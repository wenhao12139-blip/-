"""Resolve exact, source-relative evidence and flag claims for review.

A verified quotation establishes its location. A matching number or phrase
does not establish that the source supports the interpretation.
"""
import re
import unicodedata
from copy import deepcopy


# Keep signs, decimal parts, thousands groups and exponents intact. A hyphen
# joining the endpoints of a range is treated separately from unary minus.
_NUM = re.compile(
    r"(?:(?<!\d)[+＋\-−－][ \t\u00a0]*)?"
    r"(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:[.．]\d+)?|(?<![A-Za-z\d])[.．]\d+)"
    r"(?:[eE][+\-−]?\d+|[ \t]*[×·x][ \t]*10(?:\^?\{?[+\-−]?\d+\}?|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))?"
)
_POWER = r"(?:\^?\{?[+\-−]?\d{1,2}\}?|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
_BASE = (r"(?:mmHg|ppm|ppb|dB|rpm|kcal|bar|atm|ns|hr|sec|min|hours?|seconds?|minutes?|days?|"
         r"[pnuμµmkMGTcda]?(?:mol|Hz|Pa|eV|Da|rad|g|m|L|l|K|J|W|V|F|N|S|s|M|A|T|B|C|H|Ω)|h)")
_ATOM = _BASE + _POWER + r"?(?![A-Za-z])"
_UNIT = re.compile(
    r"\s*(°\s*[CF]|℃|℉|%|％|‰|°|毫秒|微秒|纳秒|秒钟?|分钟|小时|天|毫克|微克|纳克|千克|公斤|克|"
    r"千米|公里|厘米|毫米|微米|纳米|米|毫升|微升|升|"
    + _ATOM + r"(?:(?:\s*[/·⋅]\s*" + _ATOM + r")|(?:[ \t]+" + _BASE + _POWER + r"(?![a-zA-Z]))){0,3})"
)
_ALIASES = dict(毫秒="ms", 微秒="μs", 纳秒="ns", 秒="s", 秒钟="s", 分钟="min",
                小时="h", 天="day", 毫克="mg", 微克="μg", 纳克="ng", 千克="kg", 公斤="kg",
                克="g", 千米="km", 公里="km", 厘米="cm", 毫米="mm", 微米="μm", 纳米="nm",
                米="m", 毫升="mL", 微升="μL", 升="L", second="s", seconds="s", sec="s",
                minute="min", minutes="min", hour="h", hours="h", hr="h", days="day", ml="mL")
_OP = re.compile(r"(<=|>=|[≤≥<>≠≈＜＞]|不少于|不低于|至少|不超过|不高于|至多|小于|大于|at least|at most)\s*$", re.I)
_OPS = {"<=":"≤", ">=":"≥", "不少于":"≥", "不低于":"≥", "至少":"≥", "不超过":"≤",
        "不高于":"≤", "至多":"≤", "大于":">", "小于":"<", "at least":"≥", "at most":"≤"}


def _fold(s):
    return " ".join(s.split())


def _spans(source, quote):
    """Map whitespace-collapsed matches, including overlaps, to original offsets."""
    cleaned, offsets = [], []
    for i, char in enumerate(source):
        if char.isspace():
            if cleaned and cleaned[-1] == " ":
                continue
            char = " "
        cleaned.append(char)
        offsets.append(i)
    text, target = "".join(cleaned), _fold(quote)
    if not target:
        return
    pos = text.find(target)
    if pos < 0:
        return
    # Membership in the middle of a number invalidates either boundary.
    inside = {k for m in _NUM.finditer(source) for k in range(m.start()+1, m.end())}
    while pos >= 0:
        left, right = offsets[pos], offsets[pos+len(target)-1]+1
        partial_percent = right < len(source) and source[right] in "%％‰" and source[right-1].isdigit()
        if left not in inside and right not in inside and not partial_percent:
            yield left, right
        pos = text.find(target, pos+1)


