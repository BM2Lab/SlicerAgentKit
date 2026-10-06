"""
Tool:        subtract-segments.py
Category:    segmentation
Tags:        subtract, difference, minus, contour, overlap
Description: One segment minus one or more others; write *_minus (inputs unchanged)
Usage:       subtract_segments(volume_id, seg_node_id, "liver", ["liver tumor"])
Version:     1.0
Verified:    2026-10-05 (Slicer 5.10.0)
"""
# Canonical: backends/common/union_slicer.py
from backends.common.union_slicer import subtract_segments  # noqa: F401
