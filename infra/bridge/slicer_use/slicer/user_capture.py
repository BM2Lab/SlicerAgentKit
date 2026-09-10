"""
user_capture.py — Slicer-side Qt event filter for capturing user UI interactions.

Runs INSIDE Slicer (imported by bootstrap.py). Installs an application-wide
Qt event filter, takes a "before" snapshot of the active module's UI on each
meaningful event, defers a 200 ms "after" snapshot, diffs the two, and emits
a "user_action" event through the same push pipeline as VTK warnings.

Push event format:
  {"type": "user_action",
   "action_kind": "click" | "value_commit" | "selection_change"
                | "slider_release" | "key_commit" | "module_switch",
   "module": "<module_name>",
   "widget": {"path": ..., "class": ..., "object_name": ..., "text": ...},
   "ui_changes": [...],   # output of _diff_snapshots
   "ts": <float>}
"""
import slicer, qt
import time

# ─── Module-level state ───────────────────────────────────────────────────────

_push = None                # callable(event_dict) — set by install()
_log = None                 # optional callable(str) — set by install()
_filter_instance = None     # the installed _UserActionFilter
_in_capture = False         # re-entrancy guard for snapshot reads
_AFTER_DELAY_MS = 200       # ms to wait for slot + MRML to settle

# Feature flag — disable the 200ms snapshot-diff fallback.
# When False, the QApplication event filter still installs but exits early,
# so user_action events come ONLY from per-module signal taps.
# Toggle to True to re-enable the diff path.
_ENABLE_SNAPSHOT_DIFF = False

# Signal taps state (per-module install/disconnect)
_signal_connections = []    # list of (widget, signal_signature, callback)
_signal_module = ''         # which module currently has signals connected
_just_created = {}          # node_id -> ts of last nodeAddedByUser emit
_NODE_CREATE_SUPPRESS_S = 0.25  # suppress currentNodeChanged within this window after create
_scan_pending = False       # debounce flag for re-scan

# Defensive dedup at the _track level — final line of defense against the
# PythonQt wrapper-identity problem where the same QObject can yield Python
# wrappers with subtly different stable-keys across findChildren calls.
_connected_signal_keys = set()  # set of (stable_key, signal_signature) tuples

# Emit-level dedup cache for noisy duplicate signal deliveries.
# key -> ts of last emission; used to coalesce accidental duplicate callbacks.
_recent_emits = {}
_RECENT_EMIT_SUPPRESS_S = 0.20


# ─── Public entry ─────────────────────────────────────────────────────────────

def install(push_fn, log_fn=None):
    """Install the QApplication-wide event filter.

    push_fn: callable taking a dict event, used to emit captured records.
    log_fn:  optional thread-safe logger, only used for internal errors.
    """
    global _push, _log, _filter_instance
    _push = push_fn
    _log = log_fn

    app = qt.QApplication.instance()
    if app is None:
        if _log:
            _log("[user_capture] QApplication not ready, skipping install")
        return

    _filter_instance = _UserActionFilter()
    app.installEventFilter(_filter_instance)
    if _log:
        _log("[user_capture] event filter installed")
    print("[bootstrap] user_capture event filter installed", flush=True)

    # Hook module-switch so we re-install signal taps for the new module's panel.
    try:
        sel = slicer.util.moduleSelector()
        if sel is not None:
            sel.connect('moduleSelected(QString)', _install_signal_taps_for_module)
    except Exception as e:
        if _log:
            _log(f"[user_capture] moduleSelector hook failed: {e}")

    # Install signal taps for the currently-active module right away.
    _install_signal_taps_for_module(_current_module_name())


# ─── Event filter ─────────────────────────────────────────────────────────────

