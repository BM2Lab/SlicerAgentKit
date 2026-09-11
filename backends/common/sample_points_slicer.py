"""FPS+Lloyd → markups in MRML (common L3/L4 tool; not nnI-specific).

Runs inside Slicer. Sets segment 3D opacity to Eval alpha (0.3) so points
show through the closed surface. Does **not** keep-largest — that is an
agent/islands step before sampling.
"""
from __future__ import annotations

from typing import Optional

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
        dn.SetGlyphScale(2.5)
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
        "segment_opacity_3d": float(segment_opacity_3d),
        "points": points,
        "signal": "points_sampled",
        "voxel_count": int(mask.sum()),
    }