def resolve(ref, records):
    """Check a short quote and return source text with zero-based [start,end) offsets."""
    if not isinstance(ref, dict) or not isinstance(ref.get("id"), str) or ref["id"] not in records:
        raise ValueError("Unknown evidence id")
    rid = ref["id"]
    rec = records[rid]
    src, loc = rec.get("source"), rec.get("locator", {})
    if not isinstance(src, str) or not src.strip():
        raise ValueError(f"{rid}: no readable source")
    for key in ("doc", "section"):
        if key in ref and ref[key] != rec.get(key):
            raise ValueError(f"{rid}: mismatched {key}")
    loc_hint = ref.get("locator", {})
    if not isinstance(loc_hint, dict) or any(k not in loc or loc[k] != v for k,v in loc_hint.items()):
        raise ValueError(f"{rid}: mismatched locator")
    for key in ("page", "block_id", "row", "col", "table_id", "line_start", "line_end", "bbox"):
        if key in ref and ref[key] != loc.get(key):
            raise ValueError(f"{rid}: mismatched {key}")
    if "start" in ref and (type(ref["start"]) is not int or not 0 <= ref["start"] < len(src)):
        raise ValueError(f"{rid}: start must be a zero-based character offset")
    if "quote" not in ref or ref["quote"]==src:
        if ("quote" not in ref and len(src)>600) or ref.get("start",0)!=0:
            raise ValueError(f"{rid}: provide an exact, focused quote")
        a, b = 0, len(src)
    else:
        quote = ref["quote"]
        if not isinstance(quote,str) or not quote.strip():
            raise ValueError(f"{rid}: empty quote")
        hits = ((a,b) for a,b in _spans(src,quote) if ref.get("start",a)==a)
        found = next(hits,None)
        if found is None:
            raise ValueError(f"{rid}: quote missing, partial number or wrong start")
        if next(hits,None) is not None:
            raise ValueError(f"{rid}: ambiguous quote. Specify start or include more context.")
        a,b = found
    if "end" in ref and (type(ref["end"]) is not int or ref["end"]!=b):
        raise ValueError(f"{rid}: end does not match source")
    return dict(id=rid, doc=rec["doc"], section=rec["section"], locator=deepcopy(loc),
                quote=src[a:b], start=a, end=b)


def _norm(s):
    s = unicodedata.normalize("NFKC",s).replace("−","-").replace("⋅","·")
    return re.sub(r"\s+", "", s)


def _quantities(text):
    for m in _NUM.finditer(text):
        num = _norm(m[0]).replace(",","")
        unit = _UNIT.match(text,m.end())
        u = _norm(unit[1]) if unit else ""
        op = _OP.search(text[max(0,m.start()-15):m.start()])
        symbol = unicodedata.normalize("NFKC",op[1]).lower() if op else ""
        yield num, _ALIASES.get(u,u), _OPS.get(symbol,symbol)


def _verbatim(value, quote):
    """Require exact reported metric text and reject truncated units or signs."""
    for i,j in _spans(quote, value):
        # A table header may supply a unit absent from the data cell.
        if j<len(quote) and re.fullmatch("[a-zA-Z]{2}",quote[j-1:j+1]):
            continue
        if i and re.fullmatch("[a-zA-Z]{2}",quote[i-1:i+1]):
            continue
        if re.match(r"[0-9.]",value) and re.search(r"[<>≤≥≈≠＜＞]\s*$",quote[max(0,i-10):i]):
            continue
        # Includes composite units, e.g. mg must not stand for mg/L.
        if any((u:=_UNIT.match(quote,n.end())) and u.end()>j for n in _NUM.finditer(quote,i,j)):
            continue
        return True
    return False


def _flag(code, detail, severity="review"):
    return {"code":code,"severity":severity,"detail":detail}


