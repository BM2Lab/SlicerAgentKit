"""
backends/voxtell/client.py — text-prompt 3D segmentation via VoxTellPredictor.

Adapted from the eval premise backend (NIfTI in → boolean mask on source grid).
Does not use the SlicerVoxTell UI; calls the ``voxtell`` package directly.

Env:
  VOXTELL_MODEL  model directory (weights). Required unless model_dir= is passed.

Runtime: project ``.venv`` (``MODEL_PYTHON``) with ``voxtell`` + CUDA torch —
same pattern as SlicerVoxTell's ``pip install voxtell``, but not SlicerPython.
GPU: acquire via backends.gpu_lock; call close() before loading nnI.
"""
from __future__ import annotations

import gc
import os
import tempfile
from pathlib import Path
from typing import Optional

import numpy as np

from ..gpu_lock import acquire, release

# Default matches common Slicer extension download layout; override with env.
_DEFAULT_MODEL = os.path.expanduser(
    "~/.local/share/slicer.org/Slicer/voxtell/voxtell_v1.1"
)


def default_model_dir() -> str:
    return os.environ.get("VOXTELL_MODEL", _DEFAULT_MODEL)


class VoxTellClient:
    """Load-once predictor; unload with close() to free VRAM."""

    def __init__(
        self,
        model_dir: Optional[str] = None,
        device: str = "cuda",
        threshold: float = 0.8,
        *,
        claim_gpu: bool = True,
    ):
        import torch
        from voxtell.inference.predictor import VoxTellPredictor
        from nnunetv2.imageio.nibabel_reader_writer import NibabelIOWithReorient

        self.model_dir = str(model_dir or default_model_dir())
        if not Path(self.model_dir).is_dir():
            raise FileNotFoundError(
                f"VoxTell model dir missing: {self.model_dir} "
                f"(set VOXTELL_MODEL or pass model_dir=)"
            )
        self.threshold = float(threshold)
        self._claim_gpu = claim_gpu
        self.predictor = None
        self.imageIO = None
        self._closed = False
        self._emb = None
        self._emb_prompt = None
        self._img_path = None
        self._pre = self._bbox = self._orig_shape = self._props = None

        if claim_gpu:
            acquire("voxtell")
        try:
            self.device = torch.device(
                "cuda:0"
                if (device != "cpu" and torch.cuda.is_available())
                else "cpu"
            )
            if self.device.type == "cuda":
                torch.backends.cudnn.benchmark = True
                torch.backends.cuda.matmul.allow_tf32 = True
                torch.backends.cudnn.allow_tf32 = True

            self.predictor = VoxTellPredictor(
                model_dir=self.model_dir, device=self.device
            )
            self.imageIO = NibabelIOWithReorient()
        except Exception:
            if claim_gpu:
                release("voxtell")
            raise

    @property
    def closed(self) -> bool:
        return self._closed

    def predict(
        self,
        image_path: str,
        prompt: str,
        modality: str = "ct",
    ) -> np.ndarray:
        """Return boolean mask on the same ijk grid as ``nib.load(image_path)``."""
        import torch
        from acvl_utils.cropping_and_padding.bounding_boxes import (
            insert_crop_into_image,
        )
        import nibabel as nib

        if self._closed:
            raise RuntimeError("VoxTellClient is closed")
        _ = modality  # reserved for future routing

        if prompt != self._emb_prompt:
            self._emb = self.predictor.embed_text_prompts([prompt])
            self._emb_prompt = prompt

        if image_path != self._img_path:
            img, props = self.imageIO.read_images([image_path])
            pre, bbox, orig_shape = self.predictor.preprocess(img)
            self._img_path = image_path
            self._pre, self._bbox, self._orig_shape, self._props = (
                pre,
                bbox,
                orig_shape,
                props,
            )

        with torch.inference_mode():
            logits = self.predictor.predict_sliding_window_return_logits(
                self._pre, self._emb
            ).to("cpu")
        mask = torch.sigmoid(logits.float()) > self.threshold
        seg = insert_crop_into_image(
            np.zeros([mask.shape[0], *self._orig_shape], dtype=np.uint8),
            mask,
            self._bbox,
        )

        tmp = os.path.join(
            tempfile.gettempdir(),
            f"voxtell_{os.getpid()}_{os.path.basename(image_path)}.nii.gz",
        )
        self.imageIO.write_seg(seg[0].astype(np.uint8), tmp, self._props)
        try:
            return np.asanyarray(nib.load(tmp).dataobj) > 0
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def close(self) -> None:
        """Drop predictor + free CUDA cache; release GPU lock."""
        if self._closed:
            return
        import torch

        self.predictor = None
        self.imageIO = None
        self._emb = self._pre = self._bbox = self._props = None
        self._emb_prompt = self._img_path = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        if self._claim_gpu:
            release("voxtell")
        self._closed = True

    def __enter__(self) -> "VoxTellClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def load(
    model_dir: Optional[str] = None,
    device: str = "cuda",
    threshold: float = 0.8,
    **_,
) -> VoxTellClient:
    return VoxTellClient(model_dir=model_dir, device=device, threshold=threshold)