class _UserActionFilter(qt.QObject):
    def eventFilter(self, obj, event):
        # New-widget detection — when Qt finishes polishing a child, schedule
        # a debounced re-scan so dynamically created widgets get signal taps
        # without waiting for the next user action.
        try:
            if event.type() == qt.QEvent.ChildPolished and _signal_module:
                _schedule_scan()
        except Exception:
            pass

        # Pre-action intent emit — the event filter sees Qt events BEFORE any
        # slot in the connection chain runs, so emitting here lands the intent
        # record BEFORE the module handler's MRML cascade. Signal taps still
        # fire later with the final payload, giving us a head/tail pair around
        # each cascade — order in the JSONL now matches causality.
        try:
            if _is_meaningful_event(obj, event):
                kind = _classify_action(obj, event)
                if kind is not None:
                    _emit_intent(obj, kind)
        except Exception as e:
            if _log:
                _log(f"[user_capture] intent emit error: {e}")

        global _in_capture
        if not _ENABLE_SNAPSHOT_DIFF:
            return False  # signal taps are the only emit path right now
        if _in_capture:
            return False
        try:
            if not _is_meaningful_event(obj, event):
                return False
            kind = _classify_action(obj, event)
            if kind is None:
                return False
            module_before = _current_module_name()
            identity = _widget_identity(obj)

            # Snapshot now — eventFilter runs BEFORE the event is delivered
            # to the target, so widget state here is the pre-action state.
            _in_capture = True
            try:
                before = _snapshot_active_module(module_before)
            finally:
                _in_capture = False

            _schedule_after(module_before, identity, kind, before)
        except Exception as e:
            if _log:
                _log(f"[user_capture] eventFilter error: {e}")
        return False  # never block events


def _emit_intent(obj, kind: str):
    """Emit a thin `user_action_intent` record from the event filter, before
    any slot in the dispatch chain runs. Identity only — no payload, since
    the new value isn't known yet at this point in the event loop."""
    if _push is None:
        return
    identity = _widget_identity(obj)
    record = {
        'type': 'user_action',
        'source': 'intent',
        'action_kind': kind,
        'module': _current_module_name(),
        'widget': identity,
        'payload': None,
    }
    try:
        _push(record)
    except Exception as e:
        if _log:
            _log(f"[user_capture] _emit_intent failed: {e}")


# ─── Filtering noise ──────────────────────────────────────────────────────────

def _is_meaningful_event(obj, event) -> bool:
    """Whitelist filter — keep only events that plausibly mean 'user did something'."""
    try:
        et = event.type()
    except Exception:
        return False
    cls_l = type(obj).__name__.lower()

    if et == qt.QEvent.MouseButtonRelease:
        return any(kw in cls_l for kw in
                   ('button', 'checkbox', 'radio', 'slider', 'spinbox',
                    'combo', 'selector'))
    if et == qt.QEvent.KeyPress and 'lineedit' in cls_l:
        try:
            return event.key() in (qt.Qt.Key_Return, qt.Qt.Key_Enter)
        except Exception:
            return False
    if et == qt.QEvent.FocusOut:
        return 'lineedit' in cls_l or 'spinbox' in cls_l
    if et == qt.QEvent.Wheel:
        return 'slider' in cls_l or 'spinbox' in cls_l
    return False


def _classify_action(obj, event):
    """Return a short label for the action kind, or None."""
    try:
        et = event.type()
    except Exception:
        return None
    cls_l = type(obj).__name__.lower()

    if et == qt.QEvent.MouseButtonRelease:
        if 'slider' in cls_l:
            return 'slider_release'
        if 'spinbox' in cls_l:
            return 'value_commit'
        if 'combo' in cls_l or 'selector' in cls_l:
            return 'selection_change'
        if any(kw in cls_l for kw in ('button', 'checkbox', 'radio')):
            return 'click'
    if et == qt.QEvent.KeyPress:
        return 'key_commit'
    if et == qt.QEvent.FocusOut:
        return 'value_commit'
    if et == qt.QEvent.Wheel:
        return 'value_commit'
    return None


# ─── Identity ─────────────────────────────────────────────────────────────────

def _widget_identity(widget) -> dict:
    """Build a stable identity dict by walking parent chain for named ancestors."""
    cls = type(widget).__name__
    object_name = ''
    try:
        object_name = widget.objectName or ''
    except Exception:
        pass

    # Path from named ancestors (top-down)
    path_parts = []
    cur = widget
    depth = 0
    while cur is not None and depth < 30:
        try:
            n = cur.objectName or ''
        except Exception:
            n = ''
        if n and not n.startswith('qt_') and not n.startswith('_'):
            path_parts.append(n)
        try:
            cur = cur.parent()
        except Exception:
            cur = None
        depth += 1
    path_parts.reverse()
    path = '/'.join(path_parts) if path_parts else cls

    text = ''
    for attr in ('text', 'title'):
        try:
            v = getattr(widget, attr, None)
            if callable(v):
                v = v()
            if v:
                text = str(v)
                break
        except Exception:
            pass

    return {'class': cls, 'object_name': object_name, 'path': path, 'text': text}


