"""MRML glue: cross-section morphometry of a segment (runs inside Slicer).

Uses ``backends.common.cross_section``; arrays are Slicer (K,J,I) on the volume grid.
"""
from __future__ import annotations

from backends.common.cross_section import cross_sections, format_block
from backends.common.islands_slicer import _resolve
from backends.common.slicer_affine import volume_ijk_to_ras_affine


def segment_cross_section(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    plane: str = "axial",
    only_largest_component: bool = False,
    return_areas: bool = False,
) -> dict:
    import slicer

    vol, seg, sid = _resolve(volume_id, seg_node_id, segment_name)
    mask = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    r = cross_sections(mask, volume_ijk_to_ras_affine(vol), plane=plane,
                       only_largest_component=bool(only_largest_component),
                       return_areas=bool(return_areas))
    return {
        "status": "ok",
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "segment_id": sid,
        "segment_name": segment_name,
        "only_largest_component": bool(only_largest_component),
        **r,
        "text": format_block(segment_name, r),
        "signal": "cross_section",
    }
