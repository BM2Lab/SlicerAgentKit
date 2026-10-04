---
name: slicersegagent-bridge
description: >
  How a coding agent starts GUI Slicer, calls Bridge @ns.action tools, and
  captures views in SlicerSegAgent. Use when controlling Slicer via inject.py,
  listing volumes/segments, or writing PNGs to cache/agent_view.
---

# SlicerSegAgent — Bridge / inject skill

Repo root: `SlicerSegAgent/` 

## Ecosystem (do not invent parallel helpers)

```
infra/tools/<recipe>.py + index.json
  → infra/bridge @ns.action ("Migrated from: infra/tools/…")
  → python3 infra/inject.py ns.action …
```

Expand new capabilities only via **tools → `@ns.action`**. Do not hardcode
machine paths into the repo.

## Required env / args (portable)

| Name | Required? | Meaning |
|------|-----------|---------|
| `--slicer-bin` or `SLICER_BIN` | **yes** | Absolute path to the `Slicer` executable on **this** machine |
| `DISPLAY` | yes for GUI | e.g. `:1` on many Linux workstations |
| `SLICERSEG_CACHE` | no | default `<repo>/cache` |
| `SLICER_SOCK` | no | default `/tmp/slicer_agent.sock` |
| `SLICER_PUSH_SOCK` | no | default `/tmp/slicer_agent_push.sock` |
| `SLICERSEG_ACTION_LOG` | no | JSONL path; `inject.py` appends one line per action (timing, ok/error, socket round trips). Unset = off. `SLICERSEG_LOG_TAG` labels the lines |
| `SLICER_REQUEST_LOG` | no | JSONL path read by Slicer at start; the Bridge appends one line per socket request (action name, timing, ok/error, timeout flag, code hash). Unset = off |

There is **no** default Slicer install path. Each agent/machine must pass one.

## Start Slicer (GUI — never `--no-main-window`)

```bash
# from SlicerSegAgent/
# Reuse a running session: if the Bridge answers, do NOT start (or kill) anything.
python3 infra/inject.py scene.get_scene_state >/dev/null 2>&1 && echo "Bridge already running" && exit 0
# Stale sockets from a crashed session (no Bridge answered) can be removed:
rm -f /tmp/slicer_agent.sock /tmp/slicer_agent_push.sock

export DISPLAY=:1   # adjust for the host
export SLICER_BIN=/absolute/path/to/Slicer   # REQUIRED

python3 infra/start_slicer.py --slicer-bin "$SLICER_BIN"
# equivalent: SLICER_BIN=… python3 infra/start_slicer.py
```

Quit:

```bash
echo '{"id":"x","code":"slicer.app.quit()"}' | nc -U /tmp/slicer_agent.sock
rm -f /tmp/slicer_agent.sock /tmp/slicer_agent_push.sock
```

## Discover + call actions

```bash
cd SlicerSegAgent
python3 infra/inject.py --list
python3 infra/inject.py --list volume

python3 infra/inject.py scene.get_scene_state
python3 infra/inject.py volume.load_volume path=/path/to/image.nii.gz
python3 infra/inject.py volume.list_volumes
python3 infra/inject.py volume.get_volume_info node_id=vtkMRMLScalarVolumeNode1
python3 infra/inject.py segmentation.list_segmentation_nodes
python3 infra/inject.py segmentation.list_segments seg_node_id=vtkMRMLSegmentationNode1
```

## Segment visibility / 3D render

**Toggling visibility is not enough for 3D.** Display flags
(`SetSegmentVisibility` / `SetSegmentVisibility3D` / `SetVisibility3D`) only
decide *whether* to show a segment. The 3D view draws a **closed surface**
polydata, not the binary labelmap. Slice views can show fill/outline without
that mesh; 3D stays empty until:

```bash
python3 infra/inject.py visualization.ensure_closed_surface \
  seg_node_id=vtkMRMLSegmentationNode1
# optional per-segment eye:
python3 infra/inject.py visualization.set_segment_visibility \
  seg_node_id=vtkMRMLSegmentationNode1 segment_name=Segment_205 visible=True
# or one-shot camera + opacity + create surface if missing:
python3 infra/inject.py visualization.set_named_view \
  look_from_axis=3 segment_opacity_3d=0.35
```

