#!/usr/bin/env python3
"""Smoke: load nnI once, set image, one positive point → mask.

  export NNI_MODEL_DIR=/path/to/nnInteractive_checkpoint
  python backends/nninteractive/smoke_predict.py \\
      --image /path/to/ct.nii.gz --point 80,120,90

Low-level load/predict check with ONE point. The pipeline instead feeds a cloud of
~20 FPS+Lloyd points sampled from the segment (mask not used as input); a single
point is outside that setting and may return an empty mask. For a pipeline-faithful
test use ``worker_refine.py``.

Optional seed mask (off in the pipeline):
  --init-seg /path/to/premise_mask.nii.gz

``--point`` is **(k,j,i)** in session order (after nifti→KJI). For a
NIfTI index (i,j,k) pass ``k,j,i``.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import nibabel as nib
import numpy as np

_REPO = Path(__file__).resolve().parents[2]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from backends.nninteractive.client import (  # noqa: E402
    NNInteractiveClient,
    default_model_dir,
)
from backends.common.array_kji import (  # noqa: E402
    kji_to_nifti,
    nifti_dataobj_to_kji as nifti_to_kji,
    voxel_spacing_kji,
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--point", required=True, help="k,j,i on KJI grid ")
    ap.add_argument("--model-dir", type=Path, default=None)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--radius-mm", type=float, default=2.5)
    ap.add_argument(
        "--autozoom",
        dest="autozoom",
        action="store_true",
        default=True,
        help="nnI autozoom (default on)",
    )
    ap.add_argument("--no-autozoom", dest="autozoom", action="store_false")
    ap.add_argument(
        "--init-seg",
        type=Path,
        default=None,
        help="optional seed mask NIfTI (refine path); omit for scratch",
    )
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    if not args.image.is_file():
        raise SystemExit(f"missing image {args.image}")

    kji = tuple(int(x) for x in args.point.split(","))
    if len(kji) != 3:
        raise SystemExit("--point must be k,j,i")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = args.out or (
        _REPO / "cache" / "scratch" / f"nni_smoke_{stamp}.nii.gz"
    )
    out.parent.mkdir(parents=True, exist_ok=True)

    model = str(args.model_dir) if args.model_dir else default_model_dir()
    print(f"model {model} autozoom={args.autozoom}", flush=True)

    ref = nib.load(str(args.image))
    vol = nifti_to_kji(np.asanyarray(ref.dataobj)).astype(np.float32)
    spacing = voxel_spacing_kji(np.asarray(ref.affine, float))
    init = None
    if args.init_seg is not None:
        if not args.init_seg.is_file():
            raise SystemExit(f"missing init-seg {args.init_seg}")
        init = nifti_to_kji(
            (np.asanyarray(nib.load(str(args.init_seg)).dataobj) > 0).astype(np.uint8)
        ).astype(bool)

    with NNInteractiveClient(
        model_dir=model, device=args.device, do_autozoom=args.autozoom
    ) as client:
        client.set_image(vol)
        mask_kji = client.predict_positive_cloud(
            [kji], spacing, radius_mm=args.radius_mm, init_seg_kji=init
        )
        client.release_case()

    del vol, init
    mask_ijk = kji_to_nifti(mask_kji.astype(np.uint8))
    nib.save(
        nib.Nifti1Image(mask_ijk, ref.affine, ref.header),
        str(out),
    )
    print(
        f"wrote {out} vox={int(mask_kji.sum())} point_kji={kji} "
        f"vol_shape_kji={tuple(mask_kji.shape)}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
