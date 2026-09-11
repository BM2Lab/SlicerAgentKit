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

## Layers L1–L4

*(Placeholder — fill as prompts / gates migrate from `agent_dev`.)*

| Layer | Intent (draft) | Status |
|-------|----------------|--------|
| L1 | Decompose / vocab → Voxtell premise prompts | TODO |
| L2 | Island stats + keep-N CCs on premise | live (`segmentation.*`) |
| L3 | FPS+Lloyd labels → selected-cell Voronoi trim | live (`backend.sample_segment_points` + `segmentation.voronoi_carve_segment`) |
| L4 | nnInteractive refine gate | TODO |

Do not invent layer behavior here until the corresponding prompts and tools
are migrated. Prefer extending the **Reference trajectory** below as each
step lands.

## Reference trajectory

Coding-agent command sequence used so far. IDs (`vtkMRML…`) come from each
step’s `✓` JSON — re-list with `volume.list_volumes` /
`segmentation.list_segmentation_nodes` if needed. Insert new steps here as
more of `agent_dev` is migrated.

```bash
cd /path/to/SlicerSegAgent

# --- 0. Start GUI Slicer (loads .env.local) ---
# Never --no-main-window. Prefer start_slicer over inventing launch flags.
python3 infra/start_slicer.py
# optional: python3 infra/inject.py volume.list_volumes

# --- 1. Vocabulary retrieve (stdlib; no Slicer / no GPU) ---
# Canonical list / locate:
python3 agent/scripts/vocabulary.py --regions
python3 agent/scripts/vocabulary.py --locate atrium
python3 agent/scripts/vocabulary.py --concepts Heart --min-count 50
# Ontology expand (count-aware keep/expand):
python3 agent/scripts/tree_search.py --self-test
python3 agent/scripts/tree_search.py "left atrium" --trace
python3 agent/scripts/tree_search.py heart --json

# --- 2. Human or agent: load a volume into the scene ---
# (GUI File→Add Data, or a future inject load action)

# --- 3. Voxtell premise (MODEL_PYTHON worker + local VOXTELL_MODEL) ---
python3 infra/inject.py backend.voxtell_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  'prompts=["left atrium"]'
# → note seg_node_id (e.g. vtkMRMLSegmentationNode1)

# --- 4. L2 islands QC (stats → agent; keep-N if needed) ---
python3 infra/inject.py segmentation.segment_island_stats \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium'
# → read text / stats.n_islands / n_significant; if extras, keep largest:
python3 infra/inject.py segmentation.keep_n_islands \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  keep_n=1

# --- 5. L3 sample: labeled points on the cleaned premise ---
python3 infra/inject.py backend.sample_segment_points \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  n_points=20
# → inspect the labeled points in agent views; choose overseg point IDs

# --- 6. L3 trim: remove the selected points' direct Voronoi cells ---
python3 infra/inject.py segmentation.voronoi_carve_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium' \
  markups_id=vtkMRMLMarkupsFiducialNode1 \
  'remove_point_ids=[3,7]'
# → creates `left atrium_trimmed` by default; source remains unchanged

# --- 7. L4 resample the trimmed mask for positive nnI interactions ---
python3 infra/inject.py backend.sample_segment_points \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium_trimmed'
# → note the new markups_id

# --- 8. nnInteractive refine (MODEL_PYTHON + local NNI_MODEL_DIR) ---
python3 infra/inject.py backend.nni_refine_segment \
  volume_id=vtkMRMLScalarVolumeNode1 \
  seg_node_id=vtkMRMLSegmentationNode1 \
  segment_name='left atrium_trimmed' \
  markups_id=vtkMRMLMarkupsFiducialNode2
```

### Trajectory notes

- **Warm Bridge:** keep one Slicer session; do not restart between Voxtell and nnI unless the socket died.
- **GPU exclusivity:** Voxtell and nnI must not hold VRAM at once (workers load/unload per call).
- **Vocab before Voxtell:** use `vocabulary.py` / `tree_search.py` to choose canonical prompts (e.g. `left atrium`), not free-text synonyms from the open label bank.
- **Islands / keep-N:** explicit L2 Bridge actions (`segmentation.segment_island_stats`,
  `segmentation.keep_n_islands`); default connectivity **26**. Stats `text` is for the agent.
- **L3 carve:** direct nearest-center Voronoi in RAS, matching agent_dev product
  logic. The agent supplies point IDs; there is no GT oracle in live Slicer.
- **Resample after trim:** L3 labels include points selected for removal. Generate
  a fresh positive cloud on the trimmed segment before L4 nnInteractive.
- **Shared sampler:** L3 action and L4 nnI both consume
  `backends.common.fps_lloyd`; do not fork the algorithm.
- **Marker sizing:** sampled spheres use absolute world-space diameter. By
  default their combined nominal sphere volume is 1% of segment volume,
  divided across `n_points` and clamped to 2–15 mm diameter.
- **More steps TBD:** set-ops, PCA capture, L3 visual gate — append here when ready.
