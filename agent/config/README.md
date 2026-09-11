# agent/config — ontology / static agent data

Reference *data* for coding-agent trajectories (not runtime weights).

| file | what |
|------|------|
| `voxtell_vocabulary.json` | 1,087 canonical VoxTell concepts (region→subregion→label + training `count`) |
| `voxtell_vocabulary_tree.json` | Hierarchical ontology (+ `cross_region_edges`); from agent_dev `…_with_cross_region_edges.json` |

Override with env: `VOXTELL_VOCAB_JSON`, `VOXTELL_TREE_JSON`.

Scripts: `../scripts/vocabulary.py`, `../scripts/tree_search.py`.
