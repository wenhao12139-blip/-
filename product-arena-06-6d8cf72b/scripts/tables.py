"""Recover physical table fragments. All row, column and page numbers are 1-based.

Only ruled geometry establishes a span. In rows, "" is an observed empty cell,
None is a covered slot or a gap in the detected grid. Keep the cells to tell
them apart. Borderless cells have text bounds, not inferred ruling coordinates.
"""
import re
from statistics import median


def _bounds(boxes):
    return [round(fn(b[i] for b in boxes), 2)
            for i, fn in enumerate((min, min, max, max))]


def _center(box, axis=0):
    return (box[axis] + box[axis + 2]) / 2


def _contains(rect, box):
    return (rect[0] <= _center(box) <= rect[2]
            and rect[1] <= _center(box, 1) <= rect[3])


def _cell(page, r, c, box, text, nr=1, nc=1):
    return dict(page=page["page"], row=r + 1, col=c + 1, rowspan=nr, colspan=nc,
                bbox=[round(x, 2) for x in box], text=text)


def _grid(page, table, method, origin):
    xs = sorted({x for b in table.cells for x in b[::2]})
    ys = sorted({y for b in table.cells for y in b[1::2]})
    n, m = len(ys) - 1, len(xs) - 1
    if min(n, m) < 2 or m > 100 or n * m > 10000:
        return
    dx, dy = origin
    rows = [[None] * m for _ in range(n)]
    # A physical row can have fewer start positions than the union of all
    # horizontal boundaries. Use both edges, never infer spans from nulls.
    cells, covered, warnings = [], set(), []
    data = (table.extract(x_tolerance=1.6, y_tolerance=2)
            if method == "pdfplumber-lines" else table.extract())
    for line, texts in zip(table.rows, data):
        for box, value in zip(line.cells, texts):
            if box is None:
                continue
            x, y, right, bottom = box
            r, c = ys.index(y), xs.index(x)
            rr, cc = ys.index(bottom), xs.index(right)
            slots = {(i, j) for i in range(r, rr) for j in range(c, cc)}
            if slots & covered:
                warnings.append("overlapping cell boundaries")
            covered.update(slots)
            text = (value or "").strip()
            rows[r][c] = text
            cells.append(_cell(page, r, c, [x-dx, y-dy, right-dx, bottom-dy],
                               text, rr-r, cc-c))
    filled = [c for c in cells if c["text"]]
    if len({c["row"] for c in filled}) < 2 or len({c["col"] for c in filled}) < 2:
        return  # chart frames and decorative grids often have no internal text
    if len(covered) < n * m:
        warnings.append(f"{n*m-len(covered)} unbounded slots, inspect broken rulings")
    if len(filled) < len(cells) * 0.4:
        warnings.append("sparse grid, check figure or missing text layer")
    if any(len(c["text"]) > 500 for c in filled):
        warnings.append("long blocks inside frame, check boxed prose or figure panels")
    if any("\ufffd" in c["text"] or "(cid:" in c["text"] for c in filled):
        warnings.append("unmapped glyphs in grid")
    return dict(page=page["page"], bbox=_bounds([c["bbox"] for c in cells]),
                rows=rows, cells=cells, method=method,
                confidence="low" if warnings else "high", warnings=warnings)


def _join(group, unit):
    text = group[0]["text"]
    for prev, word in zip(group, group[1:]):
        gap = word["bbox"][0] - prev["bbox"][2]
        if gap > unit * .12:
            text += " "
        text += word["text"]
    return text


def _lines(words, unit):
    """Cluster by y, then split a baseline only at gaps wider than normal spaces."""
    bands = []
    for word in sorted(words, key=lambda w: _center(w["bbox"], 1)):
        y = _center(word["bbox"], 1)
        if not bands or y - bands[-1][0] > unit * .56:
            bands.append((y, []))
        bands[-1][1].append(word)
    for y, band in bands:
        groups, edge = [], None
        for word in sorted(band, key=lambda w: w["bbox"][0]):
            x, _, right, _ = word["bbox"]
            if edge is None or x - edge > unit * .87:
                groups.append([])
            groups[-1].append(word)
            edge = right if edge is None else max(edge, right)
        yield y, [(_bounds([w["bbox"] for w in g]), _join(g, unit))
                  for g in groups]


