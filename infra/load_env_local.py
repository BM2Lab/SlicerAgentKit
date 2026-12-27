"""Load SlicerAgentKit/.env.local into os.environ (local-first paths).

Does not download models. Missing file is a no-op. Existing process env wins
over file values only when already set (file fills gaps).
"""
from __future__ import annotations

import os
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_ENV_FILES = (_REPO / ".env.local", _REPO / "env.local")


def load_env_local(*, override: bool = False) -> Path | None:
    """Parse KEY=VALUE lines. Returns path loaded, or None."""
    path = next((p for p in _ENV_FILES if p.is_file()), None)
    if path is None:
        return None
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip("'").strip('"')
        if not key:
            continue
        if override or key not in os.environ or os.environ.get(key, "") == "":
            os.environ[key] = val
    return path
