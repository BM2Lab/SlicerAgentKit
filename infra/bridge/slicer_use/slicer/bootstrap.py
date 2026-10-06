"""
bootstrap.py — injected into Slicer at startup via --python-script.

Starts two Unix domain socket servers in daemon threads:
  1. Request socket  (SLICER_SOCK, default /tmp/slicer_agent.sock)
     — request/response RPC: agent sends code, Slicer returns result
  2. Push socket     (SLICER_PUSH_SOCK, default /tmp/slicer_agent_push.sock)
     — async push: Slicer sends events to all connected listeners unprompted

ALL exec() calls are dispatched to the Qt main thread via a thread-safe work queue.
The main thread's timer drains the queue, so Qt/MRML objects are always created safely.

Request Protocol:
  Request:  {"id": "<uuid>", "code": "<python>"}\n
  Response: {"id": "<uuid>", "result": <any>, "stdout": "<str>", "error": "<str|null>"}\n

Push Protocol (newline-delimited JSON, Slicer → agent):
  {"type": "vtk_warning",   "text": "...", "ts": 1234567890.123}
  {"type": "vtk_error",     "text": "...", "ts": ...}
  {"type": "vtk_text",      "text": "...", "ts": ...}
  {"type": "python_error",  "text": "...", "ts": ...}
  {"type": "stdout",        "text": "...", "ts": ...}
  {"type": "mrml_event",    "event": "NodeAdded", "node_id": "...", "node_class": "...", "node_name": "...", "ts": ...}

VTK capture during exec:
  vtkStringOutputWindow is swapped in during capturing_exec() so that C++-triggered
  VTK warnings are intercepted. After exec, captured output is:
    - included in the RPC response stdout field
    - forwarded through the original output window (preserves Python interactor colors)
    - pushed to all push listeners as typed events

Note on permanent VTK hook:
  VTK C++ virtual dispatch does NOT call Python method overrides on vtkOutputWindow
  subclasses. A permanent hook for Python-interactor-triggered VTK warnings requires
  slicer.app.errorLogModel() observers (planned for Phase 4).

State:
  _globs persists across requests. 'slicer' and 'qt' are pre-seeded.
  Assign __result__ inside exec'd code to return a value.
"""
import socket, threading, queue, json, traceback, io, os, sys, time
import slicer, qt, vtk

# Ensure sibling scripts in this directory are importable (e.g. user_capture).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import user_capture        # noqa: E402
import mrml_capture        # noqa: E402
import vtk_capture         # noqa: E402
import module_capture      # noqa: E402
import visibility_capture  # noqa: E402

SOCK_PATH      = os.environ.get("SLICER_SOCK",      "/tmp/slicer_agent.sock")
PUSH_SOCK_PATH = os.environ.get("SLICER_PUSH_SOCK", "/tmp/slicer_agent_push.sock")
_LOG_PATH      = os.environ.get("SLICER_BOOTSTRAP_LOG", "")
PUSH_LOG_PATH  = os.environ.get("SLICER_PUSH_LOG",  "/tmp/slicer_push.jsonl")
# Optional request log (JSONL, one line per socket request); unset = off.
REQUEST_LOG_PATH = os.environ.get("SLICER_REQUEST_LOG", "")
EXEC_TIMEOUT_S = 60.0

# Persistent namespace — survives across all requests
_globs: dict = {"slicer": slicer, "qt": qt}

# Work queue: handler threads post items; main thread drains via timer
_exec_queue: queue.Queue = queue.Queue()

# Push clients
_push_clients: list = []
_push_lock = threading.Lock()


_request_log_lock = threading.Lock()


def _log_request(req: dict, t0: float, t1: float, error, result) -> None:
    """Append one request record: timing, outcome and a fingerprint of the code (not the code)."""
    if not REQUEST_LOG_PATH:
        return
    import hashlib
    code = req.get("code", "") or ""
    rec = {
        "ts_start": round(t0, 3),
        "duration_s": round(t1 - t0, 3),
        "id": req.get("id"),
        "action": req.get("action") or "raw",
        "code_sha1": hashlib.sha1(code.encode("utf-8", "replace")).hexdigest()[:12],
        "code_len": len(code),
        "ok": error is None,
        "error_head": None if error is None else str(error).strip().splitlines()[-1][:300],
        # main_thread_exec returns empty after EXEC_TIMEOUT_S while the work keeps running
        "timed_out": error is None and result is None and (t1 - t0) >= EXEC_TIMEOUT_S - 0.05,
    }
    try:
        with _request_log_lock, open(REQUEST_LOG_PATH, "a") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def _log(msg: str):
    """Thread-safe file logging (never calls print from background threads)."""
    if _LOG_PATH:
        with open(_LOG_PATH, "a") as f:
            f.write(msg + "\n")


