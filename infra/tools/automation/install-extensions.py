"""
Tool:        install-extensions.py
Category:    automation
Tags:        extension, install, extensions manager, restart
Description: Install extensions by name from the Extensions Manager; optional restart (Bridge returns, scene cleared)
Usage:       install_extensions(["SlicerIGT"], restart=True)
Version:     1.0
Verified:    2026-10-05 (Slicer 5.10.0)
"""
# Canonical: backends/common/extensions_slicer.py
from backends.common.extensions_slicer import install_extensions  # noqa: F401
