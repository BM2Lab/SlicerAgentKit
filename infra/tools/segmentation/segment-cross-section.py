"""
Tool:        segment-cross-section.py
Category:    segmentation
Tags:        morphometry, cross-section, diameter, area, measurement
Description: Per-slice cross-sections of a segment: largest cross-section, longest in-plane diameter + perpendicular chord (RAS end points)
Usage:       segment_cross_section(volume_id, seg_node_id, segment_name, plane="axial", only_largest_component=False)
Version:     1.0
Verified:    2026-10-02
"""
# Canonical: backends/common/cross_section_slicer.py
from backends.common.cross_section_slicer import segment_cross_section  # noqa: F401
