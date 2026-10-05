"""
Visualization actions — migrated from infra/tools/visualization/
"""
from __future__ import annotations

import json

from ..controller.service import controller
from ..slicer.session import SlicerSession

ns = controller.namespace(
    "visualization", "Layout, camera, segment opacity, screenshots"
)


@ns.action("Switch the Slicer layout (four_up | four_up_table | 3d_table | 3d_only | red_only)")
async def set_layout(session: SlicerSession, layout: str = "3d_only") -> str:
    """Migrated from: infra/tools/visualization/set-layout.py"""
    resp = await session.run_checked(f"""
import slicer
_LAYOUTS = {{
    "four_up": slicer.vtkMRMLLayoutNode.SlicerLayoutFourUpView,
    "four_up_table": slicer.vtkMRMLLayoutNode.SlicerLayoutFourUpTableView,
    "3d_table": slicer.vtkMRMLLayoutNode.SlicerLayout3DTableView,
    "3d_only": slicer.vtkMRMLLayoutNode.SlicerLayoutOneUp3DView,
    "red_only": slicer.vtkMRMLLayoutNode.SlicerLayoutOneUpRedSliceView,
}}
layout = {json.dumps(layout)}
if layout not in _LAYOUTS:
    raise ValueError("bad layout: " + layout)
slicer.app.layoutManager().setLayout(_LAYOUTS[layout])
__result__ = layout
""")
    return resp["result"]


@ns.action(
    "Configure 3-D view: lookFromAxis, segment opacity, hide volumes, dolly"
)
async def set_named_view(
    session: SlicerSession,
    look_from_axis: int = 3,
    segment_opacity_3d: float = 1.0,
    hide_volumes: bool = True,
    dolly: float = 0.85,
    visible_seg_node_ids: list | None = None,
    clean_chrome: bool = True,
) -> dict:
    """Migrated from: infra/tools/visualization/set-named-view.py"""
    resp = await session.run_checked(f"""
import json as _json
import slicer
look_from_axis = {int(look_from_axis)}
segment_opacity_3d = {float(segment_opacity_3d)}
hide_volumes = {bool(hide_volumes)}
dolly = {float(dolly)}
visible_seg_node_ids = _json.loads({json.dumps(json.dumps(visible_seg_node_ids))})
clean_chrome = {bool(clean_chrome)}

lm = slicer.app.layoutManager()
if lm is None or lm.threeDWidget(0) is None:
    raise RuntimeError("3D view unavailable — need GUI")

if hide_volumes:
    for vol in slicer.util.getNodesByClass("vtkMRMLScalarVolumeNode"):
        dnode = vol.GetDisplayNode()
        if dnode:
            dnode.SetVisibility3D(False)

seg_nodes = list(slicer.util.getNodesByClass("vtkMRMLSegmentationNode"))
if visible_seg_node_ids is not None:
    want = set(visible_seg_node_ids)
    for seg in seg_nodes:
        dnode = seg.GetDisplayNode()
        if dnode:
            dnode.SetVisibility3D(seg.GetID() in want)
for seg in seg_nodes:
    dnode = seg.GetDisplayNode()
    if dnode is None:
        continue
    dnode.SetOpacity3D(float(segment_opacity_3d))
    closed = slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
    if not seg.GetSegmentation().ContainsRepresentation(closed):
        seg.CreateClosedSurfaceRepresentation()

view = lm.threeDWidget(0).threeDView()
view.lookFromAxis(int(look_from_axis))
view.resetFocalPoint()
cam = view.cameraNode()
if cam and dolly != 1.0:
    cam.GetCamera().Dolly(float(dolly))
rw = view.renderWindow()
ren = rw.GetRenderers().GetFirstRenderer()
if ren:
    ren.ResetCameraClippingRange()
if clean_chrome:
    viewNode = view.mrmlViewNode()
    if viewNode:
        viewNode.SetAxisLabelsVisible(False)
        viewNode.SetBoxVisible(False)
view.forceRender()
__result__ = {{
    "look_from_axis": look_from_axis,
    "segment_opacity_3d": segment_opacity_3d,
    "dolly": dolly,
}}
""")
    return resp["result"]


@ns.action("Rotate the 3D view (VTK camera azimuth/elevation)")
async def rotate_3d_view(
    session: SlicerSession,
    axis: str = "azimuth",
    degrees: float = 90.0,
) -> dict:
    """Migrated from: infra/tools/visualization/rotate-3d-view.py"""
    resp = await session.run_checked(f"""
import slicer
axis = {json.dumps(axis)}
degrees = {float(degrees)}
lm = slicer.app.layoutManager()
if lm is None or lm.threeDWidget(0) is None:
    raise RuntimeError("3D view unavailable — need GUI")
view3d = lm.threeDWidget(0).threeDView()
rw = view3d.renderWindow()
renderer = rw.GetRenderers().GetFirstRenderer()
camera = renderer.GetActiveCamera()
if axis == "azimuth":
    camera.Azimuth(degrees)
elif axis == "elevation":
    camera.Elevation(degrees)
else:
    raise ValueError("axis must be azimuth or elevation")
renderer.ResetCameraClippingRange()
rw.Render()
__result__ = {{"axis": axis, "degrees": degrees}}
""")
    return resp["result"]


