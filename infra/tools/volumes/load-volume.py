"""
Tool:        load-volume.py
Category:    volumes
Tags:        volume, load, file, nifti, nrrd, add data
Description: Load a volume file into the scene ({id, name, dimensions, spacing})
Usage:       Run inside Slicer Python
Version:     1.0
Verified:    2026-09-25  (Slicer 5.10.0)
"""
import os

import slicer


def load_volume(path, name=None, show=True):
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    props = {"show": bool(show)}
    if name:
        props["name"] = name
    node = slicer.util.loadVolume(path, properties=props)
    img = node.GetImageData()
    return {
        "id": node.GetID(),
        "name": node.GetName(),
        "path": path,
        "dimensions": list(img.GetDimensions()),
        "spacing": list(node.GetSpacing()),
    }


# Example:
# load_volume("/path/to/image.nii.gz")
