"""Find exact block text, inspect structured evidence, or crop the matching PDF page."""
import argparse
import json
import re
from pathlib import Path
from parse import digest
from reader import render

def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--out",type=Path,default=Path("/app/output"))
    a.add_argument("--doc",default="doc01")
    a.add_argument("--page",type=int)
    a.add_argument("--id",help="block or table id, e.g. p2b8 or p1t1")
    a.add_argument("--cell",help="1-based row,col with table id")
    a.add_argument("--find",help="literal substring, whitespace collapsed")
    a.add_argument("--type",help="e.g. caption")
    a.add_argument("--limit",type=int,default=20)
    a.add_argument("--pdf",type=Path)
    a.add_argument("--png",type=Path,help="path for a full page or crop; requires --pdf")
    a.add_argument("--pad",type=float,default=10)
    a.add_argument("--dpi",type=int,default=210)
    a.add_argument("--box",help="x0,y0,x1,y1 from top left in points; requires --page")
    o = a.parse_args()
    if not re.fullmatch(r"doc\d+",o.doc):
        a.error("Use the docNN id from evidence.json")
    if o.id and not re.fullmatch(r"p\d+[tb]\d+",o.id):
        a.error("Expected a table or block id")
    if o.cell and (not o.id or "t" not in o.id or not re.fullmatch(r"\d+,\d+",o.cell)):
        a.error("Use --id pNtM --cell row,col")
    if o.png:
        if not o.pdf or not (o.page or o.id) or o.png.suffix.lower() != ".png":
            a.error("Rendering needs --pdf, --page or --id and a .png destination")
        rows = json.loads((o.out/"evidence.json").read_text(encoding="utf8"))["documents"]
        if not any(d["doc"]==o.doc and d.get("sha256")==digest(o.pdf) for d in rows):
            a.error("PDF hash does not match the indexed source")
    def norm(s):
        return " ".join(s.casefold().split())
    def show(d):
        print(json.dumps(d,ensure_ascii=False))
    hits = 0
    with (o.out/o.doc/"pages.jsonl").open(encoding="utf8") as f:
        for line in f:
            p = json.loads(line)
            n = p["page"]
            if o.page and n!=o.page or o.id and not o.id.startswith(f"p{n}"):
                continue
            if not o.id and not o.find and not o.type:
                show({k:p[k] for k in ["page","width","height","method","layout","warnings","figures","images"]})
                hits += 1
            bounds = None
            for t in (p["tables"] if o.id and "t" in o.id else p["blocks"]):
                if o.id and o.id!=t["id"] or o.type and t.get("type")!=o.type:
                    continue
                if o.find and norm(o.find) not in norm(t.get("text","")):
                    continue
                if o.id:
                    bounds = t["bbox"]
                    target = t
                    if o.cell:
                        r,c = map(int,o.cell.split(","))
                        target = next((x for x in t["cells"] if x["row"]<=r<x["row"]+x["rowspan"]
                                       and x["col"]<=c<x["col"]+x["colspan"]),None)
                        if target is None:
                            a.error("No observed cell in that slot. Review full table.")
                        bounds = target["bbox"]
                    if "word_ids" in t:
                        target["words"] = [p["words"][i] for i in t["word_ids"]]
                    show(target)
                else:
                    show({k:v for k,v in t.items() if k not in {"lines","word_ids"}})
                hits += 1
                if hits>=o.limit:
                    break
            if o.png and (not o.id or bounds):
                w,h = p["width"],p["height"]
                if o.box:
                    bounds = list(map(float,o.box.split(",")))
                if bounds:
                    x,y,u,v = bounds
                    bounds = (max(0,x-o.pad),max(0,y-o.pad),min(w,u+o.pad),min(h,v+o.pad))
                    if bounds[2]<=bounds[0] or bounds[3]<=bounds[1]:
                        a.error("Crop does not intersect the page")
                o.png.parent.mkdir(parents=True,exist_ok=True)
                render(o.pdf.resolve(),n,o.png,o.dpi,bounds,(w,h))
                show(dict(doc=o.doc,page=n,crop=bounds,png=str(o.png)))
                return
            if hits>=o.limit or (o.id and hits):
                break
    if not hits:
        raise SystemExit("No matching indexed evidence; check selection and OCR before concluding absence.")

if __name__ == "__main__":
    main()