@ns.action(
    "Create closed-surface representation so segments appear in the 3D view"
)
async def ensure_closed_surface(session: SlicerSession, seg_node_id: str) -> dict:
    """Migrated from: infra/tools/visualization/ensure-closed-surface.py"""
    resp = await session.run_checked(f"""
import slicer
seg_node_id = {json.dumps(seg_node_id)}
seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
if seg is None:
    raise ValueError(f"No segmentation node: {{seg_node_id}}")
s = seg.GetSegmentation()
closed = slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
already = s.ContainsRepresentation(closed)
if not already:
    seg.CreateClosedSurfaceRepresentation()
dn = seg.GetDisplayNode()
if dn is None:
    seg.CreateDefaultDisplayNodes()
    dn = seg.GetDisplayNode()
dn.SetVisibility(True)
dn.SetVisibility3D(True)
__result__ = {{
    "seg_node_id": seg_node_id,
    "had_closed_surface": already,
    "has_closed_surface": s.ContainsRepresentation(closed),
    "visibility3d": bool(dn.GetVisibility3D()),
}}
""")
    return resp["result"]


@ns.action("Show/hide one segment via the segmentation display node. Hiding clears only the overall (eye) flag, so the user can re-show it from the Data module; showing sets the 3D and 2D flags too")
async def set_segment_visibility(
    session: SlicerSession,
    seg_node_id: str,
    segment_name: str,
    visible: bool = True,
) -> dict:
    """Migrated from: infra/tools/visualization/set-segment-visibility.py"""
    resp = await session.run_checked(f"""
import slicer
seg_node_id = {json.dumps(seg_node_id)}
segment_name = {json.dumps(segment_name)}
visible = {bool(visible)}
seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
if seg is None:
    raise ValueError(f"No segmentation node: {{seg_node_id}}")
seg_obj = seg.GetSegmentation()
sid = seg_obj.GetSegmentIdBySegmentName(segment_name)
if not sid and seg_obj.GetSegment(segment_name):
    sid = segment_name
if not sid:
    raise ValueError(f"Segment not found: {{segment_name!r}}")
dn = seg.GetDisplayNode()
if dn is None:
    seg.CreateDefaultDisplayNodes()
    dn = seg.GetDisplayNode()
vis = bool(visible)
# Hide = only the overall flag (the eye in the Data/Segmentations modules), so a user can bring the
# segment back with one click. Show = every flag, which also repairs a segment whose 3D/2D flags
# were switched off elsewhere.
dn.SetSegmentVisibility(sid, vis)
if vis:
    dn.SetSegmentVisibility3D(sid, True)
    dn.SetSegmentVisibility2DFill(sid, True)
    dn.SetSegmentVisibility2DOutline(sid, True)
__result__ = {{
    "seg_node_id": seg_node_id,
    "segment_name": segment_name,
    "segment_id": sid,
    "visible": vis,
}}
""")
    return resp["result"]


@ns.action(
    "Set 3D camera from Eval PCA view of a segment "
    "(look along least extent; Zoom=camera_zoom/fit_margin, defaults 1.0/1.12). "
    "Opacity defaults to Eval alpha 0.3. Hides other segments by default so "
    "screenshots contain only the review target, on a white background."
)
async def set_pca_view(
    session: SlicerSession,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    camera_zoom: float = 1.0,
    fit_margin: float = 1.12,
    segment_opacity_3d: float = 0.3,
    hide_volumes: bool = True,
    hide_other_segments: bool = True,
    white_background: bool = True,
    clean_chrome: bool = True,
) -> dict:
    """Migrated from: backends/nninteractive/pca_view_slicer.py"""
    from pathlib import Path

    repo = str(Path(__file__).resolve().parents[4])
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(repo)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.nninteractive.pca_view_slicer as _pca
importlib.reload(_pca)
import backends.nninteractive.sampling as _samp
importlib.reload(_samp)
__result__ = _pca.set_pca_view(
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    camera_zoom={float(camera_zoom)},
    fit_margin={float(fit_margin)},
    segment_opacity_3d={float(segment_opacity_3d)},
    hide_volumes={bool(hide_volumes)},
    hide_other_segments={bool(hide_other_segments)},
    white_background={bool(white_background)},
    clean_chrome={bool(clean_chrome)},
)
""")
    return resp["result"]


@ns.action(
    "Atomically capture one PCA-framed segment plus an explicit markups "
    "allowlist. Hides all other display content and custom point labels, then "
    "restores the prior scene by default."
)
async def capture_segment_review(
    session: SlicerSession,
    output_path: str,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    markups_ids: list[str] | None = None,
    camera_zoom: float = 1.0,
    fit_margin: float = 1.12,
    segment_opacity_3d: float = 0.3,
    white_background: bool = True,
    clean_chrome: bool = True,
    restore_scene: bool = True,
) -> dict:
    """Migrated from: infra/tools/visualization/capture-segment-review.py"""
    from pathlib import Path

    repo = str(Path(__file__).resolve().parents[4])
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(repo)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.review_capture_slicer as _review
importlib.reload(_review)
__result__ = _review.capture_segment_review(
    {json.dumps(output_path)},
    {json.dumps(volume_id)},
    {json.dumps(seg_node_id)},
    {json.dumps(segment_name)},
    markups_ids=_json.loads({json.dumps(json.dumps(markups_ids))}),
    camera_zoom={float(camera_zoom)},
    fit_margin={float(fit_margin)},
    segment_opacity_3d={float(segment_opacity_3d)},
    white_background={bool(white_background)},
    clean_chrome={bool(clean_chrome)},
    restore_scene={bool(restore_scene)},
)
""")
    return resp["result"]


