"""
Visualization / backend actions connecting Voxtell & nnInteractive to MRML.

Migrated from: backends/voxtell/slicer_run.py, backends/nninteractive/slicer_run.py
"""
from __future__ import annotations

import json
from pathlib import Path

from ..controller.service import controller
from ..slicer.session import SlicerSession

ns = controller.namespace(
    "backend", "Voxtell premise + nnInteractive refine (GPU exclusive)"
)

# SlicerAgentKit repo root (actions → slicer_use → bridge → infra → repo)
_REPO = str(Path(__file__).resolve().parents[4])


@ns.action(
    "Run Voxtell on a volume node; create/overwrite segments (one per prompt). "
    "Default overwrite=True by display name. Returns signal=segment_created."
)
async def voxtell_segment(
    session: SlicerSession,
    volume_id: str,
    prompts: str | list,
    model_dir: str | None = None,
    device: str = "cuda",
    threshold: float = 0.8,
    seg_node_id: str | None = None,
    seg_node_name: str = "VoxTell",
    ensure_closed_surface: bool = True,
    overwrite: bool = True,
    rename_previous: bool = False,
) -> dict:
    """Migrated from: backends/voxtell/slicer_run.py"""
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.voxtell.slicer_run as _vt
import backends.worker_env as _wenv
importlib.reload(_wenv)
importlib.reload(_vt)
__result__ = _vt.run_voxtell_on_volume(
    {json.dumps(volume_id)},
    {json.dumps(prompts)},
    model_dir=_json.loads({json.dumps(json.dumps(model_dir))}),
    device={json.dumps(device)},
    threshold={float(threshold)},
    seg_node_id=_json.loads({json.dumps(json.dumps(seg_node_id))}),
    seg_node_name={json.dumps(seg_node_name)},
    ensure_closed_surface={bool(ensure_closed_surface)},
    overwrite={bool(overwrite)},
    rename_previous={bool(rename_previous)},
)
""")
    return resp["result"]


@ns.action(
    "FPS+Lloyd sample points on a segment → markups; set 3D opacity to review alpha "
    "(0.3). Point count is adjustable (default 20); absolute sphere diameters "
    "share a 1% segment-volume budget. Point IDs use zoom-scalable world-space "
    "text that follows markups visibility. Common L3/L4 tool — no keep-largest. "
    "describe_cells (default on) adds per-point Voronoi cell facts — local radius, cell volume, "
    "adjacent IDs, degree (1 = tip, >=3 = branching), hops from the thickest cell — as 'cells' "
    "and a 'text' table, so carve IDs can be chosen from numbers as well as the picture."
)
async def sample_segment_points(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    n_points: int = 20,
    lloyd_iters: int = 5,
    markups_name: str | None = None,
    segment_opacity_3d: float = 0.3,
    marker_total_volume_fraction: float = 0.01,
    marker_diameter_mm: float | None = None,
    marker_min_diameter_mm: float = 2.0,
    marker_max_diameter_mm: float = 15.0,
    world_space_labels: bool = True,
    label_height_mm: float | None = None,
    ensure_closed_surface: bool = True,
    describe_cells: bool = True,
) -> dict:
    """Migrated from: backends/common/sample_points_slicer.py"""
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.sample_points_slicer as _sp
importlib.reload(_sp)
__result__ = _sp.sample_segment_points(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    n_points={int(n_points)},
    lloyd_iters={int(lloyd_iters)},
    markups_name=_json.loads({json.dumps(json.dumps(markups_name))}),
    segment_opacity_3d={float(segment_opacity_3d)},
    marker_total_volume_fraction={float(marker_total_volume_fraction)},
    marker_diameter_mm=_json.loads(
        {json.dumps(json.dumps(marker_diameter_mm))}
    ),
    marker_min_diameter_mm={float(marker_min_diameter_mm)},
    marker_max_diameter_mm={float(marker_max_diameter_mm)},
    world_space_labels={bool(world_space_labels)},
    label_height_mm=_json.loads(
        {json.dumps(json.dumps(label_height_mm))}
    ),
    ensure_closed_surface={bool(ensure_closed_surface)},
    describe_cells={bool(describe_cells)},
)
""")
    return resp["result"]


@ns.action(
    "Refine one segment with nnInteractive (FPS+Lloyd or markups points). "
    "Requires Voxtell unloaded. Cloud-only by default; no keep-largest. "
    "Returns signal=segment_refined."
)
async def nni_refine_segment(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    model_dir: str | None = None,
    device: str = "cuda",
    do_autozoom: bool = True,
    n_points: int = 20,
    lloyd_iters: int = 5,
    radius_mm: float = 2.5,
    output_segment_name: str | None = None,
    ensure_closed_surface: bool = True,
    model_python: str | None = None,
    nni_python: str | None = None,  # deprecated alias
    markups_id: str | None = None,
    points: str | list | None = None,
    overwrite: bool = True,
    seed_init: bool = False,
) -> dict:
    """Migrated from: backends/nninteractive/slicer_run.py"""
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(_REPO)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.nninteractive.slicer_run as _nni_sr
import backends.nninteractive.env as _nni_env
import backends.worker_env as _wenv
importlib.reload(_wenv)
importlib.reload(_nni_env)
importlib.reload(_nni_sr)
__result__ = _nni_sr.run_nni_refine_segment(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    model_dir=_json.loads({json.dumps(json.dumps(model_dir))}),
    device={json.dumps(device)},
    do_autozoom={bool(do_autozoom)},
    n_points={int(n_points)},
    lloyd_iters={int(lloyd_iters)},
    radius_mm={float(radius_mm)},
    output_segment_name=_json.loads({json.dumps(json.dumps(output_segment_name))}),
    ensure_closed_surface={bool(ensure_closed_surface)},
    model_python=_json.loads({json.dumps(json.dumps(model_python or nni_python))}),
    markups_id=_json.loads({json.dumps(json.dumps(markups_id))}),
    points=_json.loads({json.dumps(json.dumps(points))}),
    overwrite={bool(overwrite)},
    seed_init={bool(seed_init)},
)
""")
    return resp["result"]
