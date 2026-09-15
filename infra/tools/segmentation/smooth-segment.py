"""
Tool:        smooth-segment.py
Category:    segmentation
Tags:        smooth, Gaussian, sigma_mm, cleanup
Description: Gaussian-smooth a segment (mm sigma, 0.5 threshold); write *_smoothed
Usage:       smooth_segment(volume_id, seg_node_id, segment_name, sigma_mm=1.0)
Version:     1.0
Verified:    2026-09-15 (Slicer 5.10.0)
"""
# Canonical: backends/common/smooth_slicer.py
from backends.common.smooth_slicer import smooth_segment  # noqa: F401
