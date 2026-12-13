"""Reversible scientific spans and bilingual consistency checks. Python 3.9+, offline.

Run audit on a restored translation and the unmasked source, one aligned unit
at a time. An error means that literal evidence differs. A review is a cue
for a person or model to compare meaning. Neither establishes correctness.
"""
import re
import unicodedata
from collections import Counter
from typing import NamedTuple

_MARK = re.compile(r"⟦F+\d+⟧|⟪T\d+⟫")
_MATH = (
    r"\\begin\{(?P<env>equation\*?|align(?:ed)?\*?|gather\*?|multline\*?|math|displaymath|array)\}"
    r"[\s\S]*?\\end\{(?P=env)\}|\\\[[\s\S]*?\\\]|\\\(.*?\\\)"
    r"|(?<!\\)\$\$[\s\S]+?(?<!\\)\$\$|(?<![\\$])\$(?![\s$])(?:\\\$|[^$\n])+?(?<!\\)\$"
    r"|\\(?:d?frac|sqrt|text|mathrm|mathbf|operatorname|hat|bar|vec|label|eqref|ref|autoref|tag)"
    r"(?:\[[^\]\n]*\])?(?:\{(?:[^{}\n]|\{[^{}\n]*\})*\}){1,2}"
    r"|(?<![A-Za-z])(?:[A-Za-zΑ-ω][a-z]?[₀-₉]+)+(?:[A-Z][a-z]?)?(?![A-Za-z])"
    r"|(?<![A-Za-z])(?:\\[A-Za-z]+|[A-Za-zΑ-ω])(?:[_^](?:\{[^{}\n]+\}|[A-Za-zΑ-ω0-9])|[⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)+"
    r"|(?<![A-Za-z])(?:[A-Za-zΑ-ω]\s*=\s*[A-Za-zΑ-ω]{1,3}[⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)(?![A-Za-z])"
)
_CITE = (r"[\[［【]\s*\d+(?:\s*[,;，；、–—\-−]\s*\d+)*\s*[\]］】]"
         r"|\\cite[a-zA-Z]*\*?(?:\[[^\]\n]*\]){0,2}\{[^{}\n]+\}")
_REF = (r"(?P<label>(?i:(?<![A-Za-z])(?:fig(?:ure)?s?|tab(?:le)?s?|eq(?:uation)?s?)\.?)"
        r"|图|圖|表|(?:方程|公式|等式|式))\s*"
        r"(?P<refid>(?P<paren>[(（])?(?:[A-Z]\.?)?\d+(?:[.\-]\d+)*(?:[(（][a-zA-Z][)）]|[a-zA-Z](?![a-zA-Z]))?(?(paren)[)）]))")
_NUMBER = (
    r"(?:[+＋−﹣－±\-]\s*)?(?:\d{1,3}(?:,\d{3})+|\d+)(?:[.．]\d+)?"
    r"|(?:[+＋−﹣－±\-]\s*)?[.．]\d+"
)
_EXP = (r"(?:[eE][+−-]?\d+|\s*[×x·]\s*10\s*(?:\^\{?[+−-]?\d+\}?|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+|[+−-]\d+)"
        r"|\^\{?[+−-]?\d+\}?|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)")
_SCALE = (r"(?:[pnuμµmkMGTcda]?(?:mol|kat|Hz|Pa|eV|Da|Gy|Sv|Wb|cd|rad|sr|lm|lx|"
          r"g|m|L|l|K|J|W|V|F|N|S|s|M|A|T|B|C|H|Ω)|mmHg|dB|bar|atm|rpm|ppm|ppb|"
          r"kcal|cal|Å|bp|kb|Gb|MB|GB|px|h|min|ms|hr|sec|days?|hours?|minutes?|seconds?|yr|wk)")
