"""
infra/tools/backend/sample-segment-points.py

What:        FPS+Lloyd points → absolute spheres + zoom-scalable IDs that follow markups visibility
Runtime:     Inside Slicer (via Bridge)
Usage:       sample_segment_points(..., n_points=20, world_space_labels=True)
"""
from backends.common.sample_points_slicer import sample_segment_points  # noqa: F401
