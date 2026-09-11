"""
session_io.py — SINGLE SOURCE OF TRUTH for turning a point cloud into an
nnInteractive network input, shared by BOTH training and evaluation.

WHY THIS EXISTS
---------------
The old dataset.py hand-rolled the crop/zoom/sphere geometry in numpy. That drifted
from nnInteractive's preprocessing (different crop center, no +1/3-patch context,
different downsample kernel, spheres rebuilt instead of maxpool-preserved).
So a model trained on the numpy patches was fed subtly different tensors at
inference. This module removes the drift by routing EVERYTHING through the local
project-owned `inference_session.py` copy:

  * eval  calls predict_cloud()   -> add_cloud_interactions() + session._predict()
  * train calls training_sample() -> add_cloud_interactions() + CaptureSession
                                      .build_training_input() (+ matching gt_patch)

Both build the network input with the SAME local session code, so train == infer
by construction. The local copy intentionally diverges from upstream inference
where autozoom upsamples soft foreground probabilities before thresholding.

ONE DELIBERATE DIVERGENCE
-------------------------
Inference can adaptively zoom out FURTHER when the predicted object touches the FOV
border (the multi-step autozoom loop). That loop needs the model's own prediction,
so a single-step trainer cannot reproduce it. We match the INITIAL crop/zoom exactly
and accept the border-loop as an inference-only refinement (documented, not hidden).

runtime: nnI-venv + GPU (imports nnInteractive utilities + a loaded checkpoint).
This is a library - no CLI, no paths of its own (default model dir from
NNI_MODEL_DIR / REFINE_MODEL_DIR).
"""
from __future__ import annotations

import numpy as np
import torch
from torch.nn.functional import interpolate

# Vendored project-owned inference session (same file as Eval tuning pipeline).
from .inference_session import nnInteractiveInferenceSession
from nnInteractive.utils.crop import crop_to_valid, pad_cropped
from acvl_utils.cropping_and_padding.bounding_boxes import crop_and_pad_nd

import os

def _default_model() -> str:
    """NNI_MODEL_DIR / REFINE_MODEL_DIR (replaces Eval nninteractive_refine.DEFAULT_MODEL)."""
    return (os.environ.get("NNI_MODEL_DIR") or os.environ.get("REFINE_MODEL_DIR") or "").strip()

DEFAULT_MODEL = _default_model()  # resolved at import; make_session re-reads if empty


class CaptureSession(nnInteractiveInferenceSession):
    """Named session type for this tuning pipeline.

    The implementation lives in local `inference_session.py`; this subclass keeps
    existing callers stable while making the ownership boundary explicit.
    """


# --------------------------------------------------------------------------- #
# Session lifecycle                                                            #
# --------------------------------------------------------------------------- #
def make_session(model_dir: str | None = None, device: str = "cuda",
                 do_autozoom: bool = False,
                 use_pinned_memory: bool = False) -> CaptureSession:
    """Load a checkpoint into a CaptureSession (same construction as
    nninteractive_refine, so our fine-tuned dirs load identically).

    Defaults match keep_nnI interactive/batch refine: ``use_pinned_memory=False``
    (pinned allocator retained host RAM across shapes). Callers that want
    keep_nnI autozoom must pass ``do_autozoom=True`` (Eval CLI does).
    """
    model_dir = (model_dir or _default_model()).strip()
    if not model_dir:
        raise FileNotFoundError(
            "nnInteractive model dir missing (set NNI_MODEL_DIR or REFINE_MODEL_DIR)"
        )
    dev = torch.device(device if (device != "cuda" or torch.cuda.is_available()) else "cpu")
    s = CaptureSession(device=dev, use_torch_compile=False, do_autozoom=do_autozoom,
                       use_pinned_memory=use_pinned_memory)
    s.initialize_from_trained_model_folder(model_dir, use_fold=0)
    return s


def set_case_image(session, ct_kji: np.ndarray) -> None:
    """Per-CASE (amortized once): hand the volume to the session. nnU-Net wants a
    4D image [c, x, y, z]; we pass channel=1 and x/y/z = k/j/i. Interactions are
    added per sample afterwards without re-preprocessing the volume."""
    session.set_image(np.ascontiguousarray(ct_kji[None].astype(np.float32)))


