"""Backward-compat re-exports — prefer ``backends.common``."""
from backends.common.array_kji import (  # noqa: F401
    ijk_index_to_kji,
    kji_to_nifti,
    nifti_dataobj_to_kji as nifti_to_kji,
    voxel_spacing_kji,
)
from backends.common.fps_lloyd import (  # noqa: F401
    DEFAULT_LLOYD_ITERS,
    DEFAULT_N_POINTS,
    DEFAULT_RADIUS_MM,
    kji_to_ras,
    points_kji_tuples,
    ras_to_kji,
    sample_fps_lloyd_points,
)
from backends.common.overlay_defaults import (  # noqa: F401
    EVAL_CAMERA_ZOOM,
    EVAL_FIT_MARGIN,
    EVAL_SEGMENT_ALPHA,
    safe_zoom,
)
from backends.common.pca_view import pca_view  # noqa: F401
from backends.common.slicer_affine import volume_ijk_to_ras_affine  # noqa: F401
