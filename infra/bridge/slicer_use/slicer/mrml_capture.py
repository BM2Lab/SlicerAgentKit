"""
mrml_capture.py — Slicer-side observer for MRML scene events.

Runs INSIDE Slicer (imported by bootstrap.py). Hooks scene-level
NodeAdded / NodeAboutToBeRemoved on slicer.mrmlScene plus per-node
ModifiedEvent on every tracked node, and emits `mrml_event` records
through the same push() pipeline as user_capture and the errorLogModel
observer.

Push event format:
  {"type":"mrml_event",
   "kind":"node_added"|"node_removed"|"node_modified"|"batch_end",
   "node_id":"vtkMRMLScalarVolumeNode1",
   "node_name":"MRHead",
   "node_class":"vtkMRMLScalarVolumeNode",
   "ts":<float>}

CALLBACK SAFETY: VTK silently swallows Python exceptions raised inside
C++-invoked callbacks. Every observer callback below wraps its body in
try/except and routes the traceback to the supplied log_fn, so a buggy
callback shows up in /tmp/slicer_bootstrap.log instead of disappearing
without trace.
"""
import slicer
import vtk
import time
import traceback

# ─── Module-level state ───────────────────────────────────────────────────────

_push = None              # callable(event_dict) — set by install()
_log = None               # optional callable(str) — set by install()

_scene_obs_tags = []      # [(event_id, tag), ...] on slicer.mrmlScene
_node_obs_tags = {}       # node_id -> [(event_id, tag), ...]
_last_modified = {}       # node_id -> ts of last node_modified emit
_MOD_THROTTLE_S = 0.2     # debounce window per node for ModifiedEvent

# In-process subscribers that receive every emitted mrml_event record
# alongside the normal push() pipeline. Used by bridge actions to capture
# events fired during the action's execution window (see action_signal_registry
# in the domain config + widget.py `_open_mrml_tap` / `_close_mrml_tap`).
_subscribers = []         # list[callable(record_dict)]


def add_subscriber(fn):
    """Register a callback that fires for every mrml_event emit.

    The callback receives the same dict shape that gets pushed over the
    push socket (see module docstring for fields). Subscribers are called
    AFTER push() — they do not affect the wire stream.
    """
    if fn not in _subscribers:
        _subscribers.append(fn)


def remove_subscriber(fn):
    """Unregister a previously added subscriber. Idempotent."""
    if fn in _subscribers:
        _subscribers.remove(fn)

# ModifiedEvent gets skipped for these classes — they fire on every
# mouse move (camera) or every layout change (slice/view) and would
# flood the log. NodeAdded / NodeRemoved are still tracked for them.
_NOISE_MODIFIED_CLASSES = {
    'vtkMRMLCameraNode',
    'vtkMRMLViewNode',
    'vtkMRMLSliceNode',
    'vtkMRMLSliceCompositeNode',
    'vtkMRMLLayoutNode',
    'vtkMRMLInteractionNode',
    'vtkMRMLSelectionNode',
    'vtkMRMLCrosshairNode',
    'vtkMRMLClipNode',
}


# ─── Public entry ─────────────────────────────────────────────────────────────

def install(push_fn, log_fn=None):
    """Install scene observers + per-node observers on existing nodes."""
    global _push, _log
    _push = push_fn
    _log = log_fn

    scene = slicer.mrmlScene
    if scene is None:
        if _log:
            _log("[mrml_capture] scene not ready, skipping install")
        return

    # Scene-level events
    try:
        cls = slicer.vtkMRMLScene
        for event_id, cb in (
            (cls.NodeAddedEvent,            _on_node_added),
            (cls.NodeAboutToBeRemovedEvent, _on_node_about_to_be_removed),
            (cls.EndBatchProcessEvent,      _on_batch_end),
        ):
            tag = scene.AddObserver(event_id, cb)
            _scene_obs_tags.append((event_id, tag))
    except Exception:
        if _log:
            _log(f"[mrml_capture] scene observer install FAILED:\n{traceback.format_exc()}")
        return

    # Per-node observers for nodes that already exist in the scene
    _install_existing_node_observers(scene)

    msg = (f"[mrml_capture] installed — {len(_scene_obs_tags)} scene observers, "
           f"{len(_node_obs_tags)} node observers")
    if _log:
        _log(msg)
    print("[bootstrap] " + msg, flush=True)


def _install_existing_node_observers(scene):
    """Walk the existing scene and attach ModifiedEvent observers."""
    try:
        n = scene.GetNumberOfNodes()
        for i in range(n):
            node = scene.GetNthNode(i)
            if node is not None:
                _attach_node_observer(node)
    except Exception:
        if _log:
            _log(f"[mrml_capture] _install_existing_node_observers:\n{traceback.format_exc()}")


# ─── Per-node observer lifecycle ──────────────────────────────────────────────

