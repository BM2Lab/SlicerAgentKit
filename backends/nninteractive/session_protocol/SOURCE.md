# session_protocol — provenance

| File | Upstream (Agentic3DSlicer Eval) |
|------|----------------------------------|
| `inference_session.py` | `nnInteractive_tuning/scripts/inference_session.py` (multi-box native-res refinement stage **removed** in SlicerSegAgent) |
| `session_io.py` | `nnInteractive_tuning/scripts/session_io.py` |
| `refine_ops.py` | `nnInteractive_tuning/scripts/agent/lib/refine_ops.py` (trimmed) |

Local edits only: package-relative imports, `NNI_MODEL_DIR`/`REFINE_MODEL_DIR`
instead of `nninteractive_refine.DEFAULT_MODEL`, FPS via `backends.common.fps_lloyd`.
Do not reintroduce keep-largest / islands here.
