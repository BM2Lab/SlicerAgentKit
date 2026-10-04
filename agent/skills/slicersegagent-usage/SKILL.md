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

## User-facing conversation

Keep L1–L4 terminology internal. After setup, describe the module by its
capabilities and ask for the clinical target:

> I can create an anatomy segmentation, remove disconnected false positives,
> trim unwanted portions, and repair small holes or missing parts. What anatomy
> would you like to segment?

After initial segmentation and island QC, offer optional assistance without
running it proactively:

> The segmentation is ready and disconnected debris has been removed. If it
> still contains unwanted tissue, I can help trim it; you can describe the
> region anatomically, or I can place numbered points for you to select. I can
> also help repair small holes or missing portions.

Do not volunteer anatomy-specific examples or possible defects unless they are
supported by the user's request, vocabulary context, or reviewed image.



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

Load the volume through the Bridge and record the returned `id` for later
steps (the user may also load it via **File → Add Data**):

```bash
python3 infra/inject.py volume.load_volume path=/path/to/image.nii.gz
```

Optional: `name=<display name>`, `show=False` (skip showing it in slice views).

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
python3 infra/inject.py visualization.capture_segment_review \
  output_path="$OUT" \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  segment_opacity_3d=0.3
```

The atomic review action temporarily hides every non-target segment, markup,
custom point label, model, volume rendering, and other display object. It
captures the target on white and restores the prior scene by default. The agent
must open and visually inspect `$OUT`, not merely check that the file exists.
Compare detached components in the PNG with `text`,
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


After cleanup, repeat `capture_segment_review` to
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
python3 infra/inject.py visualization.capture_segment_review \
  output_path="$REPO/cache/agent_view/l3_left_atrium_v0.png" \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  'markups_ids=["vtkMRMLMarkupsFiducialNode1"]' \
  restore_scene=False
```

Use only the `markups_id` returned by the current sampling round. The allowlist
hides point clouds and labels from L4 or earlier trim attempts. Keeping
`restore_scene=False` leaves this same clean view in Slicer for user inspection.

Start with 20 points. The agent may increase `n_points` when a small requested
region lacks a nearby point: denser sampling produces finer Voronoi cells but
also increases label clustering. If IDs overlap, zoom the live view, capture
additional angles, reduce `label_height_mm`, or resample with fewer points.
Changing `label_height_mm` affects only display size; `n_points` controls trim
granularity.

The sampling result also carries a `text` table of the points' Voronoi cells (the exact cells a
carve removes): local radius (thickness), cell volume, adjacent IDs, degree (1 = tip, 2 = along a
tube, ≥3 = branching cell) and hops from the thickest cell. Read it alongside the picture: on a
vessel, the stem is the thick, low-hop chain; branches get thinner and end in degree-1 tips. Use the
numbers to resolve labels that overlap in the image instead of guessing.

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
the user-named region in multiple views. Present the proposed IDs and reasoning,
then ask the user to confirm or revise them in the live Slicer view. Keep
uncertain points; do not perform a semantic carve without ID confirmation.
When the request itself already names the part to keep or remove in anatomical terms (e.g. "trim the
vessel to its trunk"), the agent may carve without a confirmation round; report the IDs and why.

> Based on the requested region and the rotated views, I have a proposed set of
> point IDs to remove. Please confirm those labels in the Slicer window or send
> your corrected list.

After either mode selects the IDs, remove their direct Voronoi cells. By default
this creates `left atrium_trimmed` and leaves the source segment unchanged:

```bash
python3 infra/inject.py segmentation.voronoi_carve_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  markups_id=vtkMRMLMarkupsFiducialNode1 \
  'remove_point_ids=[3,7]' \
  output_segment_name='left atrium_trimmed' \
  overwrite=False
```

#### Reject and retry a trim

Treat every trim as a candidate and keep the source segment unchanged. If the
user rejects a result, do not rely on Segment Editor undo and do not resample
the rejected candidate. Hide it, sample the original source again—using more
points when finer cells are needed—and create another version:

```bash
python3 infra/inject.py visualization.set_segment_visibility \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium_trimmed' visible=False
python3 infra/inject.py backend.sample_segment_points \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  n_points=30 \
  markups_name='pts_left_atrium_attempt2'
python3 infra/inject.py segmentation.voronoi_carve_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  markups_id=vtkMRMLMarkupsFiducialNode2 \
  'remove_point_ids=[4,9]' \
  output_segment_name='left atrium_trimmed' \
  overwrite=False
```

With `overwrite=False`, an existing output is preserved and the new candidate
receives a suffix such as `left atrium_trimmed_2`. Render that candidate and
ask the user to accept it or request another attempt. Use
`capture_segment_review` without `markups_ids` for the result image so all point
clouds are hidden. Point IDs belong only to their sampling attempt; replace the
illustrative IDs above and always use the newly returned `markups_id`.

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
  markups_id=vtkMRMLMarkupsFiducialNode2 \
  output_segment_name='left atrium_trimmed_refined' \
  overwrite=False
```

If the refined mask drops real anatomy present in the source, combine them
(inputs stay unchanged; returns voxels unique to each input):

```bash
python3 infra/inject.py segmentation.union_segments \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  'segment_names=["left atrium_trimmed","left atrium_trimmed_refined"]' \
  output_segment_name='left atrium_union' \
  overwrite=False
```

Skip the union when the refined mask already covers the target: it re-adds the
source's rough or erroneous voxels.

Keep refinement non-destructive as well. If the user rejects it, hide the
`*_refined` candidate and return to the accepted source or trimmed segment;
do not depend on Slicer's Segment Editor undo stack for Bridge writes.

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
- **Candidate history:** keep source, carve attempts, and nnInteractive outputs
  as separate segments with `overwrite=False`. Retry trims from the unchanged
  source; Bridge writes are not guaranteed to enter Segment Editor's undo stack.
- **Resample after trim:** L3 labels include points selected for removal. Generate
  a fresh positive cloud on the trimmed segment before L4 nnInteractive.
- **Shared sampler:** L3 action and L4 nnI both consume
  `backends.common.fps_lloyd`; do not fork the algorithm.
- **Marker sizing:** sampled spheres use absolute world-space diameter. By
  default their combined nominal sphere volume is 1% of segment volume,
  divided across `n_points` and clamped to 2–15 mm diameter. Numeric IDs are
  camera-facing world-space text, so labels scale with the spheres during zoom
  instead of remaining fixed in screen pixels. Those IDs follow the markups
  node's visibility (Data-panel eye and per-point visibility).
- **Local evolution memory:** at the start of a task, read any notes under
  `agent/memory/`. During work, append confirmed bugs and fixes to `bugs.md`,
  explicit user preferences to `preferences.md`, and reusable workflow patterns
  to `patterns.md`, creating them when needed. Keep entries concise and record
  date, context, evidence, and the resulting guidance; do not generalize from
  one uncertain observation or store patient data or secrets. The entire
  `agent/memory/` directory is local and gitignored.
