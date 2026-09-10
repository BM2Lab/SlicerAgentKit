"""
Segmentation actions — migrated from infra/tools/segmentation/
"""
from __future__ import annotations

import json

from ..controller.service import controller
from ..slicer.session import SlicerSession

ns = controller.namespace("segmentation", "Segmentation / segment inventory")


@ns.action("List segmentation nodes in the scene")
async def list_segmentation_nodes(session: SlicerSession) -> list:
    """Migrated from: infra/tools/segmentation/list-segments.py (list_segmentation_nodes)"""
    resp = await session.run_checked("""
import slicer
__result__ = [
    {"id": n.GetID(), "name": n.GetName(), "class": n.GetClassName()}
    for n in slicer.util.getNodesByClass("vtkMRMLSegmentationNode")
]
""")
    return resp["result"]


@ns.action("List segments in a segmentation node (id + display name only)")
async def list_segments(session: SlicerSession, seg_node_id: str) -> list:
    """Migrated from: infra/tools/segmentation/list-segments.py"""
    resp = await session.run_checked(f"""
import slicer
seg = slicer.mrmlScene.GetNodeByID({json.dumps(seg_node_id)})
if seg is None:
    raise ValueError("No segmentation node: " + {json.dumps(seg_node_id)})
s = seg.GetSegmentation()
out = []
for i in range(s.GetNumberOfSegments()):
    sid = s.GetNthSegmentID(i)
    out.append({{"segment_id": sid, "name": s.GetSegment(sid).GetName()}})
__result__ = out
""")
    return resp["result"]