def _current_module_name() -> str:
    try:
        sel = slicer.util.moduleSelector()
        if sel is not None and sel.selectedModule:
            return sel.selectedModule.lower()
    except Exception:
        pass
    return ''


# ─── Snapshot + diff ──────────────────────────────────────────────────────────

_WIDGET_KEYWORDS = ('button', 'checkbox', 'radio', 'spinbox', 'slider',
                    'lineedit', 'combo', 'selector', 'label')


def _is_tracked_widget_class(cls: str) -> bool:
    cl = cls.lower()
    return any(kw in cl for kw in _WIDGET_KEYWORDS)


def _read_widget_value(w):
    """Best-effort current value read. Mirrors widget.get_live_ui_tree logic."""
    try:
        if hasattr(w, 'currentSegmentID') and hasattr(w, 'currentNode'):
            n = w.currentNode()
            node_id = n.GetID() if n else None
            is_multi = hasattr(w, 'multiSelection') and w.multiSelection
            seg = (list(w.selectedSegmentIDs()) if (is_multi and w.selectedSegmentIDs())
                   else (w.currentSegmentID() if not is_multi else []))
            return {'node_id': node_id, 'segment_id': seg}
        if hasattr(w, 'currentNode'):
            n = w.currentNode()
            return n.GetID() if n else None
        if hasattr(w, 'isChecked') and hasattr(w, 'text'):
            return w.isChecked()
        if hasattr(w, 'value') and hasattr(w, 'setSingleStep'):
            return w.value()
        if hasattr(w, 'text') and hasattr(w, 'setText'):
            return w.text
        if hasattr(w, 'currentText'):
            return w.currentText
    except Exception:
        return None
    return None


def _snapshot_active_module(module_name: str) -> dict:
    """Return flat {object_name: {value, enabled, visible, qt_class}} for the module panel."""
    flat = {}
    if not module_name:
        return flat
    try:
        wr = getattr(slicer.modules, module_name).widgetRepresentation()
    except Exception:
        return flat
    if wr is None:
        return flat
    try:
        children = wr.findChildren(qt.QWidget)
    except Exception:
        return flat

    for child in children:
        try:
            name = child.objectName or ''
        except Exception:
            continue
        if not name or name.startswith('qt_') or name.startswith('_'):
            continue
        cls = type(child).__name__
        if not _is_tracked_widget_class(cls):
            continue
        if name in flat:
            continue  # de-dupe on first occurrence
        try:
            enabled = child.enabled
        except Exception:
            enabled = None
        try:
            visible = child.visible
        except Exception:
            visible = None
        flat[name] = {
            'value': _read_widget_value(child),
            'enabled': enabled,
            'visible': visible,
            'qt_class': cls,
        }
    return flat


def _diff_snapshots(before: dict, after: dict) -> list:
    """Compare two flat snapshots, return list of changes."""
    changes = []
    for k in sorted(set(before) | set(after)):
        b, a = before.get(k), after.get(k)
        if b is None and a is not None:
            changes.append({'widget': k, 'change': 'appeared', **a})
        elif a is None and b is not None:
            changes.append({'widget': k, 'change': 'disappeared'})
        else:
            d = {}
            if b.get('value') != a.get('value'):
                d['value'] = {'old': b.get('value'), 'new': a.get('value')}
            if b.get('enabled') != a.get('enabled'):
                d['enabled'] = {'old': b.get('enabled'), 'new': a.get('enabled')}
            if b.get('visible') != a.get('visible'):
                d['visible'] = {'old': b.get('visible'), 'new': a.get('visible')}
            if d:
                d['widget'] = k
                changes.append(d)
    return changes


# ─── Deferred after-snapshot + emit ───────────────────────────────────────────

def _schedule_after(module_before: str, identity: dict, kind: str, before: dict):
    """Defer the after-snapshot so the Qt slot + MRML mutations have time to run."""
    def _run_after():
        global _in_capture
        _in_capture = True
        try:
            module_after = _current_module_name()
            # Module switch — diffing across panels is meaningless.
            if module_after != module_before:
                record = {
                    'type': 'user_action',
                    'action_kind': 'module_switch',
                    'module': module_after,
                    'module_before': module_before,
                    'widget': identity,
                    'ui_changes': [],
                }
            else:
                after = _snapshot_active_module(module_before)
                record = {
                    'type': 'user_action',
                    'action_kind': kind,
                    'module': module_before,
                    'widget': identity,
                    'ui_changes': _diff_snapshots(before, after),
                }
            if _push:
                _push(record)
        except Exception as e:
            if _log:
                _log(f"[user_capture] after-snapshot error: {e}")
        finally:
            _in_capture = False

    qt.QTimer.singleShot(_AFTER_DELAY_MS, _run_after)


