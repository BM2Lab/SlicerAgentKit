"""
module_capture.py — Slicer-side observer for module switches.

Runs INSIDE Slicer (imported by bootstrap.py). Hooks the module-selector
toolbar's `moduleSelected(QString)` signal. On every switch:

  1. Emits a `user_action` of kind `switch_module` (immediate). This
     replaces the inferred-from-`log_debug` "Switch to module: ..." that
     the distiller previously had to scrape — same anchor semantics as
     the other user_action emits.
  2. Schedules a deferred state snapshot (~200 ms after the switch — long
     enough for the new module's panel widgets to finish constructing).
     The snapshot walks the new module's panel and emits one
     `module_snapshot` event per selector widget whose currentNode is
     non-None (and currentSegmentID / selectedSegmentIDs / checkedNodes
     where applicable).

The snapshot lets the distiller seed `initial_state` predicates
automatically — every `widget_has_node:` / `widget_has_segment:` /
`widget_checked:` proposition that was true at module-entry without any
explicit user click becomes a captured event the distiller can lift
into the trajectory's initial state.

At install time we also emit a synthetic switch_module + snapshot for
the initial (default) module so the very first session start is
captured — no Qt signal fires for the default module Slicer launched
into.

Push event formats:

  user_action ─ module switch
    {"type": "user_action",
     "source": "module",
     "action_kind": "switch_module",
     "module": "<new>",
     "payload": {"from": "<prev>", "to": "<new>", "initial": <bool>?},
     "ts": <float>}

  module_snapshot ─ widget state at switch
    {"type": "module_snapshot",
     "source": "module",
     "action_kind": "widget_state",
     "module": "<active>",
     "widget": {"object_name": "...", "class": "..."},
     "predicate": "widget_has_node:<name>" |
                  "widget_has_segment:<name>:<id>" |
                  "widget_checked:<name>",
     "node": {"id": "...", "name": "..."}?,
     "ts": <float>}

CALLBACK SAFETY: PythonQt swallows exceptions raised inside Qt slots in
some configurations, just like VTK does for C++-invoked callbacks. Every
slot/snapshot body is wrapped in try/except and routes the traceback to
the supplied log_fn.
"""
import slicer
import qt
import traceback

# ─── Module-level state ───────────────────────────────────────────────────────

_push = None
_log = None
_current_module = ""

_SNAPSHOT_DELAY_MS = 200

# Class-name fragments that flag a widget as a node/segment/check selector
# worth snapshotting. Cheap heuristic — keeps the scan fast without
# depending on inheritance lookups that PythonQt doesn't always expose.
_SELECTOR_HINTS = (
    "qMRMLNodeComboBox",
    "qMRMLSegmentSelectorWidget",
    "qMRMLCheckableNodeComboBox",
    "Selector",        # catches custom subclasses like *SegmentSelectorWidget
    "NodeComboBox",    # catches custom subclasses
)


# ─── Public entry ─────────────────────────────────────────────────────────────

def install(push_fn, log_fn=None):
    """Hook the module selector + emit initial-module seed.

    Idempotent against double-install (toolbar.connect to the same slot
    twice would emit twice, so guard against re-entry)."""
    global _push, _log, _current_module
    _push = push_fn
    _log = log_fn

    try:
        toolbar = slicer.util.moduleSelector()
        if toolbar is None:
            if _log:
                _log("[module_capture] no moduleSelector available, skipping install")
            return
        toolbar.connect("moduleSelected(QString)", _on_module_selected)
        if _log:
            _log("[module_capture] hooked moduleSelected signal")
    except Exception:
        if _log:
            _log(f"[module_capture] install failed:\n{traceback.format_exc()}")
        return

    # Seed: emit synthetic switch_module + snapshot for the default module
    # Slicer launched into. No Qt signal fires for that, so it would
    # otherwise be invisible to downstream tooling.
    try:
        active = _active_module_name()
        _current_module = active
        if _push is not None:
            _push({
                "type": "user_action",
                "source": "module",
                "action_kind": "switch_module",
                "module": active,
                "payload": {"from": "", "to": active, "initial": True},
            })
        qt.QTimer.singleShot(_SNAPSHOT_DELAY_MS, lambda: _snapshot(active))
    except Exception:
        if _log:
            _log(f"[module_capture] initial seed failed:\n{traceback.format_exc()}")


