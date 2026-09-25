# tools/ — verified Slicer recipes (under infra/)

Verified in-Slicer recipes for this repo only.

## Expansion path

```
1. Prove pattern in tools/<category>/<verb>-<noun>.py  (+ index.json)
2. Wrap as @ns.action in infra/bridge/slicer_use/actions/
   (docstring: Migrated from: infra/tools/…)
3. Coding agent calls: python3 infra/inject.py ns.action …
```

## Agent discovery

1. Read `index.json`
2. Filter by `category` / `tags`
3. Open only the matched script(s)

## Categories

| Folder | Contents |
|--------|----------|
| `scene/` | MRML scene / node listing |
| `volumes/` | Volume loading, inventory + metadata |
| `segmentation/` | Segment inventory, L2 island cleanup, L3 Voronoi trim |
| `visualization/` | Camera, opacity, screenshots |
| `automation/` | Launch / IPC helpers; generic `module.call` into module logic (optional) |
| `snippets/` | Short markdown patterns |

## Segmentation tools

| Tool | Bridge action | Purpose |
|------|---------------|---------|
| `list-segments.py` | `segmentation.list_segments` | Segment inventory |
| `segment-island-stats.py` | `segmentation.segment_island_stats` | L2 connected-component QC |
| `keep-n-islands.py` | `segmentation.keep_n_islands` | L2 keep-N cleanup |
| `voronoi-carve-segment.py` | `segmentation.voronoi_carve_segment` | L3 selected-point cell trim |
| `smooth-segment.py` | `segmentation.smooth_segment` | Gaussian smooth (`sigma_mm`, writes `*_smoothed`) |

For review PNGs, prefer
`visualization.capture_segment_review`: its allowlist isolates one target
segment and the requested markups, then restores prior scene state. Use generic
`visualization.capture_screenshot` only when the current scene visibility is
already intentional.

## Header template

```python
"""
Tool:        <filename>
Category:    <scene|volumes|segmentation|visualization|io|automation>
Tags:        <comma-separated>
Description: <one sentence>
Usage:       Run inside Slicer Python (or via Bridge @ns.action)
Version:     1.0
Verified:    YYYY-MM-DD  (Slicer X.Y.Z)
"""
```
