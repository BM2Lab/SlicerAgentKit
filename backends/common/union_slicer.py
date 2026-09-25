"""MRML glue: voxel-wise union of segments into one output segment (runs inside Slicer)."""
from __future__ import annotations

from typing import Optional, Sequence

import numpy as np


def union_segments(
    volume_id: str,
    seg_node_id: str,
    segment_names: Sequence[str],
    *,
    output_segment_name: Optional[str] = None,
    overwrite: bool = True,
    ensure_closed_surface: bool = True,
) -> dict:
    """OR the named segments on the volume grid; write ``<first>_union`` unless named.

    Inputs are left unchanged. Typical use: source mask ∪ nnInteractive output, so a
    refinement that drops part of the source cannot shrink the result.
    """
    import slicer

    names = [str(n) for n in segment_names]
    if len(names) < 2:
        raise ValueError("union_segments needs at least two segment names")
    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")
    segmentation = seg.GetSegmentation()

    masks = []
    for name in names:
        sid = segmentation.GetSegmentIdBySegmentName(name)
        if not sid and segmentation.GetSegment(name):
            sid = name
        if not sid:
            raise ValueError(f"Segment not found: {name!r}")
        masks.append(slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0)
    union = np.logical_or.reduce(masks)

    out_name = output_segment_name or f"{names[0]}_union"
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
        union.astype(np.uint8), seg, out_sid, vol
    )
    if ensure_closed_surface:
        closed = (
            slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
        )
        if not segmentation.ContainsRepresentation(closed):
            seg.CreateClosedSurfaceRepresentation()

    # voxels each input contributes that no other input covers
    only = []
    for i, m in enumerate(masks):
        others = np.logical_or.reduce([x for j, x in enumerate(masks) if j != i])
        only.append(int(np.logical_and(m, ~others).sum()))
    return {
        "status": "ok",
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "segment_id": out_sid,
        "segment_name": out_name,
        "source_segments": names,
        "voxel_counts": {n: int(m.sum()) for n, m in zip(names, masks)},
        "voxels_only_in": dict(zip(names, only)),
        "voxel_count": int(union.sum()),
        "signal": "segments_unioned",
    }
