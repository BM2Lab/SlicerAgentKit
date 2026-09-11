#!/usr/bin/env python3
"""Worker: Voxtell predict outside Slicer (model ``.venv``, not SlicerPython).

  VOXTELL_MODEL=... MODEL_PYTHON=.../python \\
    python backends/voxtell/worker_predict.py \\
      --image vol.nii.gz --prompt "left atrium" --out mask.nii.gz

Mask is written in the same NIfTI IJK grid as ``--image``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import nibabel as nib
import numpy as np

_REPO = Path(__file__).resolve().parents[2]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from backends.voxtell.client import VoxTellClient, default_model_dir  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model-dir", type=Path, default=None)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--threshold", type=float, default=0.8)
    ap.add_argument("--meta-out", type=Path, default=None)
    args = ap.parse_args()

    if not args.image.is_file():
        raise SystemExit(f"missing image {args.image}")
    model = str(args.model_dir) if args.model_dir else default_model_dir()
    if not Path(model).is_dir():
        raise SystemExit(f"missing VOXTELL_MODEL dir {model}")

    with VoxTellClient(
        model_dir=model, device=args.device, threshold=args.threshold
    ) as client:
        mask = client.predict(str(args.image), args.prompt)

    ref = nib.load(str(args.image))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    nib.save(
        nib.Nifti1Image(mask.astype(np.uint8), ref.affine, ref.header),
        str(args.out),
    )
    meta = {
        "voxel_count": int(mask.sum()),
        "prompt": args.prompt,
        "model_dir": model,
        "out": str(args.out),
        "protocol": "voxtell_worker",
    }
    if args.meta_out:
        args.meta_out.write_text(json.dumps(meta))
    print(json.dumps(meta), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
