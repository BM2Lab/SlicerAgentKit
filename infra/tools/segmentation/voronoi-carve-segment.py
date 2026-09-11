"""
Tool:        voronoi-carve-segment.py
Category:    segmentation
Tags:        Voronoi, FPS, Lloyd, L3, trim, carve
Description: Remove source-mask Voronoi cells owned by selected markup points
Usage:       carve_segment_by_markups(volume_id, seg_node_id, segment_name, markups_id, remove_point_ids)
Version:     1.0
Verified:    2026-09-11
"""
# Canonical: backends/common/voronoi_carve_slicer.py
from backends.common.voronoi_carve_slicer import (  # noqa: F401
    carve_segment_by_markups,
)
