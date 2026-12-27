"""Atomic, allowlist-based 3D review capture for live Slicer scenes."""
from __future__ import annotations

from pathlib import Path
from typing import Optional


def capture_segment_review(
    output_path: str,
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    markups_ids: Optional[list[str]] = None,
    camera_zoom: float = 1.0,
    fit_margin: float = 1.12,
    segment_opacity_3d: float = 0.3,
    white_background: bool = True,
    clean_chrome: bool = True,
    restore_scene: bool = True,
) -> dict:
    """Capture only one segment plus an explicit markups allowlist."""
    import slicer
    import vtk

    from backends.common.sample_points_slicer import sync_world_label_visibility
    from backends.nninteractive.pca_view_slicer import set_pca_view

    volume = slicer.mrmlScene.GetNodeByID(volume_id)
    seg_node = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if volume is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg_node is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")

    segmentation = seg_node.GetSegmentation()
    segment_id = segmentation.GetSegmentIdBySegmentName(segment_name)
    if not segment_id and segmentation.GetSegment(segment_name):
        segment_id = segment_name
    if not segment_id:
        raise ValueError(f"Segment not found: {segment_name!r}")

    allowed_markups = []
    for node_id in markups_ids or []:
        node = slicer.mrmlScene.GetNodeByID(node_id)
        if node is None:
            raise ValueError(f"No markups node: {node_id}")
        if not node.IsA("vtkMRMLMarkupsNode"):
            raise ValueError(f"Node is not markups: {node_id}")
        allowed_markups.append(node)

    layout_manager = slicer.app.layoutManager()
    if layout_manager is None or layout_manager.threeDWidget(0) is None:
        raise RuntimeError("3D view unavailable — need GUI")
    view = layout_manager.threeDWidget(0).threeDView()
    renderer = view.renderWindow().GetRenderers().GetFirstRenderer()
    camera = renderer.GetActiveCamera()

    display_states = _snapshot_display_nodes(slicer)
    segment_states = _snapshot_segment_visibility(slicer)
    label_actor_states = _snapshot_world_label_actors(slicer)
    camera_state = _snapshot_camera(camera)
    view_state = _snapshot_view(view.mrmlViewNode())
    restored = False
    capture_succeeded = False

    try:
        # Hide with the overall (eye) flags only: with restore_scene=False the user can bring
        # anything back from the Data module; 3D-only flags would leave the eye ineffective.
        for display_node, _, _ in display_states:
            display_node.SetVisibility(False)

        target_display = seg_node.GetDisplayNode()
        if target_display is None:
            seg_node.CreateDefaultDisplayNodes()
            target_display = seg_node.GetDisplayNode()
        target_display.SetVisibility(True)
        target_display.SetVisibility3D(True)
        for index in range(segmentation.GetNumberOfSegments()):
            current_id = segmentation.GetNthSegmentID(index)
            target_display.SetSegmentVisibility(current_id, current_id == segment_id)
        target_display.SetSegmentVisibility3D(segment_id, True)

        for node in allowed_markups:
            display_node = node.GetDisplayNode()
            if display_node is None:
                node.CreateDefaultDisplayNodes()
                display_node = node.GetDisplayNode()
            display_node.SetVisibility(True)
            display_node.SetVisibility3D(True)
            if hasattr(node, "SetDisplayVisibility"):
                node.SetDisplayVisibility(True)

        sync_world_label_visibility(slicer)

        pca_result = set_pca_view(
            volume_id,
            seg_node_id,
            segment_name,
            camera_zoom=float(camera_zoom),
            fit_margin=float(fit_margin),
            segment_opacity_3d=float(segment_opacity_3d),
            hide_volumes=True,
            hide_other_segments=True,
            white_background=bool(white_background),
            clean_chrome=bool(clean_chrome),
        )
        view.forceRender()

        destination = Path(output_path).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        window_to_image = vtk.vtkWindowToImageFilter()
        window_to_image.SetInput(view.renderWindow())
        window_to_image.ReadFrontBufferOff()
        window_to_image.Update()
        writer = vtk.vtkPNGWriter()
        writer.SetFileName(str(destination))
        writer.SetInputConnection(window_to_image.GetOutputPort())
        writer.Write()
        if not destination.is_file():
            raise RuntimeError(f"Screenshot was not created: {destination}")
        capture_succeeded = True
    finally:
        if restore_scene or not capture_succeeded:
            _restore_display_nodes(display_states)
            _restore_segment_visibility(segment_states)
            sync_world_label_visibility(slicer)
            _restore_world_label_actors(label_actor_states)
            _restore_camera(camera, camera_state)
            _restore_view(view.mrmlViewNode(), view_state)
            view.forceRender()
            restored = True

    return {
        "status": "ok",
        "output_path": str(destination),
        "volume_id": volume_id,
        "seg_node_id": seg_node_id,
        "segment_id": segment_id,
        "segment_name": segment_name,
        "markups_ids": [node.GetID() for node in allowed_markups],
        "isolated_display_nodes": len(display_states),
        "restore_scene": bool(restore_scene),
        "restored": restored,
        "pca": pca_result,
        "signal": "segment_review_captured",
    }


