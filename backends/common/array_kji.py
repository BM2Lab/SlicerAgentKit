"""NIfTI (I,J,K) ↔ session (K,J,I) helpers.

Vendored from Eval ``run_trajectory._img_to_kji`` / ``voxel_spacing_kji``.
Protocol: nnInteractive sessions always see contiguous (K,J,I).
"""
from __future__ import annotations

import numpy as np


def nifti_dataobj_to_kji(arr) -> np.ndarray:
    """nibabel dataobj (I,J,K[,C]) → contiguous (K,J,I).

    Same transpose as Eval ``_img_to_kji`` on ``img.dataobj``.
    """
    a = np.asanyarray(arr)
    if a.ndim == 4:
        a = a[..., 0]
    elif a.ndim > 4:
        a = np.reshape(a, (*a.shape[:3], -1))[..., 0]
    if a.ndim != 3:
        raise ValueError(f"expected 3D after channel squeeze, got shape={a.shape}")
    return np.ascontiguousarray(a.transpose(2, 1, 0))


def img_to_kji(img) -> np.ndarray:
    """nibabel image → contiguous (K,J,I) — Eval ``_img_to_kji``."""
    return nifti_dataobj_to_kji(img.dataobj)


def kji_to_nifti(arr: np.ndarray) -> np.ndarray:
    """(K,J,I) → nibabel (I,J,K) for saving beside a NIfTI reference."""
    return np.ascontiguousarray(np.asarray(arr).transpose(2, 1, 0))


def voxel_spacing_kji(affine: np.ndarray) -> np.ndarray:
    """mm per (K,J,I) step — Eval ``voxel_spacing_kji``."""
    a = np.asarray(affine, float)
    s_i = float(np.linalg.norm(a[:3, 0]))
    s_j = float(np.linalg.norm(a[:3, 1]))
    s_k = float(np.linalg.norm(a[:3, 2]))
    return np.array([s_k, s_j, s_i], dtype=float)


def ijk_index_to_kji(ijk) -> tuple:
    """Single NIfTI dataobj index (i,j,k) → (k,j,i)."""
    i, j, k = (int(ijk[0]), int(ijk[1]), int(ijk[2]))
    return (k, j, i)


def save_mask_kji(mask_kji_u8, ref_img, path) -> None:
    """Write uint8 (K,J,I) mask on reference NIfTI grid — Eval ``corruption.save_mask``."""
    import nibabel as nib

    nib.save(
        nib.Nifti1Image(
            np.ascontiguousarray(np.asarray(mask_kji_u8).transpose(2, 1, 0)).astype(
                np.uint8
            ),
            ref_img.affine,
        ),
        str(path),
    )
