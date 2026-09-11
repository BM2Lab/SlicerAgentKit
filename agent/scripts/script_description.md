# agent/scripts/ — agent-side helpers (stdlib / no Slicer)

| path | status | what | runtime | data | entry |
|------|--------|------|---------|------|-------|
| `vocabulary.py` | live | list regions / concepts / locate by substring | stdlib | `../config/voxtell_vocabulary.json` (`VOXTELL_VOCAB_JSON`) | `python agent/scripts/vocabulary.py --locate atrium` |
| `tree_search.py` | live | count-aware ontology expand: term → concepts | stdlib | `../config/voxtell_vocabulary_tree.json` (`VOXTELL_TREE_JSON`); algo: `tree_search.md` | `python agent/scripts/tree_search.py "left atrium" --trace` |
| `tree_search.md` | doc | expand algorithm writeup | — | — | — |

Forked from `evaluation/domain/agent_dev` (`tools/vocabulary.py`, `sandbox/tree_search.py`).
