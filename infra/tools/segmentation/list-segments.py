"""
Tool:        list-segments.py
Category:    segmentation
Tags:        segmentation, segments, list, inventory, vtkMRMLSegmentationNode
Description: List segment id + display name for a segmentation node
Usage:       list_segments(seg_node_id)
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


def list_segments(seg_node_id: str) -> list:
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")
    s = seg.GetSegmentation()
    out = []
    for i in range(s.GetNumberOfSegments()):
        sid = s.GetNthSegmentID(i)
        out.append({"segment_id": sid, "name": s.GetSegment(sid).GetName()})
    return out


def list_segmentation_nodes() -> list:
    return [
        {"id": n.GetID(), "name": n.GetName(), "class": n.GetClassName()}
        for n in slicer.util.getNodesByClass("vtkMRMLSegmentationNode")
    ]


# Example:
# list_segmentation_nodes()
# list_segments("vtkMRMLSegmentationNode1")
