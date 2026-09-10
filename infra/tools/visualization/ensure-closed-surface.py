"""
Tool:        ensure-closed-surface.py
Category:    visualization
Tags:        segmentation, 3D, closed surface, representation, render
Description: Create closed-surface representation so segments appear in 3D view
Usage:       ensure_closed_surface(seg_node_id)
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


def ensure_closed_surface(seg_node_id: str) -> dict:
    """Labelmap alone is not enough for 3D — need closed surface polydata."""
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")
    s = seg.GetSegmentation()
    closed = slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
    already = s.ContainsRepresentation(closed)
    if not already:
        seg.CreateClosedSurfaceRepresentation()
    dn = seg.GetDisplayNode()
    if dn is None:
        seg.CreateDefaultDisplayNodes()
        dn = seg.GetDisplayNode()
    dn.SetVisibility(True)
    dn.SetVisibility3D(True)
    return {
        "seg_node_id": seg_node_id,
        "had_closed_surface": already,
        "has_closed_surface": s.ContainsRepresentation(closed),
        "visibility3d": bool(dn.GetVisibility3D()),
    }


# Example:
# ensure_closed_surface("vtkMRMLSegmentationNode1")
