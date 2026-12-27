# infra/ — tools + Bridge + inject

## Ecosystem

```
infra/tools/<category>/<verb>-<noun>.py   ← prove recipe (+ infra/tools/index.json)
        ↓
infra/bridge/…/actions/*.py               ← @ns.action ("Migrated from: infra/tools/…")
        ↓
python3 infra/inject.py ns.action …       ← coding agent
```

Expand only under `infra/tools/` → `@ns.action` → `inject.py`.

## GUI launch

`SLICER_BIN` or `--slicer-bin` is **required** (no machine-local default).

```bash
pkill -f Slicer; rm -f /tmp/slicer_agent.sock /tmp/slicer_agent_push.sock
export DISPLAY=:1
export SLICER_BIN=/absolute/path/to/Slicer
python3 infra/start_slicer.py --slicer-bin "$SLICER_BIN"
```

Never `--no-main-window`. Socket: `/tmp/slicer_agent.sock` (or `--sock`).

## Call logs (optional)

Both are JSONL and off unless the variable is set:

| variable | written by | one line per |
|---|---|---|
| `SLICER_AGENTKIT_ACTION_LOG` (+ `SLICER_AGENTKIT_LOG_TAG`) | `inject.py` | action call: name, kwargs (truncated), duration, ok/error, socket round trips |
| `SLICER_REQUEST_LOG` (set before `start_slicer.py`) | Bridge request socket in Slicer | request: action name (`raw` if not sent by `inject.py`), duration, ok/error, `timed_out` (the socket answers empty after 60 s while the work continues), code hash |

Agent skill (keep updated): `agent/skills/slicer-agentkit-bridge/SKILL.md`.

## Stage-1 actions

```bash
python3 infra/inject.py --list
python3 infra/inject.py scene.get_scene_state
python3 infra/inject.py volume.list_volumes
python3 infra/inject.py volume.get_volume_info node_id=vtkMRMLScalarVolumeNode1
python3 infra/inject.py segmentation.list_segments seg_node_id=vtkMRMLSegmentationNode1
python3 infra/inject.py visualization.set_named_view look_from_axis=3 segment_opacity_3d=0.35
python3 infra/inject.py visualization.capture_screenshot \
  output_path=…/cache/agent_view/smoke.png view=3d
```

| path | status | what |
|------|--------|------|
| `tools/` | live | verified recipes + `index.json` |
| `bridge/slicer_use/` | live | RPC + `@ns.action` registry |
| `start_slicer.py` | live | GUI + bootstrap |
| `inject.py` | live | CLI → `@ns.action` |

Env: `SLICER_BIN`, `SLICER_AGENTKIT_CACHE`, `DISPLAY`, `SLICER_SOCK`.
