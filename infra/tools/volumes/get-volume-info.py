"""
Tool:        get-volume-info.py
Category:    volumes
Tags:        volume, metadata, spacing, origin, dimensions, scalar
Description: Get spacing/origin/dimensions/scalar type/range for a volume node id
Usage:       get_volume_info(node_id)
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


def get_volume_info(node_id: str) -> dict:
    n = slicer.mrmlScene.GetNodeByID(node_id)
    if n is None:
        raise ValueError(f"No volume node: {node_id}")
    img = n.GetImageData()
    sr = img.GetScalarRange()
    return {
        "id": n.GetID(),
        "name": n.GetName(),
        "spacing": list(n.GetSpacing()),
        "origin": list(n.GetOrigin()),
        "dimensions": list(img.GetDimensions()),
        "scalar_type": img.GetScalarTypeAsString(),
        "scalar_range": [sr[0], sr[1]],
    }


# Example:
# get_volume_info("vtkMRMLScalarVolumeNode1")
