"""Audit result fields and references against the saved page evidence, offline.

This checks top-level field names, physical consistency and exact quote matches.
It does not execute arbitrary schemas or judge whether a claim follows from a quote.
"""
import argparse
import json
import math
import re
from pathlib import Path


def field_names(spec):
    if isinstance(spec, dict):
        spec = [k for k, v in spec.items()
                if v is not False and not (isinstance(v, dict) and
                                          (v.get("required") is False or v.get("optional") is True))]
    if not isinstance(spec, list):
        return []
    keys = []
    for item in spec:
        if isinstance(item, dict):
            if item.get("required") is False or item.get("optional") is True:
                continue
            item = item.get("name") or item.get("field") or item.get("key")
        if isinstance(item, str) and re.fullmatch(r"[^\s,，。:：]{1,128}", item):
            keys.append(item)
    return list(dict.fromkeys(keys))


def contract_keys(contract) -> list[str]:
    """Best-effort required root keys. Unclear contracts need manual review."""
    if isinstance(contract, list):
        return field_names(contract)
    if not isinstance(contract, dict):
        return []
    for key in ("required", "required_fields", "fields"):
        if isinstance(contract.get(key), (list, dict)):
            return field_names(contract[key])
    for key in ("json_schema", "schema", "output_schema"):
        if isinstance(contract.get(key), dict):
            return contract_keys(contract[key])
    if "properties" in contract:
        # A formal schema without required allows all its properties to be absent.
        if contract.get("type") == "object" or "$schema" in contract:
            return []
        return field_names(contract["properties"])
    meta = {"description", "instructions", "notes", "example", "examples", "format", "schema",
            "title", "type", "version", "constraints", "rules", "optional", "optional_fields",
            "additionalProperties", "required", "required_fields", "properties", "fields", "items",
            "output_file", "output_path", "filename", "path", "metadata", "description_zh",
            "schema_version", "output_format", "requirements", "说明", "示例", "要求", "格式"}
    if "title" in contract and any(k in contract for k in ("authors", "abstract", "sections")):
        meta.discard("title")
    if set(contract).intersection({"allOf", "anyOf", "oneOf", "$ref", "$schema"}):
        return []
    return field_names({k: v for k, v in contract.items() if k not in meta})


def positive(x):
    return type(x) is int and x > 0


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def box_ok(box, width, height):
    return (isinstance(box, list) and len(box) == 4 and all(map(number, box))
            and -.1 <= box[0] < box[2] <= width + .1 and -.1 <= box[1] < box[3] <= height + .1)


def empty(value):
    return value is None or value == [] or value == {} or isinstance(value, str) and not value.strip()


def normalized(text):
    return re.sub(r"\s+", " ", text).strip()


def check_page(p, location, errors, warnings):
    page = p["page"]
    words, blocks, tables = p.get("words", []), p.get("blocks", []), p.get("tables", [])
    width, height = p.get("width"), p.get("height")
    if not words:
        warnings.append(f"{location}: no words, check page status/image")
    if not all(number(x) and x > 0 for x in (width, height)):
        (errors if words or blocks or tables else warnings).append(f"{location}: missing or invalid dimensions")
        return {}, {}, {}

    def geometry(obj, tag):
        if obj.get("page") != page or not box_ok(obj.get("bbox"), width, height):
            errors.append(f"{location}/{tag}: invalid page or bbox")

    index, grids, used = {}, {}, set()
    regions = {"width":width,"height":height,"block":{},"table":{},"cell":{},"owner":{}}
    for i, word in enumerate(words):
        if not box_ok(word.get("bbox"), width, height) or not isinstance(word.get("text"), str):
            errors.append(f"{location}/word {i}: invalid bbox or text")
    for block in blocks:
        bid = block["id"]
        geometry(block, bid)
        if not bid or bid in index:
            errors.append(f"{location}: missing or repeated block ID {bid}")
        index[bid] = normalized(block["text"])
        regions["block"][bid] = block["bbox"]
        regions["owner"][bid] = block.get("table_id")
        for i in block["word_ids"]:
            if type(i) is not int or not 0 <= i < len(words) or i in used:
                errors.append(f"{location}/{bid}: invalid or repeated word ID {i}")
            else:
                used.add(i)
                x, y, u, v = words[i]["bbox"]
                left, top, right, bottom = block["bbox"]
                if not (left-.1 <= (x+u)/2 <= right+.1 and top-.1 <= (y+v)/2 <= bottom+.1):
                    errors.append(f"{location}/{bid}: center of word {i} lies outside block")
    if len(used) != len(words):
        errors.append(f"{location}: {len(words)-len(used)} unassigned words")

    for t in tables:
        tid, rows = t["id"], t["rows"]
        tag = f"{location}/{tid}"
        if not tid or tid in grids:
            errors.append(f"{tag}: missing or repeated table ID")
        if "bbox" in t:
            geometry({"page": page, **t}, tid)
            regions["table"][tid] = t["bbox"]
        if not rows or not rows[0] or any(not isinstance(row, list) or len(row) != len(rows[0]) for row in rows):
            errors.append(f"{tag}: empty or ragged grid")
            continue
        cells = grids[tid] = {}
        for cell in t["cells"]:
            geometry(cell, tid)
            r, c, nr, nc = (cell[k] for k in ("row", "col", "rowspan", "colspan"))
            if (not all(map(positive, (r, c, nr, nc))) or r+nr-1 > len(rows) or c+nc-1 > len(rows[0])):
                errors.append(f"{tag}: span out of bounds at ({r},{c})")
                continue
            for i in range(r, r+nr):
                for j in range(c, c+nc):
                    expected = cell["text"] if (i, j) == (r, c) else None
                    if (i, j) in cells or rows[i-1][j-1] != expected:
                        errors.append(f"{tag}: overlap or text mismatch at ({i},{j})")
                    cells[i, j] = normalized(cell["text"])
                    regions["cell"][tid,i,j] = cell["bbox"]
        if len(cells) < len(rows) * len(rows[0]):
            warnings.append(f"{tag}: gaps in grid, review boundaries")
            if any(value is not None and (i, j) not in cells for i, row in enumerate(rows, 1)
                   for j, value in enumerate(row, 1)):
                errors.append(f"{tag}: value without a cell")
    return index, grids, regions


