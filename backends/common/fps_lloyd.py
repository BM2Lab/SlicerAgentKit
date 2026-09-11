"""FPS + Lloyd interior point sampling.

Vendored from Eval ``data_creation/corruption.sample_fps_lloyd_points`` (+ ``kji_to_ras``).
Shared by L3 carve and L4 nnI — not an nnInteractive backend concern.
"""
from __future__ import annotations

from typing import List

import numpy as np

DEFAULT_N_POINTS = 20
DEFAULT_LLOYD_ITERS = 5
DEFAULT_RADIUS_MM = 2.5


def kji_to_ras(kji: np.ndarray, affine: np.ndarray) -> np.ndarray:
    """KJI voxel coords → RAS mm using a NIfTI IJK→RAS affine."""
    kji = np.atleast_2d(kji).astype(float)
    ijk = kji[:, [2, 1, 0]]
    homo = np.concatenate([ijk, np.ones((ijk.shape[0], 1))], axis=1)
    return (affine @ homo.T).T[:, :3]


def ras_to_kji(ras: np.ndarray, affine: np.ndarray) -> np.ndarray:
    """RAS mm → continuous KJI (round when indexing)."""
    ras = np.atleast_2d(ras).astype(float)
    inv = np.linalg.inv(np.asarray(affine, float))
    homo = np.concatenate([ras, np.ones((ras.shape[0], 1))], axis=1)
    ijk = (inv @ homo.T).T[:, :3]
    return ijk[:, [2, 1, 0]]


def sample_fps_lloyd_points(
    mask,
    affine,
    n_points: int = DEFAULT_N_POINTS,
    lloyd_iters: int = DEFAULT_LLOYD_ITERS,
) -> List[dict]:
    """Sample interior points with FPS initialization and Lloyd relaxation.

    ``mask`` must be boolean on the same (K,J,I) grid that ``affine`` maps via
    IJK = KJI[...,[2,1,0]] (Eval / NIfTI convention).
    """
    voxels = np.argwhere(np.asarray(mask).astype(bool))
    n = len(voxels)
    if n == 0:
        return []

    ras = kji_to_ras(voxels, affine)
    if n <= n_points:
        chosen_kji, chosen_ras = voxels, ras
    else:
        from scipy.spatial import cKDTree

        centroid = ras.mean(axis=0)
        seed = int(np.argmax(np.linalg.norm(ras - centroid, axis=1)))
        chosen = [seed]
        min_d = np.linalg.norm(ras - ras[seed], axis=1)
        for _ in range(n_points - 1):
            nxt = int(np.argmax(min_d))
            chosen.append(nxt)
            min_d = np.minimum(min_d, np.linalg.norm(ras - ras[nxt], axis=1))

        centers = ras[chosen].copy()
        tree_voxels = cKDTree(ras)
        for _ in range(lloyd_iters):
            _, assign = cKDTree(centers).query(ras)
            new_centers = np.empty_like(centers)
            for j in range(n_points):
                cell = ras[assign == j]
                new_centers[j] = cell.mean(axis=0) if len(cell) else centers[j]
            _, snap_idx = tree_voxels.query(new_centers)
            centers = ras[snap_idx]

        _, final_idx = tree_voxels.query(centers)
        chosen_kji, chosen_ras = voxels[final_idx], ras[final_idx]

    return [
        {
            "id": i + 1,
            "kji": [int(x) for x in chosen_kji[i]],
            "ras": [float(x) for x in chosen_ras[i]],
        }
        for i in range(len(chosen_kji))
    ]


def points_kji_tuples(points) -> list:
    out = []
    for p in points:
        kji = p.get("kji") if isinstance(p, dict) else p
        if kji is None:
            continue
        out.append((int(kji[0]), int(kji[1]), int(kji[2])))
    return out