def release_case(session=None, *arrays) -> None:
    """Drop per-case host RAM after finishing a volume (AortaSeg OOM lesson).

    Call once at the END of each case after all atoms/branches on that volume
    are done, from a ``finally`` so exceptions still free the session.

    ``*arrays`` is a no-op for caller bindings — ``del a`` only drops the
    local alias, and ``gc.collect()`` here cannot collect objects the caller
    still names. The caller MUST ``del vol, gt_dense, ref`` (etc.) *after*
    this returns, or the previous case stays reachable and RSS stacks.

    Always runs ``session._reset_session()`` (not gated on
    ``preprocessed_image``), then ``gc.collect()`` + CUDA empty_cache.
    """
    import gc
    del arrays
    if session is not None:
        session._reset_session()
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def cloud_scribble(points_kji, shape, spacing, radius_mm: float = 2.5) -> np.ndarray:
    """Point cloud -> full-volume boolean scribble: the union of physical-radius
    spheres (spacing-aware) around each (k,j,i) point. This is exactly what
    add_cloud_interactions() consumes, so sharing it keeps train and eval sphere
    geometry identical.
      points_kji : iterable of (k,j,i) voxel coords (floats ok — rounded)
      shape      : (K,J,I) full CT-grid shape   spacing : (k,j,i) mm per voxel

    LOCAL-BALL paint (was a full-volume EDT — ~92% of training data-prep, ~8.5s on a
    95M-voxel case). A global distance transform is wasted work for ~20 tiny balls: we
    stamp a precomputed spacing-aware ball offset template at each point instead. This is
    BIT-IDENTICAL to `distance_transform_edt(~seeds, sampling=spacing) <= radius_mm`
    (EDT<=r IS the union of radius-r balls, same rounding, same `<=`); verified by
    scripts/debug/scribble_equiv_check.py. ~1000x faster; also speeds up eval.
    """
    out = np.zeros(shape, dtype=bool)
    sp = np.asarray(spacing, dtype=float)                       # (sp_k, sp_j, sp_i)
    ext = np.ceil(radius_mm / sp).astype(int)                   # ball half-extent (voxels) / axis
    # Precompute, once, the in-ball voxel offsets (relative to a point center).
    ok, oj, oi = (np.arange(-e, e + 1) for e in ext)
    dk, dj, di = np.meshgrid(ok, oj, oi, indexing="ij")
    inball = (dk * sp[0]) ** 2 + (dj * sp[1]) ** 2 + (di * sp[2]) ** 2 <= radius_mm ** 2
    off_k, off_j, off_i = dk[inball], dj[inball], di[inball]    # 1-D offset arrays
    K, J, I = shape
    for k, j, i in points_kji:
        k, j, i = int(round(k)), int(round(j)), int(round(i))
        if not (0 <= k < K and 0 <= j < J and 0 <= i < I):
            continue
        kk, jj, ii = k + off_k, j + off_j, i + off_i           # candidate voxels for this ball
        m = (kk >= 0) & (kk < K) & (jj >= 0) & (jj < J) & (ii >= 0) & (ii < I)
        out[kk[m], jj[m], ii[m]] = True
    return out


# --------------------------------------------------------------------------- #
# THE canonical interaction flow — train and eval call this identically.       #
# --------------------------------------------------------------------------- #
def add_cloud_interactions(session, pos_scr, neg_scr, init_seg=None) -> None:
    """Populate the session's interaction channels for ONE cloud, then leave it
    ready to predict. Masks are full-volume (K,J,I) on the CT grid.

    Order mirrors interactive use, but collapses to a SINGLE prediction crop
    because a one-shot cloud is a single interaction (not a human clicking twice)."""
    shape = session.original_image_shape[1:]                     # (K, J, I)
    pos = np.zeros(shape, bool) if pos_scr is None else pos_scr.astype(bool)
    neg = np.zeros(shape, bool) if neg_scr is None else neg_scr.astype(bool)
    seed = np.zeros(shape, np.uint8) if init_seg is None else init_seg.astype(np.uint8)

    # Fresh target buffer per sample. add_initial_seg_interaction() RESETS every
    # interaction channel and seeds channel -7 from `seed` (all-zeros = cloud-only).
    session.set_target_buffer(np.zeros(shape, np.uint8))
    session.add_initial_seg_interaction(seed, run_prediction=False)

    # Write the scribble+ / scribble- channels. The session crops them to the
    # nonzero-image frame and applies its own decay, exactly as at inference.
    # run_prediction=False -> no forward yet; each call appends a center we discard.
    if pos.any():
        session.add_scribble_interaction(pos.astype(np.uint8), include_interaction=True,
                                         run_prediction=False)
    if neg.any():
        session.add_scribble_interaction(neg.astype(np.uint8), include_interaction=False,
                                         run_prediction=False)

    # Collapse to ONE crop center. Instead of predicting once per polarity, we crop
    # once around the whole cloud (plus the premise mask, if any, so the crop covers
    # what we're refining). We reuse the session's OWN center/zoom logic on the union
    # mask, so the crop box is identical to native nnInteractive geometry.
    union = pos | neg
    if init_seg is not None:
        union = union | seed.astype(bool)
    session.new_interaction_centers.clear()
    session.new_interaction_zoom_out_factors.clear()
    union_cropped = crop_and_pad_nd(torch.from_numpy(union.astype(np.uint8)),
                                    session.preprocessed_props["bbox_used_for_cropping"])
    session._generic_add_patch_from_image(union_cropped)         # appends one center+zoom


