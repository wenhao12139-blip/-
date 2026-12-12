"""Spatial text layers. Physical pages start at one; all boxes use top-left PDF points."""
import csv
import io
import re
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import median
from collections import defaultdict

from tables import extract_tables

def box(b):
    return [round(float(v), 2) for v in b]


def word(text, b, size=None, font="", **kw):
    return dict(text=text, bbox=box(b), size=round(float(size or b[3]-b[1]), 2),
                font=font, bold=bool(re.search("bold|black|heavy|demi", font, re.I)), **kw)


def union(boxes):
    return box([f(a) for f, a in zip([min,min,max,max], zip(*boxes))])


def new(n, w, h, method):
    return dict(page=n, width=round(w, 2), height=round(h, 2), method=method,
                words=[], images=[], tables=[], warnings=[])


# Associate small glyphs with a larger immediate neighbour. Store literal text separately.
TRANS = {"sup": dict(zip("0123456789+-=()in","⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿ")),
         "sub": dict(zip("0123456789+-=()","₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎"))}


def scripts(tokens):
    tokens = sorted(tokens, key=lambda t: t[0]["bbox"][0])
    bins = defaultdict(list)
    for i, (w, _) in enumerate(tokens):
        bins[int(w["bbox"][0]//10)].append(i)
    skip = set()
    for i, (w, gl) in enumerate(tokens):
        if i in skip or not gl:
            continue
        x, y, u, v = w["bbox"]
        s = w["size"]
        near = []
        for j in bins[int(u//10)-1]+bins[int(u//10)]+bins[int(u//10)+1]:
            t = tokens[j][0]
            l, a, r, b = t["bbox"]
            if (i != j and j not in skip and -.13*s <= l-u <= .16*s
                    and .45*s <= t["size"] <= .84*s and abs(a+b-y-v) <= 1.35*s
                    and abs(a+b-y-v) >= .3*s and len(t["text"]) <= 6):
                near.append((abs(l-u), j))
        if not near:
            continue
        j = min(near)[1]
        gl.extend(tokens[j][1])
        skip.add(j)
        end = tokens[j][0]["bbox"][2]
        for k in bins[int(end//10)-1]+bins[int(end//10)]+bins[int(end//10)+1]:
            t, g = tokens[k]
            l, a, r, b = t["bbox"]
            if (k != i and k not in skip and -.1*s <= l-end <= .12*s
                    and abs(a+b-y-v) < .2*s and abs(t["size"]-s) < .12*s):
                gl.extend(g)
                skip.add(k)
                break
    for i, (w, gl) in enumerate(tokens):
        if i in skip:
            continue
        if gl and min(g[2] for g in gl) < .86*w["size"]:
            ref = median((g[1][1]+g[1][3])/2 for g in gl if g[2] >= .92*w["size"])
            pieces, info = [], []
            for raw, rect, size in gl:
                dy = ((rect[1]+rect[3])/2-ref)/w["size"]
                t = raw
                if size <= .85*w["size"] and .15 < abs(dy) < .8:
                    pos = "sup" if dy < 0 else "sub"
                    info.append(dict(raw=raw, position=pos, bbox=rect, size=round(size,2)))
                    m = TRANS[pos]
                    t = "".join(m[c] for c in raw) if all(c in m for c in raw) else (
                        ("^" if pos == "sup" else "_")+"{"+raw+"}")
                pieces.append(t)
            w["bbox"] = union([g[1] for g in gl])
            w["raw"] = "".join(g[0] for g in gl)
            w["text"] = "".join(pieces)
            if info:
                w["scripts"] = info
        yield w


def plumber_page(pg, n):
    p = new(n, pg.width, pg.height, "pdfplumber")
    ox, oy = pg.bbox[:2]
    def rect(v):
        return box([v["x0"]-ox, v["top"]-oy, v["x1"]-ox, v["bottom"]-oy])
    p["rotation"] = pg.rotation or 0
    p["images"] = [rect(im) for im in pg.images]
    p["vector_count"] = len(pg.lines)+len(pg.curves)+len(pg.rects)
    # Only exact same-font overlays are removed, not entire repeated lines.
    dedup = pg.dedupe_chars(tolerance=.35)
    p["overlaid_glyphs_removed"] = len(pg.chars)-len(dedup.chars)
    ts = []
    for a in dedup.extract_words(return_chars=True, x_tolerance_ratio=.18,
                                 y_tolerance=3, expand_ligatures=False):
        chars = a["chars"]
        big = max(chars, key=lambda c: c["size"])
        w = word(a["text"], rect(a), big["size"], big["fontname"])
        if not a["upright"]:
            w["rotated"] = True
        ts.append((w, [(c["text"],rect(c),c["size"]) for c in chars]))
    p["words"] = list(scripts(ts))
    if any(w.get("rotated") for w in p["words"]):
        p["warnings"].append("Rotated text present; inspect axes, marginalia and reading direction.")
    return p


def mu_page(pg, n):
    import fitz
    p = new(n, pg.rect.width, pg.rect.height, "pymupdf")
    p["rotation"] = pg.rotation
    def rect(b):
        return box(fitz.Rect(b)*pg.rotation_matrix)
    ts = []
    for block in pg.get_text("rawdict", flags=fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            for s in line["spans"]:
                chars = s["chars"]
                for m in re.finditer(r"\S+", "".join(c["c"] for c in chars)):
                    glyphs = [(c["c"],rect(c["bbox"]),s["size"]) for c in chars[m.start():m.end()]]
                    w = word(m.group(),union([g[1] for g in glyphs]),s["size"],s["font"])
                    w["bold"] |= bool(s["flags"] & 16)
                    ts.append((w,glyphs))
    p["words"] = list(scripts(ts))
    p["images"] = [rect(im["bbox"]) for im in pg.get_image_info()]
    return p


def run(cmd, seconds=35):
    r = subprocess.run([str(x) for x in cmd], capture_output=True, timeout=max(1,seconds))
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf8","replace")[-240:] or "tool failed")
    return r.stdout


def poppler_page(pdf, n):
    data = run(["pdftotext","-f",n,"-l",n,"-bbox-layout","-enc","UTF-8",pdf,"-"])
    node = ET.fromstring(data).find(".//{*}page")
    p = new(n,float(node.get("width")),float(node.get("height")),"pdftotext")
    for t in node.findall(".//{*}word"):
        if t.text:
            p["words"].append(word(t.text,box([t.get(k) for k in ("xMin","yMin","xMax","yMax")])))
    p["warnings"].append("Poppler word boxes only; no font, ruling or raster image metadata.")
    return p


def render(pdf, n, dest, dpi=220, crop=None, dims=None):
    """Render a full physical page, optionally cut a top-left point box afterwards."""
    if shutil.which("pdftoppm"):
        run(["pdftoppm","-f",n,"-l",n,"-r",dpi,"-singlefile","-png",pdf, str(dest)[:-4]])
    else:
        try:
            import fitz
            with fitz.open(str(pdf)) as doc:
                doc[n-1].get_pixmap(dpi=dpi).save(str(dest))
        except ImportError:
            import pypdfium2 as pdfium
            with pdfium.PdfDocument(str(pdf)) as doc:
                doc[n-1].render(scale=dpi/72).to_pil().save(dest)
    if crop:
        from PIL import Image
        with Image.open(dest) as im:
            sx, sy = im.width/dims[0], im.height/dims[1]
            roi = im.crop(tuple(round(a*b) for a,b in zip(crop,[sx,sy,sx,sy])))
        roi.save(dest)


def ocr_page(pdf, p, lang, remaining):
    with tempfile.TemporaryDirectory() as d:
        img = Path(d)/"page.png"
        dpi = max(50, min(280, int(3400*72/max(p["width"],p["height"]))))
        render(pdf,p["page"],img,dpi)
        raw = run(["tesseract",img,"stdout","-l",lang,"--psm","3","tsv"],min(45,remaining))
    words = []
    for row in csv.DictReader(io.StringIO(raw.decode("utf8","replace")),delimiter="\t", quoting=csv.QUOTE_NONE):
        x,y,w,h = [int(row[k]) for k in ("left","top","width","height")]
        if row["level"] == "1":
            sx,sy = p["width"]/w,p["height"]/h
        elif row["level"] == "5" and (row["text"] or "").strip():
            words.append(word(row["text"],[x*sx,y*sy,(x+w)*sx,(y+h)*sy],
                              ocr_confidence=round(float(row["conf"]),1)))
    return words


def quality(words):
    raw = "".join(w["text"] for w in words)
    corrupt = re.findall(r"\(cid:\d+\)|[\ufffd\ue000-\uf8ff\x00-\x08\x0b-\x1f]",raw)
    return len(raw), len(corrupt)


def finish(pdf, p, native, opts, deadline):
    n = p["page"]
    w, h = p["width"], p["height"]
    chars,bad = quality(p["words"])
    p["native_chars"],p["suspect_glyphs"] = chars,bad
    if bad:
        p["warnings"].append(f"{bad} suspect glyphs; check encoding and original image.")
    if any((u-x)*(v-y) > .32*w*h for x,y,u,v in p["images"]):
        p["warnings"].append("Large raster region; inspect for embedded text or image-only tables.")
    if not chars or chars < 32 and p["images"] or bad > .015*chars or opts.ocr == "always":
        if opts.ocr != "off" and shutil.which("tesseract") and time.monotonic()<deadline-3:
            try:
                alt = ocr_page(pdf,p,opts.lang,deadline-time.monotonic())
                if alt:
                    low = sum(a["ocr_confidence"]<65 for a in alt)
                    p["warnings"].append(f"OCR {opts.lang}: {low}/{len(alt)} below 65. Verify digits and symbols.")
                    if not chars or opts.ocr == "always" or quality(alt)[0] > chars*.65:
                        p["native_backup"], p["words"] = p["words"],alt
                        p["method"] += "+ocr:tesseract"
                        native = None
                    else:
                        p["ocr_alternative"] = alt
                else:
                    p["warnings"].append("OCR returned no words; inspect the rendered page.")
            except Exception as e:
                p["warnings"].append("OCR failed: "+str(e)[:220])
        else:
            p["warnings"].append("OCR skipped (off, missing Tesseract, or time limit).")
    if not p["words"]:
        p["warnings"].append("No usable text; distinguish a blank from a scan by rendering.")
    try:
        p["tables"] = extract_tables(p,native)
    except Exception as e:
        p["warnings"].append("Table detection failed: "+str(e)[:180])
    for i,t in enumerate(p["tables"],1):
        t["id"] = f"p{n}t{i}"
        t["page"] = n
    return p


def selected(spec, count):
    if not spec:
        return list(range(1,count+1))
    pages = set()
    for elem in spec.split(","):
        a,_,b = elem.partition("-")
        if not a.isdigit() or b and not b.isdigit() or not 1 <= int(a) <= int(b or a) <= count:
            raise ValueError(f"Invalid page selection {elem} (PDF has {count} pages)")
        pages.update(range(int(a),int(b or a)+1))
    return sorted(pages)


def read(pdf, opts, deadline, emit):
    errors, doc = [], None
    for engine in (["pdfplumber","pymupdf","poppler"] if opts.engine == "auto" else [opts.engine]):
        try:
            if engine == "pdfplumber":
                import pdfplumber
                doc = pdfplumber.open(pdf)
                count = len(doc.pages)
                if not hasattr(pdfplumber.page.Page, "dedupe_chars") or not hasattr(pdfplumber.page.Page,"close"):
                    raise ValueError("use pdfplumber 0.11.4+")
            elif engine == "pymupdf":
                import fitz
                doc = fitz.open(str(pdf))
                if doc.needs_pass:
                    raise ValueError("password required")
                count = len(doc)
            else:
                meta = run(["pdfinfo",pdf]).decode("utf8","replace")
                count = int(re.search(r"Pages:\s+(\d+)",meta)[1])
            if count < 1:
                raise ValueError("Empty PDF")
            break
        except Exception as e:
            if doc is not None:
                doc.close()
                doc = None
            msg = type(e).__name__+" "+str(e)[:200]
            if re.search("password|encrypted",msg,re.I):
                raise ValueError("Encrypted PDF requires authorized unlocked copy") from e
            errors.append(engine+": "+msg)
    else:
        raise RuntimeError("Cannot open PDF. "+" | ".join(errors))
    pages = []
    try:
        todo = selected(opts.pages,count)
        for n in todo:
            if time.monotonic() > deadline:
                errors.append("Time budget reached before page "+str(n))
                break
            native = None
            try:
                if engine == "pdfplumber":
                    native = doc.pages[n-1]
                    p = plumber_page(native,n)
                elif engine == "pymupdf":
                    native = doc[n-1]
                    p = mu_page(native,n)
                else:
                    p = poppler_page(pdf,n)
            except Exception as e:
                msg = f"Page {n} {engine}: {type(e).__name__} {str(e)[:160]}"
                errors.append(msg)
                try:
                    if engine == "poppler":
                        raise ValueError(msg)
                    p = poppler_page(pdf,n)
                    p["warnings"].append(msg)
                except Exception:
                    if native is not None and engine == "pdfplumber":
                        native.close()
                    continue
            p = finish(pdf,p,native,opts,deadline)
            if native is not None and engine == "pdfplumber":
                native.close()
            pages.append(p)
            emit(p)
        return pages,count,errors
    finally:
        if doc is not None:
            doc.close()

