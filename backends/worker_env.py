"""Shared model-worker interpreter + clean subprocess env (Voxtell + nnI)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def model_python() -> str:
    """Project ``.venv`` python (``voxtell`` + ``nnInteractive``).

    Reads ``MODEL_PYTHON``. Deprecated aliases ``NNI_PYTHON`` / ``VOXTELL_PYTHON``
    still work if set.
    """
    return (
        os.environ.get("MODEL_PYTHON")
        or os.environ.get("NNI_PYTHON")  # deprecated alias
        or os.environ.get("VOXTELL_PYTHON")  # deprecated alias
        or ""
    ).strip()


def clean_worker_env(
    python_exe: str,
    *,
    repo_root: Path,
    extra: Optional[dict] = None,
) -> dict:
    """Strip Slicer PYTHON*/LD paths so the model venv loads cleanly."""
    keep = (
        "HOME",
        "USER",
        "LOGNAME",
        "DISPLAY",
        "XAUTHORITY",
        "CUDA_VISIBLE_DEVICES",
        "CUDA_HOME",
        "TMPDIR",
        "TMP",
        "TEMP",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "TERM",
    )
    env = {k: os.environ[k] for k in keep if k in os.environ}
    venv_bin = str(Path(python_exe).resolve().parent)
    env["PATH"] = os.pathsep.join([venv_bin, "/usr/local/bin", "/usr/bin", "/bin"])
    env["PYTHONPATH"] = str(repo_root)
    env["PYTHONNOUSERSITE"] = "1"
    for k in ("NNI_MODEL_DIR", "REFINE_MODEL_DIR", "VOXTELL_MODEL", "MODEL_PYTHON"):
        if k in os.environ and os.environ[k]:
            env[k] = os.environ[k]
    ld = []
    for p in (os.environ.get("LD_LIBRARY_PATH") or "").split(os.pathsep):
        if not p:
            continue
        if "Slicer" in p or "slicer.org" in p:
            continue
        ld.append(p)
    for p in ("/usr/local/cuda/lib64", "/usr/lib/x86_64-linux-gnu"):
        if os.path.isdir(p) and p not in ld:
            ld.append(p)
    if ld:
        env["LD_LIBRARY_PATH"] = os.pathsep.join(ld)
    if extra:
        env.update({k: str(v) for k, v in extra.items() if v is not None})
    return env
