"""
Tool:        export-segment-stl.py
Category:    segmentation
Tags:        export, stl, mesh, 3d print
Description: Export one segment's closed surface to STL and check the mesh
Usage:       export_segment_stl(seg_node_id, segment_name, output_path, coordinate_system='LPS')
Version:     1.0
Verified:    2026-10-04
"""
# Canonical: backends/common/stl_export_slicer.py
from backends.common.stl_export_slicer import export_segment_stl  # noqa: F401
