"""
infra/tools/backend/sample-segment-points.py

What:        FPS+Lloyd sample points on a segment → markups (Eval alpha 0.3)
Runtime:     Inside Slicer (via Bridge)
Usage:       sample_segment_points(volume_id, seg_node_id, segment_name)
"""
from backends.common.sample_points_slicer import sample_segment_points  # noqa: F401
