"""
tree_search.py — count-aware ontology expand for term → canonical concepts.

Given a query that matches a node in ``voxtell_vocabulary_tree.json``, expand
bottom-up: skip pathology; if sum(child covers) > node.count → EXPAND else KEEP.
See ``tree_search.md``.

Data default: ``agent/config/voxtell_vocabulary_tree.json`` (``VOXTELL_TREE_JSON``).
Stdlib only.

CLI:
  python agent/scripts/tree_search.py heart
  python agent/scripts/tree_search.py "left atrium" --trace
  python agent/scripts/tree_search.py --self-test
"""
from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

_CONFIG = Path(__file__).resolve().parents[1] / "config"
TREE_JSON = Path(
    os.environ.get("VOXTELL_TREE_JSON", str(_CONFIG / "voxtell_vocabulary_tree.json"))
)


@dataclass
class Node:
    label: str
    count: int
    labels: list[str] = field(default_factory=list)
    children: list[str] = field(default_factory=list)
    synonyms: list[str] = field(default_factory=list)


@dataclass
class TreeIndex:
    nodes: dict[str, Node]
    syn_to_canon: dict[str, str]


def is_pathology(node: Node) -> bool:
    return "pathology" in (node.labels or [])


def load_tree_roots(path: Path) -> list[dict]:
    data = json.loads(path.read_text())
    if isinstance(data, dict) and isinstance(data.get("tree"), dict):
        data = data["tree"]
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "trees" in data:
        return data["trees"]
    if isinstance(data, dict) and "regions" in data:
        return data["regions"]
    return [data]


def build_index(roots: list[dict]) -> TreeIndex:
    """Flatten nested tree → label index. Duplicate labels merge children."""
    index: dict[str, Node] = {}

    def upsert(label: str, count: int | None, labels: list | None) -> Node:
        if label not in index:
            index[label] = Node(
                label=label, count=int(count or 0), labels=list(labels or [])
            )
        else:
            n = index[label]
            if labels and (not n.labels or len(labels) > len(n.labels)):
                n.labels = list(labels)
            if count is not None and int(count) > n.count:
                n.count = int(count)
        return index[label]

    def walk(raw: dict) -> str | None:
        label = raw.get("label") or raw.get("canonical_label") or raw.get("region")
        if not label:
            return None
        node = upsert(label, raw.get("count"), raw.get("labels"))
        for syn in raw.get("synonyms") or []:
            if isinstance(syn, dict) and syn.get("label"):
                syn_lab = syn["label"]
                upsert(syn_lab, syn.get("count"), ["synonym"])
                if syn_lab not in node.synonyms:
                    node.synonyms.append(syn_lab)
            elif isinstance(syn, str) and syn not in node.synonyms:
                node.synonyms.append(syn)
        for ch in raw.get("children") or []:
            child_lab = walk(ch)
            if child_lab and child_lab not in node.children:
                node.children.append(child_lab)
        return label

    for root in roots:
        walk(root)

    syn_to_canon: dict[str, str] = {}
    for lab, node in index.items():
        for s in node.synonyms:
            syn_to_canon[s] = lab
    return TreeIndex(nodes=index, syn_to_canon=syn_to_canon)


def resolve_term(ti: TreeIndex, term: str) -> str | None:
    t = term.strip().lower()
    for lab in ti.nodes:
        if lab.lower() == t:
            if lab in ti.syn_to_canon:
                return ti.syn_to_canon[lab]
            return lab
    for syn, canon in ti.syn_to_canon.items():
        if syn.lower() == t:
            return canon
    return None


def nonpath_children(ti: TreeIndex, label: str) -> list[str]:
    node = ti.nodes[label]
    out, seen = [], set()
    for c in node.children:
        if c in seen:
            continue
        seen.add(c)
        ch = ti.nodes.get(c)
        if ch is None or is_pathology(ch):
            continue
        if ch.labels == ["synonym"]:
            continue
        out.append(c)
    return out


@dataclass
class ExpandStep:
    node: str
    count: int
    child_sum: int
    decision: str
    children: list[str]


@dataclass
class _NodeDecision:
    cover: int
    emit: list[str]
    steps: list[ExpandStep]


