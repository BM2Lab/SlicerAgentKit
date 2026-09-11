#!/usr/bin/env python3
"""Worker: nnI refine outside Slicer (calls session_protocol, not a rewrite).

  NNI_MODEL_DIR=... python backends/nninteractive/worker_refine.py \\
    --image vol.nii.gz --init-seg mask.nii.gz --out pred.nii.gz

Array convention: nibabel (I,J,K) → session (K,J,I) via ``backends.common.array_kji``.
Default: cloud-only predict (keep_nnI). Sampling uses ``backends.common.fps_lloyd``
when ``--points-json`` is omitted. **No** keep-largest / islands in this worker.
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

from backends.common.array_kji import (  # noqa: E402
    ijk_index_to_kji,
    nifti_dataobj_to_kji,
    save_mask_kji,
    voxel_spacing_kji,
)
from backends.common.fps_lloyd import (  # noqa: E402
    DEFAULT_LLOYD_ITERS,
    DEFAULT_N_POINTS,
    DEFAULT_RADIUS_MM,
    points_kji_tuples,
    sample_fps_lloyd_points,
)
from backends.nninteractive.client import NNInteractiveClient  # noqa: E402
from backends.nninteractive.session_protocol import refine_ops as RO  # noqa: E402
from backends.nninteractive.session_protocol import session_io as SIO  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--init-seg", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model-dir", type=Path, default=None)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--n-points", type=int, default=DEFAULT_N_POINTS)
    ap.add_argument("--lloyd-iters", type=int, default=DEFAULT_LLOYD_ITERS)
    ap.add_argument("--radius-mm", type=float, default=DEFAULT_RADIUS_MM)
    ap.add_argument("--autozoom", dest="autozoom", action="store_true", default=True)
    ap.add_argument("--no-autozoom", dest="autozoom", action="store_false")
    ap.add_argument("--seed-init", dest="seed_init", action="store_true", default=False)
    ap.add_argument("--no-seed-init", dest="seed_init", action="store_false")
    ap.add_argument("--meta-out", type=Path, default=None)
    ap.add_argument(
        "--points-json",
        type=Path,
        default=None,
        help="JSON {points:[{kji:[k,j,i]}…]} session order, or {ijk:[i,j,k]} NIfTI",
    )
    args = ap.parse_args()

    ref = nib.load(str(args.image))
    vol_ijk = np.asanyarray(ref.dataobj)
    init_ijk = np.asanyarray(nib.load(str(args.init_seg)).dataobj) > 0
    if init_ijk.shape != vol_ijk.shape[:3]:
        raise SystemExit(
            f"shape mismatch vol {vol_ijk.shape} init {init_ijk.shape}"
        )
    if not init_ijk.any():
        raise SystemExit("empty init seg")

    vol = nifti_dataobj_to_kji(vol_ijk).astype(np.float32)
    init = nifti_dataobj_to_kji(init_ijk.astype(np.uint8)).astype(bool)
    affine = np.asarray(ref.affine, float)
    spacing = voxel_spacing_kji(affine)
    model = str(args.model_dir) if args.model_dir else None

    if args.points_json and args.points_json.is_file():
        raw = json.loads(args.points_json.read_text())
        if isinstance(raw, dict) and "points" in raw:
            raw = raw["points"]
        points = []
        coord_mode = "kji"
        for item in raw:
            if isinstance(item, dict) and "ijk" in item:
                points.append(ijk_index_to_kji(item["ijk"]))
                coord_mode = "ijk→kji"
            elif isinstance(item, dict) and "kji" in item:
                kji = item["kji"]
                points.append((int(kji[0]), int(kji[1]), int(kji[2])))
            else:
                # bare triple: treat as true KJI
                points.append((int(item[0]), int(item[1]), int(item[2])))
        if not points:
            raise SystemExit("no sample points")
        sample_meta = {
            "source": "points_json",
            "path": str(args.points_json),
            "coords": coord_mode,
        }
        pos = SIO.cloud_scribble(points, vol.shape, spacing, args.radius_mm)
    else:
        sampled = sample_fps_lloyd_points(
            init, affine, int(args.n_points), int(args.lloyd_iters)
        )
        points = points_kji_tuples(sampled)
        if not points:
            raise SystemExit("no sample points")
        sample_meta = {
            "source": "fps_lloyd",
            "lloyd_iters": int(args.lloyd_iters),
            "n_requested": int(args.n_points),
            "coords": "kji",
            "sample_vox": int(init.sum()),
        }
        pos = SIO.cloud_scribble(points, vol.shape, spacing, float(args.radius_mm))

    if not pos.any():
        raise SystemExit("empty cloud scribble")

    seed = init if args.seed_init else None
    with NNInteractiveClient(
        model_dir=model, device=args.device, do_autozoom=args.autozoom
    ) as client:
        client.set_image(vol)
        if seed is None:
            pred_kji = RO.predict(client.session, pos)
        else:
            pred_kji = SIO.predict_cloud(client.session, pos, None, seed)
        client.release_case()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    save_mask_kji(pred_kji.astype(np.uint8), ref, args.out)
    meta = {
        "voxel_count": int(pred_kji.sum()),
        "n_points": len(points),
        "radius_mm": float(args.radius_mm),
        "vol_shape_kji": list(vol.shape),
        "spacing_kji": [float(x) for x in spacing],
        "seed_init": bool(args.seed_init),
        "out": str(args.out),
        "sampling": sample_meta,
        "protocol": "session_protocol",
    }
    if args.meta_out:
        args.meta_out.write_text(json.dumps(meta))
    print(json.dumps(meta), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
