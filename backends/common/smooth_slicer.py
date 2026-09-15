"""MRML glue: Gaussian-smooth a segment (runs inside Slicer)."""
from __future__ import annotations

from typing import Optional

import numpy as np

from backends.common.smooth import gaussian_smooth_mask


def smooth_segment(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    sigma_mm: float = 1.0,
    output_segment_name: Optional[str] = None,
    overwrite: bool = True,
    ensure_closed_surface: bool = True,
) -> dict:
    """Gaussian-smooth one segment; write ``*_smoothed`` unless a name is given."""
    import slicer

    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")

    segmentation = seg.GetSegmentation()
    source_sid = segmentation.GetSegmentIdBySegmentName(segment_name)
    if not source_sid and segmentation.GetSegment(segment_name):
        source_sid = segment_name
    if not source_sid:
        raise ValueError(f"Segment not found: {segment_name!r}")

    source = slicer.util.arrayFromSegmentBinaryLabelmap(seg, source_sid, vol) > 0
    if not source.any():
        raise ValueError(f"segment {segment_name!r} is empty")

    spacing = tuple(float(s) for s in vol.GetSpacing())
    smoothed, sigma_vox = gaussian_smooth_mask(
        source, spacing, sigma_mm=float(sigma_mm)
    )

    out_name = output_segment_name or f"{segment_name}_smoothed"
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
        smoothed.astype(np.uint8), seg, out_sid, vol
    )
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
        "source_segment_id": source_sid,
        "source_segment_name": segment_name,
        "segment_id": out_sid,
        "segment_name": out_name,
        "sigma_mm": float(sigma_mm),
        "sigma_voxel": [float(s) for s in sigma_vox],
        "spacing_xyz": [float(s) for s in spacing],
        "voxel_count_before": int(source.sum()),
        "voxel_count_after": int(smoothed.sum()),
        "signal": "segment_smoothed",
    }