_POWER = r"(?:\^?\{?[−\-+]?\d{1,2}\}?|[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)"
_ATOM = _SCALE+_POWER+r"?(?![A-Za-z])"
# Space without a slash or multiplication dot is a unit join only with an exponent.
_UNIT = (r"(?:(?:°\s*[CF]|℃|℉|%|％|‰|°|倍|[-‐‑]?fold(?![a-z])|"
         r"毫秒|微秒|纳秒|秒钟?|分钟|小时|天|毫克|微克|纳克|千克|公斤|克|"
         r"千米|公里|厘米|毫米|微米|纳米|米|毫升|微升|升)|"
         + _ATOM + r"(?:(?:\s*[/·⋅]\s*" + _ATOM + r")|(?:[ \t]+" + _SCALE + _POWER + r"(?![a-zA-Z]))){0,3})")
# A slash in a prose fraction is retained in the structural audit via the individual numbers.
_QUANTITY = (r"(?P<op>(?:<=|>=|[≤≥≠≈<>＜＞≲≳])\s*)?"
             r"(?P<val>(?:" + _NUMBER + r")" + _EXP + r"?)"
             r"(?:[ \t\u00a0\u2009\u202f]*(?P<unit>" + _UNIT + r"))?")
_SCAN = re.compile("|".join("(?P<"+k+">"+v+")" for k,v in (
    ("marker",_MARK.pattern), ("formula",_MATH), ("citation",_CITE),
    ("reference",_REF), ("number",_QUANTITY))))
_ALIASES = {
    "毫秒":"ms","微秒":"μs","纳秒":"ns","秒":"s","秒钟":"s","分钟":"min","小时":"h","天":"day",
    "毫克":"mg","微克":"μg","纳克":"ng","千克":"kg","公斤":"kg","克":"g","千米":"km","公里":"km",
    "厘米":"cm","毫米":"mm","微米":"μm","纳米":"nm","米":"m","毫升":"mL","微升":"μL","升":"L",
    "sec":"s","seconds":"s","second":"s","minutes":"min","minute":"min","hr":"h","hours":"h",
    "hour":"h","days":"day","倍":"fold","-fold":"fold","ml":"mL","μl":"μL",
}
_DASH = str.maketrans("−－﹣–—‐‑，；、【】","-------,;,[ ]".replace(" ",""))


class _Match(NamedTuple):
    kind: str
    raw: str
    start: int
    end: int
    key: tuple
    mask: tuple


def _norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC",s).translate(_DASH))


def _scan(s):
    for m in _SCAN.finditer(s):
        k = m.lastgroup
        a, b = m.span()
        val = m.group()
        x, y = a, b
        if k == "marker":
            continue
        if k == "reference":
            tag = m["label"].lower()
            kind = ("figure" if tag.startswith(("fig","图","圖")) else
                    "table" if tag.startswith(("tab","表")) else "equation")
            key = kind, _norm(m["refid"]).strip("()")
            x,y = m.span("refid")
        elif k == "number":
            num = _norm(m["val"]).replace(",","")
            # 3-5 and 3–5 express an interval rather than a negative upper bound.
            if num.startswith("-") and a and s[:a].rstrip()[-1:].isdigit():
                num = num[1:]
                x = a+1
            num = num.replace("×10","e").replace("x10","e").replace("·10","e")
            num = re.sub(r"(?<=\d)E(?=[+0-9-])","e",num)
            num = re.sub(r"(?<=e)\^?[\{]?([+-]?\d+)\}?$",r"\1",num)
            op = _norm(m["op"] or "").replace("<=","≤").replace(">=","≥")
            u = _norm(m["unit"] or "").replace("⋅","·").replace("^","").replace("{","").replace("}","")
            key = op, num, _ALIASES.get(u,u)
            # Leave ordinary-language units visible for translation.
            if re.search(r"[\u3400-\u9fff]|(?:days?|hours?|minutes?|seconds?|fold)$",u):
                y = m.end("val")
        elif k == "formula":
            key = (re.sub(r"\s+"," ",val).strip(),)
        else:
            key = (_norm(val),)
        yield _Match(k,val,a,b,key,(x,y))


def protect(source: str) -> tuple[str,dict[str,str]]:
    """Replace each occurrence, even identical ones, with its own reversible key."""
    prefix = "⟦F"
    while prefix in source:
        prefix += "F"
    mapping, parts, i = {}, [], 0
    for token in _scan(source):
        x,y = token.mask
        key = prefix+str(len(mapping)+1)+"⟧"
        parts.extend([source[i:x],key])
        mapping[key] = source[x:y]
        i = y
    parts.append(source[i:])
    return "".join(parts),mapping