# ── Push socket ──────────────────────────────────────────────────────────────

def push(event: dict):
    """Send a push event to all connected listeners and append to log file. Thread-safe."""
    event.setdefault("ts", time.time())
    line = json.dumps(event)
    data = line.encode() + b"\n"
    with _push_lock:
        dead = []
        for client in _push_clients:
            try:
                client.sendall(data)
            except OSError:
                dead.append(client)
        for d in dead:
            _push_clients.remove(d)

    # Append to persistent jsonl log for post-hoc inspection.
    # Best-effort only — logging failures must not break Slicer.
    try:
        if PUSH_LOG_PATH:
            with open(PUSH_LOG_PATH, "a") as f:
                f.write(line + "\n")
    except OSError:
        pass


def serve_push():
    try:
        if os.path.exists(PUSH_SOCK_PATH):
            os.remove(PUSH_SOCK_PATH)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(PUSH_SOCK_PATH)
        srv.listen(5)
        _log(f"[push] socket bound at {PUSH_SOCK_PATH}")
        while True:
            try:
                conn, _ = srv.accept()
                with _push_lock:
                    _push_clients.append(conn)
                _log("[push] client connected")
            except OSError as e:
                _log(f"[push] accept error: {e}")
    except Exception as e:
        _log(f"[push] serve_push() FATAL: {e}\n{traceback.format_exc()}")


# ── Exec ─────────────────────────────────────────────────────────────────────

def capturing_exec(code: str) -> tuple:
    """
    Run code in _globs. Capture sys.stdout/sys.stderr AND VTK warnings.
    Call ONLY from the Qt main thread.
    Returns (result, stdout_str, error_str_or_None).

    VTK output is captured via vtkStringOutputWindow swap (works for C++-triggered
    warnings), then forwarded to the original window (preserves interactor colors)
    and pushed to all push listeners.
    """
    # Local references: the exec'd code can delete module globals such as `sys` (see _STD_MODULES).
    import sys as _sys, io as _io, traceback as _tb
    old_out, old_err = _sys.stdout, _sys.stderr
    _sys.stdout = _sys.stderr = buf = _io.StringIO()

    # Swap in capture window — works for C++-triggered VTK output
    vtk_win = vtk.vtkStringOutputWindow()
    old_vtk_win = vtk.vtkOutputWindow.GetInstance()
    vtk.vtkOutputWindow.SetInstance(vtk_win)

    result = None
    error = None
    try:
        exec(code, _globs)
        result = _globs.pop("__result__", None)
    except Exception:
        error = _tb.format_exc()
    finally:
        _sys.stdout = old_out
        _sys.stderr = old_err
        vtk.vtkOutputWindow.SetInstance(old_vtk_win)

    stdout = buf.getvalue()
    vtk_out = vtk_win.GetOutput()

    # TEMPORARY: Hardcoded suppress list for known noisy warnings from SlicerLiver.
    # These clutter the Python interactor during demo. Remove when upstream fixes land.
    _SUPPRESS = (
        "Multi-selection is on",                      # qMRMLSegmentSelectorWidget Qt warning
        "GetNthFiducialLabel method is deprecated",   # vtkMRMLMarkupsFiducialNode VTK warning
    )

    if vtk_out and vtk_out.strip():
        # Forward to original window to preserve Python interactor colors
        # and push each chunk as a typed event
        for chunk in vtk_out.split("\n\n"):
            chunk = chunk.strip()
            if not chunk:
                continue
            if any(s in chunk for s in _SUPPRESS):
                continue
            if "Warning:" in chunk:
                push({"type": "vtk_warning", "text": chunk})
                old_vtk_win.DisplayWarningText(chunk + "\n")
            elif "Error:" in chunk:
                push({"type": "vtk_error", "text": chunk})
                old_vtk_win.DisplayErrorText(chunk + "\n")
            else:
                push({"type": "vtk_text", "text": chunk})
                old_vtk_win.DisplayText(chunk + "\n")
        prefix = "\n" if stdout else ""
        stdout += prefix + vtk_out

    # Filter suppressed warnings from stdout
    if stdout:
        filtered_lines = []
        for line in stdout.split("\n"):
            if not any(s in line for s in _SUPPRESS):
                filtered_lines.append(line)
        stdout = "\n".join(filtered_lines)

    # Push stdout and Python errors
    if stdout and stdout.strip():
        push({"type": "stdout", "text": stdout.strip()})
    if error:
        push({"type": "python_error", "text": error})

    # Force render update after every RPC exec — ensures visual state
    # matches data state (e.g. markup position changes, display updates).
    # Disabled: may cause crash during Slicer startup when layout not ready
    # try:
    #     lm = slicer.app.layoutManager()
    #     if lm and lm.threeDViewCount > 0:
    #         for i in range(lm.threeDViewCount):
    #             lm.threeDWidget(i).threeDView().renderWindow().Render()
    #         qt.QApplication.processEvents()
    # except Exception:
    #     pass

    return result, stdout, error


