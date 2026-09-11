"""
Exclusive GPU ownership for heavy backends (Voxtell XOR nnInteractive).

Only one holder may be active at a time in-process. Prefer also unloading
weights on release so VRAM is actually freed.
"""
from __future__ import annotations

from typing import Optional

_holder: Optional[str] = None


class GpuBusyError(RuntimeError):
    pass


def holder() -> Optional[str]:
    return _holder


def acquire(name: str) -> None:
    """Claim exclusive GPU use. ``name`` is e.g. ``\"voxtell\"`` or ``\"nninteractive\"``."""
    global _holder
    if _holder is not None and _holder != name:
        raise GpuBusyError(
            f"GPU held by {_holder!r}; release it before acquiring {name!r}"
        )
    _holder = name


def release(name: str) -> None:
    global _holder
    if _holder == name:
        _holder = None
    elif _holder is not None and _holder != name:
        raise GpuBusyError(
            f"release({name!r}) but GPU is held by {_holder!r}"
        )


def force_clear() -> None:
    """Test helper — drop holder without unloading models."""
    global _holder
    _holder = None
