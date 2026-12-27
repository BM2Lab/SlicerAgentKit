"""
inject.py — Send a single action to a running Slicer session (SlicerAgentKit).

Requires Slicer started with infra/start_slicer.py (GUI, Bridge socket).

Usage:
  python3 inject.py <qualified_action> [key=value ...]
  python3 inject.py <namespace> <action> [key=value ...]

Examples:
  python3 inject.py scene.get_scene_state
  python3 inject.py volume.list_volumes
  python3 inject.py volume.get_volume_info node_id=vtkMRMLScalarVolumeNode1
  python3 inject.py segmentation.list_segments seg_node_id=vtkMRMLSegmentationNode1
  python3 inject.py visualization.set_named_view look_from_axis=3 segment_opacity_3d=0.35
  python3 inject.py visualization.capture_screenshot output_path=/tmp/v.png view=3d

  # Shorthand (namespace + action as two args):
  python3 inject.py volume list_volumes
  python3 inject.py scene get_scene_state

  # List available actions:
  python3 inject.py --list
  python3 inject.py --list volume

  # Watch push events from Slicer in real time (Ctrl-C to stop):
  python3 inject.py --watch

  # Tail persisted push log (jsonl):
  # Prefer the path printed by start_slicer.py under cache/scratch/
  python3 inject.py --log
  python3 inject.py --log 50 --filter vtk_warning

Optional action log (JSONL, one line per action call; unset = off):
  SLICER_AGENTKIT_ACTION_LOG=/path/actions.jsonl   (+ SLICER_AGENTKIT_LOG_TAG to label the lines)
"""
import ast
import json
import socket
import sys
import uuid
from pathlib import Path
import datetime
import os
import time

# Ensure inject.py can import sibling load_env_local when run as script.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from load_env_local import load_env_local  # noqa: E402

load_env_local()

SOCK_PATH = "/tmp/slicer_agent.sock"
PUSH_SOCK_PATH = "/tmp/slicer_agent_push.sock"
PUSH_LOG_PATH = os.environ.get("SLICER_PUSH_LOG", "/tmp/slicer_push.jsonl")
ACTION_LOG_PATH = os.environ.get("SLICER_AGENTKIT_ACTION_LOG") or os.environ.get("SLICERSEG_ACTION_LOG", "")
_CURRENT_ACTION = None          # sent with each request so the Slicer-side log can attribute it
_RPC_STATS = {"calls": 0, "seconds": 0.0}
sys.path.insert(0, str(Path(__file__).resolve().parent / "bridge"))

import slicer_use.actions  # noqa: E402  — triggers all registrations
from slicer_use.controller.service import controller  # noqa: E402


def parse_kwargs(args):
    kwargs = {}
    for a in args:
        if "=" not in a:
            print(f"  skip unparseable arg: {a!r}")
            continue
        k, _, v = a.partition("=")
        try:
            kwargs[k] = ast.literal_eval(v)
        except Exception:
            kwargs[k] = v
    return kwargs


def rpc(code: str) -> dict:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.connect(SOCK_PATH)
    except FileNotFoundError:
        print("ERROR: No Slicer session found. Run start_slicer.py first.")
        sys.exit(1)
    t0 = time.time()
    req = json.dumps({"id": str(uuid.uuid4()), "code": code, "action": _CURRENT_ACTION}).encode() + b"\n"
    s.sendall(req)
    buf = b""
    while b"\n" not in buf:
        chunk = s.recv(65536)
        if not chunk:
            print("ERROR: Socket closed unexpectedly.")
            sys.exit(1)
        buf += chunk
    s.close()
    _RPC_STATS["calls"] += 1
    _RPC_STATS["seconds"] += time.time() - t0
    return json.loads(buf.split(b"\n", 1)[0])


def _jsonable(v, limit: int = 300):
    try:
        txt = json.dumps(v)
    except TypeError:
        txt = json.dumps(repr(v))
    return json.loads(txt) if len(txt) <= limit else txt[:limit] + "...(truncated)"


def log_action(action: str, kwargs: dict, t0: float, ok: bool, error: str | None) -> None:
    """Append one action record (timing, outcome, socket round trips) when SLICER_AGENTKIT_ACTION_LOG is set."""
    if not ACTION_LOG_PATH:
        return
    rec = {"ts_start": round(t0, 3), "duration_s": round(time.time() - t0, 3), "action": action,
           "kwargs": {k: _jsonable(v) for k, v in kwargs.items()}, "ok": ok,
           "error_head": None if error is None else error.strip().splitlines()[-1][:300],
           "rpc_calls": _RPC_STATS["calls"], "rpc_s": round(_RPC_STATS["seconds"], 3),
           "pid": os.getpid(), "tag": os.environ.get("SLICER_AGENTKIT_LOG_TAG") or os.environ.get("SLICERSEG_LOG_TAG")}
    try:
        Path(ACTION_LOG_PATH).parent.mkdir(parents=True, exist_ok=True)
        with open(ACTION_LOG_PATH, "a") as f:
            f.write(json.dumps(rec) + "\n")
    except OSError:
        pass


def print_list(namespace_filter: str | None = None):
    """Print available actions grouped by namespace."""
    schemas = controller.schemas(depth=1)
    for ns_entry in schemas:
        ns = ns_entry["namespace"]
        if namespace_filter and ns != namespace_filter:
            continue
        print(f"\n  {ns}  — {ns_entry['description']}")
        for a in ns_entry["actions"]:
            print(f"    {a['name']:40s} {a['description']}")
    if namespace_filter and not any(
        e["namespace"] == namespace_filter for e in schemas
    ):
        print(f"  Unknown namespace {namespace_filter!r}.")
        print(f"  Available: {controller.namespace_names}")


