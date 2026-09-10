# SlicerSegAgent

Coding-agent–drivable **3D Slicer** workflow for interactive segmentation.
Canonical remote: `BM2Lab/SlicerSegAgent`.

## Ecosystem (expand this way)

```
infra/tools/    verified in-Slicer recipes + index.json
infra/bridge/   @ns.action wrappers (Migrated from: infra/tools/…) + Unix socket
infra/inject.py coding-agent CLI
cache/          agent-readable PNGs (gitignored contents)
```

New capability path: prove in **`infra/tools/`**, wrap as `@ns.action`, call via
`inject.py`. Do not invent parallel helper CLIs.

## Design

1. Coding-agent drivable (Cursor / Codex / Claude Code)
2. Self-contained repo (`BM2Lab/SlicerSegAgent`)
3. Bridge under `infra/bridge/`
4. Layer prompts under `prompts/`; skills under `prompts/skills/`

## Layout

```
SlicerSegAgent/
├── infra/
│   ├── tools/       # recipes (scene, volumes, segmentation, visualization)
│   ├── bridge/      # @ns.action + socket bootstrap
│   ├── start_slicer.py
│   └── inject.py
├── prompts/ skills/
├── cache/
├── backends/ agent/ module/ sandbox/
└── …
```

## GUI start

`SLICER_BIN` (or `--slicer-bin`) is **required** — no hardcoded install path.

```bash
pkill -f Slicer; rm -f /tmp/slicer_agent.sock /tmp/slicer_agent_push.sock
export DISPLAY=:1
export SLICER_BIN=/absolute/path/to/Slicer
python3 infra/start_slicer.py --slicer-bin "$SLICER_BIN"
```

Agent command skill: `prompts/skills/slicersegagent-bridge/SKILL.md`.
