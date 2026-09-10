"""
Tool:        capture-3d-screenshot.py
Category:    visualization
Tags:        screenshot, capture, render, 3D view, PNG, VTK, WindowToImageFilter
Description: Capture the 3D render window to a PNG (works with GUI; use VTK filter)
Usage:       capture_3d_screenshot(output_path)
Version:     1.1
Verified:    2026-09-10  (Slicer 5.10.0) — VTK path (Qt grab alone is flaky headless)
"""
import slicer
import vtk


def capture_3d_screenshot(output_path: str, widget_index: int = 0) -> str:
    lm = slicer.app.layoutManager()
    if lm is None or lm.threeDWidget(widget_index) is None:
        raise RuntimeError("3D view unavailable — need GUI (no --no-main-window)")
    view3d = lm.threeDWidget(widget_index).threeDView()
    view3d.renderWindow().Render()
    wti = vtk.vtkWindowToImageFilter()
    wti.SetInput(view3d.renderWindow())
    wti.ReadFrontBufferOff()
    wti.Update()
    writer = vtk.vtkPNGWriter()
    writer.SetFileName(output_path)
    writer.SetInputConnection(wti.GetOutputPort())
    writer.Write()
    return output_path


# Example:
# capture_3d_screenshot("/tmp/view.png")
