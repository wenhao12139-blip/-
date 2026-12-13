"""Produce reversible alignments and review records; check the actual final case package."""
import re
from pathlib import Path
from collections import Counter,defaultdict
from segments import js, save, save_rows, write, read_json, load_rows, sha
from fidelity import audit
from terms import matches,audit_terms


def schema(contract):
    for _ in range(5):
        if not isinstance(contract,dict):
            break
        nested=next((contract[k] for k in ("json_schema","schema","output_schema","result.json")
                     if isinstance(contract.get(k),dict)),None)
        if nested is None:
            break
        contract=nested
    return contract


def required(contract):
    obj=schema(contract)
    if isinstance(obj,dict):
        keys=next((obj[k] for k in ("required","required_fields","fields","properties")
                   if isinstance(obj.get(k),(dict,list))),None)
        if keys is None:
            meta={"type","description","example","examples","instructions","title","version","format","notes",
                  "optional","schema_version","files","artifacts","constraints","output_file","additionalProperties"}
            keys={k:v for k,v in obj.items() if k not in meta and not k.startswith("$")}
    else:
        keys=obj
    if isinstance(keys,dict):
        keys=[k for k,v in keys.items() if not isinstance(v,dict) or v.get("required") is not False]
    fields=[]
    for item in keys if isinstance(keys,list) else []:
        if isinstance(item,dict):
            if item.get("required") is False:
                continue
            item=item.get("name") or item.get("field") or item.get("key")
        if isinstance(item,str) and re.fullmatch(r"[^\s,，:：]{1,100}",item):
            fields.append(item)
    return list(dict.fromkeys(fields))


def validate(value,definition,path,errors):
    if not isinstance(definition,dict):
        return
    typ=definition.get("type")
    actual={dict:"object",list:"array",str:"string",int:"integer",float:"number",bool:"boolean",type(None):"null"}.get(type(value))
    allowed=typ if isinstance(typ,list) else [typ]
    if typ and actual not in allowed and not (actual=="integer" and "number" in allowed):
        errors.append(f"{path} is {actual}, expected {typ}")
        return
    if "enum" in definition and value not in definition["enum"]:
        errors.append(f"{path} is outside its enum")
    if isinstance(value,dict):
        props=definition.get("properties",{})
        if not isinstance(props,dict):
            return
        for key in definition.get("required",[]) if isinstance(definition.get("required"),list) else []:
            if isinstance(key,str) and key not in value:
                errors.append(f"Missing {path}.{key}")
        for key,x in value.items():
            if definition.get("additionalProperties") is False and key not in props:
                errors.append("Unexpected "+path+"."+key)
            if key in props:
                validate(x,props[key],path+"."+key,errors)
    if isinstance(value,list):
        if len(value)<definition.get("minItems",0) or len(value)>definition.get("maxItems",len(value)):
            errors.append(f"{path} has wrong length")
        for i,x in enumerate(value):
            validate(x,definition.get("items"),f"{path}[{i}]",errors)
    if isinstance(value,str) and len(value)<definition.get("minLength",0):
        errors.append(f"{path} too short")


def compact(text):
    return re.sub(r"\s+"," ",text.strip())


def joined(rows,target):
    out=""
    for row in rows:
        if out and (not target.lower().startswith(("zh","ja","中","日","chinese","japanese"))
                    or out[-1].isascii() and row[0].isascii()):
            out+=" "
        out+=row
    return out


def review(u,t,target):
    src=u["source"]
    if not t:
        return [{"code":"missing","severity":"error","detail":"No translation for selected unit"}]
    flags=audit(src,t)
    def flag(code,note):
        flags.append(dict(code=code,severity="review",detail=note))
    if re.search(r"⟪T\d+⟫|⟦F\d+⟧",t) and not re.search(r"⟪T\d+⟫|⟦F\d+⟧",src):
        flags.append(dict(code="marker",severity="error",detail="Unresolved marker"))
    if u["kind"] not in {"equation","formula","code","reference","bibliography"}:
        latin=len(re.findall(r"[A-Za-z]{2,}",src))
        zh=lambda s:len(re.findall(r"[\u3400-\u9fff]",s))
        if compact(src)==compact(t) and (latin>=3 or zh(src)>=5):
            flag("copied","Substantial source text unchanged. Check requested language and scope.")
        elif target.lower().startswith(("zh","中","简体","繁体","chinese")) and latin>=4 and not zh(t):
            flag("language","No Chinese characters detected in a prose translation.")
        elif target.lower().startswith(("en","英")) and zh(src)>=5 and not re.search("[A-Za-z]",t):
            flag("language","No English words detected.")
        if len(src)>100 and (len(t)<len(src)*.12 or len(t)>len(src)*6):
            flag("length","Unusual length ratio. Check for omissions or added claims.")
    return flags


