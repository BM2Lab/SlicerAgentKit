#!/usr/bin/env python3
"""Smoke: one Voxtell prompt on a NIfTI (known-good env).

  export VOXTELL_MODEL=/path/to/voxtell_v1.1
  python backends/voxtell/smoke_predict.py --image /path/to/ct.nii.gz --prompt liver

Writes boolean uint8 NIfTI next to --out (default cache/scratch/).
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

from backends.voxtell.client import VoxTellClient, default_model_dir  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--model-dir", type=Path, default=None)
    ap.add_argument("--device", default="cuda")
    ap.add_argument(
        "--out",
        type=Path,
        default=None,
        help="output .nii.gz (default cache/scratch/voxtell_smoke_<stamp>.nii.gz)",
    )
    args = ap.parse_args()
    if not args.image.is_file():
        raise SystemExit(f"missing image {args.image}")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = args.out or (
        _REPO / "cache" / "scratch" / f"voxtell_smoke_{stamp}.nii.gz"
    )
    out.parent.mkdir(parents=True, exist_ok=True)

    model = str(args.model_dir) if args.model_dir else default_model_dir()
    print(f"model {model}", flush=True)
    print(f"image {args.image} prompt={args.prompt!r}", flush=True)

    with VoxTellClient(model_dir=model, device=args.device) as client:
        mask = client.predict(str(args.image), args.prompt)

    ref = nib.load(str(args.image))
    nib.save(
        nib.Nifti1Image(mask.astype(np.uint8), ref.affine, ref.header),
        str(out),
    )
    print(f"wrote {out} vox={int(mask.sum())}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
