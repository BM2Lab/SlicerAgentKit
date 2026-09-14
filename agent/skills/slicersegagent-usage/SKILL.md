---
name: slicersegagent-usage
description: >
  End-to-end coding-agent usage for SlicerSegAgent: layer L1–L4 workflow
  instructions and a reference command trajectory (Slicer → vocabulary →
  Voxtell → islands → sample/Voronoi trim → resample → nnI). Use when running
  or extending the agent pipeline, writing trajectories, or migrating steps
  from agent_dev.
---

# SlicerSegAgent — usage (L1–L4 + reference trajectory)

Repo root: `SlicerSegAgent/`. Companion Bridge skill:
[`../slicersegagent-bridge/SKILL.md`](../slicersegagent-bridge/SKILL.md).

Machine paths come from `.env.local` (see `env.local.example`): `SLICER_BIN`,
`DISPLAY`, `MODEL_PYTHON`, `VOXTELL_MODEL`, `NNI_MODEL_DIR`.

## Layers L1–L4 and context

SlicerSegAgent provides a four-layer workflow for LLM-assisted medical-image
segmentation. It resolves the user's anatomy against the VoxTell vocabulary,
generates an initial text-prompted mask, performs connected-component quality
control, and optionally applies query-directed trimming or localized
undersegmentation repair.

| Layer | Purpose | Availability |
|-------|---------|--------------|
| L1 | Match the query to the VoxTell vocabulary and decompose group anatomy into atomic concepts | live (`tree_search.py`) |
| L2 | Inspect island statistics and retain the anatomically valid connected components of each premise | live (`segmentation.*`) |
| L3 | Sample FPS+Lloyd points and remove selected Voronoi cells from oversegmented regions | live (`backend.sample_segment_points` + `segmentation.voronoi_carve_segment`) |
| L4 | Use fine-tuned nnInteractive to repair localized undersegmentation, such as holes or small missing portions | live (`backend.nni_refine_segment`) |



## Reference trajectory

Coding-agent command sequence that can be used in each stage. IDs (`vtkMRML…`) come from each step’s `✓` JSON — re-list with `volume.list_volumes` /
`segmentation.list_segmentation_nodes` if needed. Insert new steps here as
more of `agent_dev` is migrated.

### 0. Start Slicer

Start GUI Slicer through the project launcher. Never use `--no-main-window`.

```bash
cd /path/to/SlicerSegAgent
python3 infra/start_slicer.py
```

Optionally inspect loaded volumes:

```bash
python3 infra/inject.py volume.list_volumes
```

### 1. Vocabulary matching and decomposition

VoxTell has top-level regions: Chest, Brain, Spine, Head and Neck, Abdomen,
Extremities, Musculoskeletal, Pelvis, Heart, Vascular, General Pathology.
For every user query, search the most likely high-level subtree first:

```bash
python3 agent/scripts/tree_search.py "<region-or-anatomy>" --json
```

Use the best matching vocabulary entry. Search another linked region if
concepts are missing. Do not invent labels: copy canonical labels verbatim.
Decompose group, whole, or complement requests into individual anatomies in
the vocabulary tree.

### 2. Load a volume

Load the volume through Slicer’s **File → Add Data** interface. A Bridge load
action has not yet been migrated.

### 3. Generate the VoxTell premise

Run the `MODEL_PYTHON` worker with the local `VOXTELL_MODEL`. Record the
returned `seg_node_id`.

```bash
python3 infra/inject.py backend.voxtell_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  'prompts=["left atrium"]'
```

### 4. L2 island QC

Request island statistics:

```bash
python3 infra/inject.py segmentation.segment_island_stats \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium'
```

Render the same segment from its PCA view and capture the image under the
gitignored agent cache:

```bash
REPO=$(pwd)
OUT="$REPO/cache/agent_view/l2_left_atrium_before.png"
mkdir -p "$REPO/cache/agent_view"
python3 infra/inject.py visualization.set_layout layout=3d_only
python3 infra/inject.py visualization.set_pca_view \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  segment_opacity_3d=0.3 \
  hide_other_segments=True \
  white_background=True
python3 infra/inject.py system.wait_seconds seconds=0.3
python3 infra/inject.py visualization.capture_screenshot \
  output_path="$OUT" view=3d
```

`hide_other_segments=True` makes the PNG target-only even when the segmentation
node contains several anatomies. Set it to `False` only when anatomical context
from the other segments is intentionally required. `white_background=True`
removes the default blue gradient for a clean review image. The agent must open and
visually inspect `$OUT`, not merely check that the file exists. Compare detached
components in the PNG with `text`,
`stats.n_islands`, and `stats.n_significant`; decide how many components are
anatomically valid. If unwanted components exist, retain that many largest
islands:

```bash
python3 infra/inject.py segmentation.keep_n_islands \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  keep_n=N
```
Prefer N=1 when the named anatomy is a single connected object and extra islands are false-positive debris.

Prefer N=2 when either:
  - the named anatomy is paired / bilateral (two legitimate
    bodies such as lungs, basal ganglia, kidneys), or
  - one object is split into two by the image field of view
    (a vessel like aorta or organ that enters and leaves the volume, or
    is cropped at the image bounds).

Choose N>2 only if the anatomy plus QC clearly show more than
two legitimate bodies. Do not keep debris “just in case”.


After cleanup, repeat `set_pca_view` and `capture_screenshot` to
`cache/agent_view/l2_left_atrium_after.png`, then inspect the new PNG to
confirm that valid anatomy was retained and unwanted islands were removed.

