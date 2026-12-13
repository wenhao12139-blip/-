#!/usr/bin/env python3
"""Dependency-free structural validator for literature knowledge graph result.json.

Usage:
    python validate_result.py /path/to/result.json

Checks the structural contract (not scientific correctness):
  - valid JSON
  - required top-level fields (case_id, run, corpus, graph, queries)
  - run.status in enum
  - graph has nodes and edges
  - every node has node_id/canonical_label/entity_type and valid mentions
  - every edge has edge_id/source/target/relation/evidence with valid strength/status
  - edge endpoints reference existing node_id
  - alignment decisions use enum
  - at least 3 queries
Exit code 0 = passed; non-zero = failed with a list of problems.
"""
import json
import sys

ALLOWED = {
    "run.status": {"success", "partial", "unable", "refused"},
    "node.status": {"resolved", "ambiguous"},
    "mention.origin": {"stated", "transferred"},
    "edge.evidence_strength": {"direct", "inference"},
    "edge.status": {"supported", "conflict", "unresolved"},
    "alignment.decision": {"merged", "kept_separate", "ambiguous"},
}

RELATION_VOCAB = {
    "uses", "compares", "outperforms", "supports", "contradicts",
    "causes", "increases", "decreases", "inhibits", "induces", "regulates", "mediates",
    "measures", "produces", "derives_from",
    "is_a", "part_of", "has_part", "belongs_to",
    "associated_with", "correlates_with", "relates_to",
}

ENTITY_TYPES = {
    "researcher", "material", "method", "task", "metric", "conclusion",
    "dataset", "organism", "disease", "gene_protein", "concept",
}


def check_enum(value, allowed, where, problems):
    if value not in allowed:
        problems.append(f"{where}: {value!r} not in {sorted(allowed)}")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)

    problems = []

    for k in ("case_id", "run", "corpus", "graph", "queries"):
        if k not in data:
            problems.append(f"missing required top-level field: {k}")

    run = data.get("run") or {}
    check_enum(run.get("status"), ALLOWED["run.status"], "run.status", problems)
    if run.get("status") != "success" and not run.get("status_reason"):
        problems.append("run.status_reason required when status != success")

    graph = data.get("graph") or {}
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    if not isinstance(nodes, list) or not isinstance(edges, list):
        problems.append("graph.nodes and graph.edges must be lists")

    node_ids = set()
    for i, n in enumerate(nodes):
        where = f"graph.nodes[{i}]"
        for k in ("node_id", "canonical_label", "entity_type"):
            if not n.get(k):
                problems.append(f"{where}: missing {k}")
        if n.get("node_id"):
            node_ids.add(n["node_id"])
        if n.get("entity_type") and n["entity_type"] not in ENTITY_TYPES:
            problems.append(f"{where}.entity_type: {n['entity_type']!r} not in controlled vocabulary")
        check_enum(n.get("status"), ALLOWED["node.status"], f"{where}.status", problems)
        for j, m in enumerate(n.get("mentions") or []):
            for k in ("source_id", "paragraph_id", "surface", "quote"):
                if not m.get(k):
                    problems.append(f"{where}.mentions[{j}]: missing {k}")
            check_enum(m.get("origin"), ALLOWED["mention.origin"], f"{where}.mentions[{j}].origin", problems)

    for i, e in enumerate(edges):
        where = f"graph.edges[{i}]"
        for k in ("edge_id", "source", "target", "relation"):
            if not e.get(k):
                problems.append(f"{where}: missing {k}")
        if e.get("source") and e["source"] not in node_ids:
            problems.append(f"{where}.source {e['source']!r} not an existing node_id")
        if e.get("target") and e["target"] not in node_ids:
            problems.append(f"{where}.target {e['target']!r} not an existing node_id")
        if e.get("relation") and e["relation"] not in RELATION_VOCAB:
            problems.append(f"{where}.relation {e['relation']!r} not in controlled vocabulary")
        if not e.get("evidence"):
            problems.append(f"{where}: missing evidence")
        else:
            for j, ev in enumerate(e["evidence"]):
                for k in ("source_id", "paragraph_id", "quote"):
                    if not ev.get(k):
                        problems.append(f"{where}.evidence[{j}]: missing {k}")
        check_enum(e.get("evidence_strength"), ALLOWED["edge.evidence_strength"], f"{where}.evidence_strength", problems)
        check_enum(e.get("status"), ALLOWED["edge.status"], f"{where}.status", problems)

    for i, al in enumerate(data.get("alignment") or []):
        where = f"alignment[{i}]"
        for k in ("alignment_id", "nodes", "decision", "reason"):
            if not al.get(k):
                problems.append(f"{where}: missing {k}")
        check_enum(al.get("decision"), ALLOWED["alignment.decision"], f"{where}.decision", problems)

    queries = data.get("queries") or []
    if len(queries) < 3:
        problems.append(f"queries: need at least 3, found {len(queries)}")
    for i, q in enumerate(queries):
        where = f"queries[{i}]"
        for k in ("query_id", "question", "result"):
            if not q.get(k):
                problems.append(f"{where}: missing {k}")

    if problems:
        print("FAILED with", len(problems), "problem(s):")
        for p in problems:
            print("  -", p)
        return 1
    print(f"OK: {len(nodes)} nodes, {len(edges)} edges, {len(queries)} queries, structure valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
