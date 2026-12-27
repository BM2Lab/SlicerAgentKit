# session_protocol — provenance

| File | Origin |
|------|--------|
| `inference_session.py` | Modified copy of `nnInteractive/inference/inference_session.py` from [nnInteractive](https://github.com/MIC-DKFZ/nnInteractive) 1.0.1 (Apache-2.0). Changes: the 8-channel network input is built by one function (`_build_input_for_bbox`) shared with fine-tuning (`build_training_input`); empty interaction channels are tracked and skipped; the bounding-box refinement stage and the background preprocessing futures are removed. |
| `session_io.py` | SlicerAgentKit. Loads the model folder from `NNI_MODEL_DIR` / `REFINE_MODEL_DIR` and runs one refinement session. |
| `refine_ops.py` | SlicerAgentKit. One-shot refinement ops; FPS via `backends.common.fps_lloyd`. |

These files are the same code used to fine-tune the released checkpoint, so
inference matches training. Do not reintroduce keep-largest / islands here.
