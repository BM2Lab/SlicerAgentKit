# Third-party attribution — backends/

SlicerSegAgent adapters call upstream **Python packages**, not full Slicer
extension UIs. Weights are downloaded from Hugging Face
(`mrokuss/VoxTell`, `CNIsaac/nnInteractive-SlicerSegAgent`) into local dirs set via `VOXTELL_MODEL` /
`NNI_MODEL_DIR`.

## VoxTell

| Layer | Credit |
|-------|--------|
| Model + package | [MIC-DKFZ/VoxTell](https://github.com/MIC-DKFZ/VoxTell) — Rokuss et al., [arXiv:2511.11450](https://arxiv.org/abs/2511.11450) |
| Weights | v1.1 from [huggingface.co/mrokuss/VoxTell](https://huggingface.co/mrokuss/VoxTell) (`voxtell_v1.1/`) |
| Extension UI (reference only) | [lassoan/SlicerVoxTell](https://github.com/lassoan/SlicerVoxTell) (MIT). We install PyPI `voxtell` into the project `.venv` the same way the extension does `slicer.util.pip_install("voxtell")`, then run a subprocess worker — not SlicerPython. |
| Client logic adapted from | Internal eval premise backend (`VoxTellPredictor` + NibabelIO reorient write/reload) |

## nnInteractive

| Layer | Credit |
|-------|--------|
| Model + package | [MIC-DKFZ/nnInteractive](https://github.com/MIC-DKFZ/nnInteractive) — cite the nnInteractive paper / repo as upstream requires |
| Slicer extension (reference only) | [coendevente/SlicerNNInteractive](https://github.com/coendevente/SlicerNNInteractive) (Apache-2.0) |
| Session protocol (vendored) | Eval `nnInteractive_tuning/scripts/{session_io,inference_session}.py` + `agent/lib/refine_ops.py` → `backends/nninteractive/session_protocol/` |
| Point sampling (shared) | Eval `data_creation/corruption.sample_fps_lloyd_points` → `backends/common/fps_lloyd.py` |
| Fine-tuned weights | [CNIsaac/nnInteractive-SlicerSegAgent](https://huggingface.co/CNIsaac/nnInteractive-SlicerSegAgent) |
| Official weights license | **CC BY-NC-SA 4.0** (code is Apache-2.0). Finetuned weights inherit NC-SA for redistribution. |

## License files

Preserve upstream licenses when vendoring any copied snippets. Do not strip
copyright headers from adapted blocks.
