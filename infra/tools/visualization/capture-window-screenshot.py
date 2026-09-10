"""
Tool:        capture-window-screenshot.py
Category:    visualization
Tags:        screenshot, capture, window, GUI, Qt, grab, PNG
Description: Grab the full Slicer main window as PNG (requires GUI)
Usage:       capture_window_screenshot(output_path)
Version:     1.0
Verified:    2026-09-10  (Slicer 5.10.0)
"""
import qt
import slicer


def capture_window_screenshot(output_path: str) -> str:
    lm = slicer.app.layoutManager()
    if lm is None or lm.threeDWidget(0) is None:
        raise RuntimeError("Main window unavailable — need GUI")
    mw = lm.threeDWidget(0)
    while mw.parentWidget():
        mw = mw.parentWidget()
    mw.raise_()
    qt.QApplication.processEvents()
    pixmap = mw.grab()
    pixmap.save(output_path)
    return output_path


# Example:
# capture_window_screenshot("/tmp/ui.png")