_CAPTION = re.compile(r"^(?:table|tab\.?|[续續]?表)\s*([a-z]?\d+(?:[.\-]\d+)*[a-z]?|[IVX]+\b|[一二三四五六七八九十]+)", re.I)
_CONT = re.compile(r"\bcont(?:inued|[’']?d|\.)|[续續]", re.I)
_VALUE = re.compile(r"^[\s≈~<≥≤>±−+–(\[.\-]*\d")


def _caption(lines, bbox, unit):
    for y, groups in reversed(lines):
        if bbox[1] - y > 6 * unit:
            break
        if y >= bbox[1]:
            continue
        for box, text in groups:
            match = _CAPTION.match(text)
            if match and box[0] < bbox[2] and box[2] > bbox[0] - 2 * unit:
                return dict(label=match[1].casefold(), text=text, bbox=box,
                            continued=bool(_CONT.search(text)))


def _fit(anchors, parts, unit):
    """Match left-, right- or center-aligned fields without shifting a blank."""
    row = [None] * len(anchors)
    lo, hi = anchors[0][0][0] - 3 * unit, anchors[-1][0][2] + 3 * unit
    for box, text in parts:
        if box[2] < lo or box[0] > hi:
            continue
        if len(text) > 55 or len(text.split()) > 8 or _CAPTION.match(text):
            return
        def distance(a):
            return min(abs(a[0] - box[0]), abs(a[2] - box[2]),
                       abs(_center(a) - _center(box)))
        dist, col = min((distance(a), i) for i, (a, _) in enumerate(anchors))
        if dist > unit or row[col] or any(box[0] <= _center(a) <= box[2]
                                       for i, (a, _) in enumerate(anchors) if col != i):
            return
        row[col] = (box, text)
    return row if sum(bool(s) for s in row) >= max(2, len(row) * .5) else None


def _aligned(page, lines, unit):
    # A short numeric row seeds a template. Require repeated evidence and an
    # actual stable gutter. For two fields require a nearby table label too.
    taken = set()
    for index in sorted(range(len(lines)), key=lambda i: -len(lines[i][1])):
        groups = lines[index][1]
        seeds = [(b, t) for b, t in groups if len(t) <= 55 and len(t.split()) <= 8]
        if index in taken or not 2 <= len(seeds) <= 24:
            continue
        if not any(_VALUE.match(t) for _, t in seeds[1:]) and (
                len(seeds) < 3 or not _caption(lines, _bounds([b for b, _ in seeds]), unit)):
            continue
        first = _fit(seeds, groups, unit)
        if not first:
            continue
        matches = {index: first}
        for direction in (-1, 1):
            j = index + direction
            while 0 <= j < len(lines) and j not in taken and abs(j - index) < 250:
                y, parts = lines[j]
                if abs(y - lines[j - direction][0]) > 3.25 * unit:
                    break
                row = _fit(seeds, parts, unit)
                if not row:
                    break
                matches[j] = row
                j += direction
        if len(matches) < 3:
            continue
        physical = [matches[j] for j in sorted(matches)]
        cols = [[s[0] for s in col if s] for col in zip(*physical)]
        if min(map(len, cols)) < 2 or any(
                min(b[0] for b in right) - max(b[2] for b in left) < unit * .45
                for left, right in zip(cols, cols[1:])):
            continue
        rows = [[s[1] if s else None for s in row] for row in physical]
        cells = [_cell(page, r, c, *s) for r, row in enumerate(physical)
                 for c, s in enumerate(row) if s]
        bbox = _bounds([c["bbox"] for c in cells])
        caption = _caption(lines, bbox, unit)
        if len(seeds) == 2 and not caption:
            continue
        numeric = [sum(bool(_VALUE.match(t or "")) for t in row[1:]) for row in rows]
        mostly_text = sum(bool(n) for n in numeric) < 2
        if mostly_text and not (caption and len(rows) >= 4 and len(seeds) >= 3):
            continue
        if not caption and max(numeric) < 2:
            continue
        # Reject page margin line numbers, numbered equations and dense prose.
        if not caption and (all(re.fullmatch(r"\(?\d+\)?", row[-1] or "") for row in rows)
                            and any(re.search(r"[=∑∫]", t or "") for row in rows for t in row)):
            continue
        if any(_contains(bbox, box) and (box[0] < bbox[0] or box[2] > bbox[2])
               for _, parts in lines for box, _ in parts):
            continue
        taken.update(matches)
        warnings = ["inferred from alignment, verify boundaries, headers and wrapped text"]
        if mostly_text:
            warnings.append("weak numeric alignment, exclude columnar prose")
        if len(cells) < len(rows) * len(seeds):
            warnings.append("null marks a missing observation, not a proven blank or span")
        yield dict(page=page["page"], bbox=bbox, rows=rows, cells=cells,
                   method="aligned-text", warnings=warnings,
                   confidence="medium" if caption and len(warnings) == 1 else "low")


