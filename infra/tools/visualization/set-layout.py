"""
Tool:        set-layout.py
Category:    visualization
Tags:        layout, 3d_only, four_up, red_only, GUI
Description: Switch Slicer layout to four_up | 3d_only | red_only
Usage:       set_layout('3d_only')
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import slicer


_LAYOUTS = {
    "four_up": slicer.vtkMRMLLayoutNode.SlicerLayoutFourUpView,
    "3d_only": slicer.vtkMRMLLayoutNode.SlicerLayoutOneUp3DView,
    "red_only": slicer.vtkMRMLLayoutNode.SlicerLayoutOneUpRedSliceView,
}


def set_layout(layout: str = "3d_only") -> str:
    if layout not in _LAYOUTS:
        raise ValueError(f"layout must be one of {list(_LAYOUTS)}, got {layout!r}")
    slicer.app.layoutManager().setLayout(_LAYOUTS[layout])
    return layout


# Example:
# set_layout('3d_only')