def _scene_nodes(slicer):
    scene = slicer.mrmlScene
    for index in range(scene.GetNumberOfNodes()):
        yield scene.GetNthNode(index)


def _snapshot_display_nodes(slicer) -> list[tuple[object, bool, Optional[bool]]]:
    states = []
    for node in _scene_nodes(slicer):
        if not node.IsA("vtkMRMLDisplayNode"):
            continue
        visible_3d = (
            bool(node.GetVisibility3D())
            if hasattr(node, "GetVisibility3D")
            else None
        )
        states.append((node, bool(node.GetVisibility()), visible_3d))
    return states


def _restore_display_nodes(states) -> None:
    for node, visible, visible_3d in states:
        node.SetVisibility(visible)
        if visible_3d is not None:
            node.SetVisibility3D(visible_3d)


def _snapshot_segment_visibility(slicer):
    states = []
    for node in _scene_nodes(slicer):
        if not node.IsA("vtkMRMLSegmentationNode"):
            continue
        display_node = node.GetDisplayNode()
        if display_node is None:
            continue
        segmentation = node.GetSegmentation()
        visibility = {}
        for index in range(segmentation.GetNumberOfSegments()):
            segment_id = segmentation.GetNthSegmentID(index)
            visibility[segment_id] = (
                bool(display_node.GetSegmentVisibility(segment_id)),
                bool(display_node.GetSegmentVisibility3D(segment_id)),
            )
        states.append((display_node, visibility))
    return states


def _restore_segment_visibility(states) -> None:
    for display_node, visibility in states:
        for segment_id, (visible, visible_3d) in visibility.items():
            display_node.SetSegmentVisibility(segment_id, visible)
            display_node.SetSegmentVisibility3D(segment_id, visible_3d)


def _snapshot_world_label_actors(slicer):
    store = getattr(slicer, "_slicer_agentkit_world_label_actors", {})
    return [
        (actor, bool(actor.GetVisibility()))
        for record in store.values()
        for entry in _world_label_entries(record)
        for actor in [entry[1]]
    ]


def _world_label_entries(record):
    return record.get("entries", []) if isinstance(record, dict) else record


def _restore_world_label_actors(states) -> None:
    for actor, visible in states:
        actor.SetVisibility(visible)


def _snapshot_camera(camera) -> dict:
    return {
        "position": camera.GetPosition(),
        "focal_point": camera.GetFocalPoint(),
        "view_up": camera.GetViewUp(),
        "view_angle": camera.GetViewAngle(),
        "parallel_projection": camera.GetParallelProjection(),
        "parallel_scale": camera.GetParallelScale(),
        "clipping_range": camera.GetClippingRange(),
    }


def _restore_camera(camera, state: dict) -> None:
    camera.SetPosition(*state["position"])
    camera.SetFocalPoint(*state["focal_point"])
    camera.SetViewUp(*state["view_up"])
    camera.SetViewAngle(state["view_angle"])
    camera.SetParallelProjection(state["parallel_projection"])
    camera.SetParallelScale(state["parallel_scale"])
    camera.SetClippingRange(*state["clipping_range"])


def _snapshot_view(view_node) -> Optional[dict]:
    if view_node is None:
        return None
    return {
        "background": view_node.GetBackgroundColor(),
        "background2": view_node.GetBackgroundColor2(),
        "axis_labels": bool(view_node.GetAxisLabelsVisible()),
        "box": bool(view_node.GetBoxVisible()),
    }


def _restore_view(view_node, state: Optional[dict]) -> None:
    if view_node is None or state is None:
        return
    view_node.SetBackgroundColor(*state["background"])
    view_node.SetBackgroundColor2(*state["background2"])
    view_node.SetAxisLabelsVisible(state["axis_labels"])
    view_node.SetBoxVisible(state["box"])
