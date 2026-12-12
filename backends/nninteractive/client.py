"""
backends/nninteractive/client.py — thin GPU wrapper around session_protocol.

All interaction / predict logic lives in ``session_protocol.session_io`` +
``refine_ops``. This module only owns gpu_lock + load/unload lifecycle.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import numpy as np

from ..gpu_lock import acquire, release
from .env import default_model_dir
from .session_protocol import refine_ops as RO
from .session_protocol import session_io as SIO


class NNInteractiveClient:
    """Load-once session; unload with close() before loading Voxtell."""

    def __init__(
        self,
        model_dir: Optional[str] = None,
        device: str = "cuda",
        do_autozoom: bool = True,
        use_pinned_memory: bool = False,
        *,
        claim_gpu: bool = True,
    ):
        """``do_autozoom`` defaults True to match keep_nnI refine parity."""
        self.model_dir = str(model_dir or default_model_dir())
        if not self.model_dir or not Path(self.model_dir).is_dir():
            raise FileNotFoundError(
                f"nnInteractive model dir missing: {self.model_dir!r} "
                f"(set NNI_MODEL_DIR or REFINE_MODEL_DIR)"
            )
        self._claim_gpu = claim_gpu
        self.session = None
        self._closed = False
        self._has_image = False

        if claim_gpu:
            acquire("nninteractive")
        try:
            self.session = SIO.make_session(
                model_dir=self.model_dir,
                device=device,
                do_autozoom=bool(do_autozoom),
                use_pinned_memory=bool(use_pinned_memory),
            )
        except Exception:
            if claim_gpu:
                release("nninteractive")
            self.session = None
            raise

    @property
    def closed(self) -> bool:
        return self._closed

    def set_image(self, ct_kji: np.ndarray) -> None:
        if self._closed:
            raise RuntimeError("NNInteractiveClient is closed")
        SIO.set_case_image(self.session, ct_kji)
        self._has_image = True

    def release_case(self) -> None:
        if self._closed or self.session is None:
            return
        SIO.release_case(self.session)
        self._has_image = False

    def predict_cloud(
        self,
        pos_scr: Optional[np.ndarray] = None,
        neg_scr: Optional[np.ndarray] = None,
        init_seg_kji: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """One-crop cloud refine — ``session_io.predict_cloud``."""
        if self._closed:
            raise RuntimeError("NNInteractiveClient is closed")
        if not self._has_image:
            raise RuntimeError("call set_image() before predict")
        return SIO.predict_cloud(self.session, pos_scr, neg_scr, init_seg_kji)

    def predict_positive_cloud(
        self,
        points_kji,
        spacing_kji,
        *,
        radius_mm: float = 2.5,
        init_seg_kji: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """Point list → ``cloud_scribble`` → ``predict`` (keep_nnI path)."""
        if not self._has_image:
            raise RuntimeError("call set_image() before predict")
        shape = self.session.original_image_shape[1:]
        pos = SIO.cloud_scribble(points_kji, shape, spacing_kji, radius_mm)
        if not pos.any():
            raise ValueError("cloud scribble empty")
        # keep_nnI: refine_ops.predict (init_seg=None). seed only if caller asks.
        if init_seg_kji is None:
            return RO.predict(self.session, pos)
        return SIO.predict_cloud(self.session, pos, None, init_seg_kji)

    def sample_and_predict(
        self,
        mask_kji: np.ndarray,
        affine: np.ndarray,
        spacing_kji,
        *,
        n_points: int = 20,
        lloyd_iters: int = 5,
        radius_mm: float = 2.5,
    ) -> np.ndarray:
        """``refine_ops.sample_cloud`` + ``predict`` on current image."""
        if not self._has_image:
            raise RuntimeError("call set_image() before predict")
        shape = self.session.original_image_shape[1:]
        pos = RO.sample_cloud(
            mask_kji, affine, shape, spacing_kji, n_points, lloyd_iters, radius_mm
        )
        if pos is None:
            raise ValueError("empty cloud from sample_cloud")
        return RO.predict(self.session, pos)

    def close(self) -> None:
        if self._closed:
            return
        try:
            if self.session is not None:
                SIO.release_case(self.session)
        except Exception:
            pass
        self.session = None
        self._has_image = False
        if self._claim_gpu:
            release("nninteractive")
        self._closed = True

    def __enter__(self) -> "NNInteractiveClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def load(
    model_dir: Optional[str] = None,
    device: str = "cuda",
    do_autozoom: bool = True,
    **_,
) -> NNInteractiveClient:
    return NNInteractiveClient(
        model_dir=model_dir, device=device, do_autozoom=do_autozoom
    )
