"""
start_slicer.py — Launch Slicer **with GUI** and exit once the Bridge socket is ready.

IMPORTANT (GUI):
  - Never pass --no-main-window (that drops the window).
  - Set DISPLAY for the target machine (often DISPLAY=:1 on Linux workstations).

Slicer binary is **required** (no machine-local default):
  --slicer-bin /path/to/Slicer
  or env SLICER_BIN=/path/to/Slicer

Other env:
  SLICER_AGENTKIT_CACHE, SLICER_SOCK, SLICER_PUSH_SOCK, SLICER_STARTUP_TIMEOUT
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

from load_env_local import load_env_local

INFRA = Path(__file__).resolve().parent
BRIDGE = INFRA / "bridge"
REPO = INFRA.parent  # SlicerAgentKit/

# Local-first paths (NNI_*, VOXTELL_*, SLICER_BIN) — no checkpoint download.
_loaded = load_env_local()
if _loaded is not None:
    print(f"  loaded env: {_loaded}")

BOOTSTRAP = BRIDGE / "slicer_use" / "slicer" / "bootstrap.py"
DEFAULT_SOCK = "/tmp/slicer_agent.sock"
DEFAULT_PUSH_SOCK = "/tmp/slicer_agent_push.sock"
SLICER_INI = Path.home() / ".config" / "slicer.org" / "Slicer.ini"


def _clear_recent_files() -> None:
    """Avoid extension crash on stale RecentlyLoadedFiles (best-effort)."""
    if not SLICER_INI.is_file():
        return
    try:
        content = SLICER_INI.read_text()
        cleaned = re.sub(
            r"\[RecentlyLoadedFiles\].*?(?=\[|\Z)", "", content, flags=re.DOTALL
        )
        if cleaned != content:
            SLICER_INI.write_text(cleaned)
            print("  Cleared RecentlyLoadedFiles from Slicer.ini")
    except Exception as exc:  # noqa: BLE001
        print(f"  WARNING: Could not clear Slicer.ini: {exc}")


def _clean_sockets(sock_path: str, push_sock_path: str) -> None:
    for path in (sock_path, push_sock_path):
        if os.path.exists(path):
            os.remove(path)


def _wait_for_socket(sock_path: str, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if os.path.exists(sock_path):
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(5)
                s.connect(sock_path)
                s.close()
                return True
            except (ConnectionRefusedError, OSError):
                pass
        time.sleep(0.5)
    return False


def _resolve_slicer_bin(cli_value: str | None) -> Path:
    raw = cli_value or os.environ.get("SLICER_BIN") or ""
    raw = raw.strip()
    if not raw:
        raise SystemExit(
            "ERROR: Slicer binary not specified.\n"
            "  Pass:  --slicer-bin /path/to/Slicer\n"
            "  Or set: SLICER_BIN=/path/to/Slicer\n"
            "  (No default path — each machine/agent must point at its own install.)"
        )
    path = Path(raw).expanduser().resolve()
    if not path.is_file():
        raise SystemExit(f"ERROR: Slicer binary not found: {path}")
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Start Slicer GUI with Bridge bootstrap (socket RPC)."
    )
    ap.add_argument(
        "--slicer-bin",
        default=None,
        help="Path to Slicer executable (else env SLICER_BIN). Required.",
    )
    ap.add_argument(
        "--sock",
        default=os.environ.get("SLICER_SOCK", DEFAULT_SOCK),
        help=f"RPC Unix socket path (default {DEFAULT_SOCK})",
    )
    ap.add_argument(
        "--push-sock",
        default=os.environ.get("SLICER_PUSH_SOCK", DEFAULT_PUSH_SOCK),
        help=f"Push Unix socket path (default {DEFAULT_PUSH_SOCK})",
    )
    ap.add_argument(
        "--cache",
        default=os.environ.get("SLICER_AGENTKIT_CACHE") or os.environ.get("SLICERSEG_CACHE") or str(REPO / "cache"),
        help="Cache root for push logs (default: <repo>/cache or SLICER_AGENTKIT_CACHE)",
    )
    ap.add_argument(
        "--timeout",
        type=float,
        default=float(os.environ.get("SLICER_STARTUP_TIMEOUT", "120")),
        help="Seconds to wait for socket (default 120)",
    )
    ap.add_argument(
        "--keep-recent-files",
        action="store_true",
        help="Do not clear Slicer.ini RecentlyLoadedFiles",
    )
    args = ap.parse_args(argv)

    slicer_bin = _resolve_slicer_bin(args.slicer_bin)
    if not BOOTSTRAP.is_file():
        print(f"ERROR: bootstrap missing: {BOOTSTRAP}")
        return 1

    display = os.environ.get("DISPLAY")
    if not display:
        print("WARNING: DISPLAY is unset — GUI may not appear. Try e.g. DISPLAY=:1")
    else:
        print(f"DISPLAY={display}")

    sock_path = args.sock
    push_sock_path = args.push_sock
    cache = Path(args.cache).expanduser().resolve()
    push_log_dir = cache / "scratch"
    push_log_path = push_log_dir / (
        f"slicer_push_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
    )

    if not args.keep_recent_files:
        _clear_recent_files()
    _clean_sockets(sock_path, push_sock_path)
    push_log_dir.mkdir(parents=True, exist_ok=True)

    # GUI mode: ONLY --python-script + --no-splash. Never --no-main-window.
    print(f"Starting Slicer (GUI)… bin={slicer_bin}")
    print(f"  bootstrap={BOOTSTRAP}")
    print(f"  sock={sock_path}")
    print(f"  push log → {push_log_path}")
    # Detach: own session (survives the caller's shell / tool being torn down) and its own
    # output file (an inherited stdout pipe keeps the caller's command from returning).
    slicer_log_path = push_log_dir / f"slicer_stdout_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    print(f"  slicer output → {slicer_log_path}")
    slicer_log = open(slicer_log_path, "ab")
    subprocess.Popen(
        [str(slicer_bin), "--python-script", str(BOOTSTRAP), "--no-splash"],
        stdin=subprocess.DEVNULL,
        stdout=slicer_log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env={
            **os.environ,
            "SLICER_SOCK": sock_path,
            "SLICER_PUSH_SOCK": push_sock_path,
            "SLICER_PUSH_LOG": str(push_log_path),
            "SLICER_BOOTSTRAP_LOG": os.environ.get(
                "SLICER_BOOTSTRAP_LOG", "/tmp/slicer_bootstrap.log"
            ),
        },
    )

    if _wait_for_socket(sock_path, args.timeout):
        print(f"Slicer ready — socket at {sock_path}")
        return 0
    print(
        "ERROR: Slicer did not start in time. "
        f"Check {os.environ.get('SLICER_BOOTSTRAP_LOG', '/tmp/slicer_bootstrap.log')}"
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
