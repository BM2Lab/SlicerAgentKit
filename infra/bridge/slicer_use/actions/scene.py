"""
Scene actions — migrated from infra/tools/scene/
"""
from __future__ import annotations

from ..controller.service import controller
from ..slicer.session import SlicerSession

ns = controller.namespace("scene", "MRML scene inspection and snapshots")


@ns.action("List all MRML nodes in the current scene")
async def list_nodes(session: SlicerSession) -> list:
    """Migrated from: infra/tools/scene/list-mrml-nodes.py"""
    resp = await session.run_checked("""
import slicer
nodes = []
col = slicer.mrmlScene.GetNodes()
for i in range(col.GetNumberOfItems()):
    n = col.GetItemAsObject(i)
    nodes.append({"index": i, "id": n.GetID(), "name": n.GetName(), "class": n.GetClassName()})
__result__ = nodes
""")
    return resp["result"]


@ns.action("Get a compact JSON snapshot of the current MRML scene")
async def get_scene_state(session: SlicerSession) -> dict:
    """Migrated from: infra/tools/scene/get-scene-state.py"""
    resp = await session.run_checked("""
import slicer

def _info(n):
    return {"id": n.GetID(), "name": n.GetName(), "class": n.GetClassName()}

__result__ = {
    "volumes": [_info(n) for n in slicer.util.getNodesByClass("vtkMRMLVolumeNode")],
    "segmentations": [_info(n) for n in slicer.util.getNodesByClass("vtkMRMLSegmentationNode")],
    "transforms": [_info(n) for n in slicer.util.getNodesByClass("vtkMRMLTransformNode")],
    "markups": [_info(n) for n in slicer.util.getNodesByClass("vtkMRMLMarkupsNode")],
    "total_nodes": slicer.mrmlScene.GetNumberOfNodes(),
}
""")
    return resp["result"]