def _metrics(note, refs):
    metrics = note.get("metrics",[])
    if not isinstance(metrics,list):
        yield _flag("metrics_format","metrics 应为数组。","error")
        return
    for i,m in enumerate(metrics,1):
        if not isinstance(m,dict) or not all(isinstance(m.get(k),str) and m[k].strip() for k in ("name","value","ref")):
            yield _flag("metric_fields",f"第 {i} 项需要 name、value 原串与 ref 段号。","error")
            continue
        candidates = [r for r in refs if r["id"]==m["ref"]]
        label = f'{m["name"]} {m["value"]} @ {m["ref"]}'
        if not candidates:
            yield _flag("metric_anchor",label+" 缺少对应的本条引文。","error")
            continue
        hits = [r for r in candidates if _verbatim(m["value"].strip(),r["quote"])]
        if not hits:
            yield _flag("metric_value",label+" 未在所指引文中完整出现。检查符号、单位和精度。","error")
            continue
        group = str(m.get("group") or "").strip()
        if group:
            # Compare only when the exact group label appears. Translated labels
            # and detached row headers need inspection by the caller.
            clauses = [s for r in hits for s in re.split(r"[。；;，]|,(?!\d)",r["quote"])]
            labels = [s for s in clauses if group.casefold() in s.casefold()]
            if labels and not any(_verbatim(m["value"].strip(),s) for s in labels):
                yield _flag("group_context",label+f" 与组名 {group} 不在同一分句，请复核数值归属。")
        for ref in hits:
            loc = ref["locator"]
            table = loc.get("table_id")
            if not table:
                continue
            near = [s["locator"] for s in refs if s["doc"]==ref["doc"]
                    and s["locator"].get("table_id")==table and s["id"]!=ref["id"]]
            if not any(h.get("col")==loc.get("col") for h in near) or not any(h.get("row")==loc.get("row") for h in near):
                yield _flag("table_context",label+" 请同时核对行名、列头、单位和脚注，跨格表头需人工判断。")
                break


_CUES = {
    "negation":r"\b(?:not|no|none|neither|without|never|cannot|failed to|lack(?:s|ed|ing)?)\b|n['’]t\b|未|并非|不|没有|无|缺乏",
    "scope":r"\b(?:only|unless|solely|except|limited to|restricted to)\b|仅|唯有|只在|只有|限于|除非|例外",
    "hedge":r"\b(?:may|might|could|likely|possibly|potentially|appears?|suggests?|uncertain)\b|可能|提示|或许|推测|似乎|尚不确定",
    "association":r"\b(?:association|associated|correlat\w*|linked)\b|相关|关联|联系",
    "cause":r"\b(?:causes?|caused|causing|results? in|leads? to|led to|induced|due to)\b|导致|造成|引起|诱发|归因于",
    "up":r"\b(?:higher|larger|greater|faster|increase[dse]?|rose|more than|above)\b|升高|增加|高于|大于|上升|更快|提高|更高",
    "down":r"\b(?:lower|smaller|fewer|slower|reduc(?:e[ds]?|tion)|decrease[ds]?|fell|less than|below)\b|降低|减少|低于|小于|下降|更慢|更低",
    "significance":r"\b(?:significant|significantly|significance)\b|显著",
}


def _cues(text):
    text = re.sub(r"(?i)\b(?:not only|no(?:t)? (?:more|less) than)\b|不仅|不但|不少于|不低于|不高于|不超过","",text)
    return {name for name,expr in _CUES.items() if re.search(expr,text,re.I)}


