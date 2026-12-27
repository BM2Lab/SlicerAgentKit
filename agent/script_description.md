# agent/ — L1–L4 orchestration + ontology tools

Drive Slicer via `infra/inject.py`. Ontology retrieve (coding-agent trajectory)
lives here under `config/` + `scripts/` — stdlib, no GPU.

| path | status | what |
|------|--------|------|
| `config/` | live | VoxTell vocab + ontology tree JSON |
| `scripts/vocabulary.py` | live | region / concept / locate |
| `scripts/tree_search.py` | live | count-aware term → concepts |
| `run_pipeline.py` | planned | End-to-end L1→L4 |
| `l2_gate.py` / `l3_trim.py` / `l4_nni_gate.py` | planned | Stage entrypoints |

Prompts: `prompts/`. Skills: `skills/` (`slicer-agentkit-usage` = reference
trajectory). Bridge recipes: `infra/tools/`. Cache: `cache/agent_view/`.
See `scripts/script_description.md` and `config/README.md`.
