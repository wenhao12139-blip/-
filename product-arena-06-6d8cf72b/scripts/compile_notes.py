"""Resolve and validate author-supplied claims before projecting a notebook."""
import re
from collections import Counter,defaultdict
from pathlib import Path
from library import save
import evidence
import views

ROLES=("question","data","method","finding","conclusion","limitation","concept","other")
STATES=("reported","inferred","uncertain","conflict","not_reported")


def strings(value,where):
    if not isinstance(value,list) or not all(isinstance(s,str) and s.strip() for s in value):
        raise ValueError(where+" must be an array of nonempty strings")
    return value


def clean(v):
    return re.sub(r"\s+"," ",v).casefold().strip()


def check_cell(m,anchors):
    """Optional explicit bindings for row labels and multi-level column headers."""
    refs={a["id"]:a["locator"] for a in anchors}
    cell=refs[m["ref"]]
    labels=[("col",x) for x in strings(m.get("column_refs",[]),"column_refs")]
    if m.get("row_ref"):
        labels.append(("row",m["row_ref"]))
    for axis,key in labels:
        other=refs.get(key,{})
        if (not cell.get("table_id") or key==m["ref"] or axis not in cell or axis not in other
            or any(cell.get(k)!=other.get(k) for k in ("table_id","part","page"))):
            raise ValueError(f"{key} must be a different cited cell from the same table")
        if not other[axis]<=cell[axis]<other[axis]+other.get(axis+"span",1):
            raise ValueError(f"{key} does not cover the {axis} of {m['ref']}")
        if axis=="row" and m.get("group"):
            original=m.get("group_source") or m["group"]
            if not isinstance(original,str) or not any(clean(a["quote"]) in clean(original) for a in anchors if a["id"]==key):
                raise ValueError(f"Group for {m['ref']} must include the quoted row label {key}. For translations supply group_source.")


def compare(notes):
    aliases,measurements,duplicate=defaultdict(set),defaultdict(list),{}
    checks=[]
    for n in notes:
        nid=n["id"]
        def alert(code,detail):
            checks.append(dict(code=code,id=nid,severity="review",detail=detail))
        k=(n["doc"],clean(n["text"]),clean(n["conditions"]))
        if k in duplicate:
            alert("repeated","Check repeated claim with "+duplicate[k])
        duplicate[k]=nid
        if n["role"]=="concept" and n["tags"]:
            for alias in n["aliases"]:
                aliases[clean(alias)].add(clean(n["tags"][0]))
        for m in n["metrics"]:
            k=(n["doc"],clean(m["name"]),clean(m.get("group","")),clean(n["conditions"]))
            for prev,value in measurements[k]:
                if value!=clean(m["value"]):
                    alert("metric_difference",f"Compare {prev} and {nid}: verify endpoint, group, unit, time and denominator.")
                    break
            measurements[k].append((nid,clean(m["value"])))
    for alias,choices in aliases.items():
        if len(choices)>1:
            checks.append(dict(code="ambiguous_alias",id=alias,severity="review",
                               detail="Different candidate meanings: "+", ".join(sorted(choices))))
    return checks


