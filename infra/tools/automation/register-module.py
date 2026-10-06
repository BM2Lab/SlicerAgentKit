"""
Tool:        register-module.py
Category:    automation
Tags:        module, scripted, register, AdditionalPaths, revisionUserSettings
Description: Register + load a scripted module now (no restart); permanent=True adds it to Modules/AdditionalPaths
Usage:       register_module("/path/to/MyModule", permanent=True)
Version:     1.0
Verified:    2026-10-05 (Slicer 5.10.0)
"""
# Canonical: backends/common/extensions_slicer.py
from backends.common.extensions_slicer import register_module  # noqa: F401
