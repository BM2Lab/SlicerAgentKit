# backends/ — segmenter / refine model adapters

Seam for Voxtell premises and nnInteractive refine. Swap implementations without
renaming `agent/`.

| path | status | what |
|------|--------|------|
| `voxtell/` | planned | Premise / atom segmentation client |
| `nninteractive/` | planned | Interactive refine after L4 `run_nni` |

Checkpoints and large weights stay **out of git** (see root `.gitignore`).
Paths via env (e.g. `REFINE_MODEL_DIR`, dataset roots under parent `Data/`).
