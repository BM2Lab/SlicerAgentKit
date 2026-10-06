"""
System actions — control-flow on the Slicer Qt event loop (Bridge-native).
Not migrated from infra/tools/; used after view changes before screenshots.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..controller.service import controller
from ..slicer.session import SlicerSession

ns = controller.namespace(
    "system", "Control-flow, extensions and module registration"
)

_REPO = str(Path(__file__).resolve().parents[4])


@ns.action("Pause N seconds on the Slicer side while pumping the Qt event loop")
async def wait_seconds(
    session: SlicerSession,
    seconds: float,
    max_seconds: float = 300.0,
) -> dict:
    bounded = max(0.0, min(float(seconds), float(max_seconds)))
    code = f"""
import time, slicer
_t0 = time.monotonic()
_end = _t0 + {bounded}
while time.monotonic() < _end:
    slicer.app.processEvents()
    time.sleep(0.01)
__result__ = {{
    "requested_seconds": {bounded},
    "max_seconds": {float(max_seconds)},
    "actual_seconds": time.monotonic() - _t0,
}}
"""
    resp = await session.run_checked(code)
    return resp["result"]


@ns.action(
    "Install Slicer extensions by name from the Extensions Manager (skips installed ones; dependencies "
    "too by default). Needs the GUI and network. New extensions load after a restart: restart=True "
    "restarts Slicer when all installs succeeded — the Bridge comes back by itself, the scene is cleared "
    "(save it first). Returns already_installed / installed / failed / timed_out."
)
async def install_extensions(
    session: SlicerSession,
    names: str | list,
    install_dependencies: bool = True,
    timeout_s: float = 600.0,
    restart: bool = False,
) -> dict:
    """Migrated from: infra/tools/automation/install-extensions.py"""
    n = json.loads(names) if isinstance(names, str) and names.startswith("[") else (
        [names] if isinstance(names, str) else list(names))
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.extensions_slicer as _ext
importlib.reload(_ext)
__result__ = _ext.install_extensions(
    _json.loads({json.dumps(json.dumps(n))}),
    install_dependencies={bool(install_dependencies)},
    timeout_s={float(timeout_s)},
    restart={bool(restart)},
)
""")
    return resp["result"]


@ns.action(
    "Register and load a scripted module from its folder (<Name>/<Name>.py) in this session, without a "
    "restart; permanent=True (default) also adds the folder to Modules/AdditionalPaths in the "
    "per-version settings so it loads on every start. select=True opens it."
)
async def register_module(
    session: SlicerSession,
    path: str,
    permanent: bool = True,
    select: bool = False,
) -> dict:
    """Migrated from: infra/tools/automation/register-module.py"""
    resp = await session.run_checked(f"""
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.extensions_slicer as _ext
importlib.reload(_ext)
__result__ = _ext.register_module({json.dumps(path)}, permanent={bool(permanent)}, select={bool(select)})
""")
    return resp["result"]
