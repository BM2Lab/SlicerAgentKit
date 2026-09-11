"""Connected-component island stats + keep-N (L2 islands removal).

Logic forked from agent_dev ``lib/mask_stats.py`` and Eval
``agent/lib/refine_common.py``. Default connectivity **26** matches the
multimodel keep-islands batch (faces+edges+corners).
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage


def _structure(connectivity: int):
    if connectivity == 6:
        return None  # ndimage default: face connectivity
    if connectivity == 26:
        return ndimage.generate_binary_structure(3, 3)
    raise ValueError(f"connectivity must be 6 or 26, got {connectivity}")


def n_islands(mask: np.ndarray, connectivity: int = 26) -> int:
    mask = np.asarray(mask, bool)
    if not mask.any():
        return 0
    return int(ndimage.label(mask, structure=_structure(connectivity))[1])


def island_volumes(
    mask: np.ndarray, *, connectivity: int = 26, top_k: int = 5, sig_frac: float = 0.1
) -> dict:
    """total voxels, island count, top-k sizes, significant-FP count.

    A non-main island is ``significant`` if voxels >= ``sig_frac`` × largest.
    """
    mask = np.asarray(mask, bool)
    tot = int(mask.sum())
    if tot == 0:
        return {
            "total_voxels": 0,
            "n_islands": 0,
            "top_islands": [],
            "largest_frac": 0.0,
            "second_frac": 0.0,
            "n_significant": 0,
            "connectivity": int(connectivity),
        }
    lab, n = ndimage.label(mask, structure=_structure(connectivity))
    sizes = np.asarray(
        ndimage.sum(mask, lab, index=np.arange(1, n + 1)), dtype=np.int64
    )
    order = np.argsort(-sizes)
    top = []
    for rank, idx in enumerate(order[:top_k], start=1):
        top.append({"rank": rank, "voxels": int(sizes[idx])})
    largest = float(sizes[order[0]])
    second = float(sizes[order[1]]) if n > 1 else 0.0
    n_sig = (
        int((sizes[order[1:]] >= sig_frac * largest).sum()) if n > 1 else 0
    )
    return {
        "total_voxels": tot,
        "n_islands": int(n),
        "top_islands": top,
        "largest_frac": largest / float(tot),
        "second_frac": (second / largest) if largest > 0 else 0.0,
        "n_significant": n_sig,
        "sig_frac": float(sig_frac),
        "connectivity": int(connectivity),
    }


def keep_n_cc(mask: np.ndarray, n: int, connectivity: int = 26) -> np.ndarray:
    """Keep the ``n`` largest connected components. ``n<=0`` → empty."""
    mask = np.asarray(mask, bool)
    if n <= 0 or not mask.any():
        return np.zeros_like(mask, dtype=bool)
    lab, nlab = ndimage.label(mask, structure=_structure(connectivity))
    if nlab == 0:
        return np.zeros_like(mask, dtype=bool)
    if nlab <= n:
        return mask
    sizes = ndimage.sum(mask, lab, index=np.arange(1, nlab + 1))
    keep_ids = np.argsort(-np.asarray(sizes))[:n] + 1
    return np.isin(lab, keep_ids)


def keep_largest_cc(mask: np.ndarray, connectivity: int = 26) -> np.ndarray:
    return keep_n_cc(mask, 1, connectivity)


def format_island_stats_block(title: str, stats: dict | None) -> str:
    if not stats:
        return f"{title}\n  (mask stats unavailable)"
    tops = stats.get("top_islands") or []
    top_str = ", ".join(str(t["voxels"]) for t in tops) if tops else "(none)"
    return (
        f"{title}\n"
        f"  total_voxels: {stats.get('total_voxels', 0)}\n"
        f"  n_islands: {stats.get('n_islands', 0)}\n"
        f"  n_significant (@{stats.get('sig_frac', 0.1)}×largest): "
        f"{stats.get('n_significant', 0)}\n"
        f"  largest_frac: {stats.get('largest_frac', 0):.4f}\n"
        f"  top_island_voxels: [{top_str}]"
    )
