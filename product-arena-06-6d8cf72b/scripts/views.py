"""Build three offline views of the same notes. Query the saved index with --query."""
import argparse
import csv
import html
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

ROLES = dict(question="研究问题", data="数据与样本", method="方法", finding="发现",
             conclusion="结论", limitation="局限", concept="概念", other="其他")
STATES = dict(reported="原文报告", inferred="读者推断", conflict="来源冲突",
              uncertain="待核实", not_reported="未报告")
VERSION = "paper-notes/1"


def string(value):
    return "" if value is None else str(value)


def one_line(value):
    return " ".join(string(value).split())


def safe(text):
    """Treat paper text as data, including Markdown links, tables and embedded HTML."""
    return re.sub(r"([\\`*_\[\]~|])", r"\\\1", html.escape(one_line(text), quote=False))


def path(section):
    return " › ".join(section.get("path") or [section.get("title") or section.get("id","")])


def position(ref):
    loc = ref.get("locator") or {}
    parts = [ref.get("id","")]
    for field, label in [("page","页 "), ("block_id","块 "), ("column","栏 "),
                         ("part",""), ("paragraph","段 "), ("table_id","表 "),
                         ("row","行 "), ("col","列 "), ("label",""), ("source_id","原编号 "),
                         ("line","行 "), ("pointer","")]:
        if field in loc and loc[field] is not None:
            if field == "column" and loc[field] == 0:
                parts.append("通栏")
            else:
                parts.append(label+str(loc[field]))
    if "line_start" in loc:
        start, end = loc["line_start"], loc.get("line_end")
        parts.append("行 "+str(start)+(f"–{end}" if end is not None and start!=end else ""))
    if "start" in ref and "end" in ref:
        parts.append(f"字符 [{ref['start']},{ref['end']})")
    return " · ".join(map(str, filter(None,parts)))


def markdown(papers, sections, notes):
    bydoc, bysection = defaultdict(list), defaultdict(list)
    for sec in sections:
        bydoc[sec["doc"]].append(sec)
    anchors = {n["id"]:f"note-{i}" for i,n in enumerate(notes,1)}
    for note in notes:
        bysection[note.get("section")].append(note)

    def link(uid):
        return f"[{safe(uid)}](#{anchors[uid]})" if uid in anchors else safe(uid)

    def entry(note):
        role, status = note.get("role",""),note.get("status","")
        yield f'<a id="{anchors[note["id"]]}"></a>'
        yield f'**{safe(note["id"])} · {safe(ROLES.get(role,role))} · {safe(STATES.get(status,status))}**'
        yield safe(note.get("text"))
        for k,label in (("conditions","适用条件"), ("reason","判断依据与疑点"), ("derivation","推算过程")):
            if note.get(k):
                yield f"**{label}**　"+safe(note[k])
        if note.get("searched"):
            yield "**已查章节**　"+" · ".join(safe(i) for i in note["searched"])
        metrics = []
        for m in note.get("metrics") or []:
            cells = [m.get("name"),m.get("group"),m.get("value"),m.get("ref")]
            metrics.append("- "+" · ".join(safe(x) for x in cells if string(x)))
        if metrics:
            yield "\n".join(metrics)
        refs = []
        for ref in note.get("evidence") or []:
            quote = one_line(ref.get("quote"))
            if len(quote)>300:
                quote = quote[:300]+"…（完整引文见 index.json）"
            refs.append("> "+safe(position(ref))+"　"+safe(quote))
            if ref.get("warnings"):
                refs.append("> 待复核　"+" · ".join(safe(x) for x in ref["warnings"]))
        if refs:
            yield "\n>\n".join(refs)
        else:
            yield "> 无直接引文，请核查已查范围与原文可用性。"
        labels = [safe(x) for x in (note.get("tags") or [])+(note.get("aliases") or [])]
        if labels:
            yield "**检索词**　"+" · ".join(dict.fromkeys(labels))
        if note.get("links"):
            yield "**关联笔记**　"+" · ".join(link(i) for i in note["links"])

    yield "# 研究笔记"
    yield "按原文章节阅读。页码从 1 起算，字符范围按原段从 0 起算，含起点、不含终点。"
    for paper in papers:
        doc = paper["doc"]
        yield "## "+safe(doc)+" · "+safe(paper.get("title") or paper.get("input"))
        if paper.get("input"):
            yield "原件　"+safe(paper["input"])
        fields = [f"- {ROLES[k]}　"+" · ".join(link(i) for i in ids)
                  for k,ids in (paper.get("fields") or {}).items() if ids and k in ROLES]
        if fields:
            yield "\n".join(fields)
        if not bydoc[doc]:
            yield "尚未获得可用章节，请复查原件和读取记录。"
        for sec in bydoc[doc]:
            lvl = min(6,max(3,2+int(sec.get("level") or 1)))
            yield "#"*lvl+" "+safe(sec["title"])
            yield " · ".join(safe(v) for v in (sec["id"],sec.get("start"),sec.get("end")) if v)
            if sec.get("bridge"):
                yield "**与前文的联系**　"+safe(sec["bridge"])
            if sec.get("summary"):
                yield "**节要**　"+safe(sec["summary"])
            if sec.get("note_ids"):
                yield "**本节依据**　"+" · ".join(link(i) for i in sec["note_ids"])
            if sec.get("skip_reason"):
                yield "**未纳入的原因**　"+safe(sec["skip_reason"])
            elif not sec.get("summary") and not bysection[sec["id"]]:
                yield "本节暂无笔记。"
            for note in bysection[sec["id"]]:
                yield from entry(note)


