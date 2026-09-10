# SlicerSegAgent

3D Slicer module that merges the **L1–L4 agent spine** for real interactive
segmentation use. Sibling of `Agentic3DSlicer` (eval + Bridge tooling); this
repo is the product module surface.

**Remote (intended):** `git@github.com:BM2Lab/SlicerSegAgent.git`  
**Local nest:** lives under `Agentic3DSlicer/SlicerSegAgent/` and is
**gitignored** by the parent repo (same pattern as `evaluation/`).

## Design choices

1. **Coding-agent drivable** — Cursor / Codex / Claude Code drive the module
   through a stable CLI/API surface (not only GUI clicks). Prefer scriptable
   entrypoints, machine-readable status, and thin seams over Slicer MRML.
2. **Isolated git history** — develop here; sync to org `BM2Lab`. Do not commit
   this tree into `BM2Lab/Agentic3DSlicer`.
3. **Co-evolve with agent_dev** — prompts and mechanisms in
   `evaluation/domain/agent_dev/agents/` (L1–L4) will change with the module.
   Resume map: `../evaluation/domain/agent_dev/agents/AGENTS.md`.
4. **Gradual fork of Bridge / tools** — existing outer-agent ↔ Slicer work in
   parent `tools/`, `modules/Bridge/`, and other non-`evaluation/` folders will
   be discussed and copied/adapted here over time (not bulk-moved on day one).

## Product spine (target)

```
query (L1) → premise triage / keep-N (L2) → overseg Voronoi trim (L3)
  → nnI gate keep|run_nni (L4) → optional nnInteractive refine
```

Details, stamps, and eval numbers: see sibling `AGENTS.md` (path above).

## Layout (starter)

```
SlicerSegAgent/
├── README.md          ← this file
├── AGENTS.md          ← module-facing agent notes (co-evolve)
├── .gitignore
└── (module / scripts land here)
```

## Sync to BM2Lab

```bash
cd SlicerSegAgent
git remote add origin git@github.com:BM2Lab/SlicerSegAgent.git   # once
git push -u origin main
```

Create the empty GitHub repo under **BM2Lab** if it does not exist yet
(`gh repo create BM2Lab/SlicerSegAgent --private --source=. --remote=origin --push`).
