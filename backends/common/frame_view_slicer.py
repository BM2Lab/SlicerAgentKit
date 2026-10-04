"""3D view preset: frame chosen segments from a named direction or a RAS vector (runs inside Slicer).

Bridge `visualization.frame_3d`. Shows the listed segments (others optionally hidden), builds
closed surfaces if missing, puts the camera on `look_from` (camera side) at a distance that fits
the segments' joint bounds, then applies optional azimuth/elevation offsets.
"""
from __future__ import annotations

import math
from typing import Optional, Union

import numpy as np

NAMED = {"anterior": (0, 1, 0), "posterior": (0, -1, 0), "right": (1, 0, 0), "left": (-1, 0, 0),
         "superior": (0, 0, 1), "inferior": (0, 0, -1)}


def frame_3d(
    seg_node_id: str,
    segment_names: list,
    look_from: Union[str, list] = "anterior",
    azimuth_deg: float = 0.0,
    elevation_deg: float = 0.0,
    fit_margin: float = 0.8,
    hide_other_segments: bool = False,
    view_index: int = 0,
    clean_chrome: bool = True,
) -> dict:
    import slicer

    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")
    segmentation = seg.GetSegmentation()
    closed = slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
    if not segmentation.ContainsRepresentation(closed):
        seg.CreateClosedSurfaceRepresentation()
    dn = seg.GetDisplayNode() or (seg.CreateDefaultDisplayNodes() or seg.GetDisplayNode())
    dn.SetVisibility(True)
    dn.SetVisibility3D(True)

    sids, missing = [], []
    for name in segment_names:
        sid = segmentation.GetSegmentIdBySegmentName(name) or (name if segmentation.GetSegment(name) else "")
        (sids if sid else missing).append(sid or name)
    if missing:
        raise ValueError(f"Segments not found: {missing}")
    if hide_other_segments:
        for i in range(segmentation.GetNumberOfSegments()):
            other = segmentation.GetNthSegmentID(i)
            if other not in sids:
                dn.SetSegmentVisibility3D(other, False)
    lo, hi = np.full(3, np.inf), np.full(3, -np.inf)
    for sid in sids:
        dn.SetSegmentVisibility(sid, True)
        dn.SetSegmentVisibility3D(sid, True)
        poly = seg.GetClosedSurfaceInternalRepresentation(sid)
        if poly is None or poly.GetNumberOfPoints() == 0:
            continue
        b = poly.GetBounds()
        lo = np.minimum(lo, b[0::2])
        hi = np.maximum(hi, b[1::2])
    if not np.isfinite(lo).all():
        raise ValueError("listed segments are empty")

    d = np.asarray(NAMED[look_from.lower()] if isinstance(look_from, str) else look_from, dtype=float)
    if np.linalg.norm(d) == 0:
        raise ValueError("look_from vector must be non-zero")
    d /= np.linalg.norm(d)
    up = np.array([0.0, 0.0, 1.0]) if abs(d[2]) < 0.9 else np.array([0.0, 1.0, 0.0])
    centre = (lo + hi) / 2
    radius = float(np.linalg.norm(hi - lo)) / 2

    lm = slicer.app.layoutManager()
    view = lm.threeDWidget(int(view_index)).threeDView()
    cam = view.cameraNode().GetCamera()
    dist = radius * float(fit_margin) / math.tan(math.radians(cam.GetViewAngle()) / 2)
    cam.SetFocalPoint(*centre.tolist())
    cam.SetPosition(*(centre + d * dist).tolist())
    cam.SetViewUp(*up.tolist())
    if azimuth_deg:
        cam.Azimuth(float(azimuth_deg))
    if elevation_deg:
        cam.Elevation(float(elevation_deg))
    cam.OrthogonalizeViewUp()
    if clean_chrome:                      # hide the volume box and axis labels
        vn = view.mrmlViewNode()
        vn.SetBoxVisible(False)
        vn.SetAxisLabelsVisible(False)
    view.renderWindow().GetRenderers().GetFirstRenderer().ResetCameraClippingRange()
    view.forceRender()
    return {"status": "ok", "segments": segment_names, "centre_ras": centre.round(1).tolist(),
            "look_from": d.round(3).tolist(), "camera_distance_mm": round(dist, 1),
            "bounds_mm": (hi - lo).round(1).tolist()}
