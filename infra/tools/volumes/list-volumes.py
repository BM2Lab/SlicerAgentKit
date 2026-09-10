"""
Tool:        list-volumes.py
Category:    volumes
Tags:        volume, list, inventory, vtkMRMLVolumeNode, scalar
Description: List volume nodes in the scene ({id, name, class})
Usage:       Run inside Slicer Python
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


def list_volumes():
    return [
        {"id": n.GetID(), "name": n.GetName(), "class": n.GetClassName()}
        for n in slicer.util.getNodesByClass("vtkMRMLVolumeNode")
    ]


# Example:
# list_volumes()
