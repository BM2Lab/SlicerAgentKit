"""MRML glue: island stats + keep-N on a segment (runs inside Slicer).

Uses ``backends.common.islands`` (same CC logic as Eval keep-islands /
agent_dev mask_stats). Arrays are Slicer (K,J,I).
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from backends.common.islands import (
    format_island_stats_block,
    island_volumes,
    keep_n_cc,
)


def segment_island_stats(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    connectivity: int = 26,
    top_k: int = 5,
    sig_frac: float = 0.1,
) -> dict:
    import slicer

    vol, seg, sid = _resolve(volume_id, seg_node_id, segment_name)
    mask = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    stats = island_volumes(
        mask, connectivity=int(connectivity), top_k=int(top_k), sig_frac=float(sig_frac)
    )
    text = format_island_stats_block(
        f"islands[{segment_name}]", stats
    )
    return {
        "status": "ok",
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "segment_id": sid,
        "segment_name": segment_name,
        "stats": stats,
        "text": text,
        "signal": "island_stats",
    }


def keep_n_islands_segment(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    keep_n: int = 1,
    connectivity: int = 26,
    overwrite: bool = True,
    output_segment_name: Optional[str] = None,
    ensure_closed_surface: bool = True,
    top_k: int = 5,
    sig_frac: float = 0.1,
) -> dict:
    """Keep the N largest CCs; write back to MRML; return before/after stats."""
    import slicer

    vol, seg, sid = _resolve(volume_id, seg_node_id, segment_name)
    mask = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    before = island_volumes(
        mask, connectivity=int(connectivity), top_k=int(top_k), sig_frac=float(sig_frac)
    )
    kept = keep_n_cc(mask, int(keep_n), int(connectivity))
    after = island_volumes(
        kept, connectivity=int(connectivity), top_k=int(top_k), sig_frac=float(sig_frac)
    )

    out_name = output_segment_name or segment_name
    segmentation = seg.GetSegmentation()
    out_sid = segmentation.GetSegmentIdBySegmentName(out_name)
    if out_sid and overwrite:
        pass
    elif out_sid and not overwrite:
        base = out_name
        n = 2
        while segmentation.GetSegmentIdBySegmentName(out_name):
            out_name = f"{base}_keep{keep_n}_{n}"
            n += 1
        out_sid = segmentation.AddEmptySegment(out_name)
        segmentation.GetSegment(out_sid).SetName(out_name)
    else:
        out_sid = segmentation.AddEmptySegment(out_name)
        segmentation.GetSegment(out_sid).SetName(out_name)

    slicer.util.updateSegmentBinaryLabelmapFromArray(
        kept.astype(np.uint8), seg, out_sid, vol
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
        "segment_id": out_sid,
        "segment_name": out_name,
        "source_segment": segment_name,
        "keep_n": int(keep_n),
        "connectivity": int(connectivity),
        "before": before,
        "after": after,
        "voxel_count": int(kept.sum()),
        "text_before": format_island_stats_block(f"before[{segment_name}]", before),
        "text_after": format_island_stats_block(f"after[{out_name}]", after),
        "signal": "islands_kept",
    }


def _resolve(volume_id: str, seg_node_id: str, segment_name: str):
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
    return vol, seg, sid
