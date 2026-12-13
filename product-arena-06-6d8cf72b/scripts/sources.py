"""Extract addressable source units. Never invoke a translator or infer missing text."""
import json
import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile


def _put(out, text, kind, loc, warnings=()):
    if not isinstance(text, str) or not text.strip():
        return
    warnings = list(warnings)
    if re.search(r"[\ufffd\ue000-\uf8ff]|\(cid:\d+\)", text):
        warnings.append("Suspect glyphs. Check the original before translation.")
    rec = {"source": text, "kind": kind, "locator": loc}
    if warnings:
        rec["warnings"] = warnings
    out.append(rec)


def _pdf(path, opts, out, notes):
    from layout import analyze
    from reader import read, selected
    from tables import link_tables
    pages, count, errors = read(path.resolve(), opts, time.monotonic()+opts.seconds, lambda p: None)
    notes.extend(errors)
    missing = set(selected(opts.pages, count)) - {p["page"] for p in pages}
    if missing:
        notes.append(f"Unread PDF pages: {sorted(missing)}")
    link_tables(pages)
    analyze(pages)
    for p in pages:
        n = p["page"]
        notes.extend(f"p{n}: {w}" for w in p["warnings"])
        if not p["blocks"]:
            notes.append(f"p{n}: no source blocks. Check scan, empty page or lost text layer.")
        tabs = {t["id"]: t for t in p["tables"]}
        for t in tabs.values():
            if t["confidence"] == "low":
                notes.append(f"{t['id']}: uncertain grid. Source retained as page blocks. Check column order.")
        for b in p["blocks"]:
            loc = dict(page=n, block_id=b["id"], bbox=b["bbox"], column=b["column"],
                       method=p["method"], section_path=b["section_path"])
            for key in ("label", "level", "possible_continuation_of", "continuation_basis"):
                if key in b:
                    loc[key] = b[key]
            warnings = []
            if "ocr" in p["method"]:
                lows = sum(p["words"][i].get("ocr_confidence", 100)<65 for i in b["word_ids"])
                warnings.append(f"OCR, {lows} low confidence words. Verify symbols and numbers.")
            if any("scripts" in p["words"][i] for i in b["word_ids"]):
                warnings.append("Subscript or superscript inferred from geometry. Verify against PDF.")
            if b.get("table_id") not in tabs:
                _put(out, b["text"], b["type"], loc, warnings)
                continue
            t = tabs[b["table_id"]]
            loc.update(table_id=t["id"], table_shape=[len(t["rows"]),len(t["rows"][0])])
            for k in ("continues", "continued_by", "link_reason"):
                if k in t:
                    loc[k] = t[k]
            warnings.extend(t["warnings"])
            cells = sorted(t["cells"], key=lambda c:(c["row"],c["col"]))
            # Never emit both the same flat table block and its cells.
            if not any((c["text"] or "").strip() for c in cells):
                _put(out,b["text"],"table",loc,warnings+["Check empty extracted grid."])
                continue
            def glyphs(s):
                return sorted("".join(unicodedata.normalize("NFKC",s).split()))
            if glyphs(b["text"]) != glyphs("".join(c["text"] or "" for c in cells)):
                notes.append(f"{t['id']}: table cells differ from page glyphs. Inspect cell boundaries and scripts.")
            for c in cells:
                cell = dict(loc, **{k:c[k] for k in ("bbox","row","col","rowspan","colspan")})
                _put(out,c["text"],"table_cell",cell,warnings)


def _line_kind(s):
    if re.match(r"^\\(?:title|chapter|section|subsection|subsubsection|paragraph)\*?\s*\{",s):
        return "heading"
    if re.match(r"^#{1,6}\s+",s):
        return "heading"
    if re.match(r"^(?:fig(?:ure)?\.?|table|scheme|图|表)\s*(?:[a-z]?\d+|[IVX]+\b|[一二三四五六七八九十]+)",s,re.I):
        return "caption"
    if re.match(r"^\[\d+\]\s+",s):
        return "reference"
    if re.match(r"^(?:[-+*]|\d+[.)])\s+",s):
        return "list_item"
    if s.startswith("!["):
        return "image"
    return "paragraph"


