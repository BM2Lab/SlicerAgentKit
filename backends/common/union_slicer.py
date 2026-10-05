"""MRML glue: voxel-wise set operations on segments — union, subtraction (runs inside Slicer)."""
from __future__ import annotations

from typing import Optional, Sequence

import numpy as np


def _nodes(slicer, volume_id: str, seg_node_id: str):
    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")
    return vol, seg


def _mask(slicer, seg, vol, name: str) -> np.ndarray:
    """Binary mask of a segment (by name or id) on the volume grid."""
    segmentation = seg.GetSegmentation()
    sid = segmentation.GetSegmentIdBySegmentName(name)
    if not sid and segmentation.GetSegment(name):
        sid = name
    if not sid:
        raise ValueError(f"Segment not found: {name!r}")
    return slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0


def _write_output(slicer, seg, vol, mask, out_name: str, overwrite: bool, ensure_closed_surface: bool):
    """Write mask into out_name (a new suffixed segment when it exists and overwrite=False)."""
    segmentation = seg.GetSegmentation()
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
    slicer.util.updateSegmentBinaryLabelmapFromArray(mask.astype(np.uint8), seg, out_sid, vol)
    if ensure_closed_surface:
        closed = slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
        if not segmentation.ContainsRepresentation(closed):
            seg.CreateClosedSurfaceRepresentation()
    return out_sid, out_name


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
    vol, seg = _nodes(slicer, volume_id, seg_node_id)

    masks = [_mask(slicer, seg, vol, name) for name in names]
    union = np.logical_or.reduce(masks)
    out_sid, out_name = _write_output(
        slicer, seg, vol, union, output_segment_name or f"{names[0]}_union",
        overwrite, ensure_closed_surface,
    )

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


def subtract_segments(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    subtract_segment_names: Sequence[str],
    *,
    output_segment_name: Optional[str] = None,
    overwrite: bool = True,
    ensure_closed_surface: bool = True,
) -> dict:
    """``segment_name`` minus every segment in ``subtract_segment_names``; write ``<name>_minus`` unless named.

    Inputs are left unchanged. Typical use: an organ mask minus a lesion inside it, so the organ and
    lesion contours do not overlap.
    """
    import slicer

    removes = [str(n) for n in subtract_segment_names]
    if not removes:
        raise ValueError("subtract_segments needs at least one segment to subtract")
    vol, seg = _nodes(slicer, volume_id, seg_node_id)
    source = _mask(slicer, seg, vol, segment_name)
    remove_masks = [_mask(slicer, seg, vol, name) for name in removes]
    result = source & ~np.logical_or.reduce(remove_masks)
    out_sid, out_name = _write_output(
        slicer, seg, vol, result, output_segment_name or f"{segment_name}_minus",
        overwrite, ensure_closed_surface,
    )
    return {
        "status": "ok",
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "segment_id": out_sid,
        "segment_name": out_name,
        "source_segment": segment_name,
        "subtracted_segments": removes,
        "source_voxels": int(source.sum()),
        "removed_voxels": {n: int((source & m).sum()) for n, m in zip(removes, remove_masks)},
        "voxel_count": int(result.sum()),
        "signal": "segments_subtracted",
    }