def _attach_node_observer(node):
    """Add ModifiedEvent observer on this node, unless it's in the noise list.

    Skip rules (in order):
      1. Class name is in _NOISE_MODIFIED_CLASSES (camera/view/slice/layout/...)
      2. Class name contains 'Display' — display nodes' modifications are almost
         always derivative (highlight on hover, render-state, view-driven). When
         a display change reflects real user intent (visibility, color), it
         flows through Qt and is captured by user_capture instead. Skipping
         ModifiedEvent on display nodes loses nothing distillation-relevant
         and removes the hover-flood noise on 3D-view markup widgets.
    """
    try:
        cls_name = node.GetClassName()
        if cls_name in _NOISE_MODIFIED_CLASSES:
            return
        if 'Display' in cls_name:
            return
        node_id = node.GetID()
        if not node_id or node_id in _node_obs_tags:
            return
        tag = node.AddObserver(vtk.vtkCommand.ModifiedEvent, _on_node_modified)
        _node_obs_tags[node_id] = [(vtk.vtkCommand.ModifiedEvent, tag)]
    except Exception:
        if _log:
            _log(f"[mrml_capture] _attach_node_observer:\n{traceback.format_exc()}")


def _detach_node_observer(node):
    """Remove our ModifiedEvent observer before this node is destroyed."""
    try:
        node_id = node.GetID()
        if not node_id:
            return
        tags = _node_obs_tags.pop(node_id, [])
        for _, tag in tags:
            try:
                node.RemoveObserver(tag)
            except Exception:
                pass
        _last_modified.pop(node_id, None)
    except Exception:
        if _log:
            _log(f"[mrml_capture] _detach_node_observer:\n{traceback.format_exc()}")


# ─── Event callbacks — EVERY ONE wrapped in try/except ────────────────────────

@vtk.calldata_type(vtk.VTK_OBJECT)
def _on_node_added(caller, event, calldata):
    try:
        node = calldata
        if node is None:
            return
        _attach_node_observer(node)
        _emit('node_added', node)
    except Exception:
        if _log:
            _log(f"[mrml_capture] _on_node_added:\n{traceback.format_exc()}")


@vtk.calldata_type(vtk.VTK_OBJECT)
def _on_node_about_to_be_removed(caller, event, calldata):
    try:
        node = calldata
        if node is None:
            return
        # Emit BEFORE detach, while the node is still valid.
        _emit('node_removed', node)
        _detach_node_observer(node)
    except Exception:
        if _log:
            _log(f"[mrml_capture] _on_node_about_to_be_removed:\n{traceback.format_exc()}")


def _on_node_modified(caller, event):
    try:
        node = caller
        if node is None:
            return
        node_id = node.GetID()
        if not node_id:
            return
        # Per-node throttle so high-frequency modifications don't flood.
        now = time.time()
        last = _last_modified.get(node_id, 0.0)
        if (now - last) < _MOD_THROTTLE_S:
            return
        _last_modified[node_id] = now
        _emit('node_modified', node)
    except Exception:
        if _log:
            _log(f"[mrml_capture] _on_node_modified:\n{traceback.format_exc()}")


def _on_batch_end(caller, event):
    try:
        if _push is None:
            return
        _push({
            'type': 'mrml_event',
            'kind': 'batch_end',
            'observed_nodes': len(_node_obs_tags),
        })
    except Exception:
        if _log:
            _log(f"[mrml_capture] _on_batch_end:\n{traceback.format_exc()}")


# ─── Emit helper ──────────────────────────────────────────────────────────────

def _emit(kind: str, node, extra=None):
    """Build a uniform mrml_event record and push it."""
    if _push is None:
        return
    try:
        record = {
            'type': 'mrml_event',
            'kind': kind,
            'node_id': node.GetID() if node else None,
            'node_name': node.GetName() if node else None,
            'node_class': node.GetClassName() if node else None,
        }
        if extra:
            record.update(extra)
        _push(record)
        # Fan out to in-process subscribers (action taps). Each callback
        # is shielded so a buggy subscriber cannot disrupt the push stream
        # or other subscribers.
        for sub in _subscribers:
            try:
                sub(record)
            except Exception:
                if _log:
                    _log(f"[mrml_capture] subscriber {sub!r}:\n{traceback.format_exc()}")
    except Exception:
        if _log:
            _log(f"[mrml_capture] _emit:\n{traceback.format_exc()}")


# ─── Disconnect (for hot-reload / cleanup) ────────────────────────────────────

def _disconnect_all():
    """Reverse install — remove every observer this module installed."""
    global _scene_obs_tags
    scene = slicer.mrmlScene
    if scene is not None:
        for _, tag in _scene_obs_tags:
            try:
                scene.RemoveObserver(tag)
            except Exception:
                pass
    _scene_obs_tags = []

    for node_id, tags in list(_node_obs_tags.items()):
        node = scene.GetNodeByID(node_id) if scene is not None else None
        if node is None:
            continue
        for _, tag in tags:
            try:
                node.RemoveObserver(tag)
            except Exception:
                pass
    _node_obs_tags.clear()
    _last_modified.clear()
