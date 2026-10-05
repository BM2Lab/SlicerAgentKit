"""
Segmentation actions — migrated from infra/tools/segmentation/
"""
from __future__ import annotations

import json
from pathlib import Path

from ..controller.service import controller
from ..slicer.session import SlicerSession

ns = controller.namespace("segmentation", "Segmentation / segment inventory")

_REPO = str(Path(__file__).resolve().parents[4])


@ns.action("List segmentation nodes in the scene")
async def list_segmentation_nodes(session: SlicerSession) -> list:
    """Migrated from: infra/tools/segmentation/list-segments.py (list_segmentation_nodes)"""
    resp = await session.run_checked("""
import slicer
__result__ = [
    {"id": n.GetID(), "name": n.GetName(), "class": n.GetClassName()}
    for n in slicer.util.getNodesByClass("vtkMRMLSegmentationNode")
]
""")
    return resp["result"]


@ns.action("List segments in a segmentation node (id + display name only)")
async def list_segments(session: SlicerSession, seg_node_id: str) -> list:
    """Migrated from: infra/tools/segmentation/list-segments.py"""
    resp = await session.run_checked(f"""
import slicer
seg = slicer.mrmlScene.GetNodeByID({json.dumps(seg_node_id)})
if seg is None:
    raise ValueError("No segmentation node: " + {json.dumps(seg_node_id)})
s = seg.GetSegmentation()
out = []
for i in range(s.GetNumberOfSegments()):
    sid = s.GetNthSegmentID(i)
    out.append({{"segment_id": sid, "name": s.GetSegment(sid).GetName()}})
__result__ = out
""")
    return resp["result"]


@ns.action(
    "Connected-component island statistics for a segment (total voxels, "
    "n_islands, top-k sizes, significant FPs). Returns text block for the agent. "
    "L2 QC — does not modify the mask."
)
async def segment_island_stats(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    connectivity: int = 26,
    top_k: int = 5,
    sig_frac: float = 0.1,
) -> dict:
    """Migrated from: infra/tools/segmentation/segment-island-stats.py"""
    resp = await session.run_checked(f"""
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.islands as _islands
import backends.common.islands_slicer as _isl
importlib.reload(_islands)
importlib.reload(_isl)
__result__ = _isl.segment_island_stats(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    connectivity={int(connectivity)},
    top_k={int(top_k)},
    sig_frac={float(sig_frac)},
)
""")
    return resp["result"]


@ns.action(
    "Cross-section morphometry of a segment along a plane (axial | coronal | sagittal): largest "
    "cross-section (slice, area, centre RAS) and longest in-plane diameter with the longest "
    "perpendicular chord (lengths in mm, end points in RAS). Read-only."
)
async def segment_cross_section(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    plane: str = "axial",
    only_largest_component: bool = False,
    return_areas: bool = False,
) -> dict:
    """Migrated from: infra/tools/segmentation/segment-cross-section.py"""
    resp = await session.run_checked(f"""
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.cross_section as _cs
import backends.common.cross_section_slicer as _css
importlib.reload(_cs)
importlib.reload(_css)
__result__ = _css.segment_cross_section(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    plane={json.dumps(plane)},
    only_largest_component={bool(only_largest_component)},
    return_areas={bool(return_areas)},
)
""")
    return resp["result"]


