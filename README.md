# SlicerSegAgent

SlicerSegAgent lets a LLM agent control the local 3D Slicer GUI for
text-guided medical-image segmentation, quality control, trimming, and
undersegmentation refinement.

## Get started with a coding agent

Clone the repository, expose its directory or `AGENTS.md` entry point to your
coding agent, and describe the task clearly. For example:

> Use SlicerSegAgent for my segmentation task. Start with
> [AGENTS.md](AGENTS.md), configure the local environment, and ask me for paths
> you cannot determine.

The agent will use `.env.local` for machine-specific settings, locate or ask for
your 3D Slicer executable, prepare the model environment when needed, and launch
Slicer with its Bridge.

## Requirements

- A local 3D Slicer installation with GUI access.
- Python 3.12 for the external model environment.
- Local VoxTell and nnInteractive model weights for the complete pipeline.

Model weights are not committed. The fine-tuned nnInteractive checkpoint is not
yet published, so new users must defer that stage until a download location is
provided or supply a compatible local checkpoint.

## Agent guidance

[AGENTS.md](AGENTS.md) is the canonical coding-agent entry point. Detailed
procedures live in:

- [Bridge and Slicer control](agent/skills/slicersegagent-bridge/SKILL.md)
- [L1–L4 segmentation workflow](agent/skills/slicersegagent-usage/SKILL.md)

Medical data, model weights, screenshots, machine configuration, and evolution
memory remain local and are excluded from version control.