def export(w,run,paras,units,ledger,glossary):
    out=Path(run["out"])
    answers=ledger["answers"]
    index={u["id"]:u for u in units}
    flags,rows,groups=[],[],[]
    usage=defaultdict(list)
    repeats={}
    checked_terms=0
    term_consistent=0
    for p in paras:
        block=[]
        for uid in p["units"]:
            if uid not in index:
                continue
            u=index[uid]
            entry=answers.get(uid,{})
            t=entry.get("translation","")
            hits=matches(u,glossary)
            terms_used=list(dict.fromkeys(h["source"] for h in hits))
            for h in hits:
                usage[h["source"],h["target"]].append(uid)
            local=review(u,t,run["target"])
            if t:
                tf=audit_terms(u,t,glossary)
                local.extend(tf)
                checked_terms+=bool(hits)
                term_consistent+=bool(hits) and not tf
                if len(compact(t))>22:
                    previous=repeats.get(compact(t))
                    if previous and compact(previous["source"])!=compact(u["source"]):
                        local.append(dict(code="duplicate_target",severity="review",
                                          detail="Same translation for distinct sources: "+previous["id"]))
                    repeats[compact(t)]=u
            record=dict(u,translation=t or None,terms=terms_used,
                        note=entry.get("note",""),review=entry.get("review",""),
                        uncertainty=entry.get("uncertainty",""),flags=[x["code"] for x in local])
            rows.append(record)
            block.append(record)
            for f in local:
                state="reviewed" if record["review"] and f["severity"]=="review" else "open"
                flags.append(dict(f,id=uid,locator=u["locator"],state=state))
        if block:
            group=dict(id=p["id"],doc=p["doc"],kind=p["kind"],locator=p["locator"],
                       source=p["source"],selected=[r["id"] for r in block],
                       partial_selection=len(block)!=len(p["units"]),warnings=p.get("warnings",[]))
            # Never present discontiguous selections as one paragraph.
            group["translation"]=None if group["partial_selection"] or any(not r["translation"] for r in block) else joined([r["translation"] for r in block],run["target"])
            groups.append(group)
    common=[dict(t,unit_ids=list(dict.fromkeys(uid for uid in usage[t["source"],t["target"]]
                if not t.get("scope") or uid in t["scope"]))) for t in glossary]
    save_rows(out/"alignment.jsonl",rows)
    save_rows(out/"paragraphs.jsonl",groups)
    save(out/"glossary.json",common)
    save(out/"changes.json",ledger["changes"])
    markdown=["# "+str(run["case_id"] or "Document")+" · "+run["target"]]
    for g in groups:
        markdown.extend(["","## "+g["id"]+" · "+g["kind"],"",js(g["locator"])])
        for uid in g["selected"]:
            entry=answers.get(uid,{})
            markdown.extend(["","**"+uid+"**","",index[uid]["source"],"",entry.get("translation") or "[待核 / unresolved]"])
            for label in ("note","uncertainty","review"):
                if entry.get(label):
                    markdown.extend(["","> "+label+" — "+entry[label]])
    write(out/"bilingual.md","\n".join(markdown)+"\n")
    pending=[r["id"] for r in rows if not r["translation"]]
    notes=[dict(id=r["id"],reason=r["uncertainty"]) for r in rows if r["uncertainty"]]
    extraction=[dict(doc=d["doc"],reason=n) for d in run["documents"] for n in d["notes"]]
    extraction.extend(dict(id=g["id"],reason=n) for g in groups for n in g["warnings"])
    n_errors=sum(f["severity"]=="error" for f in flags)
    n_reviews=sum(f["severity"]=="review" and f["state"]=="open" for f in flags)
    summary=dict(selected=len(units),translated=len(units)-len(pending),missing=len(pending),
                 term_units=sum(bool(r["terms"]) for r in rows),term_units_without_alerts=term_consistent,
                 checked_term_units=checked_terms,errors=n_errors,open_reviews=n_reviews,
                 uncertainties=len(notes),extraction_notes=len(extraction),
                 flags_by_code=dict(Counter(f["code"] for f in flags)))
    report=dict(case_id=run["case_id"],summary=summary,flags=flags,missing_ids=pending,uncertainty=notes,
                extraction=extraction,scope=run["scope"],pages=run["pages"],target=run["target"])
    save(out/"audit.json",report)
    save(w/"snapshot.json",{str(f):sha(f) for f in [w/"run.json",w/"ledger.json",w/"glossary.json",
         out/"alignment.jsonl",out/"paragraphs.jsonl",out/"audit.json",out/"changes.json",out/"glossary.json",out/"bilingual.md"]})
    draft={k:None for k in required(run["contract"])}
    draft.update(case_id=run["case_id"],status="partial",
                 sources=[{k:d[k] for k in ("doc","input","sha256") if k in d} for d in run["documents"]],
                 changes=ledger["changes"],uncertainty=notes+extraction+[dict(reason="Review contract and audit before finalizing.")])
    save(w/"draft.json",draft)
    print(js(dict(summary=summary,first_issues=flags[:4],missing=pending[:10],out=str(out))))
    return 1 if n_errors or not units else 0


