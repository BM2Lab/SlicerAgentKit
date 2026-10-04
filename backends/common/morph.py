"""Morphological closing of a binary mask with a radius in millimetres (pure numpy / scipy).

Closing = dilation then erosion with an ellipsoid whose semi-axes are radius_mm / spacing per axis. It
bridges gaps narrower than ~2 x radius and fills small holes and dents, without growing the outline.
Arrays are Slicer (K, J, I); spacing is the volume's (sx, sy, sz).
"""
from __future__ import annotations

from typing import Sequence

import numpy as np
from scipy import ndimage


def ellipsoid(radius_mm: float, spacing_xyz: Sequence[float]) -> np.ndarray:
    r_kji = [float(radius_mm) / float(spacing_xyz[i]) for i in (2, 1, 0)]
    half = [max(1, int(np.ceil(r))) for r in r_kji]
    g = np.ogrid[tuple(slice(-h, h + 1) for h in half)]
    return sum((g[i] / max(r_kji[i], 1e-6)) ** 2 for i in range(3)) <= 1.0


def close_mask(mask: np.ndarray, spacing_xyz: Sequence[float], radius_mm: float = 1.0,
               fill_holes: bool = False) -> np.ndarray:
    if float(radius_mm) <= 0:
        raise ValueError("radius_mm must be positive")
    mask = np.asarray(mask, bool)
    if not mask.any():
        return mask.copy()
    se = ellipsoid(radius_mm, spacing_xyz)
    pad = [s // 2 + 1 for s in se.shape]
    sl = ndimage.find_objects(mask.astype(np.uint8))[0]
    lo = [max(0, s.start - p) for s, p in zip(sl, pad)]
    hi = [min(n, s.stop + p) for s, n, p in zip(sl, mask.shape, pad)]
    crop = np.pad(mask[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]], [(p, p) for p in pad])
    closed = ndimage.binary_erosion(ndimage.binary_dilation(crop, se), se)
    if fill_holes:
        closed = ndimage.binary_fill_holes(closed)
    closed = closed[pad[0]:-pad[0], pad[1]:-pad[1], pad[2]:-pad[2]] | crop[pad[0]:-pad[0], pad[1]:-pad[1], pad[2]:-pad[2]]
    out = mask.copy()
    out[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]] = closed
    return out