# ─── Per-module signal taps ───────────────────────────────────────────────────

def _disconnect_all_signal_taps():
    """Drop every signal connection installed by the previous module's panel."""
    global _signal_connections
    for widget, sig, cb in _signal_connections:
        try:
            widget.disconnect(sig, cb)
        except Exception as e:
            # If disconnect fails, old callbacks may remain connected and emit duplicates.
            if _log:
                _log(f"[user_capture] disconnect failed for {sig}: {e}")
    _signal_connections = []
    _connected_signal_keys.clear()


def _emit_signal_action(kind: str, identity: dict, payload):
    """Push a signal-sourced user_action (carries the new value directly)."""
    if _push is None:
        return
    # Coalesce duplicate node_created emits that arrive back-to-back from the same
    # widget/payload due to duplicate Qt signal connections or double deliveries.
    now = time.time()
    if kind == 'node_created':
        node_id = None
        if isinstance(payload, dict):
            node_id = payload.get('node_id')
        dedup_key = (
            kind,
            identity.get('path', ''),
            identity.get('object_name', ''),
            node_id,
        )
        last_ts = _recent_emits.get(dedup_key, 0.0)
        if (now - last_ts) < _RECENT_EMIT_SUPPRESS_S:
            if _log:
                _log(f"[user_capture] suppressed duplicate {kind} for {dedup_key}")
            return
        _recent_emits[dedup_key] = now

        # Prune stale keys opportunistically to bound cache size.
        if len(_recent_emits) > 512:
            cutoff = now - (_RECENT_EMIT_SUPPRESS_S * 10.0)
            stale = [k for k, ts in _recent_emits.items() if ts < cutoff]
            for k in stale:
                _recent_emits.pop(k, None)

    record = {
        'type': 'user_action',
        'source': 'signal',
        'action_kind': kind,
        'module': _signal_module,
        'widget': identity,
        'payload': payload,
    }
    try:
        _push(record)
    except Exception as e:
        if _log:
            _log(f"[user_capture] signal emit failed: {e}")
    # User action might have caused new widgets to appear — schedule a debounced re-scan
    _schedule_scan()


def _track(widget, sig: str, cb):
    """Connect a callback and remember it for later disconnect.

    Defensive dedup: refuses duplicate connections for the same
    (stable_key, signal_signature) pair, even if the outer scan loop
    fails to dedup (e.g. due to PythonQt wrapper churn making two
    accesses to the same QObject look like different widgets).

    Raises if the widget doesn't support `sig` — callers should wrap in try."""
    try:
        skey = _stable_key(widget)
    except Exception:
        skey = ''
    sigkey = (skey, sig)
    if sigkey in _connected_signal_keys:
        return  # already connected to this exact signal — silently skip
    widget.connect(sig, cb)
    _signal_connections.append((widget, sig, cb))
    _connected_signal_keys.add(sigkey)


def _stable_key(widget) -> str:
    """Stable string key for a Qt widget that survives PythonQt wrapper churn.
    PythonQt produces fresh Python wrappers for the same QObject each access,
    so id(widget) is unreliable. Use the widget's path + class instead."""
    identity = _widget_identity(widget)
    return identity['path'] + '#' + identity['class']


def _is_descendant_of_connected(w, connected_keys: set) -> bool:
    """True if any ancestor of w has a stable key in connected_keys."""
    try:
        cur = w.parent()
    except Exception:
        return False
    depth = 0
    while cur is not None and depth < 30:
        try:
            if _stable_key(cur) in connected_keys:
                return True
        except Exception:
            pass
        try:
            cur = cur.parent()
        except Exception:
            return False
        depth += 1
    return False


