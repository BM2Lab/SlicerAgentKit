# Shared helpers for L3 carve / L4 refine (not model backends).

| path | status | what | runtime |
|------|--------|------|---------|
| `array_kji.py` | live | NIfTI↔KJI, spacing, save_mask | any + nibabel |
| `fps_lloyd.py` | live | FPS+Lloyd point sampling (Eval corruption) | any + scipy |
| `overlay_defaults.py` | live | alpha / fit_margin / safe_zoom | any |
| `pca_view.py` | live | PCA camera from mask | any |
| `slicer_affine.py` | live | MRML IJK→RAS matrix | inside Slicer |
| `sample_points_slicer.py` | live | Adjustable FPS+Lloyd → absolute markups (1% total volume budget); Bridge `backend.sample_segment_points` | inside Slicer |
| `islands.py` | live | CC `island_volumes` / `keep_n_cc` (conn=26); agent-facing text | any + scipy |
| `islands_slicer.py` | live | MRML glue; Bridge `segmentation.segment_island_stats` / `keep_n_islands` | inside Slicer |
| `voronoi_carve.py` | live | Direct RAS-space Voronoi assignment + selected-cell removal | any + scipy |
| `voronoi_carve_slicer.py` | live | MRML/markups glue; Bridge `segmentation.voronoi_carve_segment` | inside Slicer |

Source: Eval `corruption.sample_fps_lloyd_points`, `run_trajectory._img_to_kji` /
`voxel_spacing_kji`; L2 islands from agent_dev `mask_stats` + Eval `refine_common`
(`keep_n_cc`, connectivity **26**); L3 direct cell carve from agent_dev
`agent_overseg_reduce/run_oracle_voronoi_carve.py`.
