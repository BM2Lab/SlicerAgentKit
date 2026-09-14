"""
backends/nninteractive/pca_view_slicer.py — Eval PCA camera on live 3D view.

Sets VTK camera from ``pca_view``, then Zoom = camera_zoom / fit_margin
(defaults 1.0 / 1.12). Optionally sets segment opacity to Eval 0.3 and hides
all non-target segments for an isolated review screenshot.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from backends.common.overlay_defaults import (
    EVAL_CAMERA_ZOOM,
    EVAL_FIT_MARGIN,
    EVAL_SEGMENT_ALPHA,
    safe_zoom,
)
from backends.common.pca_view import pca_view
from backends.common.slicer_affine import volume_ijk_to_ras_affine


def set_pca_view(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    camera_zoom: float = EVAL_CAMERA_ZOOM,
    fit_margin: float = EVAL_FIT_MARGIN,
    segment_opacity_3d: Optional[float] = EVAL_SEGMENT_ALPHA,
    hide_volumes: bool = True,
    hide_other_segments: bool = True,
    white_background: bool = True,
    clean_chrome: bool = True,
) -> dict:
    import slicer

    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")

    segmentation = seg.GetSegmentation()
    sid = segmentation.GetSegmentIdBySegmentName(segment_name)
    if not sid and segmentation.GetSegment(segment_name):
        sid = segment_name
    if not sid:
        raise ValueError(f"Segment not found: {segment_name!r}")

    mask = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    if not mask.any():
        raise ValueError(f"segment {segment_name!r} is empty")

    affine = volume_ijk_to_ras_affine(vol)
    view_info = pca_view(mask, affine)
    zoom = safe_zoom(camera_zoom, fit_margin)

    lm = slicer.app.layoutManager()
    if lm is None or lm.threeDWidget(0) is None:
        raise RuntimeError("3D view unavailable — need GUI")

    if hide_volumes:
        for v in slicer.util.getNodesByClass("vtkMRMLScalarVolumeNode"):
            dnode = v.GetDisplayNode()
            if dnode:
                dnode.SetVisibility3D(False)

    closed = (
        slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
    )
    if not segmentation.ContainsRepresentation(closed):
        seg.CreateClosedSurfaceRepresentation()

    seg_dn = seg.GetDisplayNode()
    if seg_dn is None:
        seg.CreateDefaultDisplayNodes()
        seg_dn = seg.GetDisplayNode()
    seg_dn.SetVisibility(True)
    seg_dn.SetVisibility3D(True)
    seg_dn.SetSegmentVisibility(sid, True)
    seg_dn.SetSegmentVisibility3D(sid, True)
    if segment_opacity_3d is not None:
        seg_dn.SetOpacity3D(float(segment_opacity_3d))

    hidden_segments = []
    if hide_other_segments:
        for other_node in slicer.util.getNodesByClass("vtkMRMLSegmentationNode"):
            other_dn = other_node.GetDisplayNode()
            if other_dn is None:
                other_node.CreateDefaultDisplayNodes()
                other_dn = other_node.GetDisplayNode()
            other_segmentation = other_node.GetSegmentation()
            for index in range(other_segmentation.GetNumberOfSegments()):
                other_sid = other_segmentation.GetNthSegmentID(index)
                if other_node == seg and other_sid == sid:
                    continue
                was_visible = bool(other_dn.GetSegmentVisibility3D(other_sid))
                other_dn.SetSegmentVisibility3D(other_sid, False)
                if was_visible:
                    hidden_segments.append(
                        {
                            "seg_node_id": other_node.GetID(),
                            "segment_id": other_sid,
                            "segment_name": (
                                other_segmentation.GetSegment(other_sid).GetName()
                            ),
                        }
                    )

    view = lm.threeDWidget(0).threeDView()
    cam_node = view.cameraNode()
    if cam_node is None:
        raise RuntimeError("no camera node on 3D view")

    cam = cam_node.GetCamera()
    focal = view_info["focal_ras"]
    pos = view_info["camera_ras"]
    up = view_info["up_ras"]
    cam.SetFocalPoint(float(focal[0]), float(focal[1]), float(focal[2]))
    cam.SetPosition(float(pos[0]), float(pos[1]), float(pos[2]))
    cam.SetViewUp(float(up[0]), float(up[1]), float(up[2]))
    # Eval: after fit, Zoom(camera_zoom/fit_margin). We already place the
    # camera at pca distance; apply the same pullback factor for parity.
    if abs(zoom - 1.0) > 1e-6:
        cam.Zoom(float(zoom))

    rw = view.renderWindow()
    ren = rw.GetRenderers().GetFirstRenderer()
    if ren:
        ren.ResetCameraClippingRange()
    view_node = view.mrmlViewNode()
    if view_node:
        if white_background:
            view_node.SetBackgroundColor(1.0, 1.0, 1.0)
            view_node.SetBackgroundColor2(1.0, 1.0, 1.0)
        if clean_chrome:
            view_node.SetAxisLabelsVisible(False)
            view_node.SetBoxVisible(False)
    view.forceRender()

    return {
        "status": "ok",
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "segment_name": segment_name,
        "voxel_count": int(mask.sum()),
        "camera_zoom": float(camera_zoom),
        "fit_margin": float(fit_margin),
        "effective_zoom": float(zoom),
        "segment_opacity_3d": (
            None if segment_opacity_3d is None else float(segment_opacity_3d)
        ),
        "hide_other_segments": bool(hide_other_segments),
        "hidden_segments": hidden_segments,
        "white_background": bool(white_background),
        "view": view_info,
        "signal": "pca_view_set",
    }
