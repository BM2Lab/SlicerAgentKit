"""
Tool:        segment-overlap.py
Category:    segmentation
Tags:        overlap, containment, QC, location
Description: Voxel overlap of one segment with each of several segments (shared voxels, share of each)
Usage:       segment_overlap(volume_id, seg_node_id, segment_name, other_segment_names)
Version:     1.0
Verified:    2026-10-02
"""
# Canonical: backends/common/overlap_slicer.py
from backends.common.overlap_slicer import segment_overlap  # noqa: F401