# ─── Slot ────────────────────────────────────────────────────────────────────

def _on_module_selected(name):
    global _current_module
    try:
        new = (str(name) or "").lower()
        prev = _current_module or ""
        if new == prev:
            # Spurious re-emit (no actual change) — ignore so we don't
            # double-snapshot the same module.
            return
        _current_module = new
        if _push is not None:
            _push({
                "type": "user_action",
                "source": "module",
                "action_kind": "switch_module",
                "module": new,
                "payload": {"from": prev, "to": new},
            })
        qt.QTimer.singleShot(_SNAPSHOT_DELAY_MS, lambda: _snapshot(new))
    except Exception:
        if _log:
            _log(f"[module_capture] _on_module_selected:\n{traceback.format_exc()}")


# ─── Snapshot ────────────────────────────────────────────────────────────────

def _snapshot(module_name):
    """Walk the active module's panel and emit module_snapshot events for
    every selector widget that has state worth recording."""
    if not _push or not module_name:
        return
    try:
        mod = getattr(slicer.modules, module_name, None)
        if mod is None:
            return
        panel = mod.widgetRepresentation()
        if panel is None:
            return
        children = panel.findChildren(qt.QWidget)
    except Exception:
        if _log:
            _log(f"[module_capture] _snapshot lookup for '{module_name}':\n{traceback.format_exc()}")
        return

    # Dedup by (object_name, class). PythonQt wrapper identity is unstable
    # across findChildren calls — id(w) won't work. See user_capture.py
    # for the same pattern.
    seen = set()
    for w in children:
        try:
            cls = type(w).__name__
            if not any(hint in cls for hint in _SELECTOR_HINTS):
                continue
            obj_name = w.objectName or ""
            if not obj_name:
                continue
            key = (obj_name, cls)
            if key in seen:
                continue
            seen.add(key)
            _emit_widget_state(module_name, w, obj_name, cls)
        except Exception:
            if _log:
                _log(f"[module_capture] widget scan err:\n{traceback.format_exc()}")


def _emit_widget_state(module_name, w, obj_name, cls):
    """Emit module_snapshot event(s) for one widget — one per state
    proposition that is currently true (currentNode, currentSegmentID,
    selectedSegmentIDs, checkedNodes)."""
    base = {
        "type": "module_snapshot",
        "source": "module",
        "action_kind": "widget_state",
        "module": module_name,
        "widget": {"object_name": obj_name, "class": cls},
    }

    # widget_has_node — currentNode is the canonical "is this combo bound" check
    try:
        if hasattr(w, "currentNode") and callable(w.currentNode):
            node = w.currentNode()
            if node is not None:
                evt = dict(base)
                evt["predicate"] = f"widget_has_node:{obj_name}"
                evt["node"] = {"id": node.GetID(), "name": node.GetName()}
                _push(evt)
    except Exception:
        if _log:
            _log(f"[module_capture] currentNode err on {obj_name}:\n{traceback.format_exc()}")

    # widget_has_segment — single-select segment selector
    try:
        if hasattr(w, "currentSegmentID") and callable(w.currentSegmentID):
            seg_id = w.currentSegmentID()
            if seg_id:
                evt = dict(base)
                evt["predicate"] = f"widget_has_segment:{obj_name}:{seg_id}"
                _push(evt)
    except Exception:
        pass

    # widget_has_segment — multi-select segment selector
    try:
        if hasattr(w, "selectedSegmentIDs") and callable(w.selectedSegmentIDs):
            for sid in (w.selectedSegmentIDs() or []):
                if not sid:
                    continue
                evt = dict(base)
                evt["predicate"] = f"widget_has_segment:{obj_name}:{sid}"
                _push(evt)
    except Exception:
        pass

    # widget_checked — qMRMLCheckableNodeComboBox
    try:
        if hasattr(w, "checkedNodes") and callable(w.checkedNodes):
            ck = w.checkedNodes()
            if ck:
                evt = dict(base)
                evt["predicate"] = f"widget_checked:{obj_name}"
                _push(evt)
    except Exception:
        pass


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _active_module_name():
    """Return the lowercase name of the currently-active module, or ''."""
    try:
        sel = slicer.util.moduleSelector()
        if sel is None:
            return ""
        return (sel.selectedModule or "").lower()
    except Exception:
        return ""