# ── Request socket ────────────────────────────────────────────────────────────

# Standard-library names this script relies on as globals. It runs as Slicer's --python-script, i.e. in
# the __main__ namespace, and some Slicer operations that run Python there (e.g. registering a scripted
# module at runtime) delete names such as `sys` from it. Restore them before each request.
_STD_MODULES = ("socket", "threading", "queue", "json", "traceback", "io", "os", "sys", "time")


def _restore_std_globals():
    import importlib
    g = globals()
    for name in _STD_MODULES:
        if name not in g:
            g[name] = importlib.import_module(name)


def _drain_exec_queue():
    """
    Called by the keepalive QTimer on the Qt main thread (every 10ms).
    Drains all pending exec requests, runs them, and wakes waiting handler threads.
    A request whose execution fails inside this function still gets an error reply (never a hang).
    """
    _restore_std_globals()
    while not _exec_queue.empty():
        try:
            code, done_event, result_box = _exec_queue.get_nowait()
        except queue.Empty:
            break
        try:
            r, o, e = capturing_exec(code)
        except BaseException:  # noqa: BLE001 - the waiting handler must always be released
            import traceback as _tb
            r, o, e = None, "", "Bridge internal error:\n" + _tb.format_exc()
        finally:
            _restore_std_globals()
        result_box[:] = [r, o, e]
        done_event.set()


def main_thread_exec(code: str, timeout: float = EXEC_TIMEOUT_S) -> tuple:
    """
    Submit code for execution on the Qt main thread and block until done.
    Safe to call from any background thread.
    """
    done_event = threading.Event()
    result_box = [None, "", None]
    _exec_queue.put((code, done_event, result_box))
    done_event.wait(timeout=timeout)
    return tuple(result_box)


def handle(conn: socket.socket):
    buf = b""
    try:
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    req = json.loads(line)
                except json.JSONDecodeError as e:
                    resp = {"id": "?", "result": None, "stdout": "", "error": f"JSON decode error: {e}"}
                    conn.sendall(json.dumps(resp).encode() + b"\n")
                    continue

                t0 = time.time()
                result, stdout, error = main_thread_exec(req["code"])
                _log_request(req, t0, time.time(), error, result)
                resp = {
                    "id":     req["id"],
                    "result": result,
                    "stdout": stdout,
                    "error":  error,
                }
                try:
                    payload = json.dumps(resp)
                except (TypeError, ValueError) as e:   # a result that is not JSON: reply, never drop
                    resp["result"] = None
                    resp["error"] = (error or "") + f"Bridge: result is not JSON-serializable ({e}); " \
                        f"repr: {repr(result)[:500]}"
                    payload = json.dumps(resp)
                try:
                    conn.sendall(payload.encode() + b"\n")
                except OSError:
                    break
    except OSError:
        pass
    finally:
        conn.close()


def serve():
    try:
        if os.path.exists(SOCK_PATH):
            os.remove(SOCK_PATH)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(SOCK_PATH)
        srv.listen(5)
        _log(f"[bootstrap] socket bound at {SOCK_PATH}")
        while True:
            try:
                conn, _ = srv.accept()
                _log("[bootstrap] client connected")
                threading.Thread(target=handle, args=(conn,), daemon=True).start()
            except OSError as e:
                _log(f"[bootstrap] accept error: {e}")
    except Exception as e:
        _log(f"[bootstrap] serve() FATAL: {e}\n{traceback.format_exc()}")


# ── Error log observer (Phase 4) ─────────────────────────────────────────────

_LOG_LEVEL_TYPE = {
    "Warning":  "log_warning",
    "Error":    "log_error",
    "Critical": "log_error",
    "Fatal":    "log_error",
    "Info":     "log_info",
    "Debug":    "log_debug",
}


