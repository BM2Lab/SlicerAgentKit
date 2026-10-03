"""Cross-section morphometry of a binary mask along one voxel axis (pure numpy / scipy).

For each slice perpendicular to the chosen axis: the in-plane area. Over all slices:
  * the largest cross-section (slice index, area, centre in RAS);
  * the longest in-plane diameter (slice, length, end points in RAS) and, on that slice, the
    longest chord perpendicular to it (width + end points);
  * the same two diameters on the largest-area slice.
Diameters and the slice centre use the largest 8-connected 2-D region of that slice (a 3-D
component may cut a slice into separate pieces); area counts the whole slice.
Distances are between voxel centres, in mm. Arrays are Slicer (K, J, I); `ijk_to_ras` is the
volume's 4x4 IJK->RAS matrix.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

AXIS_NAMES = {"S": "axial", "A": "coronal", "R": "sagittal"}


def kji_axis_for(ijk_to_ras: np.ndarray, plane: str = "axial") -> int:
    """KJI array axis whose voxel direction is closest to the plane normal (axial = S)."""
    ras_row = {"axial": 2, "coronal": 1, "sagittal": 0}[plane]
    d = ijk_to_ras[:3, :3] / np.linalg.norm(ijk_to_ras[:3, :3], axis=0)   # columns = i, j, k
    ijk_axis = int(np.argmax(np.abs(d[ras_row])))
    return 2 - ijk_axis                                                   # i,j,k -> KJI index


def largest_component(mask: np.ndarray) -> np.ndarray:
    from scipy import ndimage as ndi
    lab, n = ndi.label(mask, structure=np.ones((3, 3, 3), bool))
    if n <= 1:
        return mask
    sizes = np.bincount(lab.ravel())[1:]
    return lab == int(np.argmax(sizes)) + 1


def largest_region_2d(ij: np.ndarray) -> np.ndarray:
    """Boolean selector of the points in the largest 8-connected 2-D region of one slice
    (a 3-D component can cut a slice into several separate pieces; diameters use one piece)."""
    from scipy import ndimage as ndi
    lo = ij.min(0)
    img = np.zeros(tuple(ij.max(0) - lo + 1), bool)
    img[tuple((ij - lo).T)] = True
    lab, n = ndi.label(img, structure=np.ones((3, 3), bool))
    if n <= 1:
        return np.ones(len(ij), bool)
    ids = lab[tuple((ij - lo).T)]
    return ids == int(np.argmax(np.bincount(ids)[1:])) + 1


def _plane_diameters(pts: np.ndarray, step: float) -> dict:
    """Longest diameter and longest perpendicular chord of coplanar RAS points (one slice)."""
    if len(pts) == 1:
        p = pts[0].tolist()
        return dict(long_mm=0.0, long_ends=[p, p], short_mm=0.0, short_ends=[p, p])
    c = pts.mean(0)
    _, _, vt = np.linalg.svd(pts - c, full_matrices=False)
    p2 = (pts - c) @ vt[:2].T
    try:
        from scipy.spatial import ConvexHull
        hv = ConvexHull(p2).vertices
    except Exception:                                   # collinear / degenerate
        hv = np.arange(len(p2))
    h = p2[hv]
    d = np.linalg.norm(h[:, None] - h[None], axis=-1)
    i, j = np.unravel_index(int(np.argmax(d)), d.shape)
    long_mm = float(d[i, j])
    a, b = int(hv[i]), int(hv[j])
    out = dict(long_mm=long_mm, long_ends=[pts[a].tolist(), pts[b].tolist()],
               short_mm=0.0, short_ends=[pts[a].tolist(), pts[a].tolist()])
    if long_mm == 0:
        return out
    u = (p2[b] - p2[a]) / long_mm
    v = np.array([-u[1], u[0]])
    t, w = p2 @ u, p2 @ v
    bins = np.round(t / max(step, 1e-6)).astype(int)    # chords perpendicular to the long axis
    best = (-1.0, None, None)
    for bi in np.unique(bins):
        sel = np.flatnonzero(bins == bi)
        lo, hi = sel[np.argmin(w[sel])], sel[np.argmax(w[sel])]
        width = float(w[hi] - w[lo])
        if width > best[0]:
            best = (width, lo, hi)
    out.update(short_mm=best[0], short_ends=[pts[best[1]].tolist(), pts[best[2]].tolist()])
    return out


def cross_sections(mask_kji: np.ndarray, ijk_to_ras: np.ndarray, *, plane: str = "axial",
                   only_largest_component: bool = False, return_areas: bool = False) -> dict:
    mask = mask_kji > 0
    if only_largest_component and mask.any():
        mask = largest_component(mask)
    ax = kji_axis_for(ijk_to_ras, plane)
    idx = np.argwhere(mask)
    if len(idx) == 0:
        return dict(plane=plane, empty=True)
    ijk = idx[:, ::-1].astype(float)
    ras = ijk @ ijk_to_ras[:3, :3].T + ijk_to_ras[:3, 3]
    spacing = np.linalg.norm(ijk_to_ras[:3, :3], axis=0)          # i, j, k
    inplane_ijk = [i for i in range(3) if i != 2 - ax]
    pix_mm2 = float(spacing[inplane_ijk[0]] * spacing[inplane_ijk[1]])
    step = float(min(spacing[inplane_ijk]))

    slices = np.unique(idx[:, ax])
    areas, longest, at = {}, None, {}
    for k in slices:
        sel = idx[:, ax] == k
        areas[int(k)] = float(sel.sum()) * pix_mm2
        inplane = [a for a in range(3) if a != ax]
        part = largest_region_2d(idx[sel][:, inplane])
        dm = _plane_diameters(ras[sel][part], step)
        dm["centre"] = ras[sel][part].mean(0)
        dm["n_regions_note"] = bool(not part.all())
        at[int(k)] = dm
        if longest is None or dm["long_mm"] > longest[1]["long_mm"]:
            longest = (int(k), dm)
    k_max = max(areas, key=areas.get)
    centre = at[k_max]["centre"]
    rnd = lambda x: np.round(np.asarray(x, float), 2).tolist()
    out = dict(
        plane=plane, slice_axis_kji=ax, n_slices=int(len(slices)),
        slice_range=[int(slices.min()), int(slices.max())],
        volume_ml=round(float(len(idx)) * pix_mm2 * float(spacing[2 - ax]) / 1000.0, 3),
        largest_cross_section=dict(slice=k_max, area_mm2=round(areas[k_max], 1), centre_ras=rnd(centre),
                                   split_slice=at[k_max]["n_regions_note"],
                                   long_mm=round(at[k_max]["long_mm"], 2), long_ends_ras=rnd(at[k_max]["long_ends"]),
                                   short_mm=round(at[k_max]["short_mm"], 2), short_ends_ras=rnd(at[k_max]["short_ends"])),
        longest_diameter=dict(slice=longest[0], long_mm=round(longest[1]["long_mm"], 2),
                              long_ends_ras=rnd(longest[1]["long_ends"]),
                              short_mm=round(longest[1]["short_mm"], 2),
                              short_ends_ras=rnd(longest[1]["short_ends"]),
                              centre_ras=rnd(longest[1]["centre"]),
                              split_slice=longest[1]["n_regions_note"]),
    )
    if return_areas:
        out["areas_mm2"] = {k: round(v, 1) for k, v in areas.items()}
    return out


def format_block(name: str, r: dict) -> str:
    if r.get("empty"):
        return f"cross_section[{name}]: empty segment"
    L, D = r["largest_cross_section"], r["longest_diameter"]
    return (f"cross_section[{name}] ({r['plane']}, {r['n_slices']} slices {r['slice_range']}, {r['volume_ml']} mL)\n"
            f"  largest cross-section: slice {L['slice']}, {L['area_mm2']} mm^2, centre RAS {L['centre_ras']}, "
            f"diameters {L['long_mm']} x {L['short_mm']} mm\n"
            f"  longest in-plane diameter: slice {D['slice']}, {D['long_mm']} mm "
            f"(perpendicular {D['short_mm']} mm), centre RAS {D['centre_ras']}")