def expand(
    ti: TreeIndex,
    label: str,
    _stack: frozenset[str] | None = None,
    _memo: dict[str, _NodeDecision] | None = None,
) -> tuple[list[str], list[ExpandStep]]:
    """Bottom-up effective-coverage expand. Returns (emit labels, decision trace)."""
    if label not in ti.nodes:
        return [], []
    memo = _memo if _memo is not None else {}
    if label in memo:
        d = memo[label]
        return list(d.emit), list(d.steps)

    stack = _stack or frozenset()
    if label in stack:
        return [], []

    node = ti.nodes[label]
    if is_pathology(node):
        empty = _NodeDecision(0, [], [])
        memo[label] = empty
        return [], []

    kids = nonpath_children(ti, label)
    next_stack = stack | {label}

    if not kids:
        step = ExpandStep(label, node.count, 0, "keep", [])
        dec = _NodeDecision(node.count, [label], [step])
        memo[label] = dec
        return list(dec.emit), list(dec.steps)

    child_covers: list[int] = []
    child_emits: list[list[str]] = []
    child_steps: list[ExpandStep] = []
    for c in kids:
        sub_emit, sub_steps = expand(ti, c, next_stack, memo)
        child_steps.extend(sub_steps)
        if c in memo:
            child_covers.append(memo[c].cover)
            child_emits.append(memo[c].emit)
        else:
            child_covers.append(0)
            child_emits.append(sub_emit)

    expand_cover = sum(child_covers)
    if expand_cover > node.count:
        seen: set[str] = set()
        results: list[str] = []
        for em in child_emits:
            for s in em:
                if s not in seen:
                    seen.add(s)
                    results.append(s)
        step = ExpandStep(label, node.count, expand_cover, "expand", list(kids))
        steps = child_steps + [step]
        dec = _NodeDecision(expand_cover, results, steps)
    else:
        step = ExpandStep(label, node.count, expand_cover, "keep", list(kids))
        dec = _NodeDecision(node.count, [label], [step])

    memo[label] = dec
    return list(dec.emit), list(dec.steps)


def search(ti: TreeIndex, term: str) -> dict:
    canon = resolve_term(ti, term)
    if canon is None:
        return {
            "query": term,
            "matched": None,
            "concepts": [],
            "trace": [],
            "error": f"no node matched {term!r}",
        }
    concepts, trace = expand(ti, canon)
    return {
        "query": term,
        "matched": canon,
        "matched_count": ti.nodes[canon].count,
        "n_concepts": len(concepts),
        "concepts": [
            {
                "label": c,
                "count": ti.nodes[c].count,
                "labels": ti.nodes[c].labels,
            }
            for c in concepts
        ],
        "trace": [
            {
                "node": s.node,
                "count": s.count,
                "child_sum": s.child_sum,
                "decision": s.decision,
                "children": s.children,
            }
            for s in trace
        ],
    }


def load_index(tree: Path | None = None) -> TreeIndex:
    path = Path(tree) if tree else TREE_JSON
    if not path.is_file():
        raise FileNotFoundError(
            f"tree missing: {path} (set VOXTELL_TREE_JSON or install agent/config/)"
        )
    return build_index(load_tree_roots(path))


def self_test(ti: TreeIndex) -> None:
    r = search(ti, "heart")
    labels = {c["label"] for c in r["concepts"]}
    assert r["matched"] == "heart", r
    assert "left ventricle" not in labels, labels
    assert "left ventricular cavity" in labels and "left ventricle wall" in labels, labels
    assert "right ventricle" in labels, labels
    assert "right ventricular cavity" not in labels, labels
    assert "myocardial infarction" not in labels, labels
    assert "left atrial scars" not in labels, labels
    assert sum(1 for c in r["concepts"] if c["label"] == "left ventricular myocardium") <= 1

    r2 = search(ti, "left ventricle")
    l2 = {c["label"] for c in r2["concepts"]}
    assert "left ventricular cavity" in l2 and "left ventricle wall" in l2, l2
    assert "left ventricle" not in l2, l2

    r3 = search(ti, "pulmonary arterial tree")
    assert r3["matched"] == "pulmonary artery tree", r3

    print("self-test OK")
    print(f"  heart → {len(r['concepts'])} concepts: {sorted(labels)}")
    print(f"  left ventricle → {sorted(l2)}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("term", nargs="?", default=None, help="anatomy term (e.g. heart)")
    ap.add_argument("--tree", type=Path, default=TREE_JSON)
    ap.add_argument("--json", action="store_true", help="print full JSON result")
    ap.add_argument("--trace", action="store_true", help="print expand/keep decisions")
    ap.add_argument("--self-test", action="store_true", help="Heart-region assertions")
    args = ap.parse_args()

    ti = load_index(args.tree)

    if args.self_test or args.term is None:
        self_test(ti)
        if args.term is None:
            args.term = "heart"

    if args.term:
        result = search(ti, args.term)
        if result.get("error"):
            print(result["error"])
            return 1
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(
                f"query={result['query']!r}  matched={result['matched']!r}  "
                f"count={result['matched_count']}  → {result['n_concepts']} concepts\n"
            )
            for c in result["concepts"]:
                print(f"  {c['count']:>6d}  {c['label']}")
            if args.trace:
                print("\ntrace:")
                for s in result["trace"]:
                    print(
                        f"  {s['decision']:6s}  {s['node']!r}  "
                        f"count={s['count']}  child_sum={s['child_sum']}  "
                        f"kids={s['children']}"
                    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
