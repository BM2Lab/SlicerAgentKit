# SlicerSegAgent — coding-agent notes

Driven by outer coding agents (Cursor / Codex / Claude Code) and humans in Slicer.

## Tree (live)

| Dir | Purpose |
|-----|---------|
| `infra/` | Start Slicer / attach socket / Bridge fork |
| `agent/` | L1–L4 pipeline scripts |
| `prompts/` | Layer prompt YAML/MD |
| `skills/` | Skills that teach agents to drive this repo |
| `cache/` | Runtime images (`agent_view/`, `scratch/`) — not committed |
| `backends/` | Voxtell / nnInteractive seams |
| `module/` | In-Slicer Connect UI (path 2) |
| `sandbox/` | Throwaways |

Socket defaults (until Bridge fork lands): `/tmp/slicer_agent.sock`,
`/tmp/slicer_agent_push.sock`. Cache: `$SLICERSEG_CACHE` or `./cache`.

## Sibling eval spine (do not lose)

Parent checkout: `Agentic3DSlicer/`

| What | Where |
|------|--------|
| L1–L4 resume map | `../evaluation/domain/agent_dev/agents/AGENTS.md` |
| L1–L4 packages | `../evaluation/domain/agent_dev/agents/agent_{decompose,gate_refine,overseg_reduce,nni_gate}/` |
| Slicer tool library | `../tools/` (`index.json` first) |
| Outer-agent ↔ Slicer bridge | `../modules/Bridge/` (`USAGE.md`, `inject.py`, …) |

When prompts or layer mechanisms change in eval, update contracts here and pin
prompt ids in run manifests.

## Contract goals (draft)

- Case stems: `{Dataset}_{case}_{ConfigKey}` where applicable.
- L2 branch: `premise` | `keep1` | `keep2` (+ future keep≥3 policy).
- L4 actions: `keep` | `run_nni`.
- Product trim = Voronoi (or cell-delete equiv.); point-drop optional/research.
- Path 1: agent starts Slicer via `infra/`. Path 2: module starts listener; agent attaches.
