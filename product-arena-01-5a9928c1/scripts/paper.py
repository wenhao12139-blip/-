"""Work in source order. The host agent translates the text in each batch."""
import argparse
import json
import re
import sys
from pathlib import Path
from collections import Counter

from segments import (js, save, write, read_json, save_rows, load_rows, inventory, sha,
                      select, check_inventory)
from terms import candidates, load_terms, matches, mask_terms
from fidelity import protect
import deliver

MARK = re.compile(r"⟪T\d+⟫|⟦F\d+⟧")


def prepare(a):
    w = a.work
    if (w/"run.json").exists():
        raise ValueError("Workspace already prepared. Resume with batch, or choose a fresh --work.")
    if (a.out/"result.json").exists():
        raise ValueError("Output already has result.json. Use a fresh --out for this case.")
    case=read_json(a.case) if a.case.exists() else {}
    if not isinstance(case,dict):
        raise ValueError("case.json must be an object")
    cid=case.get("case_id")
    run=dict(case_id=cid, target=a.target,contract=case.get("output_contract",{}),
             case_sha256=sha(a.case) if a.case.is_file() else None,documents=[],
             out=str(a.out.resolve()), pages=a.pages, scope="all extracted units")
    inputs=a.input or []
    if not inputs:
        if a.field:
            inputs=[a.case]
        else:
            paths=[x for x in a.case.parent.rglob("*") if x.is_file() and
                   x.suffix.lower() in {".pdf",".md",".txt",".docx",".jsonl",".json"}
                   and x.resolve()!=a.case.resolve() and x.name.lower() not in {"task.md","readme.md","config.json"}]
            if len(paths)==1:
                inputs=paths
    if not inputs:
        raise ValueError("Select actual material(s) with --input FILE or use --field PATH for inline case text.")
    if len({p.resolve() for p in inputs})!=len(inputs):
        raise ValueError("Duplicate input path")
    a.out.mkdir(parents=True,exist_ok=True)
    w.mkdir(parents=True,exist_ok=True)
    glossary=load_terms(a.terms) if a.terms else []
    draft={k:None for k in deliver.required(run["contract"])}
    draft.update(case_id=cid,status="partial",sources=[],changes=[],
                 uncertainty=["Translation pending. Verify the input and complete the original contract."])
    save(a.out/"result.json",draft)
    run["draft_hash"]=sha(a.out/"result.json")
    paras, units, docs=inventory(a,inputs)
    check_inventory(paras,units)
    run["documents"]=docs
    run["input_paths"]=[str(p.resolve()) for p in inputs]
    save_rows(w/"paragraphs.jsonl",paras)
    save_rows(w/"units.jsonl",units)
    run["hashes"]={name:sha(w/name) for name in ("paragraphs.jsonl","units.jsonl")}
    run["selected"]=[u["id"] for u in units]
    save(w/"run.json",run)
    save(w/"glossary.json",glossary)
    save(w/"ledger.json",{"answers":{},"changes":[]})
    save(w/"candidates.json",candidates(units))
    save_rows(w/"map.jsonl",(
        dict(id=p["id"],kind=p["kind"],locator=p["locator"],count=len(p["units"]),start=p["source"][:82])
        for p in paras))
    save(a.out/"input_index.json",dict(case_id=cid,documents=docs,paragraphs=len(paras),units=len(units)))
    print(js(dict(case_id=cid,target=a.target,documents=docs,paragraphs=len(paras),units=len(units),
                  by_kind=dict(Counter(u["kind"] for u in units)),required=deliver.required(run["contract"]),
                  first=units[0]["id"] if units else None,last=units[-1]["id"] if units else None)))
    return 0 if units and all(d["available"] for d in docs) else 2


def load(w):
    run=read_json(w/"run.json")
    for name,digest in run["hashes"].items():
        if digest!=sha(w/name):
            raise ValueError("Source inventory changed. Use a fresh work directory for re-extraction.")
    paras=list(load_rows(w/"paragraphs.jsonl"))
    units=list(load_rows(w/"units.jsonl"))
    check_inventory(paras,units)
    selected=set(run["selected"])
    keep=[u for u in units if u["id"] in selected]
    if len(keep)!=len(run["selected"]):
        raise ValueError("Unknown or repeated selection")
    ledger=read_json(w/"ledger.json")
    if set(ledger["answers"])-selected:
        raise ValueError("Unrecognized answers in ledger")
    glossary=load_terms(w/"glossary.json")
    all_ids={u["id"] for u in units}
    for term in glossary:
        if set(term.get("scope") or [])-all_ids:
            raise ValueError("Unknown glossary scope for "+term["source"])
    return run,paras,units,keep,ledger,glossary