@ns.action(
    "Voxel overlap of one segment with each of several segments in the same segmentation: shared "
    "voxels, share of the reference covered and share of each other segment covered. Read-only."
)
async def segment_overlap(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    other_segment_names: str | list,
) -> dict:
    """Migrated from: infra/tools/segmentation/segment-overlap.py"""
    names = json.loads(other_segment_names) if isinstance(other_segment_names, str) else list(other_segment_names)
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.overlap_slicer as _ov
importlib.reload(_ov)
__result__ = _ov.segment_overlap(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    _json.loads({json.dumps(json.dumps(names))}),
)
""")
    return resp["result"]


@ns.action(
    "Keep the N largest connected components of a segment (default N=1). "
    "Returns before/after island stats + text for the agent. L2 islands removal."
)
async def keep_n_islands(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    keep_n: int = 1,
    connectivity: int = 26,
    overwrite: bool = True,
    output_segment_name: str | None = None,
    ensure_closed_surface: bool = True,
    top_k: int = 5,
    sig_frac: float = 0.1,
) -> dict:
    """Migrated from: infra/tools/segmentation/keep-n-islands.py"""
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.islands as _islands
import backends.common.islands_slicer as _isl
importlib.reload(_islands)
importlib.reload(_isl)
__result__ = _isl.keep_n_islands_segment(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    keep_n={int(keep_n)},
    connectivity={int(connectivity)},
    overwrite={bool(overwrite)},
    output_segment_name=_json.loads({json.dumps(json.dumps(output_segment_name))}),
    ensure_closed_surface={bool(ensure_closed_surface)},
    top_k={int(top_k)},
    sig_frac={float(sig_frac)},
)
""")
    return resp["result"]


@ns.action(
    "L3 trim: remove source-mask Voronoi cells owned by selected FPS+Lloyd "
    "markup point IDs. Writes a separate *_trimmed segment by default and "
    "returns carve + before/after island statistics for the agent."
)
async def voronoi_carve_segment(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    markups_id: str,
    remove_point_ids: list[int],
    output_segment_name: str | None = None,
    overwrite: bool = True,
    ensure_closed_surface: bool = True,
    connectivity: int = 26,
    top_k: int = 5,
) -> dict:
    """Migrated from: infra/tools/segmentation/voronoi-carve-segment.py"""
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.fps_lloyd as _fps
import backends.common.islands as _islands
import backends.common.slicer_affine as _affine
import backends.common.voronoi_carve as _carve
import backends.common.voronoi_carve_slicer as _carve_slicer
importlib.reload(_fps)
importlib.reload(_islands)
importlib.reload(_affine)
importlib.reload(_carve)
importlib.reload(_carve_slicer)
__result__ = _carve_slicer.carve_segment_by_markups(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    {json.dumps(markups_id)},
    _json.loads({json.dumps(json.dumps(remove_point_ids))}),
    output_segment_name=_json.loads(
        {json.dumps(json.dumps(output_segment_name))}
    ),
    overwrite={bool(overwrite)},
    ensure_closed_surface={bool(ensure_closed_surface)},
    connectivity={int(connectivity)},
    top_k={int(top_k)},
)
""")
    return resp["result"]


@ns.action(
    "Gaussian-smooth a segment. sigma_mm (default 1.0) is converted to per-axis "
    "voxels from the volume spacing, then thresholded at 0.5. Writes a separate "
    "*_smoothed candidate by default; set overwrite=False to keep prior results."
)
async def smooth_segment(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    sigma_mm: float = 1.0,
    output_segment_name: str | None = None,
    overwrite: bool = True,
    ensure_closed_surface: bool = True,
) -> dict:
    """Migrated from: infra/tools/segmentation/smooth-segment.py"""
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.smooth as _smooth
import backends.common.smooth_slicer as _smooth_slicer
importlib.reload(_smooth)
importlib.reload(_smooth_slicer)
__result__ = _smooth_slicer.smooth_segment(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    sigma_mm={float(sigma_mm)},
    output_segment_name=_json.loads(
        {json.dumps(json.dumps(output_segment_name))}
    ),
    overwrite={bool(overwrite)},
    ensure_closed_surface={bool(ensure_closed_surface)},
)
""")
    return resp["result"]