def _scan_and_connect_new_widgets():
    """Idempotent — scan the active module's panel, connect any widget that
    isn't already tapped and isn't a descendant of an already-tapped widget.
    Used for both the initial install and dynamic re-scans triggered by user actions."""
    if not _signal_module:
        return
    try:
        wr = getattr(slicer.modules, _signal_module).widgetRepresentation()
    except Exception:
        return
    if wr is None:
        return
    try:
        children = wr.findChildren(qt.QWidget)
    except Exception:
        return

    # Dedup by stable string key (path+class), not id() — PythonQt wrapper identity
    # is not stable across findChildren calls, so id() lets duplicates slip through.
    connected_keys = {_stable_key(cw) for cw, _, _ in _signal_connections}
    seen_keys = set(connected_keys)
    new_count = 0

    for w in children:
        try:
            name = w.objectName or ''
        except Exception:
            continue
        if not name or name.startswith('qt_') or name.startswith('_'):
            continue
        try:
            key = _stable_key(w)
        except Exception:
            continue
        if key in seen_keys:
            continue
        seen_keys.add(key)
        if _is_descendant_of_connected(w, connected_keys):
            continue
        try:
            if _connect_one(w, name):
                new_count += 1
                connected_keys.add(key)
        except Exception as e:
            if _log:
                _log(f"[user_capture] connect failed for {name}: {e}")

    if new_count > 0 and _log:
        _log(f"[user_capture] +{new_count} signal taps "
             f"(module={_signal_module}, total={len(_signal_connections)})")


def _install_signal_taps_for_module(module_name):
    """Module switch — disconnect previous taps, then scan the new module's panel."""
    global _signal_module
    module_name = (module_name or '').lower()
    if module_name == _signal_module:
        return
    _disconnect_all_signal_taps()
    _signal_module = module_name
    if not module_name:
        return
    _scan_and_connect_new_widgets()
    if _log:
        _log(f"[user_capture] signal taps installed for module={module_name} "
             f"count={len(_signal_connections)}")


def _schedule_scan():
    """Debounced re-scan to pick up dynamically created widgets after user actions."""
    global _scan_pending
    if _scan_pending:
        return
    _scan_pending = True

    def _do():
        global _scan_pending
        _scan_pending = False
        try:
            _scan_and_connect_new_widgets()
        except Exception as e:
            if _log:
                _log(f"[user_capture] re-scan error: {e}")

    qt.QTimer.singleShot(500, _do)


