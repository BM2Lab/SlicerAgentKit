"""Eval overlay / camera defaults shared by Bridge visualization helpers."""

EVAL_SEGMENT_ALPHA = 0.3
EVAL_FIT_MARGIN = 1.12
EVAL_CAMERA_ZOOM = 1.0


def safe_zoom(
    camera_zoom: float = EVAL_CAMERA_ZOOM,
    fit_margin: float = EVAL_FIT_MARGIN,
) -> float:
    """Effective VTK/Slicer Zoom after ResetCamera (eval ``_safe_zoom``)."""
    margin = max(float(fit_margin), 1.0)
    return min(float(camera_zoom), 1.0) / margin
