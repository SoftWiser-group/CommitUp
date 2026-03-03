from __future__ import annotations
import json
from collections import defaultdict
from pathlib import Path
import pydot

def dot_to_callmap(dot_path: str | Path) -> dict[str, list[str]]:
    dot_text = Path(dot_path).read_text(encoding="utf-8", errors="ignore")
    graphs = pydot.graph_from_dot_data(dot_text)
    if not graphs:
        raise ValueError("No graphs parsed from dot file. File may be invalid DOT.")

    callmap: dict[str, set[str]] = defaultdict(set)
    for g in graphs:
        id2label: dict[str, str] = {}
        for n in g.get_nodes():
            node_id = n.get_name().strip('"')
            if node_id in {"node", "edge", "graph"}:
                continue
            label = n.get("label")
            label = label.strip('"') if label else node_id
            id2label[node_id] = label
            callmap.setdefault(label, set())

        for e in g.get_edges():
            src_id = e.get_source().strip('"')
            dst_id = e.get_destination().strip('"')
            src = id2label.get(src_id, src_id)
            dst = id2label.get(dst_id, dst_id)
            callmap[src].add(dst)

    return {caller: sorted(list(callees)) for caller, callees in callmap.items()}