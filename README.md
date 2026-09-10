# SlicerSegAgent

3D Slicer module that merges the **L1–L4 agent spine** for real interactive
segmentation use. Sibling of `Agentic3DSlicer` (eval + Bridge tooling); this
repo is the product module surface.

**Remote (intended):** `git@github.com:BM2Lab/SlicerSegAgent.git`  
**Local nest:** under `Agentic3DSlicer/SlicerSegAgent/` — **gitignored** by parent.

## Design choices

1. **Coding-agent drivable** — Cursor / Codex / Claude Code drive via CLI/API.
2. **Isolated git** — sync to `BM2Lab/SlicerSegAgent`; not committed into parent.
3. **Co-evolve with agent_dev** — see sibling
   `../evaluation/domain/agent_dev/agents/AGENTS.md`.
4. **Gradual Bridge / tools fork** — start from parent `modules/Bridge` +
   `tools/`; land under `infra/`.

## Product spine (target)

```
query (L1) → premise triage / keep-N (L2) → overseg Voronoi trim (L3)
  → nnI gate keep|run_nni (L4) → optional nnInteractive refine
```

## Layout

```
SlicerSegAgent/
├── infra/           # start / attach / socket Bridge seam
├── agent/           # L1–L4 orchestration scripts
├── prompts/         # versioned layer prompts (l1–l4)
├── skills/          # Cursor/Claude skills for this repo
├── cache/           # agent-readable PNGs (contents gitignored)
├── backends/        # Voxtell + nnInteractive adapters
├── module/          # ScriptedLoadableModule (user-opened Connect)
└── sandbox/         # probes only
```

Env: `SLICERSEG_CACHE` overrides default `cache/`.

Early stage — folders will churn; keep flat and rename by purpose.

## Sync to BM2Lab

```bash
cd SlicerSegAgent
git push -u origin main   # remote already set to BM2Lab/SlicerSegAgent
```

Create the empty GitHub repo under **BM2Lab** if missing:
`gh repo create BM2Lab/SlicerSegAgent --private --source=. --remote=origin --push`
