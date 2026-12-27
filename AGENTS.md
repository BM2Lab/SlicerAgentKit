# SlicerAgentKit — coding-agent entry point

Treat this repository as self-contained. Work from its root and avoid searching
the surrounding filesystem unless setup requires locating a user-owned tool.

## Read the relevant guidance

- For installation, GUI launch, Bridge actions, scene inspection, or
  screenshots, read `agent/skills/slicer-agentkit-bridge/SKILL.md`.
- For anatomy vocabulary and the L1–L4 segmentation workflow, read
  `agent/skills/slicer-agentkit-usage/SKILL.md`.
- At task start, read `agent/memory/*.md` when present. These local notes may
  contain confirmed bugs, user preferences, and reusable patterns.

Do not preload unrelated implementation files. Follow links from the relevant
skill and inspect code only as needed for the current task.

## User-facing communication

- Speak as a segmentation assistant, not as a framework developer. Keep layer
  names, node IDs, action names, and implementation details internal unless
  they help the user make a decision.
- After orientation, briefly explain the available segmentation assistance and
  ask for the anatomy and volume. Do not give a repository tour unless asked.
- Describe optional work in clinical terms: trimming unwanted portions or
  repairing small holes and missing parts. Offer these capabilities, but do not
  run them without a corresponding user need.
- Do not introduce anatomy-specific defects or trimming targets unless they
  come from the user, the vocabulary, or evidence in the reviewed image.

## Own the local setup

1. Create `.env.local` from `env.local.example` if it is absent.
2. Determine `SLICER_BIN` and GUI `DISPLAY`; ask the user when they cannot be
   identified safely. Never hardcode machine paths in tracked files.
3. When model execution is requested, create the project `.venv` and install
   `backends/requirements.txt` there, not in SlicerPython.
4. Configure `MODEL_PYTHON`, `VOXTELL_MODEL`, and `NNI_MODEL_DIR` with local
   paths. Never guess weights or silently substitute another checkpoint.
   Download VoxTell v1.1 (`mrokuss/VoxTell`) and the fine-tuned nnInteractive
   checkpoint (`CNIsaac/nnInteractive-SlicerAgentKit`) from Hugging Face; `env.local.example` has the commands.
   Both are large (~1.5–1.7 GB); confirm with the user before downloading.

## Operational invariants

- Keep Slicer visible: never launch it with `--no-main-window`.
- Do not terminate an existing Slicer process unless the user approves it.
- Extend capabilities through `infra/tools/` → registered `@ns.action` →
  `infra/inject.py`; do not add bypass CLIs.
- Keep `.env.local`, medical data, weights, `cache/`, and `agent/memory/` local
  and uncommitted.
- Verify changes proportionally, including a live Slicer test for GUI actions
  when the user provides a scene.
