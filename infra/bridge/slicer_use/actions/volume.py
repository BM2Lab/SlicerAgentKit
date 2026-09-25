"""
Volume actions — migrated from infra/tools/volumes/
"""
from __future__ import annotations

import json

from ..controller.service import controller
from ..slicer.session import SlicerSession

ns = controller.namespace("volume", "Volume loading, inventory and metadata")


@ns.action("List volume nodes in the scene")
async def list_volumes(session: SlicerSession) -> list:
    """Migrated from: infra/tools/volumes/list-volumes.py"""
    resp = await session.run_checked("""
import slicer
__result__ = [
    {"id": n.GetID(), "name": n.GetName(), "class": n.GetClassName()}
    for n in slicer.util.getNodesByClass("vtkMRMLVolumeNode")
]
""")
    return resp["result"]


@ns.action("Get metadata for a volume: spacing, origin, dimensions, scalar type")
async def get_volume_info(session: SlicerSession, node_id: str) -> dict:
    """Migrated from: infra/tools/volumes/get-volume-info.py"""
    resp = await session.run_checked(f"""
import slicer
n = slicer.mrmlScene.GetNodeByID({json.dumps(node_id)})
if n is None:
    raise ValueError("No volume node: " + {json.dumps(node_id)})
img = n.GetImageData()
sr = img.GetScalarRange()
__result__ = {{
    "id": n.GetID(),
    "name": n.GetName(),
    "spacing": list(n.GetSpacing()),
    "origin": list(n.GetOrigin()),
    "dimensions": list(img.GetDimensions()),
    "scalar_type": img.GetScalarTypeAsString(),
    "scalar_range": [sr[0], sr[1]],
}}
""")
    return resp["result"]


@ns.action("Load a volume file (NIfTI/NRRD/...) into the scene; returns id, name, dimensions, spacing")
async def load_volume(session: SlicerSession, path: str, name: str = "", show: bool = True) -> dict:
    """Migrated from: infra/tools/volumes/load-volume.py"""
    resp = await session.run_checked(f"""
import os
import slicer
path = os.path.abspath(os.path.expanduser({json.dumps(path)}))
if not os.path.isfile(path):
    raise FileNotFoundError(path)
props = {{"show": {bool(show)!r}}}
name = {json.dumps(name)}
if name:
    props["name"] = name
node = slicer.util.loadVolume(path, properties=props)
img = node.GetImageData()
__result__ = {{
    "id": node.GetID(),
    "name": node.GetName(),
    "path": path,
    "dimensions": list(img.GetDimensions()),
    "spacing": list(node.GetSpacing()),
}}
""")
    return resp["result"]
