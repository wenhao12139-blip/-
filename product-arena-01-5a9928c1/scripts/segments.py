"""Deterministic source inventory. Offsets always point into the stored paragraph."""
import re
import hashlib
import json
from pathlib import Path

END = re.compile(r"""[。？！!?]+[”’」』'")）\]]*|[.]+[”’'")\]]*(?=\s+|$)""")
ABBR = re.compile(r"(?i)(?:\b(?:figs?|eqs?|refs?|no|vol|pp?|e\.g|i\.e|cf|vs|dr|mr|prof|approx|supp|sec|et al)|\b[a-z]|(?:\b[a-z]\.)+[a-z])\.$")
PROTECTED = re.compile(r"\$\$.*?\$\$|(?<!\\)\$[^\n$]+?\$|\\\(.*?\\\)|\\\[.*?\\\]|`[^`\n]+`|https?://\S+",re.S)


def spans(text, kind, paragraph_only):
    start = 0
    guard = list(PROTECTED.finditer(text))
    if not paragraph_only and kind not in {"equation","formula","code","table_cell","reference","bibliography"}:
        for match in END.finditer(text):
            end = match.end()
            if end == len(text) or any(m.start()<=match.start()<m.end() for m in guard):
                continue
            if match[0].startswith(".") and ABBR.search(text[:end]):
                continue
            if kind in {"caption","heading","list_item"} and re.fullmatch(
                    r"(?i)\s*(?:(?:tab(?:le)?|fig(?:ure)?|scheme|表|图)\.?\s*)?(?:[a-z]?\d+(?:[.-]\d+)*(?:[a-z]|\([a-z]\))?|[ivx]+)[.。]",
                    text[start:end]):
                continue
            if text[start:end].strip():
                yield start,end
            start = end
            while start<len(text) and text[start].isspace():
                start += 1
    if text[start:].strip():
        yield start,len(text)


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda:stream.read(2**20), b""):
            h.update(part)
    return h.hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_rows(path):
    with path.open(encoding="utf-8-sig") as stream:
        for i,line in enumerate(stream,1):
            if not line.strip():
                continue
            try:
                val = json.loads(line)
            except ValueError as exc:
                raise ValueError(f"{path.name} line {i}: {exc}") from exc
            if not isinstance(val,dict):
                raise ValueError(f"{path.name} line {i}: expected one object")
            yield val


def js(obj, indent=None):
    return json.dumps(obj, ensure_ascii=False, indent=indent, allow_nan=False)


def write(path, text):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_name(path.name+".tmp")
    tmp.write_text(text,encoding="utf8")
    tmp.replace(path)


def save(path,obj):
    write(path,js(obj,2)+"\n")


def save_rows(path,rows):
    write(path,"".join(js(r)+"\n" for r in rows))


def inventory(args, inputs):
    import sources
    paragraphs, units, docs = [], [], []
    for idx,path in enumerate(inputs,1):
        doc = "d"+str(idx)
        info = {"doc":doc,"input":path.name,"notes":[]}
        docs.append(info)
        try:
            info["sha256"] = sha(path)
            records, notes = sources.extract(path,args)
            info["notes"] = notes
        except Exception as exc:
            info["notes"] = [f"{type(exc).__name__}: {str(exc)[:300]}"]
            info["available"] = False
            continue
        info["available"] = bool(records)
        if not records:
            info["notes"].append("No readable source units. Inspect material, language or extraction dependencies.")
        for i, rec in enumerate(records,1):
            text = rec["source"]
            if not text.strip():
                info["notes"].append("Empty source at "+str(rec.get("locator",i)))
                continue
            pid = f"{doc}p{i:04d}"
            para = dict(rec, id=pid,doc=doc,ordinal=i,units=[])
            paragraphs.append(para)
            for j,(a,b) in enumerate(spans(text,rec["kind"],args.paragraphs),1):
                uid = f"{pid}s{j}"
                para["units"].append(uid)
                units.append(dict(id=uid,doc=doc,paragraph=pid,kind=rec["kind"],
                                  locator=rec["locator"],source=text[a:b],start=a,end=b))
    return paragraphs, units, docs


def select(units, ranges=None, kinds=None):
    if kinds:
        allowed = set(kinds.split(","))
        if allowed - {u["kind"] for u in units}:
            raise ValueError("Unknown kind(s): "+str(allowed-{u["kind"] for u in units}))
    else:
        allowed = None
    selected = set()
    if ranges:
        lookup = {}
        for i,u in enumerate(units):
            for key in (u["id"],u["paragraph"]):
                lookup.setdefault(key,[]).append(i)
        for part in ranges.split(","):
            a,_,b = part.strip().partition(":")
            if a not in lookup or b and b not in lookup:
                raise ValueError("Unknown source range "+part)
            first,last=lookup[a][0],lookup[b or a][-1]
            if first>last:
                raise ValueError("Reversed range "+part)
            selected.update(range(first,last+1))
    keep=[u for i,u in enumerate(units) if (not ranges or i in selected)
          and (allowed is None or u["kind"] in allowed)]
    if units and not keep:
        raise ValueError("Empty selection")
    return keep


def check_inventory(paras,units):
    indexed = {u["id"]:u for u in units}
    if len(indexed)!=len(units) or [u["id"] for u in units]!=[uid for p in paras for uid in p["units"]]:
        raise ValueError("Unit IDs do not match the paragraph inventory.")
    for para in paras:
        pos=0
        s=para["source"]
        for uid in para["units"]:
            u=indexed[uid]
            a,b=u["start"],u["end"]
            if (a<pos or b<=a or s[pos:a].strip() or s[a:b]!=u["source"] or
                    u["paragraph"]!=para["id"] or u["locator"]!=para["locator"]):
                raise ValueError("Source slice mismatch at "+uid)
            pos=b
        if s[pos:].strip():
            raise ValueError("Unassigned source tail at "+para["id"])