def _connect_one(w, name: str) -> bool:
    """Pick the right signal(s) for this widget and connect tap(s).
    Returns True if at least one signal was connected."""
    cls_l = type(w).__name__.lower()
    identity = _widget_identity(w)

    # Order matters: most specific first.

    # qMRMLSegmentSelectorWidget — composite picker with THREE signals:
    #   currentNodeChanged(vtkMRMLNode*)            → segmentation_node_selected
    #     (user picks WHICH segmentation node to use)
    #   currentSegmentChanged(QString)              → segment_selected (single)
    #     (user picks one segment within that node — single-select mode)
    #   segmentSelectionChanged(QStringList)        → segment_selected (multi)
    #     (user toggles segments — multi-select mode)
    # Multi-select widgets (e.g. InputSegmentSelectorWidget) only fire the
    # third signal; single-select widgets only fire the second. Connecting
    # both is harmless — they're mutually exclusive at runtime.
    if hasattr(w, 'currentSegmentID') and hasattr(w, 'currentNode'):
        cb_node = (lambda node=None, _id=identity:
                   _emit_signal_action('segmentation_node_selected', _id, {
                       'node_id': node.GetID() if node else None,
                       'node_name': node.GetName() if node else None}))
        cb_seg_one = (lambda seg_id='', _id=identity:
                      _emit_signal_action('segment_selected', _id,
                                          {'segment_id': seg_id}))
        cb_seg_many = (lambda seg_ids=None, _id=identity:
                       _emit_signal_action('segment_selected', _id, {
                           'segment_ids': list(seg_ids) if seg_ids else []}))
        connected_any = False
        for sig, cb in (
            ('currentNodeChanged(vtkMRMLNode*)', cb_node),
            ('currentSegmentChanged(QString)', cb_seg_one),
            ('segmentSelectionChanged(QStringList)', cb_seg_many),
        ):
            try:
                _track(w, sig, cb)
                connected_any = True
            except Exception:
                pass
        return connected_any

    # qMRMLNodeComboBox / qMRMLCheckableNodeComboBox — node payload.
    # Two signals:
    #   nodeAddedByUser     → emit node_created (user clicked "Create new …")
    #   currentNodeChanged  → emit node_selected, but DEFERRED ~60ms so that
    #                         a same-node nodeAddedByUser landing right after
    #                         can suppress the selection (Qt fires changed
    #                         BEFORE addedByUser, so we must defer to dedupe).
    # NOT connecting nodeAboutToBeRemoved — that fires for ANY scene removal of
    # a matching node, not just user-initiated. Belongs to the future MRML
    # observer, not user_capture.
    if hasattr(w, 'currentNode') and hasattr(w, 'setCurrentNode'):
        connected_any = False

        def _on_added(node, _id=identity):
            if node is None:
                return
            try:
                nid = node.GetID()
                _just_created[nid] = time.time()
                _emit_signal_action('node_created', _id, {
                    'node_id': nid,
                    'node_name': node.GetName(),
                    'node_class': node.GetClassName(),
                })
            except Exception:
                pass

        def _on_changed(node, _id=identity):
            if node is None:
                _emit_signal_action('node_selected', _id,
                                    {'node_id': None, 'node_name': None})
                return
            try:
                nid = node.GetID()
                nname = node.GetName()
            except Exception:
                return

            def _maybe_emit():
                ts0 = _just_created.get(nid)
                if ts0 and (time.time() - ts0) < _NODE_CREATE_SUPPRESS_S:
                    return  # creation already emitted by _on_added — skip the selection
                _emit_signal_action('node_selected', _id,
                                    {'node_id': nid, 'node_name': nname})

            qt.QTimer.singleShot(60, _maybe_emit)

        for sig, cb in (('nodeAddedByUser(vtkMRMLNode*)', _on_added),
                        ('currentNodeChanged(vtkMRMLNode*)', _on_changed)):
            try:
                _track(w, sig, cb)
                connected_any = True
            except Exception:
                pass

        # Checkable variant (qMRMLCheckableNodeComboBox) — toggling a check
        # fires checkedNodesChanged() (no args), which currentNodeChanged
        # does NOT pick up. Tap it separately and read checkedNodes() at emit time.
        if hasattr(w, 'checkedNodes'):
            def _on_checked(_w=w, _id=identity):
                try:
                    nodes = _w.checkedNodes() or []
                    payload = [{'id': n.GetID(), 'name': n.GetName()}
                               for n in nodes if n is not None]
                except Exception:
                    payload = []
                _emit_signal_action('node_check_changed', _id,
                                    {'checked_nodes': payload})
            try:
                _track(w, 'checkedNodesChanged()', _on_checked)
                connected_any = True
            except Exception:
                pass

        return connected_any

    # CheckBox / RadioButton — checked state
    if 'checkbox' in cls_l or 'radiobutton' in cls_l:
        cb = (lambda checked=False, _id=identity:
              _emit_signal_action('toggled', _id, {'checked': bool(checked)}))
        try:
            _track(w, 'toggled(bool)', cb)
            return True
        except Exception:
            return False

    # PushButton / ToolButton — clicks
    if 'pushbutton' in cls_l or 'toolbutton' in cls_l:
        cb = (lambda *_args, _id=identity:
              _emit_signal_action('button_clicked', _id, None))
        try:
            _track(w, 'clicked()', cb)
            return True
        except Exception:
            return False

    # SpinBox / DoubleSpinBox — final value via editingFinished
    if 'spinbox' in cls_l:
        cb = (lambda _w=w, _id=identity:
              _emit_signal_action('value_changed', _id,
                                  {'value': _read_widget_value(_w)}))
        try:
            _track(w, 'editingFinished()', cb)
            return True
        except Exception:
            return False

    # Slider / ctkSliderWidget — drag end (or valueChanged for ctk)
    if 'slider' in cls_l:
        cb = (lambda _w=w, _id=identity:
              _emit_signal_action('slider_released', _id,
                                  {'value': _read_widget_value(_w)}))
        try:
            _track(w, 'sliderReleased()', cb)
            return True
        except Exception:
            cb2 = (lambda val=0.0, _id=identity:
                   _emit_signal_action('value_changed', _id, {'value': val}))
            try:
                _track(w, 'valueChanged(double)', cb2)
                return True
            except Exception:
                return False

    # ComboBox — text
    if 'combobox' in cls_l:
        cb = (lambda text='', _id=identity:
              _emit_signal_action('combo_changed', _id, {'text': text}))
        try:
            _track(w, 'currentTextChanged(QString)', cb)
            return True
        except Exception:
            return False

    # LineEdit — final text
    if 'lineedit' in cls_l:
        cb = (lambda _w=w, _id=identity:
              _emit_signal_action('text_committed', _id, {'text': _w.text}))
        try:
            _track(w, 'editingFinished()', cb)
            return True
        except Exception:
            return False

    return False
