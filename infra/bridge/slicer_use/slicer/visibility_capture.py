"""
visibility_capture.py — Slicer-side observer for display-node visibility
toggles (the "eye icon" in the Data module / subject-hierarchy tree).

Runs INSIDE Slicer (imported by bootstrap.py). Lives alongside
`mrml_capture.py` rather than inside it, because mrml_capture
deliberately filters display-node Modified events out of its push
stream — display nodes fire Modified on every render-state change
(hover highlight, color tweak, opacity, slice projection, …) and the
flood would drown real signal. This file emits ONLY on a *visibility
state change*, by maintaining a per-node cache of the previous
visibility values and diffing on each Modified event.

Two granularities:

  1. Node-level visibility — `displayNode.GetVisibility()` 0/1 on any
     `vtkMRMLDisplayNode` subclass. The Data tree's top-level eye icon
     toggles this.

  2. Segment-level visibility — for `vtkMRMLSegmentationDisplayNode`,
     each segment has its own visibility flag stored as a per-id map.
     Toggling the eye next to a sub-segment row in the Data tree
     mutates ONLY the segment's flag, not the node-level visibility.
     We diff the per-segment map on every Modified.

Folder / subject-hierarchy eye toggles are NOT observed directly —
they cascade to children's display nodes, which surface here as
per-leaf node_visible / segment_visible events. That's intentional:
distillation usually cares which leaves changed, not which folder.

Push event formats:

  visibility_change ─ on actual transition
    {"type": "visibility_change",
     "source": "visibility",
     "node": {"id": "vtkMRMLSegmentationNode1",
              "name": "LiverSegmentation000",
              "class": "vtkMRMLSegmentationNode"},
     "predicate": "node_visible:LiverSegmentation000" |
                  "segment_visible:LiverSegmentation000:Tumor1",
     "value": true | false,
     "ts": <float>}

  visibility_snapshot ─ at install, ONLY for non-default state
    Same shape as visibility_change but type is "visibility_snapshot".
    Default = visible; only invisible items are snapshotted (keeps
    the snapshot concise without losing distinguishable state).

CALLBACK SAFETY: VTK swallows exceptions from C++-invoked callbacks;
every observer body wraps in try/except and routes the traceback to
log_fn. A bug here will surface in /tmp/slicer_bootstrap.log instead
of disappearing silently.
"""
import slicer
import vtk
import traceback


# ─── Module-level state ───────────────────────────────────────────────────────

_push = None
_log = None

_scene_obs_tags = []     # [(event_id, tag), ...] on slicer.mrmlScene
_node_obs_tags = {}      # node_id -> [(event_id, tag), ...]
_last_state = {}         # node_id -> {"visible": bool, "segments": {seg_id: bool}}


# ─── Public entry ─────────────────────────────────────────────────────────────

def install(push_fn, log_fn=None):
    """Install scene observer + per-display-node observers + initial snapshot."""
    global _push, _log
    _push = push_fn
    _log = log_fn

    scene = slicer.mrmlScene
    if scene is None:
        if _log:
            _log("[visibility_capture] scene not ready, skipping install")
        return

    # Scene-level: track display nodes added/removed at runtime.
    try:
        cls = slicer.vtkMRMLScene
        for event_id, cb in (
            (cls.NodeAddedEvent,            _on_node_added),
            (cls.NodeAboutToBeRemovedEvent, _on_node_about_to_be_removed),
        ):
            tag = scene.AddObserver(event_id, cb)
            _scene_obs_tags.append((event_id, tag))
    except Exception:
        if _log:
            _log(f"[visibility_capture] scene observer install FAILED:\n{traceback.format_exc()}")
        return

    # Per-node observers + initial snapshot for nodes already in the scene.
    _install_existing_node_observers(scene)

    msg = (f"[visibility_capture] installed — {len(_scene_obs_tags)} scene observers, "
           f"{len(_node_obs_tags)} display-node observers")
    if _log:
        _log(msg)
    print("[bootstrap] " + msg, flush=True)


