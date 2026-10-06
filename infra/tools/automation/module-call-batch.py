"""
Tool:        module-call-batch.py
Category:    automation
Tags:        module, batch, widget, panel, generic, call
Description: Several module.call specs in one request; stops at the first error
Usage:       call_batch([{"target": "widget:Liver.distanceMapsWidget.ComputeDistanceMapsPushButton", "method": "click"}])
Version:     1.0
Verified:    2026-10-05 (Slicer 5.10.0)
"""
# Canonical: backends/common/module_call_slicer.py
from backends.common.module_call_slicer import call_batch  # noqa: F401
