"""
vtk_capture.py — Slicer-side observer for direct-manipulation interactions in
3D / slice views (drag a markup control point, move a resection bezier, etc.).

Runs INSIDE Slicer (imported by bootstrap.py). Hooks vtkCommand::StartInteractionEvent
and EndInteractionEvent on data nodes that support direct manipulation. These events
are the user_action analog for actions that bypass Qt — Qt signal taps see nothing
because the click never reaches a Qt widget; the mouse goes to the VTK render-window
interactor → VTK widget → MRML node.

Emits as `user_action` (same shape as user_capture) so the distillation pipeline's
anchor logic works without changes:

  {"type":"user_action","source":"vtk",
   "action_kind":"interaction_start"|"interaction_end",
   "module":"<current module>",
   "widget":{"class":"<vtk class>","object_name":"<node name>",
             "node_id":"<MRML id>"},
   "payload":{"control_points":[[x,y,z], ...], "n_points":N},
   "ts":<float>}

CALLBACK SAFETY: same discipline as mrml_capture — VTK swallows Python
exceptions in C++-invoked callbacks, so every observer wraps its body and
routes tracebacks to the supplied log_fn.
"""
import slicer
import vtk
import traceback

# ─── Module-level state ───────────────────────────────────────────────────────

_push = None
_log = None

_scene_obs_tags = []        # observer tags on slicer.mrmlScene
_interaction_obs_tags = {}  # node_id -> [(event_id, tag), ...]

# Classes whose nodes support direct VTK-widget manipulation. Detection via
# node.IsA(...) so subclasses (Fiducial, Curve, ROI, Plane, SlicingContour,
# Line) are included automatically.
_INTERACTION_CLASSES = (
    'vtkMRMLMarkupsNode',
)


# ─── Public entry ─────────────────────────────────────────────────────────────

def install(push_fn, log_fn=None):
    """Hook scene observers + attach interaction observers to existing nodes."""
    global _push, _log
    _push = push_fn
    _log = log_fn

    scene = slicer.mrmlScene
    if scene is None:
        if _log:
            _log("[vtk_capture] scene not ready, skipping install")
        return

    # Scene-level events. Independent from mrml_capture's identical hooks —
    # VTK supports multiple observers per event.
    try:
        cls = slicer.vtkMRMLScene
        for event_id, cb in (
            (cls.NodeAddedEvent,            _on_scene_node_added),
            (cls.NodeAboutToBeRemovedEvent, _on_scene_node_about_to_be_removed),
        ):
            tag = scene.AddObserver(event_id, cb)
            _scene_obs_tags.append((event_id, tag))
    except Exception:
        if _log:
            _log(f"[vtk_capture] scene observer install FAILED:\n{traceback.format_exc()}")
        return

    _install_existing_node_observers(scene)

    msg = (f"[vtk_capture] installed — {len(_scene_obs_tags)} scene observers, "
           f"{len(_interaction_obs_tags)} interaction observers")
    if _log:
        _log(msg)
    print("[bootstrap] " + msg, flush=True)


def _install_existing_node_observers(scene):
    try:
        n = scene.GetNumberOfNodes()
        for i in range(n):
            node = scene.GetNthNode(i)
            if node is not None:
                _attach_interaction_observer(node)
    except Exception:
        if _log:
            _log(f"[vtk_capture] _install_existing_node_observers:\n{traceback.format_exc()}")


# ─── Per-node observer lifecycle ──────────────────────────────────────────────

def _is_interaction_candidate(node) -> bool:
    """True if this node belongs to a class we tap interaction events on."""
    try:
        for cls_name in _INTERACTION_CLASSES:
            if node.IsA(cls_name):
                return True
    except Exception:
        return False
    return False


def _attach_interaction_observer(node):
    """If node supports interaction, connect Start/End observers."""
    try:
        if not _is_interaction_candidate(node):
            return
        node_id = node.GetID()
        if not node_id or node_id in _interaction_obs_tags:
            return
        tags = []
        for event_id, cb in (
            (vtk.vtkCommand.StartInteractionEvent, _on_start_interaction),
            (vtk.vtkCommand.EndInteractionEvent,   _on_end_interaction),
        ):
            try:
                tag = node.AddObserver(event_id, cb)
                tags.append((event_id, tag))
            except Exception:
                pass
        if tags:
            _interaction_obs_tags[node_id] = tags
    except Exception:
        if _log:
            _log(f"[vtk_capture] _attach_interaction_observer:\n{traceback.format_exc()}")