def _parts(line):
    return re.split(r"(?<!\\)\|",re.sub(r"(?<!\\)\|$","",line.strip().removeprefix("|")))


def _text(text, out, notes, markdown):
    # Newlines inside a source paragraph remain available for exact comparison.
    chunks = text.split("\f")
    base = 1
    for page,chunk in enumerate(chunks,1):
        lines = chunk.split("\n")
        def loc(i,j):
            pos = dict(line_start=base+i,line_end=base+j-1,paragraph=len(out)+1)
            if len(chunks)>1:
                pos["page"] = page
            return pos

        def table_at(i):
            if not markdown or i+1 >= len(lines) or "|" not in lines[i]:
                return False
            cells = _parts(lines[i+1])
            return len(cells)==len(_parts(lines[i])) and all(re.fullmatch(r"\s*:?-+:?\s*",c) for c in cells)

        def fence(s):
            match = re.match(r"^(\x60{3,}|~{3,})",s)
            if match:
                return "code",match[1]
            if s.startswith("$$"):
                return "equation","$$"
            if s.startswith(r"\["):
                return "equation",r"\]"
            match = re.match(r"^\\begin\{((?:equation|align|gather|multline|displaymath)\*?)\}",s)
            if match:
                return "equation",r"\end{"+match[1]+"}"

        i = 0
        while i < len(lines):
            s = lines[i].strip()
            if not s:
                i += 1
                continue
            if table_at(i):
                width = len(_parts(lines[i]))
                row = 1
                table = "line"+str(base+i)
                while i<len(lines) and "|" in lines[i]:
                    cells = _parts(lines[i])
                    if len(cells)!=width:
                        notes.append(f"Line {base+i}: irregular Markdown table. Check escaped delimiters.")
                    for col,c in enumerate(cells,1):
                        _put(out,c.strip(),"table_cell",dict(loc(i,i+1),table_id=table,row=row,
                                                              col=col,columns=width,header=row==1))
                    i += 2 if row == 1 else 1
                    row += 1
                continue
            j = i+1
            kind = _line_kind(s)
            f = fence(s)
            if f:
                kind,end = f
                closed = kind=="equation" and end in s[2:]
                while j<len(lines) and not closed:
                    l = lines[j].strip()
                    closed = (l.startswith(end) if kind=="code" else end in l)
                    j += 1
                if not closed:
                    notes.append(f"Line {base+i}: unclosed {kind}, check end boundary.")
            elif kind not in ("heading","image"):
                while j<len(lines):
                    l = lines[j].strip()
                    if not l or _line_kind(l)!="paragraph" or fence(l) or table_at(j):
                        break
                    if markdown and re.fullmatch(r"=+|-{3,}",l) and j==i+1:
                        kind,j = "heading",j+1
                        break
                    if not markdown and re.search(r"[.?!。？！][”’\"')\]]*$",lines[j-1].rstrip()):
                        break
                    j += 1
            if kind=="image":
                notes.append(f"Line {base+i}: image link only. Inspect the image separately.")
            _put(out,"\n".join(lines[i:j]),kind,loc(i,j))
            i = j
        base += len(lines)-1


# Select a source column rather than recursively collecting all strings, which
# would also ingest instructions, translations, model answers or metadata.
_SOURCE = ("source_text","original_text","src_text","source","original","src","原文",
           "text","paragraph","sentence","content","body","markdown")
_GROUPS = {"sections","paragraphs","sentences","segments","passages","blocks","records",
           "items","data","documents","pages","units","sources","captions","abstracts",
           "source_paragraphs","source_segments","paragraph_list","lines","段落","原文段落"}
_PARTS = {"title":"title","heading":"heading","abstract":"abstract","keywords":"keywords",
          "caption":"caption","figure_caption":"caption","table_caption":"caption",
          "footnote":"footnote","equation":"equation","references":"reference"}


