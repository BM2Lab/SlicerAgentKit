"""
Tool:        set-segment-visibility.py
Category:    visualization
Tags:        segment, visibility, 2D, 3D, display node, toggle
Description: Show/hide one segment in 2D and 3D via segmentation display node
Usage:       set_segment_visibility(seg_node_id, segment_name, visible=True)
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


def set_segment_visibility(seg_node_id: str, segment_name: str, visible: bool = True) -> dict:
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")
    seg_obj = seg.GetSegmentation()
    sid = seg_obj.GetSegmentIdBySegmentName(segment_name)
    if not sid and seg_obj.GetSegment(segment_name):
        sid = segment_name
    if not sid:
        raise ValueError(f"Segment not found: {segment_name!r}")
    dn = seg.GetDisplayNode()
    if dn is None:
        seg.CreateDefaultDisplayNodes()
        dn = seg.GetDisplayNode()
    vis = bool(visible)
    dn.SetSegmentVisibility(sid, vis)
    dn.SetSegmentVisibility3D(sid, vis)
    dn.SetSegmentVisibility2DFill(sid, vis)
    dn.SetSegmentVisibility2DOutline(sid, vis)
    return {
        "seg_node_id": seg_node_id,
        "segment_name": segment_name,
        "segment_id": sid,
        "visible": vis,
    }


# Example:
# set_segment_visibility("vtkMRMLSegmentationNode1", "Segment_205", True)