def masking(u,glossary):
    if MARK.search(u["source"]):
        return u["source"],{}
    text, mapping = mask_terms(u,glossary)
    pieces=[]
    counter=0
    for part in re.split(r"(⟪T\d+⟫)",text):
        if part in mapping:
            pieces.append(part)
            continue
        masked,locked=protect(part)
        def replace(match):
            nonlocal counter
            value=locked[match[0]]
            counter+=1
            key="⟦F"+str(counter)+"⟧"
            mapping[key]=value
            return key
        pieces.append(MARK.sub(replace,masked))
    return "".join(pieces),mapping


def batch(a,run,units,keep,ledger,glossary):
    known=ledger["answers"]
    pending=[u for u in keep if u["id"] not in known or not known[u["id"]]["translation"]]
    todo=select(keep,a.ids) if a.ids else pending
    if not todo:
        print(js({"pending":0,"next":"audit"}))
        return 0
    packet=[]
    length=0
    for u in todo:
        if packet and (len(packet)>=a.limit or length+len(u["source"])>a.chars):
            break
        masked,mapping=masking(u,glossary)
        point={k:v for k,v in u["locator"].items() if k in ("page","block_id","table_id","row","col","source_id","possible_continuation_of","line","line_start","line_end","paragraph","pointer","part")}
        item=dict(id=u["id"],kind=u["kind"],source=u["source"],locator=point)
        if mapping:
            item.update(masked=masked,restore=mapping)
        found=matches(u,glossary)
        if found:
            item["terms"]=[{k:x[k] for k in ("source","target","note","accepted","lock") if x.get(k)} for x in found]
        if u["id"] in known:
            item["prior"]=known[u["id"]]
        packet.append(item)
        length+=len(u["source"])
    order={u["id"]:i for i,u in enumerate(units)}
    left,right=order[packet[0]["id"]],order[packet[-1]["id"]]
    def context(index):
        u=units[index]
        return dict(id=u["id"],source=u["source"][-420:] if index<left else u["source"][:420],
                    translation=known.get(u["id"],{}).get("translation","")[-420:])
    before=[context(i) for i in range(max(left-2,0),left) if units[i]["doc"]==units[left]["doc"]]
    after=[context(i) for i in range(right+1,min(len(units),right+3)) if units[i]["doc"]==units[right]["doc"]]
    msg=dict(target=run["target"],pending_before=len(pending),read_only_before=before,items=packet,read_only_after=after,
             instruction="Translate items only. One JSON object per line with id and translation. Preserve the exact markers or use the original facts and approved target terms. State material ambiguities in uncertainty.")
    save(a.work/"packet.json",dict(glossary=sha(a.work/"glossary.json"),items=packet))
    print(js(msg))
    return 0


