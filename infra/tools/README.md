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
| `volumes/` | Volume inventory + metadata |
| `segmentation/` | Segment inventory |
| `visualization/` | Camera, opacity, screenshots |
| `automation/` | Launch / IPC helpers (optional) |
| `snippets/` | Short markdown patterns |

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
