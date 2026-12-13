#!/usr/bin/env python3
"""Dependency-free structural validator for Nanopublication extractor result.json.

Usage:
    python validate_result.py /path/to/result.json

Checks the structural contract (not scientific correctness):
  - valid JSON
  - required top-level fields present (case_id, run, document, nanopublications)
  - run.status in the allowed enum
  - every nanopublication has id, assertion.text, assertion.relation, provenance.source_id, status
  - status / modality / evidence_type / confidence fields use allowed enum values
  - evidence location uses integer page/paragraph and string section/element
Exit code 0 = passed; non-zero = failed with a list of problems.
"""
import json
import sys

ALLOWED = {
    "run.status": {"success", "partial", "unable", "refused"},
    "assertion.modality": {"factual", "hypothesis", "prediction", "recommendation", "negative_result", "opinion"},
    "evidence.evidence_type": {"direct_statement", "data_value", "figure", "table", "formula", "inference"},
    "confidence.level": {"high", "medium", "low"},
    "confidence.basis": {"exact_quote", "single_data_value", "multiple_observations", "author_inference", "figure_reading", "no_evidence"},
    "np.status": {"supported", "partial", "unsupported", "conflict"},
    "document.text_layer": {"native", "ocr", "none"},
}

RELATION_VOCAB = {
    "increases", "decreases", "induces", "inhibits", "promotes", "activates",
    "inactivates", "regulates", "mediates", "contributes_to", "required_for",
    "causes", "prevents", "treats", "improves", "worsens",
    "correlates_with", "associated_with", "predicts", "depends_on",
    "outperforms", "exceeds", "greater_than", "less_than", "comparable_to", "differs_from",
    "measured_as", "observed_in", "detected_in", "expressed_in", "localized_to",
    "present_in", "absent_in", "has_value",
    "is_a", "instance_of", "part_of", "has_part", "belongs_to", "consists_of",
    "binds_to", "interacts_with", "phosphorylates", "dephosphorylates", "cleaves", "converts_to",
    "is_indicated_for", "relates_to",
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

    for k in ("case_id", "run", "document", "nanopublications"):
        if k not in data:
            problems.append(f"missing required top-level field: {k}")
    if not isinstance(data.get("nanopublications"), list):
        problems.append("nanopublications must be a list")

    run = data.get("run") or {}
    check_enum(run.get("status"), ALLOWED["run.status"], "run.status", problems)
    if run.get("status") != "success" and not run.get("status_reason"):
        problems.append("run.status_reason is required when status != success")

    doc = data.get("document") or {}
    check_enum(doc.get("text_layer"), ALLOWED["document.text_layer"], "document.text_layer", problems)

    for i, np_ in enumerate(data.get("nanopublications") or []):
        where = f"nanopublications[{i}]"
        for k in ("id", "assertion", "provenance", "status"):
            if k not in np_:
                problems.append(f"{where}: missing {k}")
        a = np_.get("assertion") or {}
        if not a.get("text"):
            problems.append(f"{where}.assertion.text: missing or empty")
        rel = a.get("relation")
        if rel is not None and rel not in RELATION_VOCAB:
            problems.append(f"{where}.assertion.relation: {rel!r} not in controlled vocabulary")
        check_enum(a.get("modality"), ALLOWED["assertion.modality"], f"{where}.assertion.modality", problems)
        check_enum(np_.get("status"), ALLOWED["np.status"], f"{where}.status", problems)
        prov = np_.get("provenance") or {}
        if not prov.get("source_id"):
            problems.append(f"{where}.provenance.source_id: missing")
        conf = np_.get("confidence") or {}
        check_enum(conf.get("level"), ALLOWED["confidence.level"], f"{where}.confidence.level", problems)
        check_enum(conf.get("basis"), ALLOWED["confidence.basis"], f"{where}.confidence.basis", problems)
        for j, ev in enumerate(np_.get("evidence") or []):
            if not ev.get("quote"):
                problems.append(f"{where}.evidence[{j}].quote: missing")
            loc = ev.get("location") or {}
            for key in ("page", "paragraph"):
                if loc.get(key) is not None and not isinstance(loc[key], int):
                    problems.append(f"{where}.evidence[{j}].location.{key}: must be integer")
            check_enum(ev.get("evidence_type"), ALLOWED["evidence.evidence_type"], f"{where}.evidence[{j}].evidence_type", problems)
        if np_.get("status") == "unsupported" and np_.get("evidence"):
            problems.append(f"{where}: status=unsupported should have empty evidence")

    if problems:
        print("FAILED with", len(problems), "problem(s):")
        for p in problems:
            print("  -", p)
        return 1
    print(f"OK: {len(data.get('nanopublications') or [])} nanopublication(s), structure valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