# --------------------------------------------------------------------------- #
# Entry points                                                                #
# --------------------------------------------------------------------------- #
def predict_cloud(session, pos_scr, neg_scr, init_seg=None) -> np.ndarray:
    """EVAL: run the real forward on the canonical interactions, return the refined
    binary mask on the full CT grid."""
    add_cloud_interactions(session, pos_scr, neg_scr, init_seg)
    session._predict()
    return np.asarray(session.target_buffer).astype(bool).copy()


def lowres_pred(session):
    """DEBUG: the UN-UPSAMPLED patch-size prediction for the interactions currently
    added (call after add_cloud_interactions, before/independent of _predict).

    _predict makes the network prediction at patch_size (192^3) on a zoom*patch native
    crop, then trilinear-UPSAMPLES it to the native ROI before pasting — that upsample is
    where autozoom facets could arise. This returns the prediction BEFORE that upsample,
    so its surface can be inspected on its own. It reuses build_training_input (proven
    bit-identical to _predict's initial crop) + one forward, so it faithfully reproduces
    the internal patch-size prediction without touching _predict.

    Returns (pred_kji_uint8 [patch^3], scaled_bbox, zoom). NOTE: the array is at the
    patch grid, so 1 voxel ~= `zoom` native voxels — physically smaller than the ROI.
    """
    x, scaled_bbox, zoom = session.build_training_input()
    dev = session.device
    with torch.inference_mode():
        with torch.autocast(dev.type, enabled=dev.type == "cuda"):
            logits = session.network(x.to(dev)[None])[0].float()
    pred = (torch.softmax(logits, 0)[1] >= 0.5).to(torch.uint8).cpu().numpy()
    return pred, scaled_bbox, float(zoom)


def gt_patch(session, gt_full: np.ndarray, scaled_bbox) -> torch.Tensor:
    """Crop the GT label through the SAME box + resample the session used for the
    input, so the training target lines up with the input voxel-for-voxel.
    (scaled_bbox already encodes the zoom; the resample target is always patch_size.)"""
    ps = session.configuration_manager.patch_size
    # 1) into the nonzero-image frame (interactions live here).
    gt_c = crop_and_pad_nd(torch.from_numpy(gt_full.astype(np.uint8)),
                           session.preprocessed_props["bbox_used_for_cropping"])
    # 2) crop the scaled native box (crop_to_valid pads if it ran off the edge).
    gt_crop, pad = crop_to_valid(gt_c[None], scaled_bbox)        # [1, *scaled_valid]
    if any(x for lohi in pad for x in lohi):
        gt_crop = pad_cropped(gt_crop, pad)                      # [1, *scaled_patch]
    # 3) resample to patch_size. Labels use area-average then >=0.5 (majority vote) —
    #    the label-safe analogue of the image's trilinear / interactions' area resample.
    if list(gt_crop.shape[1:]) != list(ps):
        # threshold at 0.5 so it becomes binary again.
        gt_crop = interpolate(gt_crop[None].float(), size=tuple(ps), mode="area")[0] >= 0.5
    else:
        gt_crop = gt_crop.bool()
    return gt_crop[0].long()                                     # [*patch] int64


def training_sample(session, pos_scr, neg_scr, gt_full, init_seg=None):
    """TRAIN: (8-ch input, GT patch) for one cloud — both built by the session, so
    they match what eval feeds and scores."""
    add_cloud_interactions(session, pos_scr, neg_scr, init_seg)
    x, scaled_bbox, _zoom = session.build_training_input()      # zoom kept for parity/debug
    g = gt_patch(session, gt_full, scaled_bbox)
    return x, g