def _json_record(data, field, out, notes, line=None):
    def walk(x, ptr, loc, keys=(), kind="paragraph"):
        def note(message):
            notes.append(f"{'line '+str(line)+' ' if line else ''}{ptr or '/'}: {message}")
        def child(key, remaining=(), label=None):
            escaped = str(key).replace("~","~0").replace("/","~1")
            walk(x[key],ptr+"/"+escaped,loc,remaining,label or kind)
        if isinstance(x,list):
            if keys and keys[0].isdigit():
                if int(keys[0])<len(x):
                    child(int(keys[0]),keys[1:])
                else:
                    note("source index not found")
            else:
                for j in range(len(x)):
                    child(j,keys[1:] if keys and keys[0]=="*" else keys)
            return
        if isinstance(x,dict):
            loc = loc.copy()
            for k in ("segment_id","paragraph_id","sentence_id","block_id","pid","sid","id","source_id"):
                if isinstance(x.get(k),(str,int)):
                    loc["source_id"] = x[k]
                    loc[k if k!="id" else "upstream_id"] = x[k]
                    break
            for ref in (x.get("locator"),x):
                if not isinstance(ref,dict):
                    continue
                for k in ("page","page_number","page_no","section","block","block_id","row","col","paragraph_id"):
                    if isinstance(ref.get(k),(str,int)):
                        loc["page" if k.startswith("page") else k] = ref[k]
                if isinstance(ref.get("bbox"),list) and len(ref["bbox"])==4:
                    loc["bbox"] = ref["bbox"]
            if keys:
                if keys[0] in x:
                    child(keys[0],keys[1:])
                else:
                    note("source field not found: "+keys[0])
                return
            tag = x.get("kind") or x.get("type")
            if any(str(x.get(k,"")).casefold() in {"translation","translated","target","译文","译稿"}
                   for k in ("role","type","kind","side")):
                note("target-side record skipped")
                return
            if isinstance(tag,str) and tag in {*_PARTS.values(),"header","footer","paragraph","table_cell","list_item"}:
                kind = tag
            group = [k for k in x if k in _GROUPS and isinstance(x[k],(list,dict))]
            cols = [k for k in _SOURCE if isinstance(x.get(k),(str,dict,list)) and x[k]]
            if "source" in cols:
                src = x["source"]
                if ((isinstance(src,dict) and not set(src).intersection(_GROUPS | set(_SOURCE) | set(_PARTS)))
                        or (isinstance(src,str) and "\n" not in src and re.search(
                            r"^(?:https?://\S+|.{1,180}\.(?:pdf|txt|docx|md|jsonl?))$",src,re.I))):
                    cols.remove("source")
            # Nested records take precedence over a duplicate aggregate text.
            if group and cols:
                note("both aggregate text and structured records present. Using structured fields, verify scope.")
            if not group and len(cols)>1:
                note("multiple possible source fields. Using "+cols[0]+", check with --field.")
            chosen = group or cols[:1]
            keep = [k for k in x if k in chosen or k in _PARTS]
            if not keep:
                note("no unambiguous source. Inspect fields and use --field.")
            for k in keep:
                child(k,label=_PARTS.get(k,kind))
            return
        if keys or not isinstance(x,str) or not x.strip():
            note("empty or non-text source, verify field")
        else:
            _put(out,x,kind,dict(loc,pointer=ptr))
    if field:
        field = field.removeprefix("$.").replace("[]",".*")
    walk(data,"",{"line":line} if line else {},tuple(field.split(".")) if field else ())


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"


