"""
Tool:        nni-refine-segment.py
Category:    backend
Tags:        nnInteractive, refine, scribble cloud, MRML
Description: Refine one segment with on-call nnInteractive
Usage:       run_nni_refine_segment(volume_id, seg_node_id, segment_name)
Version:     1.0
Verified:    2026-09-11
"""
from backends.nninteractive.slicer_run import run_nni_refine_segment  # noqa: F401
