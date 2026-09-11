# SlicerSegAgent — coding-agent notes

Standalone repo. Treat paths and docs as self-contained.

## Expand functions (mandatory path)

1. Add/verify `infra/tools/<category>/<verb>-<noun>.py` + row in `infra/tools/index.json`
2. Wrap with `@ns.action` under `infra/bridge/slicer_use/actions/`
   (`Migrated from: infra/tools/…`)
3. Call via `python3 infra/inject.py namespace.action …`

Do not add ad-hoc helper CLIs that bypass the registry.

## Tree

| Dir | Purpose |
|-----|---------|
| `infra/tools/` | Verified Slicer recipes + `index.json` |
| `infra/bridge/` | `@ns.action` registry + Unix socket |
| `infra/start_slicer.py` / `inject.py` | GUI launch / coding-agent CLI |
| `prompts/` / `prompts/skills/` | Layer prompts / coding-agent skills |
| `cache/` | Runtime PNGs (`agent_view/`) — not committed |
| `backends/` | Voxtell / nnInteractive clients (`VOXTELL_MODEL`, `NNI_MODEL_DIR`) |
| `agent/` | Agent pipeline (later) |
| `module/` | In-Slicer Connect (path 2, later) |
| `sandbox/` | Throwaways |

Copy `env.local.example` → `.env.local` for machine paths. Loaded by
`infra/start_slicer.py` / `infra/inject.py`. Model packages (Voxtell + nnI):
`backends/requirements.txt` into `SlicerSegAgent/.venv` — **not** SlicerPython.
Checkpoints stay local (`VOXTELL_MODEL`, `NNI_MODEL_DIR`).

**GUI:** `DISPLAY=…` + required `SLICER_BIN` / `--slicer-bin` — never `--no-main-window`.  
Skills: `agent/skills/slicersegagent-bridge/SKILL.md`,
`agent/skills/slicersegagent-usage/SKILL.md` (reference trajectory).
Sockets: `/tmp/slicer_agent.sock`, `/tmp/slicer_agent_push.sock` (overridable).

## Stage-1 inject cheat sheet

```bash
export SLICER_BIN=/absolute/path/to/Slicer
export DISPLAY=:1
python3 infra/start_slicer.py --slicer-bin "$SLICER_BIN"

python3 infra/inject.py scene.get_scene_state
python3 infra/inject.py volume.list_volumes
python3 infra/inject.py volume.get_volume_info node_id=…
python3 infra/inject.py segmentation.list_segments seg_node_id=…
python3 infra/inject.py visualization.ensure_closed_surface seg_node_id=…
python3 infra/inject.py visualization.set_named_view look_from_axis=3 segment_opacity_3d=0.35
python3 infra/inject.py visualization.capture_screenshot output_path=…/cache/agent_view/x.png view=3d
```

3D needs a **closed surface** (`ensure_closed_surface` / `set_named_view`);
visibility toggles alone do not draw labelmaps in the 3D view.

## Contract (draft)

- Case stems: `{Dataset}_{case}_{ConfigKey}` when applicable
- Path 1: agent starts Slicer via `infra/`. Path 2: module starts listener; agent attaches.
