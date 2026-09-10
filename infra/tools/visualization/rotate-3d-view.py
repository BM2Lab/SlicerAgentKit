"""
Tool:        rotate-3d-view.py
Category:    visualization
Tags:        rotation, 3D view, camera, azimuth, elevation, VTK
Description: Rotate the live 3D camera by azimuth/elevation degrees (VTK camera)
Usage:       rotate_3d_view(axis='azimuth', degrees=30)
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0) — VTK camera (YawLeft is unreliable live)
"""
import slicer


def rotate_3d_view(axis: str = "azimuth", degrees: float = 90.0, widget_index: int = 0):
    lm = slicer.app.layoutManager()
    if lm is None or lm.threeDWidget(widget_index) is None:
        raise RuntimeError("3D view unavailable — need GUI")
    view3d = lm.threeDWidget(widget_index).threeDView()
    rw = view3d.renderWindow()
    renderer = rw.GetRenderers().GetFirstRenderer()
    camera = renderer.GetActiveCamera()
    if axis == "azimuth":
        camera.Azimuth(float(degrees))
    elif axis == "elevation":
        camera.Elevation(float(degrees))
    else:
        raise ValueError("axis must be 'azimuth' or 'elevation'")
    renderer.ResetCameraClippingRange()
    rw.Render()
    return {"axis": axis, "degrees": degrees}


# Example:
# rotate_3d_view('azimuth', 30)
