# backends/ — segmenter / refine model adapters

Thin Python clients for Voxtell (premise) and nnInteractive (on-call refine).
**Single project `.venv`** (`MODEL_PYTHON`) runs **both** stacks in
subprocesses — do **not** pip-install into SlicerPython. Same idea as
[SlicerVoxTell](https://github.com/lassoan/SlicerVoxTell) `pip install voxtell`,
but the target is our `.venv`.

**GPU rule:** never load both weights at once (`backends/gpu_lock.py`). Lock is
**in-process only** — two Python processes can still both allocate VRAM.

Checkpoints stay **local** (`VOXTELL_MODEL`, `NNI_MODEL_DIR` /
`REFINE_MODEL_DIR`). Hugging Face upload later. See `ATTRIBUTION.md`.

**Env wire:** copy `env.local.example` → `.env.local` (gitignored).
`infra/start_slicer.py` and `infra/inject.py` load it via `infra/load_env_local.py`.
Packages: `backends/requirements.txt` (`voxtell==0.1.0` + `nnInteractive==1.0.1`;
**no** weight download).

nnI refine uses **`session_protocol/`** (`session_io` +
`inference_session` + `refine_ops`). Point sampling lives in
**`backends/common/`** (shared L3/L4). **No** keep-largest / islands in the
nnI backend — that is an agent pre-step.

| path | status | what | runtime |
|------|--------|------|---------|
| `gpu_lock.py` | live | exclusive acquire/release | any |
| `common/` | live | FPS+Lloyd, KJI helpers, sample→markups | see `common/script_description.md` |
| `voxtell/client.py` | live | `VoxTellClient` text→mask | GPU + model `.venv` |
| `voxtell/worker_predict.py` | live | subprocess Voxtell (NIfTI→mask) | MODEL_PYTHON |
| `voxtell/slicer_run.py` | live | MRML → worker → Bridge `backend.voxtell_segment` | inside Slicer |
| `nninteractive/session_protocol/` | live | fine-tune/inference protocol: session_io / inference_session / refine_ops | GPU + nnInteractive |
| `nninteractive/client.py` | live | thin gpu_lock + session_protocol lifecycle | GPU + nnInteractive |
| `nninteractive/slicer_run.py` | live | MRML refine → Bridge `backend.nni_refine_segment` | inside Slicer |
| `nninteractive/worker_refine.py` | live | subprocess nnI (common FPS or points JSON) | MODEL_PYTHON |
| `nninteractive/pca_view_slicer.py` | live | PCA camera; target-only visibility and white background by default | inside Slicer |
| `nninteractive/sampling.py` | dead(shim) | re-exports `backends.common` — do not extend | any |
| `nninteractive/sample_points_slicer.py` | dead(shim) | → `backends.common.sample_points_slicer` | inside Slicer |
| `nninteractive/smoke_predict.py` | live | one-point (+ optional `--init-seg`) | same |
| `worker_env.py` | live | `MODEL_PYTHON` resolve + clean subprocess env | any |

## Env

| var | default | meaning |
|-----|---------|---------|
| `MODEL_PYTHON` | (required) | shared `.venv` python (`voxtell` + `nnInteractive`) |
| `VOXTELL_MODEL` | `~/.local/share/slicer.org/Slicer/voxtell/voxtell_v1.1` | VoxTell weights dir |
| `NNI_MODEL_DIR` | (required) | nnInteractive trained-model folder |
| `REFINE_MODEL_DIR` | fallback if `NNI_MODEL_DIR` unset | same |

Package install: `backends/requirements.txt` (code only; mirrors SlicerVoxTell’s
`pip install voxtell` into **our** `.venv`).
Local paths: repo `.env.local` (see `env.local.example`).

Default constants (`backends/common`): **alpha=0.3**, **fit_margin=1.12**,
**camera_zoom=1.0**, **n_points=20**, **lloyd_iters=5**, **radius_mm=2.5**.

## Smoke

```bash
export VOXTELL_MODEL=/path/to/voxtell_v1.1
python backends/voxtell/smoke_predict.py \
  --image /path/to/ct.nii.gz --prompt "left atrium"

export NNI_MODEL_DIR=/path/to/nnInteractive_ckpt
# Pipeline-faithful: ~20 FPS+Lloyd points sampled from the mask, cloud-only
# (the mask itself is not a model input; --seed-init is off by default)
python backends/nninteractive/worker_refine.py \
  --image /path/to/ct.nii.gz --init-seg /path/to/voxtell_mask.nii.gz \
  --out /path/to/refined.nii.gz
```

Run them **sequentially** (not overlapping) so VRAM stays safe.
