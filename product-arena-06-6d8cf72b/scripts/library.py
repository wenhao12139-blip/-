"""Material inventory and source-side retrieval. All snippets come from actual files."""
import hashlib
import json
import re
from pathlib import Path
from collections import Counter
from outline import outline
from sources import extract


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, text):
    path.parent.mkdir(parents=True,exist_ok=True)
    staged=path.with_name(path.name+".part")
    staged.write_text(text,encoding="utf8")
    staged.replace(path)


def js(value,pretty=False):
    return json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2 if pretty else None)


def save(path,value):
    write(path,js(value,True)+"\n")


def dump_rows(path,values):
    write(path,"".join(js(x)+"\n" for x in values))


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda:stream.read(2**20),b""):
            h.update(chunk)
    return h.hexdigest()


def read_ledger(work):
    state=load(work/"state.json")
    for name,expected in state["checksums"].items():
        if sha(work/name)!=expected:
            raise ValueError(f"{name} changed. Prepare a fresh index or recover the original.")
    records={}
    with (work/"source.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            item=json.loads(line)
            if item["id"] in records:
                raise ValueError("Duplicate evidence ID "+item["id"])
            records[item["id"]]=item
    return state,records,load(work/"outline.json")


CUES={
 "question":r"\b(?:question|investigat\w+|objective|hypothes\w+|aim\w*|whether|purpose|unknown|gap)\b|目的|旨在|研究问题|尚不清楚|是否|假设",
 "data":r"\b(?:datasets?|participants?|sample|cohort|records|corpus|collected|observations?|enrolled|specimens?)\b|样本|数据集|受试|入组|语料|数据来源|采集|选取|纳入|观测点",
 "method":r"\b(?:protocol|random\w+|controls?|parameters?|baseline|adjusted|trained|measured|compared|design|assumption|proof|derived|estimated|calibrat\w+|observers?|readings?)\b|采用|方法|对照|基线|参数|假定|证明|测量",
 "finding":r"\b(?:found|observed|results?|difference|increas\w+|decreas\w+|outperform\w+|confidence interval|accuracy|error|CI)\b|发现|显示|差异|降低|升高|区间|结果|平均|中位|[%±≤≥]|\d+\.\d+",
 "conclusion":r"\b(?:conclude\w*|suggest\w*|demonstrat\w+|implications?|indicate\w*)\b|结论|表明|提示|意义|推论",
 "limitation":r"\b(?:limitation\w*|bias\w*|only|however|cannot|uncertain\w*|failed|caution|threats|restricted|lack\w*|future|not|except)\b|不足|局限|仅|偏差|未能|尚未|不能|未报告|无显著|限制|例外",
 "concept":r"\b(?:defined|definition|denoted|denotes|refers to|theorem|abbreviation)\b|定义|记为|定理|指的是|称为"
}
PATTERNS={k:re.compile(v,re.I) for k,v in CUES.items()}


def signals(r):
    if r["kind"] in {"header","footer","reference","bibliography","code"}:
        return []
    return [k for k,p in PATTERNS.items() if p.search(r["source"])]


def discover(a):
    if a.input:
        return a.input
    if a.field:
        return [a.case]
    paths=sorted(p for p in a.case.parent.rglob("*") if p.is_file() and p.suffix.lower() in
                 {".txt",".md",".pdf",".docx",".tex",".json",".jsonl",".ndjson",".markdown"}
                 and p.name.lower() not in {"case.json","task.md","readme.md","config.json","rubric.md"})
    if len(paths)==1:
        return paths
    raise ValueError("Specify source file(s) with --input, or --field for inline case text.")


def index(a,case,paths):
    docs,records,sections=[],[],[]
    overrides=load(a.overrides) if a.overrides else {}
    if not isinstance(overrides,dict):
        raise ValueError("Overrides must map source IDs to heading specifications")
    if len({p.resolve() for p in paths})!=len(paths):
        raise ValueError("Same input path supplied twice")
    for n,path in enumerate(paths,1):
        doc=f"d{n}"
        meta=dict(doc=doc,input=path.name,title=path.name,available=False,notes=[],pages_requested=a.pages)
        docs.append(meta)
        try:
            meta["sha256"]=sha(path)
            rows,notes=extract(path,a)
        except (OSError,ValueError) as exc:
            meta["notes"]=[f"{type(exc).__name__}: {path.name}. Inspect file and permissions."]
            continue
        for i,row in enumerate(rows,1):
            row.update(doc=doc,id=f"{doc}p{i:04d}")
            row["signals"]=signals(row)
        meta.update(available=bool(rows),notes=notes,count=len(rows),kinds=dict(Counter(r["kind"] for r in rows)))
        if not rows:
            continue
        ids={r["id"] for r in rows}
        secs=outline(rows,doc,{k:v for k,v in overrides.items() if k in ids})
        meta["title"]=next((r["source"].strip() for r in rows[:10] if r["kind"]=="title"),
                           next((r["source"][2:].strip() for r in rows[:4] if r["source"].startswith("# ")),path.name))
        sections.extend(secs)
        records.extend(rows)
    if set(overrides)-{row["id"] for row in records}:
        raise ValueError("Unknown source ID in heading overrides")
    sec_ids=[s["id"] for s in sections]
    if len(set(sec_ids))!=len(sec_ids) or any(r["section"] not in sec_ids for r in records):
        raise ValueError("Section inventory inconsistent")
    dump_rows(a.work/"source.jsonl",records)
    save(a.work/"outline.json",sections)
    save(a.out/"materials.json",dict(case_id=case.get("case_id"),papers=docs))
    state=dict(case_id=case.get("case_id"),case_file=str(a.case.resolve()),
        case_sha256=sha(a.case) if a.case.is_file() else None,
        files=[str(p.resolve()) for p in paths],out=str(a.out.resolve()),papers=docs,
        contract=case.get("output_contract"),overrides=overrides,
        checksums={k:sha(a.work/k) for k in ("source.jsonl","outline.json")})
    save(a.work/"state.json",state)
    dump_rows(a.work/"map.jsonl",(
        {**{k:r[k] for k in ("id","kind","section","signals","locator")},
         "preview":r["source"][:90]} for r in records))
    save(a.work/"draft.json",dict(
        sections=[dict(id=s["id"],summary="",bridge="",note_ids=[]) for s in sections],
        notes=[],changes=[],uncertainty=[]))
    return state,records,sections


def select(records,a):
    items=list(records.values())
    ids=[r["id"] for r in items]
    if a.ids:
        keep=set()
        for part in a.ids.split(","):
            lo,_,hi=part.strip().partition(":")
            i,j=ids.index(lo),ids.index(hi or lo)
            if j<i:
                raise ValueError("ID range is reversed")
            keep.update(ids[i:j+1])
        items=[r for r in items if r["id"] in keep]
    if a.section:
        items=[r for r in items if r["section"]==a.section]
    if a.doc:
        items=[r for r in items if r["doc"]==a.doc]
    if a.kind:
        items=[r for r in items if r["kind"]==a.kind]
    if a.role:
        items=[r for r in items if a.role in r["signals"]]
    if a.query:
        words=[s.strip().casefold() for s in a.query.split("|") if s.strip()]
        items=[r for r in items if any(s in r["source"].casefold() for s in words)]
    if a.context:
        found={r["id"] for r in items}
        window=set()
        for i,r in enumerate(records.values()):
            if r["id"] in found:
                for uid in ids[max(0,i-a.context):i+a.context+1]:
                    if records[uid]["doc"]==r["doc"]:
                        window.add(uid)
        items=[records[uid] for uid in ids if uid in window]
    end=min(len(items),a.offset+a.limit)
    print(js(dict(total=len(items),next_offset=end if end<len(items) else None)))
    for r in items[a.offset:end]:
        print(js(r))
