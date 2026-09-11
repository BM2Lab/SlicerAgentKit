"""PCA camera pose from a mask (Eval ``run_trajectory.pca_view`` extract)."""
from __future__ import annotations

import numpy as np

from backends.common.fps_lloyd import kji_to_ras


def pca_view(mask_kji: np.ndarray, affine: np.ndarray) -> dict:
    """PCA of segment in RAS; look along least-extent axis."""
    coords = np.argwhere(np.asarray(mask_kji).astype(bool)).astype(float)
    if len(coords) == 0:
        raise ValueError("empty mask for pca_view")
    ras = kji_to_ras(coords, affine)
    centroid = ras.mean(axis=0)
    cov = np.cov((ras - centroid).T)
    evals, evecs = np.linalg.eigh(cov)
    order = np.argsort(evals)[::-1]
    e1 = evecs[:, order[0]]
    e3 = evecs[:, order[2]]
    if e1[np.argmax(np.abs(e1))] < 0:
        e1 = -e1
    if e3[np.argmax(np.abs(e3))] < 0:
        e3 = -e3
    extent = float(np.linalg.norm(ras.max(0) - ras.min(0)))
    dist = max(extent * 1.5, 1.0)
    cam_pos = centroid + e3 * dist
    return {
        "focal_ras": centroid.tolist(),
        "camera_ras": cam_pos.tolist(),
        "up_ras": e1.tolist(),
        "view_dir_ras": (-e3).tolist(),
        "eigen_signs": [
            float(np.sign(e1[np.argmax(np.abs(e1))])),
            float(np.sign(e3[np.argmax(np.abs(e3))])),
        ],
        "extent_mm": extent,
        "camera_dist_mm": dist,
    }
