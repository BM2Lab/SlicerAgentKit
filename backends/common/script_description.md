# Shared helpers for L3 carve / L4 refine (not model backends).

| path | status | what | runtime |
|------|--------|------|---------|
| `array_kji.py` | live | NIfTI↔KJI, spacing, save_mask | any + nibabel |
| `fps_lloyd.py` | live | FPS+Lloyd point sampling (Eval corruption) | any + scipy |
| `overlay_defaults.py` | live | alpha / fit_margin / safe_zoom | any |
| `pca_view.py` | live | PCA camera from mask | any |
| `slicer_affine.py` | live | MRML IJK→RAS matrix | inside Slicer |
| `sample_points_slicer.py` | live | FPS+Lloyd → markups; Bridge `backend.sample_segment_points` | inside Slicer |

Source: Eval `corruption.sample_fps_lloyd_points`, `run_trajectory._img_to_kji` /
`voxel_spacing_kji`. Islands / keep-N CC are **not** here — agent pre-step.