def csv_text(value):
    # CSV viewers may evaluate seemingly textual data; index.json retains the original.
    text = string(value)
    probe = unicodedata.normalize("NFKC",text)
    probe = re.sub(r"^[\s\x00-\x1f\ufeff\u200b\u200c\u200d]+","",probe)
    return "'" + text if probe.startswith(("=","+","-","@")) or text.startswith(("\t","\r","\n")) else text


def comparison(stream, papers, sections, notes):
    titles = {p["doc"]:p.get("title") or p.get("input") for p in papers}
    paths = {s["id"]:path(s) for s in sections}
    table = csv.writer(stream, quoting=csv.QUOTE_ALL)
    table.writerow("doc title section section_path id role status text conditions metric group value ref locator reason derivation searched tags aliases links".split())
    for n in notes:
        doc,sec = n["doc"],n["section"]
        refs = n.get("evidence") or []
        for m in n.get("metrics") or [{}]:
            selected = [r for r in refs if r.get("id")==m.get("ref")] if m.get("ref") else refs
            row = [doc,titles[doc],sec,paths[sec],n["id"],n.get("role"),n.get("status"),
                   n.get("text"),n.get("conditions"),m.get("name"),m.get("group"),m.get("value"),
                   m.get("ref") or " | ".join(r["id"] for r in refs),
                   " | ".join(position(r) for r in selected),n.get("reason"),n.get("derivation")]
            row.extend(" | ".join(n.get(k) or []) for k in ("searched","tags","aliases","links"))
            table.writerow([csv_text(x) for x in row])


def export(out: Path, papers: list[dict], sections: list[dict], notes: list[dict]) -> None:
    """Sort sections in supplied order. Do not merge records from different settings."""
    out = Path(out)
    out.mkdir(parents=True,exist_ok=True)
    order = {s["id"]:i for i,s in enumerate(sections)}
    docs = {p["doc"] for p in papers}
    if len(docs)!=len(papers) or len(order)!=len(sections) or len({n["id"] for n in notes})!=len(notes):
        raise ValueError("Duplicate document, section or note ID")
    if any(s["doc"] not in docs for s in sections):
        raise ValueError("Section without document")
    for n in notes:
        sec = n.get("section")
        if sec not in order or sections[order[sec]]["doc"] != n.get("doc"):
            raise ValueError("Unknown or mismatched section for "+str(n["id"]))
    rows = sorted(notes,key=lambda n:order[n["section"]])
    index = dict(version=VERSION,papers=papers,sections=sections,notes=rows)
    with (out/"index.json").open("w",encoding="utf8") as fp:
        json.dump(index,fp,ensure_ascii=False,allow_nan=False,separators=(",",":"))
        fp.write("\n")
    with (out/"notes.md").open("w",encoding="utf8") as fp:
        for part in markdown(papers,sections,rows):
            fp.write(part+"\n\n")
    with (out/"comparison.csv").open("w",encoding="utf-8-sig",newline="") as fp:
        comparison(fp,papers,sections,rows)


def norm(text):
    return unicodedata.normalize("NFKC",one_line(text)).casefold()


def search(index,query="",role=None,doc=None,limit=10):
    """Match literal alternatives. An alias is local to its note, not a global equivalence."""
    if index.get("version") != VERSION:
        raise ValueError("Unrecognized index format")
    words = [norm(x) for x in query.split("|") if x.strip()]
    paths = {s["id"]:path(s) for s in index["sections"]}
    hits = []
    for n in index["notes"]:
        if (doc and doc!=n["doc"]) or (role and role!=n.get("role")):
            continue
        labels = (n.get("tags") or [])+(n.get("aliases") or [])
        values = [x for m in n.get("metrics") or [] for x in (m.get("name"),m.get("group"),m.get("value"))]
        fields = [("id",[n["id"]]),("label",labels),("metric",values),
                  ("text",[n.get("text"),n.get("conditions"),n.get("reason")]),
                  ("section",[paths[n["section"]]]),
                  ("evidence",[x for e in n.get("evidence") or [] for x in (e.get("id"),e.get("quote"),position(e))])]
        rank = None
        for i,(field,items) in enumerate(fields):
            for item in items:
                form = norm(item)
                for q in words:
                    if q in form:
                        hit = (int(q!=form),i,field)
                        if rank is None or hit<rank:
                            rank = hit
        if words and rank is None:
            continue
        hits.append((rank or (0,0,"filter"),n))
    hits.sort(key=lambda pair:pair[0][:2])
    return dict(total=len(hits),hits=[dict(n,matched=k[2],section_path=paths[n["section"]])
                                      for k,n in hits[:limit]])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=Path("/app/output"))
    p.add_argument("--query",default="",help="literal search, use | between alternatives")
    p.add_argument("--role")
    p.add_argument("--doc")
    p.add_argument("--limit",type=int,default=10)
    a = p.parse_args()
    if a.limit<1:
        p.error("--limit must be positive")
    try:
        idx=json.loads((a.out/"index.json").read_text(encoding="utf-8-sig"))
        print(json.dumps(search(idx,a.query,a.role,a.doc,a.limit),ensure_ascii=False))
    except (OSError,KeyError,ValueError,TypeError) as e:
        p.error(str(e))


if __name__=="__main__":
    main()
