"""Build a local PDF evidence index. Final case-specific interpretations belong to the caller."""
import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

from reader import read, union
from tables import link_tables
from layout import analyze
from check import contract_keys


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",",":"))


def save(path, obj):
    temp = path.with_suffix(path.suffix+".part")
    temp.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2)+"\n",encoding="utf8")
    os.replace(temp,path)


def digest(src):
    h = hashlib.sha256()
    with src.open("rb") as f:
        for chunk in iter(lambda:f.read(1048576),b""):
            h.update(chunk)
    return h.hexdigest()


def compact(b):
    return {k:b[k] for k in ("page","id","type","bbox","label","level","text","section_path") if k in b}


def associate(p):
    # Preserve geometry and labels independently. No assertion about figure meaning.
    figures = []
    blocks = p["blocks"]
    for i,b in enumerate(blocks):
        if b["type"] != "caption":
            continue
        label = b.get("label","")
        if re.match(r"^(?:tables?|附?表)",label,re.I):
            for t in p["tables"]:
                hint = t.get("caption_hint",{})
                if hint.get("bbox") and abs(b["bbox"][1]-hint["bbox"][1]) <= 5:
                    t["caption_id"] = b["id"]
            continue
        if not re.match(r"^(?:fig|附?图|scheme)",label,re.I):
            continue
        x,y,u,v = b["bbox"]
        labels = []
        for item in reversed(blocks[:i]):
            if item["type"] != "figure_label":
                break
            labels.insert(0,item)
        photos = [a for a in p["images"] if -2 <= y-a[3] < p["height"]*.1
                  and min(a[2],u)>max(a[0],x) and a[2]-a[0]>20]
        fig = dict(label=label,caption_id=b["id"],caption_bbox=b["bbox"],
                   label_ids=[q["id"] for q in labels],image_candidates=photos)
        group = photos+[a["bbox"] for a in labels]
        fig["content_bbox_hint"] = union(group) if group else None
        fig["basis"] = "nearby images or axis labels; inspect extent" if group else "caption only"
        figures.append(fig)
    p["figures"] = figures


def grid(t):
    cells = {(a["row"],a["col"]):a for a in t["cells"]}
    hidden = {(i,j) for (r,c),a in cells.items() for i in range(r,r+a["rowspan"])
              for j in range(c,c+a["colspan"]) if (i,j)!=(r,c)}
    buf = ["<table>"]
    for i,row in enumerate(t["rows"],1):
        buf.append("<tr>")
        for j,_ in enumerate(row,1):
            if (i,j) in hidden:
                continue
            c = cells.get((i,j))
            if not c:
                buf.append('<td data-uncertain="true">[?]</td>')
                continue
            value = html.escape(c["text"] or "").replace("\n","<br>")
            buf.append(f'<td rowspan="{c["rowspan"]}" colspan="{c["colspan"]}">{value}</td>')
        buf.append("</tr>")
    return "".join(buf)+"</table>"