@ns.action(
    "Voxel-wise union of two or more segments (e.g. source + nnInteractive output). "
    "Inputs stay unchanged; writes *_union by default; set overwrite=False to keep "
    "prior results. Returns per-input voxels not covered by the others."
)
async def union_segments(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_names: str | list,
    output_segment_name: str | None = None,
    overwrite: bool = True,
    ensure_closed_surface: bool = True,
) -> dict:
    """Migrated from: infra/tools/segmentation/union-segments.py"""
    names = json.loads(segment_names) if isinstance(segment_names, str) else list(segment_names)
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.union_slicer as _union_slicer
importlib.reload(_union_slicer)
__result__ = _union_slicer.union_segments(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    _json.loads({json.dumps(json.dumps(names))}),
    output_segment_name=_json.loads(
        {json.dumps(json.dumps(output_segment_name))}
    ),
    overwrite={bool(overwrite)},
    ensure_closed_surface={bool(ensure_closed_surface)},
)
""")
    return resp["result"]


@ns.action(
    "Voxel-wise subtraction: one segment minus one or more others (e.g. an organ minus a lesion inside "
    "it, so their contours do not overlap). Inputs stay unchanged; writes *_minus by default; set "
    "overwrite=False to keep prior results. Returns the voxels each subtracted segment removed."
)
async def subtract_segments(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    subtract_segment_names: str | list,
    output_segment_name: str | None = None,
    overwrite: bool = True,
    ensure_closed_surface: bool = True,
) -> dict:
    """backends/common/union_slicer.subtract_segments"""
    names = (json.loads(subtract_segment_names) if isinstance(subtract_segment_names, str)
             and subtract_segment_names.startswith("[") else
             [subtract_segment_names] if isinstance(subtract_segment_names, str) else list(subtract_segment_names))
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.union_slicer as _union_slicer
importlib.reload(_union_slicer)
__result__ = _union_slicer.subtract_segments(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    _json.loads({json.dumps(json.dumps(names))}),
    output_segment_name=_json.loads(
        {json.dumps(json.dumps(output_segment_name))}
    ),
    overwrite={bool(overwrite)},
    ensure_closed_surface={bool(ensure_closed_surface)},
)
""")
    return resp["result"]


@ns.action(
    "Morphological closing of a segment: dilation then erosion with an ellipsoid of radius_mm (per-axis "
    "voxels from the spacing). Bridges gaps narrower than ~2x radius and fills small holes without growing "
    "the outline; fill_holes=True also fills enclosed cavities. Writes *_closed by default; reports islands "
    "before/after."
)
async def close_segment(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    radius_mm: float = 1.0,
    fill_holes: bool = False,
    output_segment_name: str | None = None,
    overwrite: bool = True,
) -> dict:
    """Migrated from: infra/tools/segmentation/close-segment.py"""
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.morph as _m
import backends.common.morph_slicer as _ms
importlib.reload(_m)
importlib.reload(_ms)
__result__ = _ms.close_segment(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    radius_mm={float(radius_mm)},
    fill_holes={bool(fill_holes)},
    output_segment_name=_json.loads({json.dumps(json.dumps(output_segment_name))}),
    overwrite={bool(overwrite)},
)
""")
    return resp["result"]


@ns.action(
    "Export ONE segment's closed surface to an STL file at output_path (binary; coordinate_system LPS "
    "(default, like Slicer's own export) or RAS), then read it back and check it: triangles, watertight "
    "(no open/non-manifold edges), number of separate shells, mesh volume vs the segment's voxel volume, bounds."
)
async def export_segment_stl(
    session: SlicerSession,
    seg_node_id: str,
    segment_name: str,
    output_path: str,
    coordinate_system: str = "LPS",
) -> dict:
    """Migrated from: infra/tools/segmentation/export-segment-stl.py"""
    resp = await session.run_checked(f"""
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.stl_export_slicer as _se
importlib.reload(_se)
__result__ = _se.export_segment_stl(
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    {json.dumps(output_path)},
    coordinate_system={json.dumps(coordinate_system)},
)
""")
    return resp["result"]
