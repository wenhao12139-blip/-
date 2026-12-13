"""Index papers, inspect material, assemble a grounded notebook and validate the case result."""
import argparse
import sys
from pathlib import Path

import contract
from library import load, save, js, index, discover, select, read_ledger, sha, CUES
from compile_notes import compile_book, publish


def prepare(a):
    a.work.mkdir(parents=True,exist_ok=True)
    a.out.mkdir(parents=True,exist_ok=True)
    if (a.work/"state.json").exists() or (a.out/"result.json").exists():
        raise ValueError("Use a fresh case directory. Existing work can be resumed with read/build/check.")
    case=load(a.case) if a.case.exists() else {}
    if not isinstance(case,dict):
        raise ValueError("Expected a case object")
    keys=contract.required(case.get("output_contract"))
    basic={key:None for key in keys}
    basic.update(case_id=case.get("case_id"),status="partial",sources=[],changes=[],
                 uncertainty=["Indexing pending. Read actual materials and complete output_contract."])
    save(a.out/"result.json",basic)
    try:
        paths=discover(a)
        state,records,sections=index(a,case,paths)
    except Exception as exc:
        basic["uncertainty"]=[str(exc)]
        save(a.out/"result.json",basic)
        raise
    basic.update(sources=[{k:p.get(k) for k in ("doc","input","sha256")} for p in state["papers"]],
                 uncertainty=[t for p in state["papers"] for t in p["notes"]]+["Reading and synthesis pending."])
    save(a.out/"result.json",basic)
    state["initial_result"]=sha(a.out/"result.json")
    save(a.work/"state.json",state)
    print(js(dict(case_id=state["case_id"],required=keys,records=len(records),sections=len(sections),
                  papers=[dict(doc=p["doc"],input=p["input"],available=p["available"],
                               notes=p["notes"][:4]) for p in state["papers"]],
                  outline=[{k:s[k] for k in ("id","title","start","end")} for s in sections[:25]])))
    return 0 if records and all(p["available"] for p in state["papers"]) else 2


def changed_inputs(state):
    problems=[]
    pairs=[(p,m.get("sha256")) for p,m in zip(state["files"],state["papers"])]
    pairs.append((state["case_file"],state["case_sha256"]))
    for path,expected in pairs:
        if expected and (not Path(path).is_file() or sha(Path(path))!=expected):
            problems.append("Source changed or missing: "+Path(path).name)
    return problems


def build(a,state,records,sections):
    w,out=a.work,Path(state["out"])
    errors=changed_inputs(state)
    if errors:
        raise ValueError(str(errors))
    draft_path=a.draft or w/"draft.json"
    draft=load(draft_path)
    book,qa=compile_book(state,records,sections,draft)
    stats=qa["summary"]
    good=publish(state,book,qa)
    if good:
        base={k:None for k in contract.required(state["contract"])}
        base.update(book,status="partial")
        save(w/"result-draft.json",base)
        result=out/"result.json"
        old=load(w/"export.json") if (w/"export.json").exists() else {}
        if not result.exists() or sha(result) in {state["initial_result"],old.get("draft_hash")}:
            save(result,base)
        artifacts=["notebook.json","notes.md","comparison.csv","index.json","audit.json","materials.json"]
        save(w/"export.json",dict(draft=str(draft_path.resolve()),source_hash=sha(draft_path),
             draft_hash=sha(w/"result-draft.json"),exports={name:sha(out/name) for name in artifacts}))
    print(js(dict(exported=good,summary=stats,issues=qa["issues"][:8],out=str(out))))
    return int(not good)


def objects(x):
    if isinstance(x,dict):
        yield x
        for val in x.values():
            yield from objects(val)
    elif isinstance(x,list):
        for val in x:
            yield from objects(val)


