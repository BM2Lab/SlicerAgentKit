"""Slicer MRML volume ↔ affine helpers (shared by sampling / refine glue)."""
from __future__ import annotations

import numpy as np


def volume_ijk_to_ras_affine(vol_node) -> np.ndarray:
    """4x4 IJK→RAS from a vtkMRMLScalarVolumeNode."""
    import vtk

    m = vtk.vtkMatrix4x4()
    vol_node.GetIJKToRASMatrix(m)
    aff = np.eye(4, dtype=float)
    for r in range(4):
        for c in range(4):
            aff[r, c] = m.GetElement(r, c)
    return aff
