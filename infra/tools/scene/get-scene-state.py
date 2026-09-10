"""
Tool:        get-scene-state.py
Category:    scene
Tags:        mrml, scene, volumes, segmentations, snapshot, inventory
Description: Compact JSON snapshot of volumes, segmentations, transforms, markups
Usage:       Run inside Slicer Python; returns a dict
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


def _info(n):
    return {"id": n.GetID(), "name": n.GetName(), "class": n.GetClassName()}


def get_scene_state():
    return {
        "volumes": [_info(n) for n in slicer.util.getNodesByClass("vtkMRMLVolumeNode")],
        "segmentations": [
            _info(n) for n in slicer.util.getNodesByClass("vtkMRMLSegmentationNode")
        ],
        "transforms": [
            _info(n) for n in slicer.util.getNodesByClass("vtkMRMLTransformNode")
        ],
        "markups": [_info(n) for n in slicer.util.getNodesByClass("vtkMRMLMarkupsNode")],
        "total_nodes": slicer.mrmlScene.GetNumberOfNodes(),
    }


# Example:
# get_scene_state()