def check(a,state,records,sections):
    w,out=a.work,Path(state["out"])
    errors=changed_inputs(state)
    warnings=[]
    result=load(out/"result.json")
    if not isinstance(result,dict):
        raise ValueError("result.json must be an object")
    if result.get("case_id")!=state["case_id"] or state["case_id"] is None:
        errors.append("case_id missing or changed")
    keys=contract.required(state["contract"])
    if not keys:
        warnings.append("No explicit required fields understood. Check the original task manually.")
    for k in keys:
        if k not in result:
            errors.append("Missing result field: "+k)
        elif result[k] is None or result[k]=="":
            warnings.append("Check unfilled value: "+k)
    definition=contract.schema(state["contract"])
    if isinstance(definition,dict) and "properties" in definition:
        contract.validate(result,definition,"result",errors)
    mode=str(result.get("status",result.get("run_status",""))).casefold()
    success=mode in {"success","ok","completed","complete","成功","完成"}
    if not mode:
        warnings.append("Verify case-specific status field")
    if not success and not (result.get("reason") or result.get("uncertainty")):
        warnings.append("Document reason, affected pages and recovery for partial output")
    if not (w/"export.json").exists():
        if records or success:
            errors.append("No validated notebook. Build it from selected evidence first.")
        else:
            warnings.append("No readable records. Check unavailable status and explicit cause.")
    else:
        saved=load(w/"export.json")
        path=Path(saved["draft"])
        if sha(path)!=saved["source_hash"]:
            errors.append("Draft changed after build")
        if sha(out/"result.json") in {state["initial_result"],saved["draft_hash"]}:
            errors.append("Initial draft unchanged. Complete the actual case contract.")
        for filename,expected in saved["exports"].items():
            if not (out/filename).exists() or sha(out/filename)!=expected:
                errors.append("Missing or stale artifact "+filename)
        book,qa=compile_book(state,records,sections,load(path))
        if load(out/"notebook.json")!=book or qa!=load(out/"audit.json"):
            errors.append("Recomputed notebook or evidence audit differs. Rebuild.")
        if qa["summary"]["errors"]:
            errors.append("Unresolved source errors")
        if qa["summary"]["reviews"]:
            warnings.append("Check review items in audit.json, including excluded or absent roles.")
        if success and (not book["notes"] or any(not p["available"] for p in book["papers"])):
            errors.append("Success inconsistent with missing material or empty notes.")
        if book["uncertainty"] and not result.get("uncertainty"):
            warnings.append("Verify that case-specific output retains all uncertainties")
        known={n["id"]:n for n in book["notes"]}
        original_sections={s["id"]:s for s in book["sections"]}
        source_hash={p["doc"]:p.get("sha256") for p in book["papers"]}
        if isinstance(result.get("notes"),list) and all(
                isinstance(n,dict) and "id" in n and "role" in n for n in result["notes"]):
            copy_ids=[n["id"] for n in result["notes"]]
            if len(copy_ids)!=len(set(copy_ids)):
                errors.append("Duplicate inline note IDs")
            if set(copy_ids)-set(known):
                errors.append("Unknown inline note ID")
            if set(known)-set(copy_ids):
                warnings.append("Some notes only appear in notebook.json. Verify coverage.")
        if isinstance(result.get("sections"),list) and result["sections"] and all(
                isinstance(s,dict) and s.get("id") for s in result["sections"]):
            ids=[s["id"] for s in result["sections"]]
            original=[s["id"] for s in book["sections"]]
            if set(ids)<=set(original) and ids!=[x for x in original if x in ids]:
                errors.append("Section order or multiplicity inconsistent with input")
        for obj in objects(result):
            if isinstance(obj.get("doc"),str) and "sha256" in obj:
                doc=obj["doc"]
                if doc in source_hash and obj["sha256"]!=source_hash[doc]:
                    errors.append("Incorrect material hash for "+doc)
            if "note_ids" in obj and isinstance(obj["note_ids"],list):
                for nid in obj["note_ids"]:
                    if isinstance(nid,str) and nid not in known:
                        errors.append("Unknown note reference "+nid)
            rid=obj.get("id")
            if not isinstance(rid,str):
                continue
            if rid in original_sections and "summary" in obj:
                for k in ("summary","bridge","start","end","note_ids","title","path","doc"):
                    if k in obj and obj[k]!=original_sections[rid].get(k):
                        errors.append(f"Changed section field {k} at {rid}")
            if rid in known and "role" in obj and "text" in obj:
                for k in ("text","role","doc","section","status","conditions","metrics","links"):
                    if k in obj and obj[k]!=known[rid].get(k):
                        errors.append(f"Changed note field {k} at {rid}")
                if isinstance(obj.get("evidence"),list):
                    pairs=[(r.get("id"),r.get("quote")) if isinstance(r,dict) else (r,None) for r in obj["evidence"]]
                    expected=[(r["id"],r["quote"]) for r in known[rid]["evidence"]]
                    if len(pairs)!=len(expected) or any(
                            pid!=eid or (q is not None and q!=eq) for (pid,q),(eid,eq) in zip(pairs,expected)):
                        errors.append("Evidence linked to a different note: "+rid)
                    if expected and not obj["evidence"]:
                        errors.append("Empty inline evidence for "+rid)
            if "quote" in obj:
                if rid not in records:
                    errors.append("Unknown cited paragraph "+rid)
                    continue
                r=records[rid]
                from evidence import resolve
                try:
                    match=resolve(obj,records)
                    if any(k in obj and obj[k]!=match[k] for k in ("locator","doc","section","start","end")):
                        errors.append("Incorrect evidence location "+rid)
                    if any(k in obj and r["locator"].get(k)!=obj[k] for k in ("page","row","col","block_id","bbox")):
                        errors.append("Incorrect page, block or cell "+rid)
                except (ValueError,KeyError,TypeError):
                    errors.append("Invalid quote at "+rid)
    print(js(dict(case_id=state["case_id"],ok=not errors,errors=errors[:25],warnings=warnings[:25])))
    return int(bool(errors))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest="command",required=True)
    for command in ("prepare","read","build","check"):
        p=subs.add_parser(command)
        p.add_argument("--work",type=Path,default=Path("/app/work/notes"))
        if command=="prepare":
            p.add_argument("--case",type=Path,default=Path("/input/case.json"))
            p.add_argument("--input",type=Path,action="append",help="One actual input, repeat for more papers")
            p.add_argument("--field",help="Path to source records nested in JSON")
            p.add_argument("--out",type=Path,default=Path("/app/output"))
            p.add_argument("--overrides",type=Path,help="JSON mapping paragraph IDs to verified headings or null")
            p.add_argument("--pages",help="Physical PDF pages, e.g. 1,3-5")
            p.add_argument("--engine",default="auto",choices=["auto","pdfplumber","pymupdf","poppler"])
            p.add_argument("--ocr",default="auto",choices=["auto","always","off"])
            p.add_argument("--lang",default="eng")
            p.add_argument("--seconds",type=int,default=240)
        elif command=="read":
            p.add_argument("--doc")
            p.add_argument("--section")
            p.add_argument("--kind")
            p.add_argument("--role",choices=list(CUES))
            p.add_argument("--ids",help="Inclusive and ordered, e.g. d1p0002:d1p0008,d1p0011")
            p.add_argument("--query",help="Pipe-separated literal alternatives")
            p.add_argument("--limit",type=int,default=15)
            p.add_argument("--offset",type=int,default=0)
            p.add_argument("--context",type=int,default=0)
        elif command=="build":
            p.add_argument("--draft",type=Path)
    args=parser.parse_args()
    if args.command=="prepare":
        return prepare(args)
    state,records,sections=read_ledger(args.work)
    if args.command=="read":
        if args.limit<=0 or min(args.context,args.offset)<0:
            parser.error("Invalid limit, context or offset")
        select(records,args)
        return 0
    if args.command=="build":
        return build(args,state,records,sections)
    return check(args,state,records,sections)


if __name__=="__main__":
    try:
        sys.exit(main())
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError) as exc:
        print(f"{type(exc).__name__}: {exc}",file=sys.stderr)
        sys.exit(2)