def dicts(obj):
    if isinstance(obj,dict):
        yield obj
        for v in obj.values():
            yield from dicts(v)
    elif isinstance(obj,list):
        for v in obj:
            yield from dicts(v)


def verify(case,w,run,units,ledger):
    out=Path(run["out"])
    errors,warnings=[],[]
    if not case.is_file() or sha(case)!=run["case_sha256"]:
        errors.append("No matching case.json. Prepare with the original case file.")
    for path,doc in zip(run.get("input_paths",[]),run["documents"]):
        if doc.get("sha256") and (not Path(path).is_file() or sha(Path(path))!=doc["sha256"]):
            errors.append("Input absent or changed: "+doc["doc"])
    if sha(out/"result.json")==run["draft_hash"]:
        errors.append("Replace initial result.json with the actual case result.")
    result=read_json(out/"result.json")
    if not isinstance(result,dict) or result.get("case_id")!=run["case_id"] or run["case_id"] is None:
        raise ValueError("Missing or inconsistent case_id")
    contract=run["contract"]
    keys=required(contract)
    if not keys:
        warnings.append("Review free-form output_contract and attachments manually.")
    for k in keys:
        if k not in result:
            errors.append("Missing field "+k)
        elif result[k] is None:
            warnings.append("Confirm nullable field "+k)
    spec=schema(contract)
    if isinstance(spec,dict) and isinstance(spec.get("properties"),dict):
        validate(result,spec,"result",errors)
    for name,digest in read_json(w/"snapshot.json").items():
        if not Path(name).is_file() or sha(Path(name))!=digest:
            errors.append(f"Changed since audit: {Path(name).name}. Re-run audit.")
    report=read_json(out/"audit.json")
    state=str(result.get("status",result.get("run_status",""))).lower()
    complete=state in {"complete","completed","success","ok","成功","完成"}
    if not state:
        warnings.append("Check case-specific status field")
    if complete and (report["summary"]["errors"] or not units or
                     any(not d["available"] for d in run["documents"])):
        errors.append("Success inconsistent with missing input or unresolved fidelity errors.")
    if not complete and not result.get("uncertainty") and not result.get("reason"):
        warnings.append("Explain partial status, affected locations and next steps")
    if report["summary"]["open_reviews"] or report["extraction"] or report["uncertainty"]:
        warnings.append("Review audit.json flags and source extraction coverage")
    indexed={u["id"]:u for u in units}
    align=list(load_rows(out/"alignment.jsonl"))
    if [x["id"] for x in align]!=list(indexed):
        errors.append("Missing, reordered or duplicated alignment")
    for row in align:
        uid=row["id"]
        if (uid not in indexed or any(row[k]!=indexed[uid][k] for k in ("source","locator","start","end")) or
                row["translation"]!=(ledger["answers"].get(uid,{}).get("translation") or None)):
            errors.append("Inconsistent evidence "+uid)
    verified=0
    cited=set()
    for item in dicts(result):
        uid=item.get("unit_id",item.get("id"))
        if not isinstance(uid,str) or not re.fullmatch(r"d\d+p\d+s\d+",uid):
            continue
        if uid not in indexed:
            errors.append("Unrecognized evidence ID "+uid)
            continue
        if not any(k in item for k in ("source","quote","translation","locator","page","block_id")):
            continue
        u=indexed[uid]
        cited.add(uid)
        for field in ("quote","source"):
            if field in item and isinstance(item[field],str) and compact(item[field]) not in compact(u["source"]):
                errors.append("Mismatched "+field+" at "+uid)
        if "translation" in item and item["translation"]!=(ledger["answers"].get(uid,{}).get("translation") or None):
            errors.append("Translation differs from alignment at "+uid)
        if "doc" in item and item["doc"]!=u["doc"]:
            errors.append("Incorrect document at "+uid)
        for loc in (item,item.get("locator",{})):
            if not isinstance(loc,dict):
                continue
            for key in ("page","block_id","row","col","bbox","line_start","line_end","pointer","source_id"):
                if key in loc and key in u["locator"] and loc[key]!=u["locator"][key]:
                    errors.append("Incorrect locator at "+uid+": "+key)
        verified+=1
    if cited and len(cited)<len(units):
        warnings.append("Some units only appear in sidecars. Check requested coverage in result.json.")
    if not verified:
        warnings.append("No inline unit ID checked. Verify the contract's links to alignment.jsonl.")
    print(js(dict(ok=not errors,case_id=run["case_id"],checked_units=len(align),
                  references=verified,errors=errors[:24],warnings=warnings[:20])))
    return int(bool(errors))
