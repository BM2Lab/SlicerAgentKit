"""
Tool:        set-named-view.py
Category:    visualization
Tags:        camera, lookFromAxis, opacity, segment, 3D, dolly, screenshot-prep
Description: Set 3D look-from axis, segment 3D opacity, optional hide volumes, dolly
Usage:       set_named_view(look_from_axis=3, segment_opacity_3d=0.4)
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


def set_named_view(
    look_from_axis: int = 3,
    segment_opacity_3d: float = 1.0,
    hide_volumes: bool = True,
    dolly: float = 0.85,
    visible_seg_node_ids=None,
    clean_chrome: bool = True,
):
    """
    look_from_axis: 0=-X … 5=+Z (Slicer lookFromAxis enum).
    segment_opacity_3d: 1.0 opaque, <1 transparent in 3D.
    """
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
        # ensure closed surface exists for 3D
        if not seg.GetSegmentation().ContainsRepresentation(
            slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
        ):
            seg.CreateClosedSurfaceRepresentation()

    view = lm.threeDWidget(0).threeDView()
    view.lookFromAxis(int(look_from_axis))
    view.resetFocalPoint()
    cam = view.cameraNode()
    if cam and dolly != 1.0:
        cam.GetCamera().Dolly(float(dolly))
    # Clipping range is on the VTK renderer, not qMRMLThreeDView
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
    return {
        "look_from_axis": look_from_axis,
        "segment_opacity_3d": segment_opacity_3d,
        "dolly": dolly,
    }


# Example:
# set_named_view(look_from_axis=3, segment_opacity_3d=0.35)
