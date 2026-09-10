# agent/ — L1–L4 orchestration (outer coding agent)

Product spine scripts. Will churn; keep entrypoints thin and prompt ids explicit.

| path | status | what |
|------|--------|------|
| `run_pipeline.py` | planned | End-to-end L1→L4 driver |
| `l2_gate.py` | planned | Premise triage / keep-N |
| `l3_trim.py` | planned | Overseg Voronoi (or equiv.) trim |
| `l4_nni_gate.py` | planned | `keep` \| `run_nni` vision gate |

Prompts live under `../prompts/{l1,l2,l3,l4}/`. Agent-readable PNGs under
`../cache/agent_view/` (or `$SLICERSEG_CACHE`).

Co-evolve with sibling eval: `../evaluation/domain/agent_dev/agents/AGENTS.md`.