def write_doc(root, pages, meta):
    index, counts, risks = [],Counter(),[]
    with (root/"pages.jsonl.part").open("w",encoding="utf8") as lines, \
         (root/"reading.md.part").open("w",encoding="utf8") as md:
        for p in pages:
            n = p["page"]
            associate(p)
            ids = [j for b in p["blocks"] for j in b["word_ids"]]
            if sorted(ids) != list(range(len(p["words"]))):
                raise ValueError(f"word coverage check failed on page {n}")
            p["coverage"] = {"assigned_once":len(ids),"word_count":len(p["words"])}
            counts.update(b["type"] for b in p["blocks"])
            warnings = list(p["warnings"])+[t["id"]+" "+w for t in p["tables"] for w in t["warnings"]]
            if warnings:
                risks.append({"page":n,"warnings":warnings})
            md.write(f'\n## PDF p.{n} · {p["method"]} · {p["layout"]["columns"]} column(s)\n\n')
            tabs = {t["id"]:t for t in p["tables"]}
            for b in p["blocks"]:
                kind = b["type"]
                if kind in {"title","heading","caption","equation","authors","affiliation","keywords"}:
                    index.append(compact(b))
                if kind in {"header","footer"}:
                    continue
                md.write(f'[{b["id"]} | {kind} | col {b["column"]}]\n\n')
                if b.get("table_id"):
                    t = tabs[b["table_id"]]
                    md.write(t["id"]+" ("+t["confidence"]+")\n\n"+grid(t)+"\n\n")
                else:
                    md.write(b["text"]+"\n\n")
            if not p["words"]:
                md.write("[No text recovered. Inspect this physical page.]\n\n")
            lines.write(encode(p)+"\n")
    for name in ("pages.jsonl","reading.md"):
        os.replace(root/(name+".part"),root/name)
    meta.update(types=dict(counts), review=risks, word_count=sum(len(p["words"]) for p in pages),
                tables=[{"id":t["id"],"page":p["page"],"bbox":t["bbox"],"confidence":t["confidence"],
                         "shape":[len(t["rows"]),len(t["rows"][0])]} for p in pages for t in p["tables"]])
    meta.update(pages=[p["page"] for p in pages],status="indexed" if meta["word_count"] else "no_text")
    save(root/"index.json",dict(meta,structure=index))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case",type=Path,default=Path("/input/case.json"))
    ap.add_argument("--pdf",type=Path,action="append",help="explicit file, repeatable; default discover beside case")
    ap.add_argument("--out",type=Path,default=Path("/app/output"))
    ap.add_argument("--pages",help="physical pages e.g. 1,3-7; default all")
    ap.add_argument("--engine",choices=["auto","pdfplumber","pymupdf","poppler"],default="auto")
    ap.add_argument("--ocr",choices=["auto","always","off"],default="auto")
    ap.add_argument("--lang",default="eng",help="installed Tesseract language(s), e.g. chi_sim+eng")
    ap.add_argument("--seconds",type=int,default=420,help="soft cutoff between pages, total for all sources")
    opts = ap.parse_args()
    start = time.monotonic()
    out = opts.out
    out.mkdir(parents=True,exist_ok=True)
    case, issues = {}, []
    if opts.case.is_file():
        try:
            case = json.loads(opts.case.read_text(encoding="utf-8-sig"))
            if not isinstance(case,dict):
                raise ValueError("expected case object")
        except (ValueError,OSError) as e:
            case = {}
            issues.append("Unreadable case.json: "+str(e))
    elif not opts.pdf:
        issues.append("Missing case.json")
    case_id = case.get("case_id")
    contract = case.get("output_contract",{})
    keys = contract_keys(contract)
    pdfs = opts.pdf or sorted(f for f in opts.case.parent.rglob("*") if f.is_file() and f.suffix.lower()==".pdf")
    if not pdfs:
        issues.append("No PDF found. Check the material paths in the case.")
    manifest = dict(case_id=case_id, contract_fields=keys, documents=[], issues=issues,
                    requested_pages=opts.pages or "all", units="physical 1-based page, top-left PDF points",
                    limits="Extraction only. Check contract, meaning, symbols and regions against the original.")
    target = out/"result.json"
    existing = target.exists()
    def checkpoint():
        save(out/"evidence.json",manifest)
        if existing:
            return
        draft = {k:None for k in keys}
        draft.update(case_id=case_id, status="partial" if manifest["documents"] else "unable_to_determine",
                     sources=[dict(doc=d["doc"],input=d["input"],pages=d.get("pages",[]),
                                   path=d["doc"]+"/pages.jsonl") for d in manifest["documents"] if d.get("pages")],
                     changes=["Indexed physical pages. Check evidence.json and finalize the requested fields."],
                     uncertainty=issues+[m for d in manifest["documents"] for m in d.get("issues",[])]+[
                         "Unreviewed extraction draft. Complete contract fields and verify against the PDF."])
        save(target,draft)
    checkpoint()
    for i,pdf in enumerate(pdfs,1):
        name = f"doc{i:02d}"
        folder = out/name
        folder.mkdir(exist_ok=True)
        try:
            origin = pdf.resolve().relative_to(opts.case.parent.resolve()).as_posix()
        except ValueError:
            origin = pdf.name
        m = dict(doc=name,input=origin,issues=[],status="unavailable")
        manifest["documents"].append(m)
        try:
            if not pdf.is_file():
                raise FileNotFoundError("Missing source PDF "+pdf.name)
            m["sha256"] = digest(pdf)
            with (folder/"raw.partial.jsonl").open("w",encoding="utf8") as raw:
                def emit(page):
                    raw.write(encode(page)+"\n")
                    raw.flush()
                pages,count,notes = read(pdf.resolve(),opts,start+opts.seconds,emit)
            m.update(page_count=count,issues=notes,methods=dict(Counter(p["method"] for p in pages)))
            if not pages:
                raise ValueError("No pages could be read.")
            link_tables(pages)
            analyze(pages)
            write_doc(folder,pages,m)
            (folder/"raw.partial.jsonl").unlink()
        except Exception as e:
            m["issues"].append(type(e).__name__+": "+str(e)[:450])
        checkpoint()
        print(encode({k:v for k,v in m.items() if k not in ["tables","review","pages"]}),flush=True)
    print(encode(dict(case_id=case_id,contract_fields=keys,issues=issues,
                      elapsed_seconds=round(time.monotonic()-start,2),
                      result="existing result.json untouched" if existing else "partial scaffold, review required")))
    return 0 if all(d["status"]=="indexed" for d in manifest["documents"]) and not issues else 2


if __name__ == "__main__":
    sys.exit(main())