def _header_values(note, evidence):
    """Use only a cited, geometrically bound column heading with one explicit unit."""
    if not isinstance(note.get("metrics"),list) or not note["metrics"]:
        return
    refs={a["id"]:a for a in evidence if "id" in a}
    for m in note.get("metrics",[]):
        if not isinstance(m,dict) or not isinstance(m.get("value"),str):
            continue
        headers=m.get("column_refs") or []
        if not headers or m.get("ref") not in refs:
            continue
        loc=refs[m["ref"]]["locator"]
        if not loc.get("table_id") or not loc.get("col"):
            continue
        units=set()
        for key in headers:
            if key not in refs:
                continue
            top=refs[key]["locator"]
            if top.get("table_id")!=loc["table_id"] or top.get("row",0)>=loc.get("row",0):
                continue
            c=top.get("col",0)
            if not c<=loc["col"]<c+top.get("colspan",1):
                continue
            label=refs[key]["quote"].strip()
            parts=re.findall(r"[(（\[]([^()（）\[\]]+)[)）\]]",label)+[label]
            for v in parts:
                if _UNIT.fullmatch(v.strip()):
                    t=_norm(v)
                    units.add(_ALIASES.get(t,t))
        if len(units)==1:
            unit=next(iter(units))
            for num,u,op in _quantities(m["value"]):
                if not u:
                    yield num,unit,op


def audit(note, evidence):
    """Check notes against their resolved excerpts. Warnings require reading in context."""
    issues = list(_metrics(note,evidence))
    state = note.get("status","reported")
    if state=="not_reported":
        return issues
    if not evidence:
        issues.append(_flag("no_evidence","需提供来源或说明材料缺失。",
                            "error" if state in {"reported","inferred","conflict"} else "review"))
        return issues
    text = str(note.get("text") or "")
    conditions = str(note.get("conditions") or "")
    source = "\n".join(r["quote"] for r in evidence)
    if state=="conflict" and len(evidence)<2:
        issues.append(_flag("conflict_sources","冲突项需分别定位各方证据，或核实是否同一句中存在冲突。"))
    if state=="inferred" and not str(note.get("derivation") or "").strip():
        issues.append(_flag("inference","请记录推断所依据的前提、计算或推理，并与作者报告区分。"))
    # Summaries may omit quantities. Inspect only those asserted in the note.
    values = {q for r in evidence for q in _quantities(r["quote"])}
    values.update(_header_values(note,evidence))
    for n,u,op in dict.fromkeys(list(_quantities(text))+list(_quantities(conditions))):
        if (n,u,op) in values:
            continue
        label = op+n+u
        if not any(num==n for num,unit,sym in values):
            msg = "检查是否有来源或明确推导及舍入依据。"
            issues.append(_flag("quantity",label+" "+msg))
        elif u and not any((num,unit)==(n,u) for num,unit,sym in values):
            issues.append(_flag("unit",label+" 核对量纲、单位、数值配对及换算依据。"))
        elif any(sym!=op and (sym or op) for num,unit,sym in values if num==n):
            issues.append(_flag("comparator",label+" 核对上下界、近似符与不等号。"))
        elif not u and any(unit for num,unit,sym in values if num==n):
            issues.append(_flag("unit_omitted",label+" 核对是否需保留单位及百分号。"))
    left,right = _cues(source), _cues(text+"\n"+conditions)
    if state in {"reported","inferred"} and note.get("role") in {"finding","conclusion","limitation"}:
        if "negation" in left ^ right:
            issues.append(_flag("negation","检查否定是否保留，区分未发现差异与证明无差异。"))
        if "scope" in left-right:
            issues.append(_flag("scope","核对人群、前提、例外与适用范围是否遗漏。"))
        if "hedge" in left-right:
            issues.append(_flag("hedge","原文有不确定语气。核实结论强度。"))
        if "cause" in right-left and "negation" not in right:
            issues.append(_flag("causality","检查研究设计与证据能否支持因果表述，避免将相关写成因果。"))
        if "significance" in right-left:
            issues.append(_flag("significance","核实显著性的依据、检验和阈值。"))
        if (left & {"up","down"},right & {"up","down"}) in [({"up"},{"down"}),({"down"},{"up"})]:
            issues.append(_flag("direction","比较方向可能相反。核对对照、变量、指标定义和分母。"))
    return issues
