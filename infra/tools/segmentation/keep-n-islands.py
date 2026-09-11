"""
Tool:        keep-n-islands.py
Category:    segmentation
Tags:        islands, keep-N, connected components, L2, cleanup
Description: Keep the N largest CCs of a segment; return before/after stats
Usage:       keep_n_islands_segment(volume_id, seg_node_id, segment_name, keep_n=1)
Version:     1.0
Verified:    2026-09-11
"""
# Canonical: backends/common/islands_slicer.py
from backends.common.islands_slicer import keep_n_islands_segment  # noqa: F401
