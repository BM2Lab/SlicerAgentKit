"""
Tool:        module-call.py
Category:    automation
Tags:        module, logic, extension, generic, call, rpc
Description: Call a method on module logic/widget, a node, the scene or slicer.util; keep non-JSON results as handles
Usage:       call("util", "arrayFromVolume", ["node:vtkMRMLScalarVolumeNode1"], store_as="arr")
Version:     1.0
Verified:    2026-09-25 (Slicer 5.10.0)
"""
# Canonical: backends/common/module_call_slicer.py
from backends.common.module_call_slicer import call  # noqa: F401