Inside Slicer: `seg.CreateClosedSurfaceRepresentation()`.

## Camera / opacity / cache PNG

Eval parity for segment review screenshots:
- **alpha** = `0.3` (shell / segment 3D opacity)
- **PCA** camera (look along least-extent axis) + **fit_margin=1.12**,
  **camera_zoom=1.0** → effective Zoom `1/1.12`

```bash
REPO=$(pwd)   # SlicerSegAgent root
OUT="$REPO/cache/agent_view/smoke.png"
mkdir -p "$REPO/cache/agent_view"

python3 infra/inject.py visualization.set_layout layout=3d_only
# Prefer atomic allowlist capture for segment review:
python3 infra/inject.py visualization.capture_segment_review \
  output_path="$OUT" \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode2 \
  segment_name='left atrium' \
  segment_opacity_3d=0.3 camera_zoom=1.0 fit_margin=1.12
```

`look_from_axis` (via `set_named_view`) remains available for quick axis looks.
Prefer writing under `cache/agent_view/` (gitignored).
The review action hides every non-allowlisted display object and custom point
label, captures, and restores the scene. Pass `restore_scene=False` only when
the same isolated view should remain visible for user review.

## Backend models (Voxtell / nnInteractive)

GPU exclusive — Voxtell then unload, then nnI. Local checkpoints via env.

Eval interaction defaults: **FPS+Lloyd** `n_points=20`, `lloyd_iters=5`,
`radius_mm=2.5`. Sample first (eyeball markups through α=0.3 surface), then refine.

```bash
# after volume is loaded in the GUI:
python3 infra/inject.py volume.list_volumes
python3 infra/inject.py backend.voxtell_segment \
  volume_id=vtkMRMLScalarVolumeNode1 prompts='["left atrium"]'
# RPC result includes signal=segment_created + segments[]; also watch:
#   python3 infra/inject.py --watch   # mrml_event NodeAdded / Modified

# FPS+Lloyd → markups (opacity 0.3); then PCA screenshot to eyeball
python3 infra/inject.py backend.sample_segment_points \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode2 \
  segment_name='left atrium'
python3 infra/inject.py visualization.capture_segment_review \
  output_path="$REPO/cache/agent_view/premise_pca.png" \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode2 \
  segment_name='left atrium' \
  'markups_ids=["vtkMRMLMarkupsFiducialNode1"]' \
  restore_scene=False

# Refine using those markups (or omit markups_id → worker FPS+Lloyd).
# Islands/keep-N are an agent pre-step — not inside nni_refine_segment.
export MODEL_PYTHON=/path/to/SlicerSegAgent/.venv/bin/python
export NNI_MODEL_DIR=/path/to/nnInteractive_ckpt
export VOXTELL_MODEL=/path/to/voxtell_v1.0
python3 infra/inject.py backend.nni_refine_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode2 \
  segment_name='left atrium' \
  markups_id=vtkMRMLMarkupsFiducialNode1

# Double-check after refine with isolated PCA + alpha
python3 infra/inject.py visualization.capture_segment_review \
  output_path="$REPO/cache/agent_view/refined_pca.png" \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode2 \
  segment_name='left atrium'
```

Env: `VOXTELL_MODEL`, `NNI_MODEL_DIR` / `REFINE_MODEL_DIR`, `MODEL_PYTHON`.
Session protocol is vendored under `backends/nninteractive/session_protocol/`.
FPS+Lloyd lives in `backends/common/` (shared L3/L4).

## Cursor / sandbox notes

- Agent shells often have **`DISPLAY` unset** — set it explicitly.
- Launch/RPC needs host permissions (Unix sockets + X11); sandboxed runs may fail without elevated permissions.
- Grow capabilities only via `infra/tools` → `@ns.action` under `infra/bridge`. Do not invent parallel helper CLIs.

## Resume docs

- `AGENTS.md` — contract + cheat sheet
- `infra/script_description.md` — infra index
- `infra/tools/index.json` — tool discovery