def _detach_interaction_observer(node):
    try:
        node_id = node.GetID()
        if not node_id:
            return
        tags = _interaction_obs_tags.pop(node_id, [])
        for _, tag in tags:
            try:
                node.RemoveObserver(tag)
            except Exception:
                pass
    except Exception:
        if _log:
            _log(f"[vtk_capture] _detach_interaction_observer:\n{traceback.format_exc()}")


# ─── Scene-level callbacks ────────────────────────────────────────────────────

@vtk.calldata_type(vtk.VTK_OBJECT)
def _on_scene_node_added(caller, event, calldata):
    try:
        node = calldata
        if node is None:
            return
        _attach_interaction_observer(node)
    except Exception:
        if _log:
            _log(f"[vtk_capture] _on_scene_node_added:\n{traceback.format_exc()}")


@vtk.calldata_type(vtk.VTK_OBJECT)
def _on_scene_node_about_to_be_removed(caller, event, calldata):
    try:
        node = calldata
        if node is None:
            return
        _detach_interaction_observer(node)
    except Exception:
        if _log:
            _log(f"[vtk_capture] _on_scene_node_about_to_be_removed:\n{traceback.format_exc()}")


# ─── Interaction callbacks ────────────────────────────────────────────────────

def _on_start_interaction(caller, event):
    try:
        node = caller
        if node is None:
            return
        _emit('interaction_start', node, _extract_payload(node))
    except Exception:
        if _log:
            _log(f"[vtk_capture] _on_start_interaction:\n{traceback.format_exc()}")


def _on_end_interaction(caller, event):
    try:
        node = caller
        if node is None:
            return
        _emit('interaction_end', node, _extract_payload(node))
    except Exception:
        if _log:
            _log(f"[vtk_capture] _on_end_interaction:\n{traceback.format_exc()}")


# ─── Payload extraction ───────────────────────────────────────────────────────

def _extract_payload(node) -> dict:
    """Class-aware payload — returns the meaningful state at interaction time."""
    payload = {}
    try:
        if node.IsA('vtkMRMLMarkupsNode'):
            n_pts = node.GetNumberOfControlPoints()
            pts = []
            for i in range(n_pts):
                pos = [0.0, 0.0, 0.0]
                node.GetNthControlPointPosition(i, pos)
                pts.append([round(pos[0], 3), round(pos[1], 3), round(pos[2], 3)])
            payload['control_points'] = pts
            payload['n_points'] = n_pts
    except Exception:
        if _log:
            _log(f"[vtk_capture] _extract_payload:\n{traceback.format_exc()}")
    return payload


# ─── Emit ─────────────────────────────────────────────────────────────────────

def _current_module_name() -> str:
    try:
        sel = slicer.util.moduleSelector()
        if sel is not None and sel.selectedModule:
            return sel.selectedModule.lower()
    except Exception:
        pass
    return ''


def _emit(action_kind: str, node, payload: dict):
    """Build a user_action record (source='vtk') and push it."""
    if _push is None:
        return
    try:
        record = {
            'type': 'user_action',
            'source': 'vtk',
            'action_kind': action_kind,
            'module': _current_module_name(),
            'widget': {
                'class': node.GetClassName() if node else None,
                'object_name': node.GetName() if node else None,
                'node_id': node.GetID() if node else None,
            },
            'payload': payload or {},
        }
        _push(record)
    except Exception:
        if _log:
            _log(f"[vtk_capture] _emit:\n{traceback.format_exc()}")


# ─── Disconnect (for hot-reload / cleanup) ────────────────────────────────────

def _disconnect_all():
    global _scene_obs_tags
    scene = slicer.mrmlScene
    if scene is not None:
        for _, tag in _scene_obs_tags:
            try:
                scene.RemoveObserver(tag)
            except Exception:
                pass
    _scene_obs_tags = []

    for node_id, tags in list(_interaction_obs_tags.items()):
        node = scene.GetNodeByID(node_id) if scene is not None else None
        if node is None:
            continue
        for _, tag in tags:
            try:
                node.RemoveObserver(tag)
            except Exception:
                pass
    _interaction_obs_tags.clear()