def _install_existing_node_observers(scene):
    try:
        n = scene.GetNumberOfNodes()
        for i in range(n):
            node = scene.GetNthNode(i)
            if node is None:
                continue
            if not _is_display_node(node):
                continue
            _attach_node_observer(node)
            _emit_snapshot_if_nondefault(node)
    except Exception:
        if _log:
            _log(f"[visibility_capture] _install_existing_node_observers:\n{traceback.format_exc()}")


# ─── Display-node detection ───────────────────────────────────────────────────

def _is_display_node(node):
    """True for any vtkMRMLDisplayNode subclass."""
    try:
        return bool(node.IsA("vtkMRMLDisplayNode"))
    except Exception:
        return False


def _is_segmentation_display_node(node):
    try:
        return bool(node.IsA("vtkMRMLSegmentationDisplayNode"))
    except Exception:
        return False


# ─── Per-node observer lifecycle ──────────────────────────────────────────────

def _attach_node_observer(node):
    """Add a ModifiedEvent observer on a display node + seed the cache."""
    try:
        node_id = node.GetID()
        if not node_id or node_id in _node_obs_tags:
            return
        tag = node.AddObserver(vtk.vtkCommand.ModifiedEvent, _on_display_modified)
        _node_obs_tags[node_id] = [(vtk.vtkCommand.ModifiedEvent, tag)]
        _last_state[node_id] = _read_state(node)
    except Exception:
        if _log:
            _log(f"[visibility_capture] _attach_node_observer:\n{traceback.format_exc()}")


def _detach_node_observer(node):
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
        _last_state.pop(node_id, None)
    except Exception:
        if _log:
            _log(f"[visibility_capture] _detach_node_observer:\n{traceback.format_exc()}")


# ─── State read / diff ────────────────────────────────────────────────────────

def _read_state(node):
    """Read current visibility state of a display node into a cache shape:

      {"visible": bool,
       "segments": {seg_id: bool}}     # empty for non-segmentation displays
    """
    state = {"visible": True, "segments": {}}
    try:
        state["visible"] = bool(node.GetVisibility())
    except Exception:
        pass

    if _is_segmentation_display_node(node):
        try:
            disp = node
            seg_node = disp.GetDisplayableNode()
            if seg_node is not None:
                segmentation = seg_node.GetSegmentation()
                if segmentation is not None:
                    seg_ids = vtk.vtkStringArray()
                    segmentation.GetSegmentIDs(seg_ids)
                    for i in range(seg_ids.GetNumberOfValues()):
                        sid = seg_ids.GetValue(i)
                        try:
                            state["segments"][sid] = bool(disp.GetSegmentVisibility(sid))
                        except Exception:
                            pass
        except Exception:
            if _log:
                _log(f"[visibility_capture] _read_state segments:\n{traceback.format_exc()}")
    return state


def _diff_and_emit(node, prev_state, cur_state):
    """Compare prev/cur and push one visibility_change event per changed flag."""
    if prev_state.get("visible") != cur_state.get("visible"):
        _emit_change(node, _node_predicate(node), cur_state["visible"])

    prev_seg = prev_state.get("segments", {}) or {}
    cur_seg = cur_state.get("segments", {}) or {}
    # Iterate the union: catches added segments, removed segments, and value flips.
    seg_node = _seg_node_for(node)
    seg_name = seg_node.GetName() if seg_node is not None else None
    for sid in set(prev_seg.keys()) | set(cur_seg.keys()):
        prev_v = prev_seg.get(sid)
        cur_v = cur_seg.get(sid)
        if prev_v == cur_v:
            continue
        # Removed segments fall through with cur_v is None — skip; the
        # mrml_capture path emits node_modified for the segmentation
        # node when segments are added/removed, which is the right signal
        # for that lifecycle. Visibility-change is for actual flag flips.
        if cur_v is None:
            continue
        _emit_change(node,
                     f"segment_visible:{seg_name or node.GetID()}:{sid}",
                     cur_v)


