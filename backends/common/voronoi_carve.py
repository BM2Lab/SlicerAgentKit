"""Direct Voronoi cell carving on a binary (K,J,I) mask.

Forked from the L3 product path in agent_dev
``agent_overseg_reduce/scripts/run_oracle_voronoi_carve.py``. Each foreground
voxel is assigned to its nearest saved point in RAS space; cells owned by
selected point IDs are removed.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np
from scipy.spatial import cKDTree

from backends.common.fps_lloyd import kji_to_ras


def voronoi_parent_ids(
    mask: np.ndarray,
    affine: np.ndarray,
    points: Sequence[dict],
) -> tuple[np.ndarray, np.ndarray]:
    """Return foreground KJI voxels and each voxel's nearest point ID."""
    voxels = np.argwhere(np.asarray(mask, dtype=bool))
    if len(voxels) == 0 or not points:
        return voxels, np.zeros((0,), dtype=np.int32)

    centers = np.asarray([point["ras"] for point in points], dtype=float)
    ids = np.asarray([int(point["id"]) for point in points], dtype=np.int32)
    if centers.ndim != 2 or centers.shape[1] != 3:
        raise ValueError("each point must contain a three-value RAS coordinate")
    if len(set(ids.tolist())) != len(ids):
        raise ValueError("point IDs must be unique")

    foreground_ras = kji_to_ras(voxels, affine)
    _, nearest = cKDTree(centers).query(foreground_ras)
    return voxels, ids[nearest]


def carve_voronoi_cells(
    mask: np.ndarray,
    affine: np.ndarray,
    points: Sequence[dict],
    remove_point_ids: Iterable[int],
) -> tuple[np.ndarray, dict]:
    """Remove foreground voxels owned by the requested Voronoi parent IDs."""
    source = np.asarray(mask, dtype=bool)
    remove_ids = {int(point_id) for point_id in remove_point_ids}
    available_ids = {int(point["id"]) for point in points}
    unknown = sorted(remove_ids - available_ids)
    if unknown:
        raise ValueError(f"remove_point_ids not present in points: {unknown}")

    voxels, parent_ids = voronoi_parent_ids(source, affine, points)
    carved = source.copy()
    drop = np.isin(parent_ids, list(remove_ids))
    if drop.any():
        dropped_voxels = voxels[drop]
        carved[
            dropped_voxels[:, 0],
            dropped_voxels[:, 1],
            dropped_voxels[:, 2],
        ] = False

    source_voxels = int(source.sum())
    output_voxels = int(carved.sum())
    return carved, {
        "method": "direct_voronoi_on_saved_ras_points",
        "n_points": len(points),
        "remove_point_ids": sorted(remove_ids),
        "n_removed_points": len(remove_ids),
        "source_voxels": source_voxels,
        "dropped_voxels": source_voxels - output_voxels,
        "output_voxels": output_voxels,
        "retained_fraction": (
            output_voxels / source_voxels if source_voxels else 0.0
        ),
    }
