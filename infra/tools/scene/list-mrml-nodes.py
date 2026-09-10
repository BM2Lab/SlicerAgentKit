"""
Tool:        list-mrml-nodes.py
Category:    scene
Tags:        mrml, nodes, scene, list, inspect, debug, vtkMRMLNode
Description: List all MRML nodes in the current scene with index, class, and name
Usage:       Run inside Slicer Python; optionally pass save_path
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


def list_mrml_nodes(save_path=None):
    scene = slicer.mrmlScene
    col = scene.GetNodes()
    nodes = []
    for i in range(col.GetNumberOfItems()):
        node = col.GetItemAsObject(i)
        nodes.append(
            {
                "index": i,
                "id": node.GetID(),
                "name": node.GetName(),
                "class": node.GetClassName(),
            }
        )

    if save_path:
        import json
        with open(save_path, "w") as f:
            json.dump(nodes, f, indent=2)

    return nodes


# Example:
# list_mrml_nodes()
