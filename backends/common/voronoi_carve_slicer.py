"""MRML glue for L3 direct Voronoi cell carving (runs inside Slicer)."""
from __future__ import annotations

from typing import Optional

import numpy as np

from backends.common.islands import format_island_stats_block, island_volumes
from backends.common.slicer_affine import volume_ijk_to_ras_affine
from backends.common.voronoi_carve import carve_voronoi_cells


def carve_segment_by_markups(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    markups_id: str,
    remove_point_ids: list[int],
    *,
    output_segment_name: Optional[str] = None,
    overwrite: bool = True,
    ensure_closed_surface: bool = True,
    connectivity: int = 26,
    top_k: int = 5,
) -> dict:
    """Remove cells of selected FPS+Lloyd markups and write a new segment."""
    import slicer

    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    markups = slicer.mrmlScene.GetNodeByID(markups_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")
    if markups is None:
        raise ValueError(f"No markups node: {markups_id}")

    segmentation = seg.GetSegmentation()
    source_sid = segmentation.GetSegmentIdBySegmentName(segment_name)
    if not source_sid and segmentation.GetSegment(segment_name):
        source_sid = segment_name
    if not source_sid:
        raise ValueError(f"Segment not found: {segment_name!r}")

    source = (
        slicer.util.arrayFromSegmentBinaryLabelmap(seg, source_sid, vol) > 0
    )
    if not source.any():
        raise ValueError(f"segment {segment_name!r} is empty")

    points = _markups_points(markups)
    if not points:
        raise ValueError(f"markups {markups_id} has no control points")

    affine = volume_ijk_to_ras_affine(vol)
    carved, carve_stats = carve_voronoi_cells(
        source, affine, points, remove_point_ids
    )
    before = island_volumes(
        source, connectivity=int(connectivity), top_k=int(top_k)
    )
    after = island_volumes(
        carved, connectivity=int(connectivity), top_k=int(top_k)
    )

    out_name = output_segment_name or f"{segment_name}_trimmed"
    out_sid = segmentation.GetSegmentIdBySegmentName(out_name)
    if out_sid and not overwrite:
        base = out_name
        suffix = 2
        while segmentation.GetSegmentIdBySegmentName(out_name):
            out_name = f"{base}_{suffix}"
            suffix += 1
        out_sid = None
    if not out_sid:
        out_sid = segmentation.AddEmptySegment(out_name)
        segmentation.GetSegment(out_sid).SetName(out_name)

    slicer.util.updateSegmentBinaryLabelmapFromArray(
        carved.astype(np.uint8), seg, out_sid, vol
    )
    if ensure_closed_surface:
        closed = (
            slicer.vtkSegmentationConverter
            .GetSegmentationClosedSurfaceRepresentationName()
        )
        if not segmentation.ContainsRepresentation(closed):
            seg.CreateClosedSurfaceRepresentation()

    text = (
        f"L3 Voronoi carve[{segment_name} -> {out_name}]\n"
        f"  remove_point_ids: {carve_stats['remove_point_ids']}\n"
        f"  dropped_voxels: {carve_stats['dropped_voxels']}\n"
        f"  retained_fraction: {carve_stats['retained_fraction']:.4f}\n"
        f"{format_island_stats_block('before', before)}\n"
        f"{format_island_stats_block('after', after)}"
    )
    return {
        "status": "ok",
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "source_segment_id": source_sid,
        "source_segment_name": segment_name,
        "segment_id": out_sid,
        "segment_name": out_name,
        "markups_id": markups_id,
        "points": points,
        "carve": carve_stats,
        "before": before,
        "after": after,
        "text": text,
        "signal": "segment_trimmed",
    }


def _markups_points(markups) -> list[dict]:
    """Read control points in world RAS; IDs follow sampler labels/order."""
    points = []
    for index in range(markups.GetNumberOfControlPoints()):
        ras = [0.0, 0.0, 0.0]
        try:
            markups.GetNthControlPointPositionWorld(index, ras)
        except TypeError:
            position = markups.GetNthControlPointPositionWorld(index)
            ras = [float(position[0]), float(position[1]), float(position[2])]

        point_id = index + 1
        label = markups.GetNthControlPointLabel(index)
        if label and label.startswith("p") and label[1:].isdigit():
            point_id = int(label[1:])
        points.append(
            {
                "id": point_id,
                "label": label,
                "ras": [float(ras[0]), float(ras[1]), float(ras[2])],
            }
        )
    return points
