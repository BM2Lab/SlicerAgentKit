"""
System actions — control-flow on the Slicer Qt event loop (Bridge-native).
Not migrated from infra/tools/; used after view changes before screenshots.
"""
from __future__ import annotations

from ..controller.service import controller
from ..slicer.session import SlicerSession

ns = controller.namespace(
    "system", "Control-flow: wait while Slicer pumps Qt events"
)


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
