"""MRML glue: morphological closing of a segment (runs inside Slicer)."""
from __future__ import annotations

from typing import Optional

import numpy as np

from backends.common.islands import island_volumes
from backends.common.morph import close_mask


def close_segment(volume_id: str, seg_node_id: str, segment_name: str, *, radius_mm: float = 1.0,
                  fill_holes: bool = False, output_segment_name: Optional[str] = None,
                  overwrite: bool = True) -> dict:
    """Close one segment; write ``*_closed`` unless a name is given. Reports islands before/after."""
    import slicer

    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if vol is None or seg is None:
        raise ValueError(f"No volume/segmentation node: {volume_id} / {seg_node_id}")
    segmentation = seg.GetSegmentation()
    sid = segmentation.GetSegmentIdBySegmentName(segment_name) or (
        segment_name if segmentation.GetSegment(segment_name) else None)
    if not sid:
        raise ValueError(f"Segment not found: {segment_name!r}")
    src = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    if not src.any():
        raise ValueError(f"segment {segment_name!r} is empty")
    out = close_mask(src, vol.GetSpacing(), float(radius_mm), bool(fill_holes))

    out_name = output_segment_name or f"{segment_name}_closed"
    out_sid = segmentation.GetSegmentIdBySegmentName(out_name)
    if out_sid and not overwrite:
        base, k = out_name, 2
        while segmentation.GetSegmentIdBySegmentName(out_name):
            out_name, k = f"{base}_{k}", k + 1
        out_sid = None
    if not out_sid:
        out_sid = segmentation.AddEmptySegment(out_name)
        segmentation.GetSegment(out_sid).SetName(out_name)
    slicer.util.updateSegmentBinaryLabelmapFromArray(out.astype(np.uint8), seg, out_sid, vol)
    b, a = island_volumes(src), island_volumes(out)
    return {"status": "ok", "segment_id": out_sid, "segment_name": out_name, "source_segment_name": segment_name,
            "radius_mm": float(radius_mm), "fill_holes": bool(fill_holes),
            "voxels_before": int(src.sum()), "voxels_after": int(out.sum()),
            "islands_before": b["n_islands"], "islands_after": a["n_islands"],
            "text": (f"closed[{segment_name} -> {out_name}] r={radius_mm} mm: voxels {int(src.sum())} -> "
                     f"{int(out.sum())}, islands {b['n_islands']} -> {a['n_islands']}"),
            "signal": "segment_closed"}