def _install_error_log_observer():
    """
    Install observer on slicer.app.errorLogModel() to push ALL Slicer messages
    including those from the Python interactor — achieving true bidirectional messaging.

    Deferred via QTimer.singleShot(0) to run after the event loop starts,
    when errorLogModel is fully initialised.
    """
    try:
        model = slicer.app.errorLogModel()
        _baseline = [model.rowCount()]  # only push rows added after observer install

        def _on_rows_inserted(parent, first, last):
            # Skip rows that existed before observer install
            if last < _baseline[0]:
                return
            start = max(first, _baseline[0])
            for row in range(start, last + 1):
                # Columns: 0=Time, 1=icon, 2=Level, 3=Origin/Category, 4=Description
                level    = str(model.data(model.index(row, 2)) or "").strip()
                category = str(model.data(model.index(row, 3)) or "").strip()
                text     = str(model.data(model.index(row, 4)) or "").strip()
                if not text:
                    continue
                event_type = _LOG_LEVEL_TYPE.get(level, "log_info")
                push({"type": event_type, "level": level, "category": category, "text": text})

        model.connect("rowsInserted(QModelIndex,int,int)", _on_rows_inserted)
        _log("[push] errorLogModel observer installed")
        print("[bootstrap] errorLogModel observer installed", flush=True)
    except Exception as e:
        _log(f"[push] errorLogModel observer FAILED: {e}\n{traceback.format_exc()}")


# ── Startup ───────────────────────────────────────────────────────────────────

threading.Thread(target=serve,      daemon=True).start()
threading.Thread(target=serve_push, daemon=True).start()

# Keepalive timer: fires on Qt main thread every 10ms.
# Dual purpose: (1) keeps the event loop alive, (2) drains the exec work queue.
_keepalive = qt.QTimer()
_keepalive.setInterval(10)
_keepalive.timeout.connect(_drain_exec_queue)
_keepalive.start()

# Modal dialog auto-dismiss timer: fires periodically on the Qt main thread.
# Finds and accepts open QMessageBoxes whose text matches a known
# auto-dismissable pattern (e.g., "Distance map computation finished",
# "Resection surface initialization finished") so RPC calls are never
# blocked. Modals NOT matching the allowlist (e.g. "Save scene before
# closing?", error popups) are left alone so the user can interact with
# them manually.
_AUTO_DISMISS_PATTERNS = (
    "computed",
)

def _qt_str(obj, attr):
    """Read a Qt accessor that PythonQt may expose either as a string
    property or as a callable method. Returns '' on any failure."""
    try:
        v = getattr(obj, attr, "")
        return v() if callable(v) else (v or "")
    except Exception:
        return ""


def _auto_dismiss_modal_dialogs():
    app = qt.QApplication.instance()
    if app is None:
        return
    modal = app.activeModalWidget()
    if modal is None or not isinstance(modal, qt.QMessageBox):
        return
    parts = [
        _qt_str(modal, "windowTitle"),
        _qt_str(modal, "text"),
        _qt_str(modal, "informativeText"),
    ]
    # Some Slicer dialogs put the visible message in child QLabels rather
    # than QMessageBox.text. Walk them as a fallback so the pattern check
    # has something to match against.
    try:
        for lbl in modal.findChildren(qt.QLabel):
            parts.append(_qt_str(lbl, "text"))
    except Exception:
        pass
    haystack = " ".join(p for p in parts if p).lower()
    if any(p in haystack for p in _AUTO_DISMISS_PATTERNS):
        modal.accept()

_modal_timer = qt.QTimer()
_modal_timer.setInterval(500)
_modal_timer.timeout.connect(_auto_dismiss_modal_dialogs)
_modal_timer.start()

# Defer observer install so the event loop and errorLogModel are fully ready
qt.QTimer.singleShot(500, _install_error_log_observer)

# Defer user-action capture install for the same reason — QApplication and
# module panels need to be fully constructed before we hook the event filter.
qt.QTimer.singleShot(500, lambda: user_capture.install(push, _log))

# MRML scene observer — fills in the mrml_event events advertised in the
# protocol docstring at the top of this file.
qt.QTimer.singleShot(500, lambda: mrml_capture.install(push, _log))

# VTK widget interaction observer — captures direct-manipulation actions
# in 3D / slice views (markup drag, resection bezier, etc.) that bypass Qt.
qt.QTimer.singleShot(500, lambda: vtk_capture.install(push, _log))

# Module switch observer — captures banner-UI module changes (which
# don't surface as user_action via the panel event filter) plus a
# state-snapshot of the new module's selectors so the distiller can
# seed initial_state predicates from auto-populated widgets.
qt.QTimer.singleShot(500, lambda: module_capture.install(push, _log))

# Visibility observer — captures eye-icon toggles in the Data module
# (and anywhere else display-node visibility is toggled). Emits one
# event per actual node-visibility / per-segment-visibility transition;
# diffs against cached state to filter the stream of derivative
# Modified events that mrml_capture deliberately drops.
qt.QTimer.singleShot(500, lambda: visibility_capture.install(push, _log))

print(f"[bootstrap] socket ready at {SOCK_PATH}", flush=True)
print(f"[bootstrap] push   socket at {PUSH_SOCK_PATH}", flush=True)
