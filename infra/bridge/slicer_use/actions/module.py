"""
Module actions — generic calls into installed Slicer modules (logic / widget),
MRML nodes, the scene or slicer.util. Module-specific recipes live in skills,
not here.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..controller.service import controller
from ..slicer.session import SlicerSession

_REPO = str(Path(__file__).resolve().parents[4])

ns = controller.namespace(
    "module", "Generic calls into Slicer modules, nodes, scene and slicer.util"
)


@ns.action(
    "Call <target>.<method>(*args, **kwargs). target = logic:<Module> | widget:<Module> | "
    "node:<id> | obj:<handle> | scene | util | app, optionally followed by .<attribute> and "
    "#<Qt objectName> steps (e.g. widget:Liver.distanceMapsWidget.ComputeDistanceMapsPushButton, "
    "widget:Liver#ResectionVolumetryGroupWidget#ReferenceVolumeSelector). A non-callable "
    "method name (Qt property such as value) is read and returned. String args 'node:<id>'/'obj:<handle>' are "
    "resolved; {\"vtkVector3d\": [x,y,z]} builds a vector, {\"ndarray\": [...]} a numpy array. store_as keeps the raw result "
    "Slicer-side as obj:<store_as> (tuple items as <store_as>.0, .1 ...)."
)
async def call(
    session: SlicerSession,
    target: str,
    method: str,
    args: str | list | None = None,
    kwargs: str | dict | None = None,
    store_as: str | None = None,
) -> dict:
    """Migrated from: infra/tools/automation/module-call.py"""
    a = json.loads(args) if isinstance(args, str) else (args or [])
    k = json.loads(kwargs) if isinstance(kwargs, str) else (kwargs or {})
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.module_call_slicer as _mc
importlib.reload(_mc)
__result__ = _mc.call(
    {json.dumps(target)},
    {json.dumps(method)},
    _json.loads({json.dumps(json.dumps(a))}),
    _json.loads({json.dumps(json.dumps(k))}),
    _json.loads({json.dumps(json.dumps(store_as))}),
)
""")
    return resp["result"]


@ns.action(
    "Run several module.call specs in ONE request: calls = JSON list of {target, method, args?, "
    "kwargs?, store_as?} (same rules as module.call; later calls may use handles stored by "
    "earlier ones). Stops at the first error unless stop_on_error=false; returns each call's "
    "result or error. Use it to fill a module panel in one step."
)
async def call_batch(
    session: SlicerSession,
    calls: str | list,
    stop_on_error: bool = True,
) -> dict:
    """Batch form of module.call (backends/common/module_call_slicer.call_batch)."""
    c = json.loads(calls) if isinstance(calls, str) else calls
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.module_call_slicer as _mc
importlib.reload(_mc)
__result__ = _mc.call_batch(_json.loads({json.dumps(json.dumps(c))}), {bool(stop_on_error)})
""")
    return resp["result"]