def compile_book(state,records,sections,draft):
    if not isinstance(draft,dict) or not isinstance(draft.get("notes"),list):
        raise ValueError("Draft needs a notes array")
    sec={s["id"]:dict(s,note_ids=[],summary="",bridge="") for s in sections}
    papers=[dict(p) for p in state["papers"]]
    docs={p["doc"]:p for p in papers}
    by_id={}
    findings=[]
    issues=strings(draft.get("uncertainty",[]),"uncertainty").copy()
    changes=strings(draft.get("changes",[]),"changes").copy()
    for doc,p in docs.items():
        for t in p["notes"]:
            findings.append(dict(id=doc,code="source_check",severity="review",detail=str(t)))
        if not p["available"]:
            issues.append(f"{doc}: no readable material. Check the source and extraction.")
    # An observation is anchored to its own paper. Use links for other studies.
    for j,spec in enumerate(draft["notes"],1):
        if not isinstance(spec,dict):
            raise ValueError(f"Expected object for note {j}")
        n=dict(spec)
        uid=n.get("id")
        if not isinstance(uid,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*",uid) or uid in by_id:
            raise ValueError(f"Invalid or duplicate note id {uid!r}")
        by_id[uid]=n
        n.setdefault("status","reported")
        if n.get("role") not in ROLES or n["status"] not in STATES:
            raise ValueError(uid+": invalid role or status")
        for k in ("conditions","reason","derivation","text"):
            if not isinstance(n.setdefault(k,""),str):
                raise ValueError(uid+": invalid "+k)
        if not n["text"].strip():
            raise ValueError(uid+": missing note text")
        for k in ("aliases","tags","links","searched"):
            n[k]=strings(n.get(k,[]),uid+"."+k)
        refs=n.get("evidence",[])
        if not isinstance(refs,list):
            raise ValueError(uid+": evidence must be a list")
        anchors=[]
        for r in refs:
            r={"id":r} if isinstance(r,str) else r
            if not isinstance(r,dict) or not isinstance(r.get("id"),str) or r["id"] not in records:
                raise ValueError(uid+": unknown evidence ID "+str(r))
            try:
                ref=evidence.resolve(r,records)
            except (KeyError,ValueError,TypeError) as exc:
                raise ValueError(uid+" @ "+r["id"]+": "+str(exc)) from exc
            src=records[ref["id"]]
            # Anchor identity is based on the source, not user-supplied page metadata.
            if any(k in r and r[k]!=src[k] for k in ("doc","section","locator")):
                raise ValueError(uid+": conflicting source locator")
            if any(k in r and r[k]!=src["locator"].get(k) for k in ("page","row","col","bbox","block_id")):
                raise ValueError(uid+": conflicting page, box or cell")
            if src["source"][ref["start"]:ref["end"]]!=ref["quote"]:
                raise ValueError(uid+": unresolved quote offsets")
            if any(ref["id"]==x["id"] and ref["start"]==x["start"] for x in anchors):
                raise ValueError(uid+": duplicate anchor")
            if src.get("warnings"):
                ref["warnings"]=src["warnings"]
                findings.append(dict(id=uid,ref=ref["id"],severity="review",code="source_warning",detail=" | ".join(src["warnings"])))
            anchors.append(ref)
        n["evidence"]=anchors
        if n["status"]=="not_reported":
            if not n["searched"] or not n["reason"].strip():
                raise ValueError(uid+": give searched section IDs and reason for non-reporting")
            if set(n["searched"])-sec.keys():
                raise ValueError(uid+": unknown searched section")
            issues.append(uid+" — "+n["reason"])
        elif not anchors:
            raise ValueError(uid+": positive claims need evidence")
        if n["status"] in {"uncertain","inferred","conflict"}:
            if not n["reason"].strip():
                raise ValueError(uid+": explain the uncertainty or inference")
            if n["status"]!="inferred":
                issues.append(uid+" — "+n["reason"])
        if n["status"]=="conflict" and len(anchors)<2:
            raise ValueError(uid+": cite both sides of a conflict")
        sid=n.get("section") or (anchors[0]["section"] if anchors else n["searched"][0])
        if sid not in sec:
            raise ValueError(uid+": unknown section")
        doc=sec[sid]["doc"]
        if n.get("doc",doc)!=doc or any(a["doc"]!=doc for a in anchors) or any(
                x not in sec or sec[x]["doc"]!=doc for x in n["searched"]):
            raise ValueError(uid+": document mismatch. Split claims and link the notes.")
        if anchors and sid not in {a["section"] for a in anchors}:
            raise ValueError(uid+": selected section must contain cited evidence")
        n.update(doc=doc,section=sid)
        if n["status"]=="not_reported" and n.get("metrics"):
            raise ValueError(uid+": an unreported field cannot carry a reported measurement")
        if n["status"]=="not_reported" and not docs[doc]["available"]:
            raise ValueError(uid+": inaccessible material cannot establish non-reporting")
        if not isinstance(n.setdefault("metrics",[]),list):
            raise ValueError(uid+": metrics must be an array")
        for m in n["metrics"]:
            if not isinstance(m,dict) or not all(isinstance(m.get(k),str) and m[k].strip() for k in ("name","value","ref")):
                raise ValueError(uid+": metrics need name, literal value and ref strings")
            if m["ref"] not in {a["id"] for a in anchors} or not isinstance(m.get("group",""),str):
                raise ValueError(uid+": metric must point to an actual cited source")
            check_cell(m,anchors)
        if n["status"]!="not_reported":
            for f in evidence.audit(n,anchors):
                findings.append(dict(f,id=uid))
        if n["role"]=="finding" and n["status"]!="not_reported" and not n["conditions"].strip():
            findings.append(dict(id=uid,code="conditions",severity="review",detail="State scope, design, comparison and observation window where relevant."))
        if n["role"] in {"finding","conclusion"} and all(records[a["id"]]["kind"] in
                {"title","heading","header","footer","reference","bibliography"} for a in anchors) and anchors:
            findings.append(dict(id=uid,code="weak_source",severity="review",detail="Verify against the actual result, not just its heading or references."))
        sec[sid]["note_ids"].append(uid)
    for n in by_id.values():
        if n["id"] in n["links"] or set(n["links"])-by_id.keys():
            raise ValueError(n["id"]+": self-link or unknown note")
    edited=set()
    for item in draft.get("sections",[]):
        sid=item["id"]
        if sid not in sec or sid in edited:
            raise ValueError("Unknown or duplicate section "+sid)
        edited.add(sid)
        s=sec[sid]
        for k in ("summary","bridge","skip_reason"):
            val=item.get(k,"")
            if not isinstance(val,str):
                raise ValueError(sid+": "+k+" must be text")
            s[k]=val
        ids=strings(item.get("note_ids",[]),sid+".note_ids")
        if any(i not in by_id or by_id[i]["doc"]!=s["doc"] for i in ids):
            raise ValueError(sid+": unknown or cross-document note in section")
        s["note_ids"]=list(dict.fromkeys(s["note_ids"]+ids))
        if s["summary"] and not s["note_ids"]:
            raise ValueError(sid+": link summary to supporting notes")
        if s["skip_reason"] and (s["summary"] or s["note_ids"]):
            raise ValueError(sid+": both summarized and excluded")
    for s in sec.values():
        if not s.get("skip_reason") and not s["summary"]:
            findings.append(dict(id=s["id"],code="section_gap",severity="review",detail="Summarize this section or explain exclusion."))
        if s["summary"] and s["note_ids"] and not any(by_id[i]["section"]==s["id"] for i in s["note_ids"]):
            findings.append(dict(id=s["id"],code="nonlocal",severity="review",detail="Check that child notes support the section summary."))
    order={sid:i for i,sid in enumerate(sec)}
    rows=sorted(by_id.values(),key=lambda n:order[n["section"]])
    findings.extend(compare(rows))
    for p in papers:
        subset=[n for n in rows if n["doc"]==p["doc"]]
        p["fields"]={k:[n["id"] for n in subset if n["role"]==k] for k in ROLES}
        for role in ROLES[:6]:
            if not p["fields"][role] and p["available"]:
                findings.append(dict(id=p["doc"],code="field_gap",severity="review",
                                     detail="Check relevance and support for "+role))
    counts=Counter(x["code"] for x in findings)
    stats=dict(papers=len(papers),sections=len(sec),summarized=sum(bool(x["summary"]) for x in sec.values()),
               excluded=sum(bool(x.get("skip_reason")) for x in sec.values()),notes=len(rows),
               anchors=sum(len(n["evidence"]) for n in rows),metrics=sum(len(n["metrics"]) for n in rows),
               errors=sum(f["severity"]=="error" for f in findings),reviews=sum(f["severity"]=="review" for f in findings),
               by_code=dict(counts))
    if not rows:
        issues.append("No substantive notes were supplied.")
    notebook=dict(case_id=state["case_id"],papers=papers,sections=list(sec.values()),notes=rows,
                  sources=[{k:p.get(k) for k in ("doc","input","sha256")} for p in papers],
                  uncertainty=issues,changes=changes)
    return notebook,dict(summary=stats,issues=findings)


def publish(state,book,qa):
    out=Path(state["out"])
    save(out/"audit.json",qa)
    if qa["summary"]["errors"]:
        return False
    save(out/"notebook.json",book)
    views.export(out,book["papers"],book["sections"],book["notes"])
    return True
