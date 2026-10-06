# Shared helpers for L3 carve / L4 refine (not model backends).

| path | status | what | runtime |
|------|--------|------|---------|
| `array_kji.py` | live | NIfTI↔KJI, spacing, save_mask | any + nibabel |
| `fps_lloyd.py` | live | FPS+Lloyd point sampling (Eval corruption) | any + scipy |
| `overlay_defaults.py` | live | alpha / fit_margin / safe_zoom | any |
| `pca_view.py` | live | PCA camera from mask | any |
| `slicer_affine.py` | live | MRML IJK→RAS matrix | inside Slicer |
| `sample_points_slicer.py` | live | FPS+Lloyd → absolute spheres + scalable world-space IDs that follow markups visibility; Bridge `backend.sample_segment_points` | inside Slicer |
| `review_capture_slicer.py` | live | Atomic target-segment/markups screenshot with visibility and camera restoration | inside Slicer |
| `islands.py` | live | CC `island_volumes` / `keep_n_cc` (conn=26); agent-facing text | any + scipy |
| `islands_slicer.py` | live | MRML glue; Bridge `segmentation.segment_island_stats` / `keep_n_islands` | inside Slicer |
| `cross_section.py` | live | per-slice area, largest cross-section, longest in-plane diameter + perpendicular chord (mm, RAS end points) | any + scipy |
| `cross_section_slicer.py` | live | MRML glue; Bridge `segmentation.segment_cross_section` | inside Slicer |
| `overlap_slicer.py` | live | MRML glue; Bridge `segmentation.segment_overlap` (shared voxels of one segment with several others) | inside Slicer |
| `morph.py` | live | morphological closing with a radius in mm (ellipsoid per spacing), optional hole fill | any + scipy |
| `morph_slicer.py` | live | MRML glue; Bridge `segmentation.close_segment` | inside Slicer |
| `stl_export_slicer.py` | live | Bridge `segmentation.export_segment_stl`: one segment → STL (LPS/RAS) + mesh check (watertight, shells, volume) | inside Slicer |
| `voronoi_carve.py` | live | Direct RAS-space Voronoi assignment + selected-cell removal; `describe_voronoi_cells` (per-point radius, cell volume, adjacency, degree, hops — returned by `backend.sample_segment_points`) | any + scipy |
| `voronoi_carve_slicer.py` | live | MRML/markups glue; Bridge `segmentation.voronoi_carve_segment` | inside Slicer |
| `smooth.py` | live | Gaussian mask smooth (mm sigma → voxel sigma, 0.5 threshold) | any + scipy |
| `smooth_slicer.py` | live | MRML glue; Bridge `segmentation.smooth_segment` | inside Slicer |
| `union_slicer.py` | live | MRML glue; Bridge `segmentation.union_segments` (voxel OR of ≥2 segments → `*_union`) and `segmentation.subtract_segments` (one segment minus others → `*_minus`) | inside Slicer |
| `module_call_slicer.py` | live | MRML glue; Bridge `module.call` / `module.call_batch` — generic call into module logic/widget, node, scene or slicer.util; `.attr` / `#objectName` target paths, property reads, case-insensitive module names; stores non-JSON results as handles | inside Slicer |
| `extensions_slicer.py` | live | Bridge `system.install_extensions` (Extensions Manager install by name, optional restart) and `system.register_module` (register + load a scripted module now; permanent → `revisionUserSettings` Modules/AdditionalPaths) | inside Slicer (GUI) |
| `frame_view_slicer.py` | live | Bridge `visualization.frame_3d`: frame listed segments from a named side or RAS vector | inside Slicer |

Source: Eval `corruption.sample_fps_lloyd_points`, `run_trajectory._img_to_kji` /
`voxel_spacing_kji`; L2 islands from agent_dev `mask_stats` + Eval `refine_common`
(`keep_n_cc`, connectivity **26**); L3 direct cell carve from agent_dev
`agent_overseg_reduce/run_oracle_voronoi_carve.py`.