def _node_predicate(node):
    """`node_visible:<NodeName>` (or `node_visible:<class>` if name empty).

    For SegmentationDisplayNode, the user's mental model is the
    *Segmentation* node, not the display node — predicate uses the
    underlying displayable node's name."""
    try:
        target = node.GetDisplayableNode() if hasattr(node, 'GetDisplayableNode') else None
        name = (target.GetName() if target is not None else "") or ""
        if not name:
            name = node.GetName() or node.GetClassName() or "unknown"
        return f"node_visible:{name}"
    except Exception:
        return f"node_visible:{node.GetID() or 'unknown'}"


def _seg_node_for(disp):
    try:
        return disp.GetDisplayableNode()
    except Exception:
        return None


# ─── Emit ─────────────────────────────────────────────────────────────────────

def _node_metadata(node):
    """Best-effort {id, name, class} block for the event payload.

    For display nodes, prefer the displayable node's identity since
    that's what the user thinks they toggled."""
    try:
        target = node.GetDisplayableNode() if hasattr(node, 'GetDisplayableNode') else None
        if target is None:
            target = node
        return {
            "id": target.GetID() or "",
            "name": target.GetName() or "",
            "class": target.GetClassName() or "",
        }
    except Exception:
        return {"id": "", "name": "", "class": ""}


def _emit_change(node, predicate, value):
    if _push is None:
        return
    try:
        _push({
            "type": "visibility_change",
            "source": "visibility",
            "node": _node_metadata(node),
            "predicate": predicate,
            "value": bool(value),
        })
    except Exception:
        if _log:
            _log(f"[visibility_capture] _emit_change:\n{traceback.format_exc()}")


def _emit_snapshot(node, predicate, value):
    if _push is None:
        return
    try:
        _push({
            "type": "visibility_snapshot",
            "source": "visibility",
            "node": _node_metadata(node),
            "predicate": predicate,
            "value": bool(value),
        })
    except Exception:
        if _log:
            _log(f"[visibility_capture] _emit_snapshot:\n{traceback.format_exc()}")


def _emit_snapshot_if_nondefault(node):
    """At install time, emit ONLY non-default (i.e., invisible) state.

    Default for both node-level and per-segment visibility is True
    (visible). So an empty snapshot stream means nothing was hidden
    at install — which is the implicit baseline the distiller assumes."""
    state = _last_state.get(node.GetID(), {})
    if state.get("visible") is False:
        _emit_snapshot(node, _node_predicate(node), False)
    seg_node = _seg_node_for(node)
    seg_name = seg_node.GetName() if seg_node is not None else None
    for sid, v in (state.get("segments") or {}).items():
        if v is False:
            _emit_snapshot(node,
                           f"segment_visible:{seg_name or node.GetID()}:{sid}",
                           False)


# ─── Event callbacks ─────────────────────────────────────────────────────────

@vtk.calldata_type(vtk.VTK_OBJECT)
def _on_node_added(caller, event, calldata):
    try:
        node = calldata
        if node is None or not _is_display_node(node):
            return
        _attach_node_observer(node)
        # Don't snapshot on add — newly-added display nodes are
        # default-visible at construction. Any subsequent flip will
        # surface via _on_display_modified.
    except Exception:
        if _log:
            _log(f"[visibility_capture] _on_node_added:\n{traceback.format_exc()}")


@vtk.calldata_type(vtk.VTK_OBJECT)
def _on_node_about_to_be_removed(caller, event, calldata):
    try:
        node = calldata
        if node is None or not _is_display_node(node):
            return
        _detach_node_observer(node)
    except Exception:
        if _log:
            _log(f"[visibility_capture] _on_node_about_to_be_removed:\n{traceback.format_exc()}")


def _on_display_modified(caller, event):
    """ModifiedEvent on a display node: diff against cached state, emit deltas."""
    try:
        node = caller
        if node is None:
            return
        node_id = node.GetID()
        if not node_id:
            return
        prev = _last_state.get(node_id, {"visible": True, "segments": {}})
        cur = _read_state(node)
        _diff_and_emit(node, prev, cur)
        _last_state[node_id] = cur
    except Exception:
        if _log:
            _log(f"[visibility_capture] _on_display_modified:\n{traceback.format_exc()}")