def objects(value, path="result"):
    if isinstance(value, dict):
        yield path, value
        for k, v in value.items():
            yield from objects(v, path + "." + k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from objects(v, f"{path}[{i}]")


def check_result(case, result, pages, errors, warnings):
    keys = contract_keys(case.get("output_contract"))
    if not keys:
        warnings.append("Review original output_contract manually. No explicit required keys recognized.")
    if empty(case.get("case_id")) or result.get("case_id") != case.get("case_id"):
        errors.append("case_id missing or different")
    for key in keys:
        if key not in result:
            errors.append("missing field: " + key)
        elif empty(result[key]):
            warnings.append("empty required value, verify reason or allowed empty list: " + key)

    status = result.get("status", result.get("run_status"))
    if empty(status):
        warnings.append("verify status and failure reasons")
    issues = ("uncertainty", "uncertainties", "limitations", "issues", "unknowns")
    if not any(k in result for k in issues):
        warnings.append("verify uncertainty and unreported items")
    complete = str(status).lower() in {"success", "ok", "complete", "completed", "成功", "完成"}
    if not complete and not any(not empty(result.get(k)) for k in (*issues, "reason", "errors", "notes")):
        warnings.append("verify the reason for incomplete status and manual review locations")
    if not any(k in result for k in ("changes", "change_log", "change_records")):
        warnings.append("verify change records")
    if complete and "sources" in result and empty(result["sources"]):
        warnings.append("empty sources on successful result")
    if complete and not pages:
        errors.append("successful result without page evidence")
    docs = {doc for doc, _ in pages}
    verified = 0
    for path, ref in objects(result):
        bid, tid, quote = ref.get("block_id"), ref.get("table_id"), ref.get("quote")
        page = ref.get("page", ref.get("page_number"))
        if bid is None and re.fullmatch(r"p\d+b\d+", str(ref.get("block", ""))):
            bid = ref["block"]
        if bid is None and tid is None and quote is None:
            continue
        if page is None:
            warnings.append(f"{path}: review reference without page number")
            continue
        if isinstance(page, str) and page.isdecimal():
            page = int(page)
        doc = ref.get("doc", ref.get("doc_id"))
        if doc is None and len(docs) == 1:
            doc = next(iter(docs))
        if not isinstance(doc, str) or not re.fullmatch(r"doc\d+", doc):
            warnings.append(f"{path}: check document identifier manually")
            continue
        if not positive(page) or (doc, page) not in pages:
            errors.append(f"{path}: page not found ({doc}, {page})")
            continue
        blocks, tables, regions = pages[doc, page]
        if bid is not None and (not isinstance(bid, str) or bid not in blocks):
            errors.append(f"{path}: block not found on cited page")
            continue
        texts = [blocks[bid]] if bid else list(blocks.values())
        bounds = regions.get("block",{}).get(bid)
        if tid is not None:
            if not isinstance(tid, str) or tid not in tables:
                errors.append(f"{path}: table not found on cited page")
                continue
            cells = tables[tid]
            if bid and regions["owner"].get(bid) != tid:
                errors.append(f"{path}: cited block does not represent the cited table")
                continue
            bounds = regions["table"].get(tid)
            texts = list(cells.values())
            if ("row" in ref) != ("col" in ref):
                warnings.append(f"{path}: specify both row and col to identify a cell")
            if "row" in ref and "col" in ref:
                at = ref["row"], ref["col"]
                if not all(map(positive, at)) or at not in cells:
                    errors.append(f"{path}: no observed cell at {at}")
                    continue
                texts = [cells[at]]
                bounds = regions["cell"][tid,at[0],at[1]]
        if "bbox" in ref:
            rect = ref["bbox"]
            if not box_ok(rect,regions.get("width",0),regions.get("height",0)):
                errors.append(f"{path}: invalid source box")
                continue
            if bounds and any(rect[i]>=bounds[i+2] or rect[i+2]<=bounds[i] for i in (0,1)):
                errors.append(f"{path}: source box does not intersect the cited region")
                continue
        if "quote" in ref:
            if not isinstance(quote, str) or not normalized(quote):
                warnings.append(f"{path}: empty or non-text quote")
                continue
            q = normalized(quote)
            if re.fullmatch(r"[+−-]?\d[\d.,]*(?:[eE][+−-]?\d+)?%?",q):
                matches = any(q == text if tid and re.fullmatch(r"[+−\d.,%Ee-]+",text)
                              else re.search(r"(?<![\d.−+-])"+re.escape(q)+r"(?!\d|[.,]\d)", text)
                              for text in texts)
            else:
                matches = any(q in text for text in texts)
            if not matches:
                (errors if bid or tid else warnings).append(f"{path}: quote not matched in cited text")
                continue
        verified += 1
    if not verified:
        warnings.append("No structured source verified. Review sources or explain why evidence is unavailable.")
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, default=Path("/input/case.json"))
    parser.add_argument("--out", type=Path, default=Path("/app/output"))
    parser.add_argument("--evidence-only", action="store_true")
    args = parser.parse_args()
    pages, errors, warnings, verified = {}, [], [], 0
    for file in sorted(args.out.glob("doc[0-9]*/pages.jsonl")):
        doc, previous = file.parent.name, 0
        try:
            with file.open(encoding="utf-8-sig") as stream:
                for i, line in enumerate(stream, 1):
                    try:
                        p = json.loads(line)
                        n = p["page"]
                        if not positive(n) or n <= previous:
                            errors.append(f"{doc}:{i}: invalid, duplicate or out-of-order page")
                            continue
                        if n != previous+1:
                            warnings.append(f"{doc}: check page selection before p{n}")
                        previous = n
                        pages[doc, n] = check_page(p, f"{doc}/p{n}", errors, warnings)
                    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError) as exc:
                        errors.append(f"{doc}:{i}: malformed evidence: {exc}")
        except (OSError, UnicodeError) as exc:
            errors.append(f"{doc}: {exc}")
        if not previous:
            errors.append(f"{doc}: no valid page records")
    if not pages:
        (errors if args.evidence_only else warnings).append("No docNN/pages.jsonl evidence")
    manifest = args.out / "evidence.json"
    run_id = None
    if manifest.is_file():
        try:
            run = json.loads(manifest.read_text(encoding="utf-8-sig"))
            run_id = run.get("case_id")
            expected = {(d["doc"], n) for d in run["documents"] for n in d.get("pages", [])}
            if expected != set(pages):
                errors.append("Page inventory differs from evidence.json. Check missing or stale files.")
        except (ValueError, OSError, TypeError, AttributeError, KeyError) as exc:
            errors.append(f"invalid evidence.json: {exc}")
    if not args.evidence_only:
        try:
            case = json.loads(args.case.read_text(encoding="utf-8-sig"))
            result = json.loads((args.out / "result.json").read_text(encoding="utf-8-sig"))
            if not isinstance(case, dict) or not isinstance(result, dict):
                raise ValueError("case and result must be objects")
            if run_id is not None and run_id != case.get("case_id"):
                errors.append("evidence.json belongs to a different case")
            verified = check_result(case, result, pages, errors, warnings)
        except (ValueError, OSError, TypeError, OverflowError) as exc:
            errors.append(str(exc))
    print(json.dumps(dict(ok=not errors, documents=len({doc for doc, _ in pages}),
                          pages=len(pages), verified_sources=verified,
                          error_count=len(errors), warning_count=len(warnings),
                          errors=errors[:30], warnings=warnings[:30]), ensure_ascii=False, indent=2))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
