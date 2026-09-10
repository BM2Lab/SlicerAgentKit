# SlicerSegAgent — coding-agent notes

This module is meant to be driven by outer coding agents (Cursor / Codex /
Claude Code) as well as humans in Slicer.

## Sibling eval spine (do not lose)

Parent checkout: `Agentic3DSlicer/`

| What | Where |
|------|--------|
| L1–L4 resume map | `../evaluation/domain/agent_dev/agents/AGENTS.md` |
| L1–L4 packages | `../evaluation/domain/agent_dev/agents/agent_{decompose,gate_refine,overseg_reduce,nni_gate}/` |
| Slicer tool library | `../tools/` (`index.json` first) |
| Outer-agent ↔ Slicer bridge | `../modules/Bridge/` (`USAGE.md`, `registry.json`, `inject.py`, …) |

When prompts or layer mechanisms change in eval, update the module contract
here and link the commit / prompt id.

## Contract goals (draft)

- Stable case / anatomy / branch identifiers compatible with eval stems:
  `{Dataset}_{case}_{ConfigKey}` where applicable.
- Explicit L2 branch enum: `premise` | `keep1` | `keep2` (+ future keep≥3 policy).
- L4 actions: `keep` | `run_nni`.
- Prefer Voronoi (or equivalent cell trim) over research-only point-drop for product.

Fork Bridge/tools pieces only after a short design pass — keep a seam, not a
deep import into parent trees.