### 5. L3 point-guided Voronoi trimming

Sample labeled FPS+Lloyd points on the cleaned premise. Record the returned
`markups_id`, frame the target-only segment, and capture the initial PCA view.

```bash
REPO=$(pwd)
mkdir -p "$REPO/cache/agent_view"
python3 infra/inject.py backend.sample_segment_points \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  n_points=20
python3 infra/inject.py visualization.set_pca_view \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  hide_other_segments=True \
  white_background=True
python3 infra/inject.py visualization.capture_screenshot \
  output_path="$REPO/cache/agent_view/l3_left_atrium_v0.png" view=3d
```

Choose one of two ID-selection modes:

#### Major mode: user-selected point IDs

The agent must inspect `l3_left_atrium_v0.png` and verify that the mask, sampled
spheres, and their point IDs are rendered clearly. Then ask the user to eyeball
the live Slicer 3D window and return the IDs covering regions to remove. Do not
carve until the user supplies the IDs.

#### Semantic mode: agent-inferred point IDs

Ask the user which semantic part of the segment should be removed. The user
describes anatomy or location; they do not need to identify point numbers.
In addition to the existing v0 PCA image, capture three cumulative 60-degree
azimuth rotations, reproducing the L3 four-view pattern at 0°, 60°, 120°, and
180°:

```bash
for AZ in 60 120 180; do
  python3 infra/inject.py visualization.rotate_3d_view \
    axis=azimuth degrees=60
  python3 infra/inject.py system.wait_seconds seconds=0.3
  python3 infra/inject.py visualization.capture_screenshot \
    output_path="$REPO/cache/agent_view/l3_left_atrium_v${AZ}.png" view=3d
done
```

The agent must inspect all four PNGs and cross-reference the stable labels
across angles before deducing IDs. Remove a point only when it clearly lies on
the user-named region in multiple views. Keep uncertain points and ask the user
when the semantic-to-ID mapping remains ambiguous.

After either mode selects the IDs, remove their direct Voronoi cells. By default
this creates `left atrium_trimmed` and leaves the source segment unchanged:

```bash
python3 infra/inject.py segmentation.voronoi_carve_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  markups_id=vtkMRMLMarkupsFiducialNode1 \
  'remove_point_ids=[3,7]'
```

### 6. L4 fill undersegmentation with fine-tuned nnInteractive

Use the fine-tuned nnInteractive model to repair localized undersegmentation,
such as holes or small missing portions of otherwise established anatomy. It is
not intended to infer a large absent structure without adequate positive
evidence. First generate a fresh FPS+Lloyd point cloud from the retained mask
and record its `markups_id`. If L3 was skipped, sample the current source
segment instead of a `*_trimmed` segment and use that same name for refinement.

```bash
python3 infra/inject.py backend.sample_segment_points \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium_trimmed'
```

The sampled points are converted into a positive 3D scribble cloud. Rather than
copying the trimmed mask, nnInteractive combines these foreground interactions
with image features to predict the complete object. Our corrupt-cloud
fine-tuning teaches the model to reconstruct the intended anatomy from sparse,
imperfect positive evidence, allowing it to fill plausible undersegmented
regions while remaining anchored by points sampled from the current mask.

Run the one-shot refinement using `MODEL_PYTHON` and the local `NNI_MODEL_DIR`:

```bash
python3 infra/inject.py backend.nni_refine_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium_trimmed' \
  markups_id=vtkMRMLMarkupsFiducialNode2
```

### Trajectory notes

L2 quality control is expected for every atomic premise produced through L1:
run it after VoxTell creates the corresponding mask. L3 and L4 are
query-directed optional operations. Do not invoke trimming or undersegmentation
repair proactively when the user has not requested or indicated either need.

- **Warm Bridge:** keep one Slicer session; do not restart between Voxtell and nnI unless the socket died.
- **GPU exclusivity:** Voxtell and nnI must not hold VRAM at once (workers load/unload per call).
- **Vocab before Voxtell:** use `vocabulary.py` / `tree_search.py` to choose canonical prompts (e.g. `left atrium`).
- **Islands / keep-N:** explicit L2 Bridge actions (`segmentation.segment_island_stats`,
  `segmentation.keep_n_islands`); default connectivity **26**. Stats `text` is for the agent.
- **L3 carve:** direct nearest-center Voronoi in RAS, matching agent_dev product
  logic. IDs come either from the user in major mode or from the agent's
  four-view semantic inference.
- **Resample after trim:** L3 labels include points selected for removal. Generate
  a fresh positive cloud on the trimmed segment before L4 nnInteractive.
- **Shared sampler:** L3 action and L4 nnI both consume
  `backends.common.fps_lloyd`; do not fork the algorithm.
- **Marker sizing:** sampled spheres use absolute world-space diameter. By
  default their combined nominal sphere volume is 1% of segment volume,
  divided across `n_points` and clamped to 2–15 mm diameter.
- **Local evolution memory:** at the start of a task, read any notes under
  `agent/memory/`. During work, append confirmed bugs and fixes to `bugs.md`,
  explicit user preferences to `preferences.md`, and reusable workflow patterns
  to `patterns.md`, creating them when needed. Keep entries concise and record
  date, context, evidence, and the resulting guidance; do not generalize from
  one uncertain observation or store patient data or secrets. The entire
  `agent/memory/` directory is local and gitignored.
