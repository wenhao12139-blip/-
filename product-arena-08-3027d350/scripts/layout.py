"""Geometry-first reading order for top-left point coordinates. Never delete a word."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import re


def _box(boxes):
    xs, ys, xe, ye = zip(*boxes)
    return [min(xs), min(ys), max(xe), max(ye)]


def _mid(box):
    return (box[1] + box[3]) / 2


def _size(w):
    return max(1, w.get("size") or w["bbox"][3] - w["bbox"][1])


def _em(words):
    hist = Counter()
    for word in words:
        hist[round(_size(word) * 2) / 2] += max(1, len(word["text"]))
    return hist.most_common(1)[0][0] if hist else 10


def _rows(words, ids):
    """Start with physical baselines. Attach small scripts to nearby larger text."""
    groups = []
    for i in sorted(ids, key=lambda i: (_mid(words[i]["bbox"]), i)):
        word = words[i]
        y, s = _mid(word["bbox"]), _size(word)
        for group in reversed(groups[-4:]):
            center, size, row = group
            small, large = sorted((s, size))
            if abs(y - center) > (.52 * large if small < .82 * large else .37 * small):
                continue
            if s > size * 1.2:
                group[:2] = [y, s]
            row.append(i)
            break
        else:
            groups.append([y, s, [i]])
    return [sorted(row, key=lambda i: words[i]["bbox"][0]) for _, _, row in groups]


_CJK = re.compile(r"[\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]")


def _line(words, ids):
    text = ""
    prior = None
    for i in ids:
        w = words[i]
        t = w["text"]
        if prior is not None and t and text and not text[-1].isspace() and not t[0].isspace():
            gap = w["bbox"][0] - prior["bbox"][2]
            both_cjk = _CJK.match(t[0]) and _CJK.match(text[-1])
            if gap > (.56 if both_cjk else .085) * min(_size(prior), _size(w)):
                text += " "
        text += t
        prior = w
    return {"bbox": _box(words[i]["bbox"] for i in ids), "word_ids": ids, "text": text}


def _partition(page):
    """Assign strong table cells before looking for column gaps."""
    words = page["words"]
    tables = [t for t in page.get("tables", []) if t["confidence"] != "low"]
    claimed, free = defaultdict(list), []
    for i, w in enumerate(words):
        x, y, r, b = w["bbox"]
        for t in tables:
            x0, y0, x1, y1 = t["bbox"]
            if x0 <= (x+r)/2 <= x1 and y0 <= (y+b)/2 <= y1:
                claimed[t["id"]].append(i)
                break
        else:
            free.append(i)
    objects = []
    for t in tables:
        ids = claimed[t["id"]]
        if ids:
            lines = [_line(words, row) for row in _rows(words, ids)]
            objects.append({"bbox": t["bbox"], "type": "table", "table_id": t["id"], "lines": lines})
    return [_line(words, row) for row in _rows(words, free)], objects


def _edge(line, height):
    y = _mid(line["bbox"]) / max(height, 1)
    side = "header" if y < .083 else ("footer" if y > .905 else "")
    if not side:
        return "", ""
    text = re.sub(r"\s+", " ", line["text"].strip().casefold())
    if _CAP.match(text) or _ROMAN.match(text):
        return "", ""
    return side, re.sub(r"\d+", "#", text)


def _runs(words, line, em):
    """Split at wide spaces *only* for voting, never as final text boundaries."""
    run, end = [], None
    for i in line["word_ids"]:
        x0, _, x1, _ = words[i]["bbox"]
        if run and x0 - end > .71 * em:
            yield _line(words, run)
            run = []
        run.append(i)
        end = x1
    yield _line(words, run)


def _gutters(lines, words, width, em):
    """A gutter needs a repeated right-hand start and text alongside on the left.

    Looking for an empty strip over the entire page would fail under spanning
    titles and tables. Use local vertical overlap, including offset baselines.
    """
    runs = [r for line in lines for r in _runs(words, line, em)]
    anchors = []
    for x in sorted(r["bbox"][0] for r in runs if .2*width < r["bbox"][0] < .84*width):
        if not anchors or x - anchors[-1][0] > .48 * em:
            anchors.append([])
        anchors[-1].append(x)
    candidates = []
    for cluster in anchors:
        if len(cluster) < 2:
            continue
        edge = cluster[0]
        starts = [r for r in runs if edge <= r["bbox"][0] <= cluster[-1]]
        left = [r for r in runs if r["bbox"][0] < edge - .135 * width
                and r["bbox"][2] <= edge - .38 * em]
        left.sort(key=lambda r: _mid(r["bbox"]))
        ys = [_mid(r["bbox"]) for r in left]
        paired, ends = [], []
        for r in starts:
            y = _mid(r["bbox"])
            a, b = bisect_left(ys, y-1.35*em), bisect_right(ys, y+1.35*em)
            if b > a:
                j = min(range(a, b), key=lambda j: (abs(ys[j]-y), -left[j]["bbox"][2]))
                paired.append((r, left[j]))
                ends.append(max(l["bbox"][2] for l in left[a:b]))
        n = len(paired)
        if n < 2 or len({_mid(l["bbox"]) for _, l in paired}) < 2:
            continue
        if any(not any(any(c.isalpha() for c in pair[j]["text"]) for pair in paired) for j in (0, 1)):
            continue
        end = max(ends)
        cut = edge - min(.023 * width, (edge-end)/2)
        through = sum(r["bbox"][0] < cut < r["bbox"][2] for r in runs)
        if through > max(4, 3*n-2) and n < 5:
            continue
        candidates.append({"x": round(cut, 2), "right_start": round(edge, 2),
                           "paired_rows": n, "crossing_runs": through})
    picks = []
    for item in sorted(candidates, key=lambda c: (-c["paired_rows"], c["crossing_runs"], c["x"])):
        if len(picks) < 3 and all(abs(item["x"] - prior["x"]) > .155*width for prior in picks):
            picks.append(item)
    return sorted(picks, key=lambda c: c["x"])


def _order(page, rows, tables, repeated, em):
    words, h, w = page["words"], page["height"], page["width"]
    items, body = [], []
    for line in rows:
        edge, key = _edge(line, h)
        folio = re.fullmatch(r"[-–— ]*(?:page |第 ?)?(?:#|[ivxlcdm]+)(?: ?(?:/|of) ?#| ?页)?[-–— ]*", key)
        if edge and ((edge, key) in repeated or folio):
            items.append({"lines": [line], "bbox": line["bbox"], "type": edge, "column": 0})
        else:
            body.append(line)
    votes = _gutters(body, words, w, em)
    cuts = [v["x"] for v in votes]
    if any(v["paired_rows"] <= 3 for v in votes):
        page.setdefault("warnings", []).append("Few paired rows support a column split. Check the gutter visually.")
    for line in body:
        parts = list(_runs(words, line, em))
        spans = any(r["bbox"][0] < cut < r["bbox"][2] for cut in cuts for r in parts)
        x0, _, x1, _ = line["bbox"]
        if cuts and page["page"] == 1 and _mid(line["bbox"]) < .35*h and x0 < w/2 < x1:
            spans |= _em([words[i] for i in line["word_ids"]]) > 1.32*em
        if spans or not cuts:
            items.append({"lines": [line], "bbox": line["bbox"], "column": 0 if spans else 1})
        else:
            bins = defaultdict(list)
            for part in parts:
                col = 1 + bisect_left(cuts, part["bbox"][0])
                bins[col].extend(part["word_ids"])
            for col, ids in bins.items():
                ln = _line(words, ids)
                items.append({"lines": [ln], "bbox": ln["bbox"], "column": col})
    for item in tables:
        x0, _, x1, _ = item["bbox"]
        item["column"] = 0 if any(x0 < x < x1 for x in cuts) else 1 + bisect_left(cuts, x0)
        items.append(item)

    # A full-width item ends the current horizontal band. Flush left to right.
    ordered, band = [], []
    for item in sorted(items, key=lambda obj: (_mid(obj["bbox"]), obj["bbox"][0])):
        if item["column"]:
            band.append(item)
        else:
            ordered.extend(sorted(band, key=lambda obj: obj["column"]))
            band = []
            ordered.append(item)
    ordered.extend(sorted(band, key=lambda obj: obj["column"]))
    page["layout"] = {"columns": 1+len(cuts), "gutters": votes, "body_size": em,
                      "spanning_boxes": [i["bbox"] for i in ordered if not i.get("type") and not i["column"]]}
    _figure_labels(ordered, em)
    return ordered


_CAP = re.compile(r"^(fig(?:ure)?s?\.?|tables?|scheme|algorithm|图|表|附图|附表)\s*"
                  r"(?:[A-Z]?\d+(?:[.-]\d+)*|[IVX]+(?![a-z])|[一二三四五六七八九十]+)", re.I)
_EQ = re.compile(r"[(（]([AS]?\d+(?:[.\-]\d+)*[a-z]?)[）)]\s*$", re.I)
_NUM = re.compile(r"^(\d{1,2}(?:\.\d+){0,5})(?:[.、)]?\s+|[、.](?=[^\d])|(?=[\u3400-\u9fff]))")
_ROMAN = re.compile(r"^(?:[IVX]+\. |第[一二三四五六七八九十\d]+[章节]|[一二三四五六七八九十]+、)")
_REF = re.compile(r"^(?:references?|bibliography|works cited|literature cited|参考文献|引用文献)\s*[:：]?$", re.I)
_AB = re.compile(r"^(?:abstract\b|摘\s*要|summary\b)", re.I)
_SEC = re.compile(r"^(?:introduction|background|related work|prior work|methods?|materials? (?:and|&) methods?|"
                  r"experiments?|results?(?: and discussion)?|discussion|conclusions?|limitations|data availability|"
                  r"acknowledg[e]?ments?|appendix(?: [A-Z])?|supplementary (?:information|material)|"
                  r"引言|前言|绪论|研究背景|实验方法|材料与方法|结果与讨论|结果|讨论|结论|致谢|附录)\s*[:：]?$", re.I)
_AFF = re.compile(r"university|institute|department|school of|lab(?:oratory)?\b|college|@|大学|学院|研究所|实验室", re.I)
_ENTRY = re.compile(r"^\s*(?:\[\d+\]|\d+[.)]\s+)")


def _figure_labels(items, em):
    """Detect vector plots whose labels would otherwise be guessed as headings."""
    for i, caption in enumerate(items):
        text = caption["lines"][0]["text"].strip()
        if not _CAP.match(text) or not text.casefold().startswith(("fig", "图", "附图")):
            continue
        bottom, labels = caption["bbox"][1], []
        for obj in reversed(items[max(0, i-40):i]):
            t = obj["lines"][0]["text"].strip()
            if (obj.get("type") or obj["column"] != caption["column"] or len(t) > 34
                    or bottom - obj["bbox"][3] > 5*em or _CAP.match(t)):
                break
            labels.append(obj)
            bottom = obj["bbox"][1]
        if sum(bool(re.fullmatch(r"[-+−.,\d% ]+", ob["lines"][0]["text"].strip())) for ob in labels) >= 3:
            for obj in labels:
                obj["type"] = "figure_label"
                obj["label"] = _CAP.match(text)[0]


def _classify(item, words, em, height, front, refs, in_abstract):
    """Semantic labels are candidates. Keep the line and all constituent indices."""
    if "type" in item:
        return item["type"]
    line = item["lines"][0]
    text = line["text"].strip()
    ids = line["word_ids"]
    size = _em([words[i] for i in ids])
    bold = sum(bool(words[i].get("bold")) for i in ids) > len(ids) / 2
    high = size > 1.11 * em or (bold and size >= .91 * em)
    end = bool(re.search(r"[。；，,;!?！？.]$", text))
    y = _mid(line["bbox"]) / max(height, 1)
    if refs and _ENTRY.match(text):
        return "reference"
    cap = _CAP.match(text)
    if cap and (bold or not re.match(r"\s+(?:is|are|shows?|summarizes?|illustrates?|presents?|lists?|depicts?)\b|所示", text[cap.end():], re.I)):
        item["label"] = cap[0]
        return "caption"
    eq = _EQ.search(text)
    operators = re.search(r"[=≡≈≠≤≥∫∑∏∝∂√∇±→]", text)
    if (operators and (eq or (len(text) < 105 and len(re.findall(r"[A-Za-z]{4,}", text)) <= 4))) or (
            eq and len(text) <= 90 and re.search(r"[\u0370-\u03ff∈∥×÷]", text)):
        if eq:
            item["label"] = eq[0]
        return "equation"
    if size <= .93 * em and (re.match(r"^(?:note[:.]|注[：:])", text, re.I) or
                             (y > .68 and re.match(r"^(?:[*†‡§⁎]|\d{1,2}(?!\d)|[①-⑳])", text))):
        return "footnote"
    num = _NUM.match(text)
    tail = text[num.end():] if num else _ROMAN.sub("", text)
    known = _REF.match(tail) or _SEC.match(tail) or re.fullmatch(r"(?:abstract|摘\s*要|summary)\s*[:：]?", tail, re.I)
    if known or (len(text) <= 115 and (num or _ROMAN.match(text)) and (high or (size >= .93*em and not end))
                 and not re.match(r"^[=\-+±×/<>]", tail) and any(c.isalpha() for c in tail)):
        item["level"] = num[1].count(".")+1 if num else 1
        return "heading"
    if _AB.match(text):
        return "abstract"
    if re.match(r"^(?:key\s*words?|index terms|关键词)\s*[:：—-]?", text, re.I):
        return "keywords"
    if front and y < .56:
        if size >= 1.32 * em or (size >= 1.18 * em and bold):
            return "title"
        if _AFF.search(text):
            return "affiliation"
        if front == "byline" and len(text) < 170 and not end and (
                re.search(r"\b[A-Z][a-z]+ (?:[A-Z]\. )?[A-Z][a-z]+", text) or
                re.fullmatch(r"[\u3400-\u9fff,，、* \d†‡]{2,65}", text)):
            return "authors"
    if refs and not re.match(r"^(?:appendix\b|附录)", text, re.I):
        return "reference"
    if high and len(text) <= 95 and not end and not _AFF.search(text) and any(c.isalpha() for c in text):
        return "heading"
    return "abstract" if in_abstract else "paragraph"


def _join(prev, item, em):
    if not prev or prev["column"] != item["column"]:
        return False
    kind, prev_kind = item["type"], prev["type"]
    if kind != prev_kind and not (kind == "paragraph" and prev_kind in ("caption", "footnote")):
        return False
    if kind not in {"paragraph", "abstract", "title", "authors", "affiliation", "reference"}:
        return False
    before, after = prev["lines"][-1], item["lines"][0]
    a, b = before["bbox"], after["bbox"]
    delta = _mid(b)-_mid(a)
    if delta < .43 * em or b[1] - a[3] > .78 * em:
        return False
    if kind == "reference":
        return not _ENTRY.match(after["text"])
    if kind == "title":
        return True
    if b[0] - a[0] > .85*em or abs(a[0] - b[0]) > 3.1*em:
        return False
    if re.search(r"[。.!?！？]\s*$", before["text"]) and (
            b[2] - a[2] > em or prev["bbox"][2]-a[2] > em or prev_kind in ("caption", "footnote")):
        return False
    return True


def _continuations(pages):
    """Record a hypothesis only. Leave hyphens and physical page breaks intact."""
    prior = None
    for page in pages:
        for block in page["blocks"]:
            if block["type"] in ("header", "footer", "footnote"):
                continue
            prev, prior = prior, block
            if not prev or prev["type"] != block["type"] or block["type"] not in ("paragraph", "abstract"):
                continue
            next_page = block["page"] == prev["page"] + 1
            next_col = (block["page"] == prev["page"] and prev["column"] > 0
                        and block["column"] == prev["column"] + 1)
            if not (next_page or next_col) or prev["section_path"] != block["section_path"]:
                continue
            left, right = prev["text"].rstrip(), block["text"].lstrip()
            if (len(left) < 12 or len(right) < 4 or not re.search(r"[\w,，\-\u00ad\u2010]$", left)
                    or not (right[0].islower() or "\u3400" <= right[0] <= "\u9fff")):
                continue
            block["possible_continuation_of"] = prev["id"]
            boundary = "page" if next_page else "column"
            block["continuation_basis"] = f"Shared section, open ending, lowercase or CJK start across {boundary}."


def analyze(pages):
    """Add ordered blocks, section links and gutter evidence in place."""
    parts = [_partition(page) for page in pages]
    counts = Counter()
    for page, (rows, _) in zip(pages, parts):
        counts.update(set(_edge(row, page["height"]) for row in rows))
    repeated = {key for key, n in counts.items() if key[0] and n >= max(2, len(pages)*.25)}
    stack = []
    refs = abstract = False
    last_page = None
    for page, (rows, tables) in zip(pages, parts):
        if last_page is not None and page["page"] != last_page + 1:
            stack.clear()
            refs = abstract = False
        last_page = page["page"]
        words = page["words"]
        em = _em([words[i] for row in rows for i in row["word_ids"]])
        items = _order(page, rows, tables, repeated, em)
        front = "start" if page["page"] == 1 else ""
        blocks = []
        for item in items:
            kind = _classify(item, words, em, page["height"], front, refs, abstract)
            item["type"] = kind
            if kind == "title":
                front = "byline"
            if kind in ("heading", "abstract", "keywords"):
                front = ""
                text = item["lines"][0]["text"].strip()
                title = _ROMAN.sub("", _NUM.sub("", text))
                abstract = kind == "abstract" or bool(_AB.match(title))
                refs = bool(_REF.match(title))
            if _join(blocks[-1] if blocks else None, item, em):
                blocks[-1]["lines"].extend(item["lines"])
                blocks[-1]["bbox"] = _box([blocks[-1]["bbox"], item["bbox"]])
                continue
            item["page"] = page["page"]
            item["id"] = f"p{page['page']}b{len(blocks)+1}"
            if kind == "heading":
                level = item.setdefault("level", 1)
                while stack and stack[-1][0] >= level:
                    stack.pop()
                stack.append((level, item["id"]))
            item["section_path"] = [] if kind in ("header", "footer") else [bid for _, bid in stack]
            blocks.append(item)
        for block in blocks:
            block["text"] = "\n".join(line["text"] for line in block["lines"])
            block["word_ids"] = [i for line in block["lines"] for i in line["word_ids"]]
        page["blocks"] = blocks
    _continuations(pages)
    return pages
