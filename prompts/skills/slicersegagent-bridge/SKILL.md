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

There is **no** default Slicer install path. Each agent/machine must pass one.

## Start Slicer (GUI — never `--no-main-window`)

```bash
# from SlicerSegAgent/
pkill -f Slicer || true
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

```bash
REPO=$(pwd)   # SlicerSegAgent root
OUT="$REPO/cache/agent_view/smoke.png"
mkdir -p "$REPO/cache/agent_view"

python3 infra/inject.py visualization.set_layout layout=3d_only
python3 infra/inject.py visualization.set_named_view \
  look_from_axis=3 segment_opacity_3d=0.35
python3 infra/inject.py system.wait_seconds seconds=0.3
python3 infra/inject.py visualization.capture_screenshot \
  output_path="$OUT" view=3d
```

`look_from_axis`: 0=-X … 5=+Z. Prefer writing under `cache/agent_view/` (gitignored).

## Cursor / sandbox notes

- Agent shells often have **`DISPLAY` unset** — set it explicitly.
- Launch/RPC needs host permissions (Unix sockets + X11); sandboxed runs may fail without elevated permissions.
- Grow capabilities only via `infra/tools` → `@ns.action` under `infra/bridge`. Do not invent parallel helper CLIs.

## Resume docs

- `AGENTS.md` — contract + cheat sheet
- `infra/script_description.md` — infra index
- `infra/tools/index.json` — tool discovery
