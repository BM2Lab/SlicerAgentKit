"""
vocabulary.py — VoxTell CANONICAL-vocabulary navigator (agent fetch-on-demand).

Region-first, canonical concepts only (not the ~13k synonym bank). Only the
~1k canonical labels carry a training ``count`` reliability signal.

  list_regions()
  list_concepts(region[, subregion])
  locate(term)

Data default: ``agent/config/voxtell_vocabulary.json`` (override ``VOXTELL_VOCAB_JSON``).
Stdlib only.

CLI:
  python agent/scripts/vocabulary.py --regions
  python agent/scripts/vocabulary.py --concepts Heart [--subregion Ventricles] [--min-count 50]
  python agent/scripts/vocabulary.py --locate atrium
"""
from __future__ import annotations

import argparse
import functools
import json
import os
from pathlib import Path

_CONFIG = Path(__file__).resolve().parents[1] / "config"
VOCAB_JSON = os.environ.get(
    "VOXTELL_VOCAB_JSON", str(_CONFIG / "voxtell_vocabulary.json")
)

TIERS = [(500, "heavy"), (50, "well"), (5, "thin"), (0, "anecdotal")]


def tier(count: int) -> str:
    return next(name for lo, name in TIERS if count >= lo)


@functools.lru_cache(maxsize=1)
def _vocab() -> dict:
    path = Path(VOCAB_JSON)
    if not path.is_file():
        raise FileNotFoundError(
            f"vocab missing: {path} (set VOXTELL_VOCAB_JSON or install agent/config/)"
        )
    return json.loads(path.read_text())


def list_regions() -> list[dict]:
    """Top-level anatomical regions, biggest training-mask counts first."""
    rs = [
        {
            "region": r["region"],
            "n_concepts": r["n_concepts"],
            "n_masks": r["n_masks_in_training"],
            "subregions": [s["subregion"] for s in r["subregions"]],
        }
        for r in _vocab()["regions"]
    ]
    return sorted(rs, key=lambda x: -x["n_masks"])


def list_concepts(
    region: str, subregion: str | None = None, min_count: int = 0
) -> list[dict]:
    """Canonical concepts in ``region``, count DESC. Each: label/count/tier/subregion."""
    reg = next(
        (r for r in _vocab()["regions"] if r["region"].lower() == region.lower()),
        None,
    )
    if reg is None:
        raise KeyError(
            f"no region {region!r}; have {[r['region'] for r in _vocab()['regions']]}"
        )
    out = []
    for s in reg["subregions"]:
        if subregion and s["subregion"].lower() != subregion.lower():
            continue
        for st in s["structures"]:
            if st["count"] >= min_count:
                out.append(
                    {
                        "label": st["label"],
                        "count": st["count"],
                        "tier": tier(st["count"]),
                        "subregion": s["subregion"],
                    }
                )
    return sorted(out, key=lambda x: -x["count"])


def locate(term: str) -> list[dict]:
    """Every (region, subregion, label, count) whose label contains ``term``."""
    t = term.lower().strip()
    out = []
    for r in _vocab()["regions"]:
        for s in r["subregions"]:
            for st in s["structures"]:
                if t in st["label"].lower():
                    out.append(
                        {
                            "region": r["region"],
                            "subregion": s["subregion"],
                            "label": st["label"],
                            "count": st["count"],
                        }
                    )
    return sorted(out, key=lambda x: -x["count"])


def _main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--regions", action="store_true")
    g.add_argument("--concepts", metavar="REGION")
    g.add_argument("--locate", metavar="TERM")
    ap.add_argument("--subregion", default=None)
    ap.add_argument("--min-count", type=int, default=0)
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    a = ap.parse_args()
    if a.regions:
        rows = list_regions()
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                print(
                    f"  {r['region']:22s} concepts={r['n_concepts']:4d}  "
                    f"masks={r['n_masks']:>8d}  "
                    f"subregions: {', '.join(r['subregions'])}"
                )
    elif a.concepts:
        rows = list_concepts(a.concepts, a.subregion, a.min_count)
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            for c in rows:
                print(
                    f"  {c['count']:>6d} [{c['tier']:>9s}] "
                    f"{c['subregion']:24s} {c['label']}"
                )
    elif a.locate:
        rows = locate(a.locate)
        if a.json:
            print(json.dumps(rows, indent=2))
        else:
            for h in rows:
                print(
                    f"  {h['count']:>6d}  [{h['region']} / {h['subregion']}] "
                    f"{h['label']}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
