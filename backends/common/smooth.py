"""Gaussian smooth of a binary mask (shared by the live Slicer action).

Migrated from Bridge ``segment_editor.gaussian_smooth``: sigma is specified in
millimetres, converted to per-axis voxels, then thresholded at 0.5.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np
from scipy import ndimage


def gaussian_smooth_mask(
    mask: np.ndarray,
    spacing_xyz: Sequence[float],
    *,
    sigma_mm: float = 1.0,
    threshold: float = 0.5,
) -> tuple[np.ndarray, tuple[float, float, float]]:
    """Smooth a (K,J,I) binary mask. ``spacing_xyz`` is volume (sx, sy, sz)."""
    if float(sigma_mm) <= 0:
        raise ValueError("sigma_mm must be positive")
    spacing = [float(s) for s in spacing_xyz]
    if len(spacing) != 3 or any(s <= 0 for s in spacing):
        raise ValueError(f"invalid spacing_xyz: {spacing_xyz!r}")

    # Slicer util arrays are (K,J,I); GetSpacing() is (sx, sy, sz).
    sigma_vox = (
        float(sigma_mm) / spacing[2],
        float(sigma_mm) / spacing[1],
        float(sigma_mm) / spacing[0],
    )
    blurred = ndimage.gaussian_filter(
        np.asarray(mask, dtype=np.float32), sigma=sigma_vox
    )
    result = blurred > float(threshold)
    return result, sigma_vox