def restore(text: str, mapping: dict) -> str:
    """One pass. Never infer, renumber, delete or add missing placeholders."""
    return _MARK.sub(lambda m: mapping.get(m[0],m[0]),text)


def _issue(code, severity, detail, left=None, right=None):
    row = {"code":code,"severity":severity,"detail":detail}
    for name,token in (("source",left),("target",right)):
        if token:
            row[name] = token.raw[:160]
            row[name+"_span"] = [token.start,token.end]
    return row


def _diff(left,right):
    """Find remaining occurrences after exact bag matching, preserving offsets."""
    available = Counter(t.key for t in right)
    missing = []
    for t in left:
        if available[t.key]:
            available[t.key] -= 1
        else:
            missing.append(t)
    return missing


_CUES = {
    "negation":(r"\b(?:not|never|no|none|neither|nor|without|cannot|failed to|lack(?:s|ed|ing)?)\b|n['’]t\b",
                r"未|不|无|無|没有|沒有|并非|而非|並非|否定|缺乏|缺少|难以"),
    "hedge":(r"\b(?:may|might|could|possibly|possible|potential(?:ly)?|perhaps|likely|appear(?:s|ed)?|suggest(?:s|ed)?)\b",
             r"或许|可能|可望|也许|提示|似乎|推测|推測|倾向|大概|有望"),
    "scope":(r"\b(?:only|solely|exclusively|except|unless|restricted to|limited to)\b",
             r"仅|僅|唯有|只有|只是|只在|只对|只适用|只限|局限|限于|除非|除了|以外"),
    "contrast":(r"\b(?:although|even though|despite|whereas|however|nevertheless)\b",
                r"尽管|雖|虽|即使|然而|但是|但|而(?!非)|(?<!冷)却|仍然"),
    "causal":(r"\b(?:caused?|causes|causing|leads? to|led to|results? in|resulted in|induced|because|due to)\b",
              r"导致|導致|引起|造成|诱导|诱发|致使|是因为|由于|归因|所致"),
    "association":(r"\b(?:associated|associations?|correlat(?:ed|ion|es?|ions)|linked)\b",
                   r"相关|相關|关联|關聯|联系|有关|有關"),
    "lower_bound":(r"\b(?:at least|no less than|not less than)\b|≥|>=",r"至少|不低于|不少于|最少|及以上|≥|>="),
    "upper_bound":(r"\b(?:at most|no more than|not more than|up to)\b|≤|<=",r"最多|不超过|不高于|至多|最高|可达|≤|<="),
    "approximation":(r"\b(?:about|approximately|roughly|circa)\b|≈",r"大约|约|左右|大致|将近|≈"),
    "lower":(r"\b(?:lower|less|smaller|shorter|weaker|slower|fewer)\s+than\b|\bbelow\b",
             r"低于|小于|少于|短于|弱于|慢于|更低|更小|更少|更短|更弱|更慢"),
    "higher":(r"\b(?:higher|greater|more|larger|longer|stronger|faster)\s+than\b|\babove\b",
              r"高于|大于|多于|长于|强于|快于|更高|更大|更多|更长|更强|更快"),
    "respectively":(r"\brespectively\b",r"分别|分別|依次|各为"),
}


def _semantic(source,target):
    def language(s):
        han = len(re.findall(r"[\u3400-\u9fff]",s))
        if han >= 2:
            return 1
        if re.search(r"\b(?:the|of|for|was|were|is|are|did|had|to|in|a|at|only|may|no|not|without|could|might|causes?|associated|although|about|approximately|than|respectively|above|below)\b",s,re.I):
            return 0
        return None
    a,b = language(source),language(target)
    if a is None or b is None or a==b:
        return
    for tag,pair in _CUES.items():
        l,r = source,target
        if tag in {"scope","negation","lower","higher"}:
            def strip_idioms(t):
                t = re.sub(r"\b(?:not only|no(?:t)? (?:less|more) than)\b","",t,flags=re.I)
                return re.sub("不仅|不僅|不但|不低于|不少于|不超过|不高于","",t)
            l,r = strip_idioms(l),strip_idioms(r)
        left,right = re.search(pair[a],l,re.I),re.search(pair[b],r,re.I)
        if bool(left) != bool(right):
            cue = (left or right)[0]
            side = "原文" if left else "译文"
            yield _issue(tag,"review",f"{side}有“{cue}”提示。请对照上下文核实语气、条件或关系是否等价。")