_EVENT_COLORS = {
    "vtk_warning":  "\033[33m",   # yellow
    "vtk_error":    "\033[31m",   # red
    "vtk_text":     "\033[0m",    # default
    "python_error": "\033[31;1m", # bold red
    "stdout":       "\033[36m",   # cyan
    "mrml_event":   "\033[32m",   # green
}
_RESET = "\033[0m"


def watch_push(push_sock_path: str = PUSH_SOCK_PATH):
    """Connect to push socket and print events as they arrive."""
    from slicer_use.slicer.push_listener import PushListener
    print(f"Watching push events from {push_sock_path} (Ctrl-C to stop)…", flush=True)
    try:
        with PushListener(push_sock_path) as pl:
            for event in pl.events():
                ts = datetime.datetime.fromtimestamp(event.get("ts", 0)).strftime("%H:%M:%S.%f")[:-3]
                kind = event.get("type", "unknown")
                color = _EVENT_COLORS.get(kind, "")
                if kind == "mrml_event":
                    text = f"{event.get('event')} {event.get('node_class')} {event.get('node_id')} {event.get('node_name', '')}"
                else:
                    text = event.get("text", "").strip()
                print(f"{color}[{ts}] {kind}: {text}{_RESET}", flush=True)
    except FileNotFoundError:
        print("ERROR: No Slicer push socket found. Run start_slicer.py first.")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nStopped.")


def tail_log(n: int = 20, type_filter: str | None = None, path: str = PUSH_LOG_PATH):
    """Tail last N events from the persistent jsonl push log."""
    try:
        with open(path, "r") as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"ERROR: No push log found at {path!r}. Make sure SLICER_PUSH_LOG is set and Slicer has run.")
        sys.exit(1)

    if not lines:
        print(f"(log {path!r} is empty)")
        return

    lines = lines[-n:]
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = event.get("type", "unknown")
        if type_filter and kind != type_filter:
            continue
        ts = datetime.datetime.fromtimestamp(event.get("ts", 0)).strftime("%H:%M:%S.%f")[:-3]
        color = _EVENT_COLORS.get(kind, "")
        if kind == "mrml_event":
            text = f"{event.get('event')} {event.get('node_class')} {event.get('node_id')} {event.get('node_name', '')}"
        else:
            text = event.get("text", "").strip()
        print(f"{color}[{ts}] {kind}: {text}{_RESET}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    if sys.argv[1] == "--watch":
        watch_push()
        sys.exit(0)

    if sys.argv[1] == "--list":
        ns_filter = sys.argv[2] if len(sys.argv) > 2 else None
        print_list(ns_filter)
        sys.exit(0)

    if sys.argv[1] == "--log":
        # Syntax: --log [N] [--filter TYPE]
        n = 20
        type_filter = None
        args = sys.argv[2:]
        i = 0
        while i < len(args):
            a = args[i]
            if a == "--filter" and i + 1 < len(args):
                type_filter = args[i + 1]
                i += 2
            elif a.isdigit():
                n = int(a)
                i += 1
            else:
                i += 1
        tail_log(n=n, type_filter=type_filter)
        sys.exit(0)

    # Parse action name: either "ns.action" or "ns action"
    first = sys.argv[1]
    if "." in first:
        action_name = first
        rest = sys.argv[2:]
    elif len(sys.argv) >= 3 and "=" not in sys.argv[2]:
        action_name = f"{first}.{sys.argv[2]}"
        rest = sys.argv[3:]
    else:
        action_name = first
        rest = sys.argv[2:]

    kwargs = parse_kwargs(rest)

    # Verify action exists
    entry = controller._actions.get(action_name)
    if entry is None:
        matches = [k for k in controller._actions if k.endswith(f".{action_name}")]
        if len(matches) == 1:
            action_name = matches[0]
            entry = controller._actions[action_name]
        elif len(matches) > 1:
            print(f"Ambiguous action {action_name!r}. Matches: {matches}")
            sys.exit(1)
        else:
            print(f"Unknown action: {action_name!r}")
            print(f"Run: python3 inject.py --list")
            sys.exit(1)

    import asyncio

    class _SyncSession:
        async def run_checked(self, code):
            resp = rpc(code)
            if resp.get("stdout") and resp["stdout"].strip():
                print(f"[slicer] {resp['stdout'].strip()}")
            if resp.get("error"):
                raise RuntimeError(f"Slicer error:\n{resp['error']}")
            return resp

    async def _run():
        session = _SyncSession()
        return await entry["fn"](session, **kwargs)

    kw_str = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
    print(f"→ {action_name}({kw_str})")
    global _CURRENT_ACTION
    _CURRENT_ACTION = action_name
    t0 = time.time()
    try:
        result = asyncio.run(_run())
    except BaseException as e:               # incl. SystemExit from rpc() and KeyboardInterrupt
        log_action(action_name, kwargs, t0, False, str(e) or type(e).__name__)
        if isinstance(e, Exception):
            print(f"✗ {e}")
            sys.exit(1)
        raise
    log_action(action_name, kwargs, t0, True, None)
    print(f"✓ {result}")


if __name__ == "__main__":
    main()