def apply(a,run,keep,ledger,glossary):
    answers=ledger["answers"]
    by_id={u["id"]:u for u in keep}
    seen=set()
    packet=read_json(a.work/"packet.json") if (a.work/"packet.json").is_file() else {}
    cached={row["id"]:row for row in packet.get("items",[])}
    for row in load_rows(a.file):
        uid=row.get("id")
        if not isinstance(uid,str) or uid not in by_id or uid in seen:
            raise ValueError(f"Missing, unknown, excluded or duplicate id {uid}")
        seen.add(uid)
        u=by_id[uid]
        if "source" in row and row["source"]!=u["source"]:
            raise ValueError("Wrong source for "+uid)
        if set(row)-{"id","source","translation","note","uncertainty","review","reason"}:
            raise ValueError("Unexpected fields in "+uid+". Use translation, note, uncertainty, review, reason.")
        record={k:row.get(k,"") for k in ("translation","note","uncertainty","review")}
        if any(not isinstance(v,str) for v in record.values()):
            raise ValueError("Values must be strings at "+uid)
        text=record["translation"].strip()
        if not text and not record["uncertainty"].strip():
            raise ValueError("Missing translation needs an uncertainty explanation at "+uid)
        if MARK.search(text) and not MARK.search(u["source"]):
            if uid not in cached or packet.get("glossary")!=sha(a.work/"glossary.json"):
                raise ValueError("Stale placeholder map. Run batch again for "+uid)
            mapping=cached[uid].get("restore",{})
            if Counter(MARK.findall(text))!=Counter(mapping.keys()):
                raise ValueError("Missing, unknown or repeated marker in "+uid+". Either use every marker once or give plain text.")
            text=MARK.sub(lambda m:mapping[m[0]],text)
        record["translation"]=text
        prev=answers.get(uid)
        if prev==record:
            continue
        if prev is not None and not a.revise:
            raise ValueError("Already translated. Use --revise and give a reason for "+uid)
        reason=row.get("reason") or a.reason
        if prev is not None and (not isinstance(reason,str) or not reason.strip()):
            raise ValueError("Revision reason required for "+uid)
        if prev is not None:
            ledger["changes"].append(dict(id=uid,previous=prev,new=record,reason=reason))
        answers[uid]=record
    if not seen:
        raise ValueError("Empty translation file")
    save(a.work/"ledger.json",ledger)
    print(js(dict(accepted=len(seen),remaining=len(keep)-sum(bool(r["translation"]) for r in answers.values()))))
    return 0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="command",required=True)
    for cmd in ("prepare","scope","batch","apply","audit","check"):
        p=subs.add_parser(cmd)
        p.add_argument("--work",type=Path,default=Path("/app/work/translation"))
        if cmd in {"prepare","check"}:
            p.add_argument("--case",type=Path,default=Path("/input/case.json"))
        if cmd=="prepare":
            p.add_argument("--input",action="append",type=Path)
            p.add_argument("--out",type=Path,default=Path("/app/output"))
            p.add_argument("--field")
            p.add_argument("--target",required=True)
            p.add_argument("--terms",type=Path)
            p.add_argument("--paragraphs",action="store_true")
            p.add_argument("--pages")
            p.add_argument("--engine",default="auto",choices=["auto","pdfplumber","pymupdf","poppler"])
            p.add_argument("--lang",default="eng")
            p.add_argument("--ocr",default="auto",choices=["auto","off","always"])
            p.add_argument("--seconds",default=200,type=int)
        if cmd in {"batch","scope"}:
            p.add_argument("--ids",help="Inclusive IDs, e.g. d1p0001:d1p0006,d1p0009s1")
        if cmd=="scope":
            p.add_argument("--kinds")
            p.add_argument("--reason",required=True)
        if cmd=="batch":
            p.add_argument("--limit",type=int,default=32)
            p.add_argument("--chars",type=int,default=6000)
        if cmd=="apply":
            p.add_argument("file",type=Path)
            p.add_argument("--revise",action="store_true")
            p.add_argument("--reason")
    a=parser.parse_args()
    if a.command=="prepare":
        return prepare(a)
    w=a.work
    run,paras,units,keep,ledger,glossary=load(w)
    if a.command=="scope":
        if ledger["answers"]:
            raise ValueError("Set scope before translating")
        run["selected"]=[u["id"] for u in select(units,a.ids,a.kinds)]
        run["scope"]=dict(ids=a.ids,kinds=a.kinds,reason=a.reason)
        save(w/"run.json",run)
        chosen=set(run["selected"])
        save(w/"candidates.json",candidates([u for u in units if u["id"] in chosen]))
        print(js(dict(selected=len(run["selected"]),total=len(units))))
        return 0
    if a.command=="batch":
        return batch(a,run,units,keep,ledger,glossary)
    if a.command=="apply":
        return apply(a,run,keep,ledger,glossary)
    if a.command=="audit":
        return deliver.export(w,run,paras,keep,ledger,glossary)
    return deliver.verify(a.case,w,run,keep,ledger)


if __name__=="__main__":
    try:
        sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        print(f"{type(exc).__name__}: {exc}",file=sys.stderr)
        sys.exit(2)
