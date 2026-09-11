"""FPS+Lloyd → markups in MRML (common L3/L4 tool; not nnI-specific).

Runs inside Slicer. Sets segment 3D opacity to Eval alpha (0.3) so points
show through the closed surface. Does **not** keep-largest — that is an
agent/islands step before sampling.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np

from backends.common.fps_lloyd import (
    DEFAULT_LLOYD_ITERS,
    DEFAULT_N_POINTS,
    sample_fps_lloyd_points,
)
from backends.common.overlay_defaults import EVAL_SEGMENT_ALPHA
from backends.common.slicer_affine import volume_ijk_to_ras_affine


def sample_segment_points(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    n_points: int = DEFAULT_N_POINTS,
    lloyd_iters: int = DEFAULT_LLOYD_ITERS,
    markups_name: Optional[str] = None,
    segment_opacity_3d: float = EVAL_SEGMENT_ALPHA,
    marker_total_volume_fraction: float = 0.01,
    marker_diameter_mm: Optional[float] = None,
    marker_min_diameter_mm: float = 2.0,
    marker_max_diameter_mm: float = 15.0,
    ensure_closed_surface: bool = True,
) -> dict:
    import slicer

    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")

    segmentation = seg.GetSegmentation()
    sid = segmentation.GetSegmentIdBySegmentName(segment_name)
    if not sid and segmentation.GetSegment(segment_name):
        sid = segment_name
    if not sid:
        raise ValueError(f"Segment not found: {segment_name!r}")

    # Slicer util arrays are (K,J,I); affine is IJK→RAS — matches Eval kji_to_ras.
    mask = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    if not mask.any():
        raise ValueError(f"segment {segment_name!r} is empty")

    affine = volume_ijk_to_ras_affine(vol)
    points = sample_fps_lloyd_points(
        mask, affine, n_points=int(n_points), lloyd_iters=int(lloyd_iters)
    )
    if not points:
        raise ValueError("FPS+Lloyd produced no points")

    voxel_volume_mm3 = abs(float(np.linalg.det(affine[:3, :3])))
    segment_volume_mm3 = float(mask.sum()) * voxel_volume_mm3
    computed_diameter_mm = marker_diameter_for_volume_budget(
        segment_volume_mm3,
        len(points),
        total_volume_fraction=float(marker_total_volume_fraction),
        min_diameter_mm=float(marker_min_diameter_mm),
        max_diameter_mm=float(marker_max_diameter_mm),
    )
    glyph_diameter_mm = (
        float(marker_diameter_mm)
        if marker_diameter_mm is not None
        else computed_diameter_mm
    )
    if glyph_diameter_mm <= 0:
        raise ValueError("marker_diameter_mm must be positive")

    mk_name = markups_name or f"pts_{segment_name}"
    existing = slicer.util.getFirstNodeByClassByName(
        "vtkMRMLMarkupsFiducialNode", mk_name
    )
    if existing is not None:
        slicer.mrmlScene.RemoveNode(existing)
    markups = slicer.mrmlScene.AddNewNodeByClass(
        "vtkMRMLMarkupsFiducialNode", mk_name
    )
    markups.CreateDefaultDisplayNodes()
    for p in points:
        ras = p["ras"]
        markups.AddControlPoint(ras[0], ras[1], ras[2], f"p{p['id']}")

    dn = markups.GetDisplayNode()
    if dn:
        dn.SetVisibility(True)
        dn.SetVisibility3D(True)
        # Absolute world-space diameter. It changes in screen pixels with zoom,
        # but not relative to the anatomy.
        dn.SetUseGlyphScale(False)
        dn.SetGlyphSize(glyph_diameter_mm)
        dn.SetTextScale(2.0)

    seg_dn = seg.GetDisplayNode()
    if seg_dn is None:
        seg.CreateDefaultDisplayNodes()
        seg_dn = seg.GetDisplayNode()
    seg_dn.SetOpacity3D(float(segment_opacity_3d))
    seg_dn.SetVisibility(True)
    seg_dn.SetVisibility3D(True)
    seg_dn.SetSegmentVisibility(sid, True)
    seg_dn.SetSegmentVisibility3D(sid, True)

    if ensure_closed_surface:
        closed = (
            slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
        )
        if not segmentation.ContainsRepresentation(closed):
            seg.CreateClosedSurfaceRepresentation()

    return {
        "status": "ok",
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "segment_id": sid,
        "segment_name": segment_name,
        "markups_id": markups.GetID(),
        "markups_name": mk_name,
        "n_points": len(points),
        "lloyd_iters": int(lloyd_iters),
        "marker_size_mode": "absolute",
        "marker_diameter_mm": glyph_diameter_mm,
        "marker_diameter_computed_mm": computed_diameter_mm,
        "marker_total_volume_fraction": float(marker_total_volume_fraction),
        "marker_min_diameter_mm": float(marker_min_diameter_mm),
        "marker_max_diameter_mm": float(marker_max_diameter_mm),
        "segment_volume_mm3": segment_volume_mm3,
        "segment_opacity_3d": float(segment_opacity_3d),
        "points": points,
        "signal": "points_sampled",
        "voxel_count": int(mask.sum()),
    }


def marker_diameter_for_volume_budget(
    segment_volume_mm3: float,
    n_points: int,
    *,
    total_volume_fraction: float = 0.01,
    min_diameter_mm: float = 2.0,
    max_diameter_mm: float = 15.0,
) -> float:
    """Sphere diameter when all marker volumes sum to a segment-volume fraction."""
    if segment_volume_mm3 <= 0:
        raise ValueError("segment_volume_mm3 must be positive")
    if n_points <= 0:
        raise ValueError("n_points must be positive")
    if total_volume_fraction <= 0:
        raise ValueError("total_volume_fraction must be positive")
    if min_diameter_mm <= 0 or max_diameter_mm < min_diameter_mm:
        raise ValueError("invalid marker diameter limits")

    each_sphere_mm3 = segment_volume_mm3 * total_volume_fraction / n_points
    radius_mm = (3.0 * each_sphere_mm3 / (4.0 * math.pi)) ** (1.0 / 3.0)
    diameter_mm = 2.0 * radius_mm
    return min(max(diameter_mm, min_diameter_mm), max_diameter_mm)