@ns.action(
    "View preset: frame the listed segments in the 3D view. look_from = anterior | posterior | "
    "left | right | superior | inferior or a RAS vector (camera side, e.g. oblique to a cut "
    "surface: normal + an in-plane axis); optional azimuth/elevation offsets; shows the listed "
    "segments (hide_other_segments to hide the rest). Builds closed surfaces if missing."
)
async def frame_3d(
    session: SlicerSession,
    seg_node_id: str,
    segment_names: str | list,
    look_from: str | list = "anterior",
    azimuth_deg: float = 0.0,
    elevation_deg: float = 0.0,
    fit_margin: float = 0.8,
    hide_other_segments: bool = False,
) -> dict:
    """backends/common/frame_view_slicer.py"""
    from pathlib import Path

    repo = str(Path(__file__).resolve().parents[4])
    names = json.loads(segment_names) if isinstance(segment_names, str) and segment_names.startswith("[") else segment_names
    names = [names] if isinstance(names, str) else names
    lf = json.loads(look_from) if isinstance(look_from, str) and look_from.startswith("[") else look_from
    resp = await session.run_checked(f"""
import json as _json
import sys
import importlib
_REPO = {json.dumps(repo)}
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)
import backends.common.frame_view_slicer as _fv
importlib.reload(_fv)
__result__ = _fv.frame_3d(
    {json.dumps(seg_node_id)},
    _json.loads({json.dumps(json.dumps(names))}),
    look_from=_json.loads({json.dumps(json.dumps(lf))}),
    azimuth_deg={float(azimuth_deg)},
    elevation_deg={float(elevation_deg)},
    fit_margin={float(fit_margin)},
    hide_other_segments={bool(hide_other_segments)},
)
""")
    return resp["result"]


@ns.action("Capture a PNG screenshot: view='3d' or view='window'")
async def capture_screenshot(
    session: SlicerSession,
    output_path: str,
    view: str = "3d",
) -> str:
    """
    Migrated from: infra/tools/visualization/capture-3d-screenshot.py
    and infra/tools/visualization/capture-window-screenshot.py
    """
    if view not in ("3d", "window"):
        raise ValueError(f"view must be '3d' or 'window', got {view!r}")
    if view == "3d":
        code = f"""
import slicer, vtk
lm = slicer.app.layoutManager()
if lm is None or lm.threeDWidget(0) is None:
    raise RuntimeError("view='3d' requires GUI")
view3d = lm.threeDWidget(0).threeDView()
view3d.renderWindow().Render()
wti = vtk.vtkWindowToImageFilter()
wti.SetInput(view3d.renderWindow())
wti.ReadFrontBufferOff()
wti.Update()
writer = vtk.vtkPNGWriter()
writer.SetFileName({json.dumps(output_path)})
writer.SetInputConnection(wti.GetOutputPort())
writer.Write()
__result__ = {json.dumps(output_path)}
"""
    else:
        code = f"""
import slicer, qt
lm = slicer.app.layoutManager()
if lm is None or lm.threeDWidget(0) is None:
    raise RuntimeError("view='window' requires GUI")
mw = lm.threeDWidget(0)
while mw.parentWidget():
    mw = mw.parentWidget()
mw.raise_()
qt.QApplication.processEvents()
pixmap = mw.grab()
pixmap.save({json.dumps(output_path)})
__result__ = {json.dumps(output_path)}
"""
    resp = await session.run_checked(code)
    return resp["result"]
