"""nnInteractive backend package.

Avoid eager imports of GPU/session stack — SlicerPython does not have
``nnInteractive``; only ``MODEL_PYTHON`` workers do. Import submodules explicitly:
  backends.nninteractive.slicer_run
  backends.nninteractive.client   # MODEL_PYTHON only
"""

__all__: list[str] = []
