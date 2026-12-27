# SlicerAgentKit

SlicerAgentKit lets a LLM agent control the local 3D Slicer GUI for
text-guided medical-image segmentation, quality control, trimming, and
undersegmentation refinement.

## Get started with a coding agent

Clone the repository, expose its directory or `AGENTS.md` entry point to your
coding agent, and describe the task clearly. For example:

> Use SlicerAgentKit for my segmentation task. Start with
> [AGENTS.md](AGENTS.md), configure the local environment, and ask me for paths
> you cannot determine.

The agent will use `.env.local` for machine-specific settings, locate or ask for
your 3D Slicer executable, prepare the model environment when needed, and launch
Slicer with its Bridge.

## Requirements

- A local 3D Slicer installation with GUI access.
- Python 3.12 for the external model environment.
- Local VoxTell and nnInteractive model weights for the complete pipeline.

### Tested setup

| Component | Version |
|-----------|---------|
| OS | Ubuntu 24.04 LTS (Linux only: the Bridge uses Unix sockets and an X11 `DISPLAY`) |
| 3D Slicer | 5.10.0 |
| Python (model env) | 3.12, PyTorch 2.8.0 + CUDA 12.8 wheels |
| GPU | NVIDIA RTX 5090 (32 GB), driver 580 |

Other Linux distributions and recent CUDA GPUs are likely to work but are untested.

## Model weights

| Model | Version | Source |
|-------|---------|--------|
| VoxTell | v1.1 | [mrokuss/VoxTell](https://huggingface.co/mrokuss/VoxTell) |
| nnInteractive (fine-tuned) | — | [CNIsaac/nnInteractive-SlicerAgentKit](https://huggingface.co/CNIsaac/nnInteractive-SlicerAgentKit) |

```bash
hf download mrokuss/VoxTell --include "voxtell_v1.1/*" \
  --local-dir ~/.local/share/slicer.org/Slicer/voxtell
hf download CNIsaac/nnInteractive-SlicerAgentKit --local-dir ~/.local/share/slicer-agentkit/nnInteractive_ft
```

The `hf` command comes with the project `.venv` (`.venv/bin/hf`) or
`pip install -U huggingface_hub`.

In `.env.local`, point `VOXTELL_MODEL` at `.../voxtell/voxtell_v1.1` and
`NNI_MODEL_DIR` at `.../nnInteractive_ft`. The fine-tuned nnInteractive weights
are CC BY-NC-SA 4.0 (research, non-commercial use).

Model weights are not committed; download them as shown above.

## Agent guidance

[AGENTS.md](AGENTS.md) is the canonical coding-agent entry point. Detailed
procedures live in:

- [Bridge and Slicer control](agent/skills/slicer-agentkit-bridge/SKILL.md)
- [L1–L4 segmentation workflow](agent/skills/slicer-agentkit-usage/SKILL.md)

Medical data, model weights, screenshots, machine configuration, and evolution
memory remain local and are excluded from version control.

## License

Code is licensed under [Apache-2.0](LICENSE); see [NOTICE](NOTICE) for third-party
code. Model weights are licensed separately (the fine-tuned nnInteractive
weights are CC BY-NC-SA 4.0).