def _docx(path,out,notes):
    # Physical pages are rendering-dependent. Use part/paragraph or table cells.
    with ZipFile(path) as z:
        aux = sorted(f for f in z.namelist() if re.fullmatch(r"word/(?:header\d+|footer\d+|footnotes|endnotes)\.xml",f))
        for part in ["word/document.xml"]+aux:
            xml = ET.fromstring(z.read(part))
            zone = re.sub(r"\d+$","",Path(part).stem)
            zone = {"footnotes":"footnote","endnotes":"endnote","document":None}.get(zone,zone)
            counts = {"p":0,"tbl":0}
            if any(e.tag in (_W+"drawing",_W+"pict",_W+"object",_W+"txbxContent") for e in xml.iter()):
                notes.append(f"{part}: images or embedded objects present. Check original and text boxes.")
            def visit(node, loc):
                if node.tag in (_W+"del",_W+"moveFrom"):
                    return
                if node.tag in (_W+"footnote",_W+"endnote"):
                    if node.get(_W+"type") in ("separator","continuationSeparator"):
                        return
                    loc = dict(loc,note_id=node.get(_W+"id"))
                if node.tag == _W+"tbl":
                    counts["tbl"] += 1
                    table_no = counts["tbl"]
                    for r,tr in enumerate(node.findall(_W+"tr"),1):
                        col = 1
                        for tc in tr.findall(_W+"tc"):
                            span = tc.find(_W+"tcPr/"+_W+"gridSpan")
                            w = int(span.get(_W+"val","1")) if span is not None else 1
                            cell = dict(loc,table_id=f"t{table_no}",row=r,col=col,colspan=w)
                            vert = tc.find(_W+"tcPr/"+_W+"vMerge")
                            if vert is not None:
                                cell["vertical_merge"] = vert.get(_W+"val","continue")
                            visit(tc,cell)
                            col += w
                    return
                if node.tag == _W+"p":
                    counts["p"] += 1
                    loc = dict(loc,paragraph=counts["p"])
                    style = node.find(_W+"pPr/"+_W+"pStyle")
                    tag = style.get(_W+"val","") if style is not None else ""
                    if tag:
                        loc["style"] = tag
                    parts, warns = [], []
                    for e in node.iter():
                        if e.tag in (_W+"t",_M+"t"):
                            parts.append(e.text or "")
                        elif e.tag == _W+"tab":
                            parts.append("\t")
                        elif e.tag in (_W+"br",_W+"cr"):
                            parts.append("\n")
                        elif e.tag in (_W+"footnoteReference",_W+"endnoteReference"):
                            loc.setdefault("note_refs",[]).append(e.get(_W+"id"))
                        elif e.tag in (_M+"oMath",_W+"vertAlign",_W+"sym"):
                            warns.append("Check mathematical layout, glyphs and baselines in original DOCX.")
                    text = "".join(parts)
                    kind = "table_cell" if "table_id" in loc else (zone or _line_kind(text.strip()))
                    if kind=="paragraph":
                        if re.match(r"^(?:heading|标题)",tag,re.I):
                            kind = "heading"
                        elif tag.lower() in ("title","caption","abstract"):
                            kind = tag.lower()
                    _put(out,text,kind,loc,dict.fromkeys(warns))
                    return
                for e in node:
                    visit(e,loc)
            visit(xml,dict(part=part))


def extract(path: Path, opts):
    """Return source records and document-level review notes, preserving partial reads."""
    path = Path(path)
    out, notes = [], []
    ext = path.suffix.lower()
    try:
        if not path.is_file():
            return [], [f"Missing source file: {path.name}"]
        if ext==".pdf":
            _pdf(path,opts,out,notes)
        elif ext==".docx":
            _docx(path,out,notes)
        elif ext in (".txt",".md",".markdown",".json",".jsonl",".ndjson",".tex"):
            raw = path.read_bytes()
            encoding = "utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig"
            text = raw.decode(encoding).replace("\r\n","\n").replace("\r","\n")
            if ext==".json":
                _json_record(json.loads(text),opts.field,out,notes)
            elif ext in (".jsonl",".ndjson"):
                for n,line in enumerate(text.split("\n"),1):
                    if line.strip():
                        try:
                            _json_record(json.loads(line),opts.field,out,notes,n)
                        except json.JSONDecodeError as e:
                            notes.append(f"Line {n}: invalid JSON at column {e.colno}, unread.")
            else:
                _text(text,out,notes,ext in (".md",".markdown",".tex"))
        else:
            return [], [f"Unsupported source type: {ext}. Convert with provenance and verify scope."]
    except Exception as e:
        notes.append(f"Incomplete source read ({type(e).__name__}): {str(e)[:250]}")
    if not out:
        notes.append("No readable source units. Check file, fields, page range, encoding or OCR.")
    return out,notes
