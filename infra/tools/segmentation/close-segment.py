"""
Tool:        close-segment.py
Category:    segmentation
Tags:        closing, morphology, gaps, holes
Description: Morphological closing of a segment (radius in mm)
Usage:       close_segment(volume_id, seg_node_id, segment_name, radius_mm=1.0, fill_holes=False)
Version:     1.0
Verified:    2026-10-04
"""
# Canonical: backends/common/morph_slicer.py
from backends.common.morph_slicer import close_segment  # noqa: F401
