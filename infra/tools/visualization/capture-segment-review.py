"""
Tool:        capture-segment-review.py
Category:    visualization
Tags:        screenshot, isolate, segment, markups, visibility, restore
Description: Capture one segment plus allowed markups, hiding all other 3D content
Usage:       capture_segment_review(output_path, volume_id, seg_node_id, segment_name)
Version:     1.0
Verified:    2026-09-15 (Slicer 5.10.0)
"""
from backends.common.review_capture_slicer import capture_segment_review  # noqa: F401
