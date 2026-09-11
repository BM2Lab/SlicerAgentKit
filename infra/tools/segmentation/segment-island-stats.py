"""
Tool:        segment-island-stats.py
Category:    segmentation
Tags:        islands, connected components, L2, QC, statistics
Description: Report CC island stats for a segment (top-k sizes, significant FPs)
Usage:       segment_island_stats(volume_id, seg_node_id, segment_name)
Version:     1.0
Verified:    2026-09-11
"""
# Canonical: backends/common/islands_slicer.py
from backends.common.islands_slicer import segment_island_stats  # noqa: F401
