"""
Tool:        union-segments.py
Category:    segmentation
Tags:        union, combine, logical or, merge, nnInteractive
Description: Voxel-wise union of two or more segments; write *_union (inputs unchanged)
Usage:       union_segments(volume_id, seg_node_id, ["liver", "liver_refined"])
Version:     1.0
Verified:    2026-09-25 (Slicer 5.10.0)
"""
# Canonical: backends/common/union_slicer.py
from backends.common.union_slicer import union_segments  # noqa: F401
