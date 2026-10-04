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


def describe_voronoi_cells(
    mask: np.ndarray,
    affine: np.ndarray,
    points: Sequence[dict],
) -> tuple[list[dict], str]:
    """Per-point facts about each point's Voronoi cell, for choosing carve IDs from numbers.

    radius_mm: largest inscribed-sphere radius inside the cell (≈ local tube radius
               for a vessel; a thick stem has a larger radius than its branches);
    cell_ml:   cell volume; neighbors: IDs of face-adjacent cells; degree = len(neighbors)
               (1 = an end / tip cell, 2 = along a tube, ≥3 = a branching cell);
    hops_from_thickest: graph steps from the thickest cell.
    Same nearest-point assignment as carve_voronoi_cells, so the cells are exactly what a carve
    of that ID removes.
    """
    from collections import deque

    from scipy import ndimage

    source = np.asarray(mask, dtype=bool)
    voxels, parent = voronoi_parent_ids(source, affine, points)
    if len(voxels) == 0:
        return [], ""
    lo = voxels.min(0)
    hi = voxels.max(0) + 1
    crop = source[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
    label = np.zeros(crop.shape, dtype=np.int32)
    rel = voxels - lo
    label[rel[:, 0], rel[:, 1], rel[:, 2]] = parent

    spacing_kji = np.linalg.norm(affine[:3, :3], axis=0)[::-1]
    edt = ndimage.distance_transform_edt(np.pad(crop, 1), sampling=spacing_kji)[1:-1, 1:-1, 1:-1]
    ids = [int(p["id"]) for p in points]
    radius = ndimage.maximum(edt, label, ids)
    counts = ndimage.sum(np.ones_like(label), label, ids)
    voxel_ml = abs(float(np.linalg.det(affine[:3, :3]))) / 1000.0

    adj: dict[int, set] = {i: set() for i in ids}
    for ax in range(3):
        a = np.moveaxis(label, ax, 0)
        x, y = a[:-1], a[1:]
        touch = (x > 0) & (y > 0) & (x != y)
        for u, v in set(zip(x[touch].tolist(), y[touch].tolist())):
            adj[u].add(v)
            adj[v].add(u)

    thick = ids[int(np.argmax(radius))]
    hops = {thick: 0}
    q = deque([thick])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in hops:
                hops[v] = hops[u] + 1
                q.append(v)

    cells = []
    for i, r, n in zip(ids, radius, counts):
        nb = sorted(adj[i])
        cells.append({"id": i, "radius_mm": round(float(r), 1), "cell_ml": round(float(n) * voxel_ml, 2),
                      "neighbors": nb, "degree": len(nb), "hops_from_thickest": hops.get(i)})
    lines = ["cells (radius = local thickness; degree 1 = tip, >=3 = branching; hops from thickest "
             f"cell p{thick})", "  id  radius_mm  cell_ml  degree  hops  neighbors"]
    for c in sorted(cells, key=lambda c: (c["hops_from_thickest"] is None, c["hops_from_thickest"] or 0, c["id"])):
        lines.append(f"  p{c['id']:<3d} {c['radius_mm']:8.1f} {c['cell_ml']:8.2f} {c['degree']:6d} "
                     f"{'-' if c['hops_from_thickest'] is None else c['hops_from_thickest']:>5} "
                     f" {c['neighbors']}")
    return cells, "\n".join(lines)