def audit(source: str, translation: str) -> list[dict]:
    """Compare occurrence bags, units tied to values, then relative order and semantic cues."""
    result = []
    if not translation.strip() and source.strip():
        return [_issue("empty","error","译文为空，请回查来源并补译或标为无法判断。")]
    for marker,count in (Counter(_MARK.findall(translation))-Counter(_MARK.findall(source))).items():
        result.append(_issue("placeholder","error",f"仍有 {count} 个未回填标记 {marker}。"))
    left,right = list(_scan(source)),list(_scan(translation))
    labels = {"formula":"公式或特殊符号","reference":"图、表或公式编号","number":"数字、符号或单位","citation":"引用标记"}
    for kind,label in labels.items():
        x,y = [t for t in left if t.kind==kind],[t for t in right if t.kind==kind]
        lost,new = _diff(x,y),_diff(y,x)
        for i in range(max(len(lost),len(new))):
            l = lost[i] if i<len(lost) else None
            r = new[i] if i<len(new) else None
            code,severity = kind,"error"
            detail = label+("发生变化" if l and r else "可能遗漏" if l else "可能新增")
            if kind=="number" and l and r:
                if l.key[:2]==r.key[:2]:
                    code,detail = "unit","同一数值所配单位发生变化"
                elif l.key[1:]==r.key[1:]:
                    code,detail = "operator","数值比较关系发生变化"
            result.append(_issue(code,severity,detail+"。核对定位及原串，单位换算需单独给出依据。",l,r))
    keys = lambda seq: [(t.kind,t.key) for t in seq]
    x,y = keys(left),keys(right)
    if x!=y and Counter(x)==Counter(y):
        i = next(i for i,pair in enumerate(zip(x,y)) if pair[0]!=pair[1])
        result.append(_issue("order","review","标记数量与内容相同，但排列有变。逐一核对指代对象与数值归属。",left[i],right[i]))
    def ranges(text, sequence):
        out=[]
        for a,b in zip(sequence,sequence[1:]):
            if a.kind==b.kind=="number" and (re.fullmatch(r"(?:-|–|—|−|~|～|至|到|to)", text[a.end:b.start].strip(), re.I)
                    or (b.raw.startswith("-") and a.end==b.start and not b.key[1].startswith("-"))):
                out.append((a.key[1],b.key[1]))
        return Counter(out)
    if ranges(source,left)!=ranges(translation,right):
        result.append(_issue("range","review","核对区间端点、负号及连接词，检查范围是否误译为两个独立读数。"))
    def author_year(text):
        # Use surnames only where a year is syntactically adjacent to an author.
        pattern = (r"(?<![A-Za-z])([A-ZÀ-Þ][A-Za-zÀ-ÿ'’-]{1,40})"
                   r"(?:\s+et\s+al\.?|\s*等(?:人)?)?\s*[,，(（]\s*"
                   r"(?:[(（]\s*)?((?:19|20)\d{2}[a-z]?)\b")
        return Counter((m[1].casefold(),m[2]) for m in re.finditer(pattern,text))
    left_auth,right_auth=author_year(source),author_year(translation)
    if left_auth and left_auth!=right_auth:
        result.append(_issue("author_year","review","作者姓氏与年份组合有变。核对是否为译名、标点差异或误引。"))
    result.extend(_semantic(source,translation))
    return result


if __name__=="__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("translation",nargs="?")
    opts=parser.parse_args()
    if opts.translation is None:
        masked,mapping=protect(opts.source)
        print(json.dumps({"masked":masked,"mapping":mapping},ensure_ascii=False))
    else:
        print(json.dumps(audit(opts.source,opts.translation),ensure_ascii=False))
