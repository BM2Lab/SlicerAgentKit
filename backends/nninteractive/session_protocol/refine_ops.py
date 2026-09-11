"""
refine_ops.py — shared nnInteractive one-shot ops (vendored from Eval agent/lib).

Kept surface used by keep_nnI:
  * sample_cloud  — FPS+Lloyd points over a mask -> positive scribble
  * predict       — one-shot positive-only nnI prediction (RESETS channels each call)

Imports point at SlicerSegAgent packages (session_protocol + backends.common),
not Eval sys.path hacks. scribble_dice / keep_largest paths intentionally omitted.
"""
from __future__ import annotations

import numpy as np

from backends.common.fps_lloyd import sample_fps_lloyd_points
from backends.nninteractive.session_protocol import session_io as SIO


def sample_cloud(mask, affine, vol_shape, spacing, n_points, lloyd_iters, radius_mm):
    """FPS+Lloyd points over `mask` -> positive scribble on the image grid (or None if empty)."""
    if not mask.any():
        return None
    pts = [p["kji"] for p in sample_fps_lloyd_points(mask, affine, n_points, lloyd_iters)]
    pos = SIO.cloud_scribble(pts, vol_shape, spacing, radius_mm)
    return pos if pos.any() else None


def predict(session, pos):
    """One-shot positive-only prediction -> boolean mask on the reference grid."""
    SIO.add_cloud_interactions(session, pos, None)            # RESETS channels each call
    session._predict()
    return np.asarray(session.target_buffer).astype(bool).copy()
