"""Env helpers shared by Bridge glue and workers (no heavy imports)."""
from __future__ import annotations

import os

from backends.worker_env import model_python


def default_model_dir() -> str:
    return os.environ.get("NNI_MODEL_DIR") or os.environ.get("REFINE_MODEL_DIR") or ""


def default_python() -> str:
    """Project model ``.venv`` via ``MODEL_PYTHON``."""
    return model_python()