def extract_tables(page, native=None):
    """Return fragments in geometric order. Never remove words in this function."""
    tables = []
    if native is not None and hasattr(native, "find_tables"):
        try:
            candidates = []
            if hasattr(native, "edges"):
                method, origin = "pdfplumber-lines", native.bbox[:2]
                if len(native.edges) <= 3000:
                    candidates = native.find_tables()
                else:
                    page.setdefault("warnings", []).append("dense vector page, grid detection skipped")
            elif not native.rotation:
                method, origin = "pymupdf-lines", (0, 0)
                candidates = native.find_tables(strategy="lines").tables
            else:
                page.setdefault("warnings", []).append("rotated PyMuPDF page, grid detection skipped")
            for candidate in candidates:
                table = _grid(page, candidate, method, origin)
                if table:
                    tables.append(table)
        except Exception as exc:
            page.setdefault("warnings", []).append("grid detection failed: " + type(exc).__name__)
    words = [w for w in page.get("words", []) if w["text"].strip()]
    if words:
        unit = max(3, median(w["bbox"][3] - w["bbox"][1] for w in words))
        lines = list(_lines(words, unit))
        for table in _aligned(page, lines, unit):
            box = table["bbox"]
            if all(box[0] >= b[2] or box[2] <= b[0] or box[1] >= b[3] or box[3] <= b[1]
                   for b in (t["bbox"] for t in tables)):
                tables.append(table)
        for table in tables:
            caption = _caption(lines, table["bbox"], unit)
            if caption:
                table["caption_hint"] = caption
            if "ocr" in str(page.get("method", "")).lower():
                table["confidence"] = "low"
                table["warnings"].append("OCR, verify signs, decimal points and alignment")
    return sorted(tables, key=lambda t: (t["bbox"][1], t["bbox"][0]))


def _header(t):
    return [re.sub(r"\s+", "", s or "").casefold() for s in t["rows"][0]]


def link_tables(pages):
    """Attach reversible continuation hints. Do not concatenate or drop a header."""
    for prev, curr in zip(pages, pages[1:]):
        if curr["page"] != prev["page"] + 1:
            continue
        links = []
        for a in prev.get("tables", []):
            if a["bbox"][3] < .72 * prev["height"]:
                continue
            for b in curr.get("tables", []):
                if b["bbox"][1] > .28 * curr["height"] or "continues" in b:
                    continue
                if len(a["rows"][0]) != len(b["rows"][0]):
                    continue
                u, v = a.get("caption_hint", {}), b.get("caption_hint", {})
                if v and v.get("label") != u.get("label"):
                    continue
                if v.get("continued") and u:
                    links.append((a, b, "same table label and explicit continuation"))
                    continue
                if v or a["confidence"] == "low" or b["confidence"] == "low":
                    continue
                if (_header(a) == _header(b)
                        and sum(any(ch.isalpha() for ch in s) for s in _header(a)) >= 2
                        and all(abs(a["bbox"][i]/prev["width"] - b["bbox"][i]/curr["width"]) < .035
                                for i in (0, 2))):
                    links.append((a, b, "adjacent page edges, matching header and horizontal bounds"))
        for a, b, reason in links:
            if sum(left is a or right is b for left, right, _ in links) == 1:
                a["continued_by"], b["continues"] = b["id"], a["id"]
                b["link_reason"] = reason
                b["warnings"].append("possible continuation, verify before joining rows")
