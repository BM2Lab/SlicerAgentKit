"""
infra/tools/backend/sample-segment-points.py

What:        FPS+Lloyd points → absolute-size markups (default N=20; total sphere volume=1% of segment)
Runtime:     Inside Slicer (via Bridge)
Usage:       sample_segment_points(volume_id, seg_node_id, segment_name, n_points=20)
"""
from backends.common.sample_points_slicer import sample_segment_points  # noqa: F401
