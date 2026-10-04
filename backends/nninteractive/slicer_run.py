"""
backends/nninteractive/slicer_run.py — MRML glue: refine a segment with nnI.

Runs inside Slicer Python but **executes inference in a subprocess** using
``MODEL_PYTHON`` (project ``.venv`` with ``nnInteractive``). Result mask is
written back to the MRML segment — not via SlicerPython packages.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional

import numpy as np

_REPO = Path(__file__).resolve().parents[2]
_WORKER = _REPO / "backends" / "nninteractive" / "worker_refine.py"


def run_nni_refine_segment(
    volume_id: str,
    seg_node_id: str,
    segment_name: str,
    *,
    model_dir: Optional[str] = None,
    device: str = "cuda",
    do_autozoom: bool = True,
    n_points: int = 20,
    lloyd_iters: int = 5,
    radius_mm: float = 2.5,
    output_segment_name: Optional[str] = None,
    ensure_closed_surface: bool = True,
    model_python: Optional[str] = None,
    nni_python: Optional[str] = None,  # deprecated alias of model_python
    markups_id: Optional[str] = None,
    points: Optional[List[dict]] = None,
    overwrite: bool = True,
    seed_init: bool = False,
    session_dir: Optional[str] = None,  # ignored; vendored session_protocol only
) -> dict:
    import slicer
    import nibabel as nib

    from backends.common.array_kji import kji_to_nifti, nifti_dataobj_to_kji
    from backends.common.fps_lloyd import ras_to_kji
    from backends.common.slicer_affine import volume_ijk_to_ras_affine
    from backends.nninteractive.env import default_model_dir, default_python
    from backends.worker_env import clean_worker_env

    del session_dir  # kept in signature for Bridge compat; not used

    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")
    if seg is None:
        raise ValueError(f"No segmentation node: {seg_node_id}")

    segmentation = seg.GetSegmentation()
    sid = segmentation.GetSegmentIdBySegmentName(segment_name)
    if not sid and segmentation.GetSegment(segment_name):
        sid = segment_name
    if not sid:
        raise ValueError(f"Segment not found: {segment_name!r}")

    # Slicer util arrays are (K,J,I)
    init = slicer.util.arrayFromSegmentBinaryLabelmap(seg, sid, vol) > 0
    if not init.any():
        raise ValueError(f"segment {segment_name!r} is empty")

    md = model_dir or default_model_dir()
    py = (model_python or nni_python or default_python()).strip()
    if not py or not Path(py).is_file():
        raise FileNotFoundError(
            "Set MODEL_PYTHON to the project .venv python "
            f"(got {py!r}). Not SlicerPython."
        )

    # Resolve interaction points (markups / explicit) → true KJI on Slicer grid
    point_dicts = None
    if points:
        point_dicts = list(points)
    elif markups_id:
        mk = slicer.mrmlScene.GetNodeByID(markups_id)
        if mk is None:
            raise ValueError(f"No markups node: {markups_id}")
        affine = volume_ijk_to_ras_affine(vol)
        point_dicts = []
        for i in range(mk.GetNumberOfControlPoints()):
            ras = [0.0, 0.0, 0.0]
            try:
                mk.GetNthControlPointPositionWorld(i, ras)
            except TypeError:
                pos = mk.GetNthControlPointPositionWorld(i)
                ras = [float(pos[0]), float(pos[1]), float(pos[2])]
            kji = ras_to_kji(np.array(ras[:3], float), affine)[0]
            point_dicts.append(
                {
                    "id": i + 1,
                    "ras": [float(ras[0]), float(ras[1]), float(ras[2])],
                    "kji": [
                        int(round(kji[0])),
                        int(round(kji[1])),
                        int(round(kji[2])),
                    ],
                }
            )
        if not point_dicts:
            raise ValueError(f"markups {markups_id} has no control points")

    tmp_dir = tempfile.mkdtemp(prefix="nni_slicer_")
    try:
        img_path = os.path.join(tmp_dir, "volume.nii.gz")
        init_path = os.path.join(tmp_dir, "init.nii.gz")
        out_path = os.path.join(tmp_dir, "pred.nii.gz")
        meta_path = os.path.join(tmp_dir, "meta.json")
        points_path = os.path.join(tmp_dir, "points.json")

        # Force Slicer (K,J,I) → NIfTI (I,J,K) for BOTH volume and init.
        # Do not use saveNode alone: cubic volumes can look shape-OK while axes differ.
        affine = volume_ijk_to_ras_affine(vol)
        vol_kji = np.asarray(slicer.util.arrayFromVolume(vol))
        vol_ijk = kji_to_nifti(vol_kji.astype(np.float32))
        init_ijk = kji_to_nifti(init.astype(np.uint8))
        if init_ijk.shape != vol_ijk.shape[:3]:
            raise ValueError(
                f"init IJK {init_ijk.shape} != volume IJK {vol_ijk.shape[:3]}"
            )
        nib.save(nib.Nifti1Image(vol_ijk, affine), img_path)
        nib.save(nib.Nifti1Image(init_ijk, affine), init_path)

        cmd = [
            py,
            str(_WORKER),
            "--image",
            img_path,
            "--init-seg",
            init_path,
            "--out",
            out_path,
            "--meta-out",
            meta_path,
            "--device",
            device,
            "--n-points",
            str(int(n_points)),
            "--lloyd-iters",
            str(int(lloyd_iters)),
            "--radius-mm",
            str(float(radius_mm)),
        ]
        if seed_init:
            cmd.append("--seed-init")
        else:
            cmd.append("--no-seed-init")
        if point_dicts is not None:
            # True KJI for the session grid (worker does not IJK-swap these)
            Path(points_path).write_text(
                json.dumps(
                    {
                        "points": [
                            {"id": p.get("id"), "kji": list(p["kji"])}
                            for p in point_dicts
                            if p.get("kji") is not None
                        ]
                    }
                )
            )
            cmd += ["--points-json", points_path]

        if md:
            cmd += ["--model-dir", md]
        if do_autozoom:
            cmd.append("--autozoom")
        else:
            cmd.append("--no-autozoom")

        env = clean_worker_env(
            py, repo_root=_REPO, extra={"NNI_MODEL_DIR": md or ""}
        )
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, check=False
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"nnI worker failed (code {proc.returncode}):\n"
                f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
            )

        pred_nifti = nib.load(out_path)
        pred_kji = nifti_dataobj_to_kji(np.asanyarray(pred_nifti.dataobj)) > 0
        vol_arr = slicer.util.arrayFromVolume(vol)
        if pred_kji.shape != vol_arr.shape[:3]:
            raise ValueError(
                f"pred KJI {pred_kji.shape} != volume array {vol_arr.shape[:3]}"
            )
        pred_u8 = pred_kji.astype(np.uint8)

        out_name = output_segment_name or segment_name
        out_sid = segmentation.GetSegmentIdBySegmentName(out_name)
        if out_sid and overwrite:
            pass  # overwrite same segment
        elif out_sid and not overwrite:
            base = out_name
            n = 2
            while segmentation.GetSegmentIdBySegmentName(out_name):
                out_name = f"{base}_{n}"
                n += 1
            out_sid = segmentation.AddEmptySegment(out_name)
            segmentation.GetSegment(out_sid).SetName(out_name)
        else:
            out_sid = segmentation.AddEmptySegment(out_name)
            segmentation.GetSegment(out_sid).SetName(out_name)

        slicer.util.updateSegmentBinaryLabelmapFromArray(
            pred_u8, seg, out_sid, vol
        )

        if ensure_closed_surface:
            closed = (
                slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
            )
            if not segmentation.ContainsRepresentation(closed):
                seg.CreateClosedSurfaceRepresentation()

        meta = {}
        if os.path.isfile(meta_path):
            meta = json.loads(Path(meta_path).read_text())

        return {
            "status": "ok",
            "volume_id": volume_id,
            "seg_node_id": seg_node_id,
            "segment_id": out_sid,
            "segment_name": out_name,
            "source_segment": segment_name,
            "voxel_count": int(pred_u8.sum()),
            "n_points": meta.get("n_points", n_points),
            "lloyd_iters": int(lloyd_iters),
            "sampling": meta.get("sampling"),
            "markups_id": markups_id,
            "model_dir": md,
            "model_python": py,
            "signal": "segment_refined",
            "worker_stdout": proc.stdout.strip()[-500:],
        }
    finally:
        for p in Path(tmp_dir).glob("*"):
            try:
                p.unlink()
            except OSError:
                pass
        try:
            os.rmdir(tmp_dir)
        except OSError:
            pass

