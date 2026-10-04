"""
backends/voxtell/slicer_run.py — MRML glue: volume → Voxtell worker → segment.

Runs **inside** Slicer Python but executes inference in a **subprocess** using
``MODEL_PYTHON`` (project ``.venv`` with ``voxtell``). New users do not
configure SlicerPython packages — see backends/requirements.txt.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Union

import numpy as np

_REPO = Path(__file__).resolve().parents[2]
_WORKER = _REPO / "backends" / "voxtell" / "worker_predict.py"


def run_voxtell_on_volume(
    volume_id: str,
    prompts: Union[str, List[str]],
    *,
    model_dir: Optional[str] = None,
    device: str = "cuda",
    threshold: float = 0.8,
    seg_node_id: Optional[str] = None,
    seg_node_name: str = "VoxTell",
    ensure_closed_surface: bool = True,
    overwrite: bool = True,
    rename_previous: bool = False,
    model_python: Optional[str] = None,
) -> dict:
    import slicer
    import nibabel as nib

    from backends.common.array_kji import kji_to_nifti, nifti_dataobj_to_kji
    from backends.common.slicer_affine import volume_ijk_to_ras_affine
    from backends.voxtell.client import default_model_dir
    from backends.worker_env import clean_worker_env, model_python as resolve_py

    if isinstance(prompts, str):
        prompt_list = [p.strip() for p in prompts.splitlines() if p.strip()]
    else:
        prompt_list = [str(p).strip() for p in prompts if str(p).strip()]
    if not prompt_list:
        raise ValueError("prompts must be non-empty")

    vol = slicer.mrmlScene.GetNodeByID(volume_id)
    if vol is None:
        raise ValueError(f"No volume node: {volume_id}")

    md = model_dir or default_model_dir()
    py = (model_python or resolve_py()).strip()
    if not py or not Path(py).is_file():
        raise FileNotFoundError(
            "Set MODEL_PYTHON to the project .venv python "
            f"that has voxtell installed (got {py!r}). "
            "See backends/requirements.txt — do not use SlicerPython."
        )

    tmp_dir = tempfile.mkdtemp(prefix="voxtell_slicer_")
    try:
        img_path = os.path.join(tmp_dir, "volume.nii.gz")
        affine = volume_ijk_to_ras_affine(vol)
        vol_kji = np.asarray(slicer.util.arrayFromVolume(vol))
        vol_ijk = kji_to_nifti(vol_kji.astype(np.float32))
        nib.save(nib.Nifti1Image(vol_ijk, affine), img_path)

        env = clean_worker_env(py, repo_root=_REPO, extra={"VOXTELL_MODEL": md})
        segments_out = []
        for prompt in prompt_list:
            out_path = os.path.join(
                tmp_dir, f"mask_{len(segments_out):02d}.nii.gz"
            )
            meta_path = os.path.join(
                tmp_dir, f"meta_{len(segments_out):02d}.json"
            )
            cmd = [
                py,
                str(_WORKER),
                "--image",
                img_path,
                "--prompt",
                prompt,
                "--out",
                out_path,
                "--meta-out",
                meta_path,
                "--device",
                device,
                "--threshold",
                str(float(threshold)),
                "--model-dir",
                md,
            ]
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, check=False
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Voxtell worker failed (code {proc.returncode}):\n"
                    f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
                )
            mask_ijk = np.asanyarray(nib.load(out_path).dataobj) > 0
            mask_kji = nifti_dataobj_to_kji(mask_ijk.astype(np.uint8)) > 0
            seg_node, sid, name, written_voxels, action = _write_mask_as_segment(
                vol,
                mask_kji,
                prompt,
                seg_node_id=seg_node_id,
                seg_node_name=seg_node_name,
                overwrite=overwrite,
                rename_previous=rename_previous,
            )
            seg_node_id = seg_node.GetID()
            meta = {}
            if os.path.isfile(meta_path):
                meta = json.loads(Path(meta_path).read_text())
            segments_out.append(
                {
                    "prompt": prompt,
                    "segment_id": sid,
                    "segment_name": name,
                    "voxel_count": int(written_voxels),
                    "mask_voxel_count_raw": int(meta.get("voxel_count", mask_kji.sum())),
                    "write_action": action,
                }
            )

        if ensure_closed_surface and seg_node_id:
            seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
            if seg is not None:
                closed = (
                    slicer.vtkSegmentationConverter.GetSegmentationClosedSurfaceRepresentationName()
                )
                if not seg.GetSegmentation().ContainsRepresentation(closed):
                    seg.CreateClosedSurfaceRepresentation()
                dn = seg.GetDisplayNode()
                if dn:
                    dn.SetVisibility(True)
                    dn.SetVisibility3D(True)

        seg_name = None
        if seg_node_id:
            n = slicer.mrmlScene.GetNodeByID(seg_node_id)
            seg_name = n.GetName() if n else None

        return {
            "status": "ok",
            "volume_id": volume_id,
            "seg_node_id": seg_node_id,
            "seg_node_name": seg_name,
            "model_dir": md,
            "model_python": py,
            "device": device,
            "segments": segments_out,
            "signal": "segment_created",
            "n_segments": len(segments_out),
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


def _write_mask_as_segment(
    vol_node,
    mask_kji: np.ndarray,
    prompt: str,
    *,
    seg_node_id: Optional[str],
    seg_node_name: str,
    overwrite: bool = True,
    rename_previous: bool = False,
):
    """``mask_kji`` must already match ``arrayFromVolume`` (K,J,I)."""
    import slicer

    if seg_node_id:
        seg = slicer.mrmlScene.GetNodeByID(seg_node_id)
        if seg is None:
            raise ValueError(f"No segmentation node: {seg_node_id}")
    else:
        existing = slicer.util.getFirstNodeByClassByName(
            "vtkMRMLSegmentationNode", seg_node_name
        )
        if existing is not None:
            seg = existing
        else:
            seg = slicer.mrmlScene.AddNewNodeByClass(
                "vtkMRMLSegmentationNode", seg_node_name
            )
            seg.CreateDefaultDisplayNodes()
            seg.SetReferenceImageGeometryParameterFromVolumeNode(vol_node)

    vol_arr = slicer.util.arrayFromVolume(vol_node)
    mask = np.asarray(mask_kji).astype(bool)
    if mask.shape != vol_arr.shape[:3]:
        raise ValueError(
            f"mask KJI {mask.shape} != volume array {vol_arr.shape[:3]}"
        )
    mask_u8 = mask.astype(np.uint8)

    name = prompt.replace("/", "_").strip() or "voxtell"
    segmentation = seg.GetSegmentation()
    sid = segmentation.GetSegmentIdBySegmentName(name)
    action = "created"
    if sid and overwrite:
        if rename_previous:
            old = segmentation.GetSegment(sid)
            old_name = old.GetName() if old else name
            renamed = f"{old_name}__prev"
            n = 1
            while segmentation.GetSegmentIdBySegmentName(renamed):
                n += 1
                renamed = f"{old_name}__prev{n}"
            old.SetName(renamed)
            sid = segmentation.AddEmptySegment(name)
            segmentation.GetSegment(sid).SetName(name)
            action = "renamed_previous"
        else:
            action = "overwrote"
    elif not sid:
        sid = segmentation.AddEmptySegment(name)
        segmentation.GetSegment(sid).SetName(name)
        action = "created"
    else:
        base = name
        n = 2
        while segmentation.GetSegmentIdBySegmentName(name):
            name = f"{base}_{n}"
            n += 1
        sid = segmentation.AddEmptySegment(name)
        segmentation.GetSegment(sid).SetName(name)
        action = "created_unique"

    slicer.util.updateSegmentBinaryLabelmapFromArray(mask_u8, seg, sid, vol_node)
    return seg, sid, name, int(mask_u8.sum()), f"{action}:kji"
