"""MRML glue: voxel overlap of one segment with each of several others (runs inside Slicer).

Read-only. For each other segment: shared voxels, the share of the reference segment it covers
and the share of itself covered. Arrays are Slicer (K,J,I) on the reference volume grid.
"""
from __future__ import annotations

from backends.common.islands_slicer import _resolve


def segment_overlap(volume_id: str, seg_node_id: str, segment_name: str, other_segment_names: list) -> dict:
    import slicer

    vol, seg, sid = _resolve(volume_id, seg_node_id, segment_name)
    ref = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    n_ref = int(ref.sum())
    rows = []
    for name in other_segment_names:
        _, _, oid = _resolve(volume_id, seg_node_id, name)
        other = slicer.util.arrayFromSegmentBinaryLabelmap(seg, oid, vol) > 0
        shared, n_o = int((ref & other).sum()), int(other.sum())
        rows.append({"segment_name": name, "voxels": n_o, "shared_voxels": shared,
                     "frac_of_reference": round(shared / n_ref, 4) if n_ref else None,
                     "frac_of_other": round(shared / n_o, 4) if n_o else None})
    rows.sort(key=lambda r: -r["shared_voxels"])
    lines = [f"overlap[{segment_name}] ({n_ref} voxels)"] + [
        f"  {r['segment_name']}: {r['shared_voxels']} shared = {100 * (r['frac_of_reference'] or 0):.1f}% of "
        f"{segment_name}, {100 * (r['frac_of_other'] or 0):.1f}% of {r['segment_name']}" for r in rows]
    return {"status": "ok", "volume_id": volume_id, "seg_node_id": seg_node_id, "segment_name": segment_name,
            "reference_voxels": n_ref, "overlaps": rows, "text": "\n".join(lines), "signal": "segment_overlap"}
