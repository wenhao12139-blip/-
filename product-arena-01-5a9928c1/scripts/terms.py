"""Source-grounded term discovery and scoped glossary checks. No external lexicon.

A glossary is a JSON list of objects or a TSV with source,target columns. Optional
aliases, accepted, scope are lists (pipe-separated in TSV). A scoped sense
overrides the global sense for the same spelling. Only lock=true permits masking.
"""
import csv
import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path


# Replace protected spans by non-word sentinels, preserving all source offsets.
_GUARD = re.compile(
    r"⟪T\d+⟫|⟦F\d+⟧|\x60+[^\x60]*\x60+|https?://[^\s<>]+|\b10\.\d{4,9}/\S+"
    r"|\\begin\{(equation\*?|align\*?|gather\*?|math|displaymath)\}.*?\\end\{\1\}"
    r"|\\\(.*?\\\)|\\\[.*?\\\]|\$\$.*?\$\$|(?<!\\)\$[^$]+\$|<math\b.*?</math>"
    r"|\\[A-Za-z]+(?:\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\})+"
    r"|\[[^\[\]\n]{0,130}\d[^\[\]\n]{0,65}\]"
    r"|[（(][^()（）\n]{0,100}\b(?:19|20)\d{2}[a-z]?[^()（）\n]{0,45}[）)]"
    r"|[^\s,，;；。]*[=≠≤≥±∑∫≈<>^][^\s,，;；。]*", re.S)
_NO_TEXT = {"formula", "equation", "math", "code", "reference", "bibliography"}
_MARK = re.compile(r"⟪T\d+⟫|⟦F\d+⟧")
_WORD = r"[^\W\u2e80-\u9fff\uf900-\ufaff]"
_SHORT = re.compile(r"(?=[a-zA-Z0-9-]{2,16}$)(?=.*[A-Z])[A-Za-z][A-Za-z0-9-]+")
_HAN = re.compile(r"[\u3400-\u9fff]")


def _prose(text):
    return _GUARD.sub(lambda m: "\x00" * len(m[0]), text)


def _key(text):
    text = " ".join(text.split()).replace("‐", "-").replace("‑", "-")
    # Distinguish pH, CO, Co, US, us. Ordinary long title words can change case.
    sensitive = bool(_SHORT.fullmatch(text) and
                     (len(text) <= 3 or any(c.isupper() for c in text[1:])))
    return (text if sensitive else text.casefold(), sensitive)


@lru_cache(maxsize=4096)
def _pattern(text):
    value, sensitive = _key(text)
    left = r"(?<!" + _WORD + ")" if re.fullmatch(_WORD, value[0]) else ""
    right = r"(?!" + _WORD + ")" if re.fullmatch(_WORD, value[-1]) else ""
    body = re.escape(value).replace(r"\ ", r"\s+").replace(r"\-", "[-‐‑]")
    return re.compile(left + body + right, 0 if sensitive else re.I)


def _items(value):
    if not value:
        return []
    if isinstance(value, str):
        value = value.split("|")
    if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
        raise ValueError("expected a list of strings or pipe-separated values")
    return list(dict.fromkeys(x.strip() for x in value if x.strip()))


def load_terms(path):
    path = Path(path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        if path.suffix.lower() == ".tsv":
            reader = csv.DictReader(f, delimiter="\t")
            if not {"source", "target"} <= set(reader.fieldnames or []):
                raise ValueError("TSV glossary needs source and target headers")
            rows = list(reader)
        else:
            rows = json.load(f)
            if isinstance(rows, dict):
                rows = rows.get("terms")
    if not isinstance(rows, list):
        raise ValueError("Use a JSON list of terms or a terms array")
    result, seen = [], defaultdict(list)
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k].strip()
                                                for k in ("source", "target")):
            raise ValueError(f"Glossary row {i} needs nonempty source and target strings")
        lock = str(row.get("lock", "")).strip().lower()
        if lock not in ("true", "yes", "1", "", "no", "false", "0"):
            raise ValueError(f"Invalid lock flag in glossary row {i}")
        t = {k: row[k].strip() for k in ("source", "target")}
        t.update({k: _items(row.get(k)) for k in ("aliases", "accepted", "scope")})
        t.update(lock=lock in ("true", "yes", "1"), note=str(row.get("note") or ""))
        if any(_MARK.search(s) or "\x00" in s for s in
               [t["source"], t["target"]] + t["aliases"] + t["accepted"]):
            raise ValueError(f"Reserved marker in glossary row {i}")
        scope = set(t["scope"])
        for key in {_key(s) for s in [t["source"]] + t["aliases"]}:
            for prev, j in seen[key]:
                if (not scope and not prev) or (scope & prev):
                    raise ValueError(f"Ambiguous glossary rows {j} and {i} for {key[0]!r}. "
                                     "Use accepted, aliases or non-overlapping scope IDs.")
            seen[key].append((scope, i))
        result.append(t)
    return result


def _hits(text, entries, target=False):
    clean = _prose(text)
    field, extra = ("target", "accepted") if target else ("source", "aliases")
    spans = []
    for i, t in entries:
        for phrase in [t[field]] + t.get(extra, []):
            spans.extend((m.start(), m.end(), i, bool(t.get("scope")))
                         for m in _pattern(phrase).finditer(clean))
    # A longer compound claims its words before any nested match. Local senses
    # take priority only for the same length. Never rewrite out of source order.
    used, chosen = bytearray(len(text)), []
    for a, b, i, scoped in sorted(spans, key=lambda x: (x[0]-x[1], not x[3], x[0], x[2])):
        if not any(used[a:b]):
            chosen.append((a, b, i))
            used[a:b] = b"\1" * (b-a)
    return sorted(chosen)


def _source_hits(unit, terms):
    if not terms or unit.get("kind") in _NO_TEXT:
        return []
    available = ((i, t) for i, t in enumerate(terms)
                 if not t.get("scope") or unit["id"] in t["scope"])
    return _hits(unit["source"], available)


def matches(unit, terms):
    """Return each applicable entry once in source order."""
    return [terms[i] for i in dict.fromkeys(j for _, _, j in _source_hits(unit, terms))]


def mask_terms(unit, terms):
    text, mapping = unit["source"], {}
    if _MARK.search(text) or any(text.count(a) != text.count(b)
                                 for a,b in [(r"\(",r"\)"),(r"\[",r"\]")]) or text.count("$") % 2:
        return text, mapping
    parts, last = [], 0
    for a, b, i in _source_hits(unit, terms):
        t = terms[i]
        if t.get("lock") is not True or not any(ch.isalpha() for ch in text[a:b]):
            continue
        # Do not turn quantities, identifiers, or operands into prose.
        if (re.search(r"[\d$%\\{}\[\]∑≤≥><=^_±]", text[a:b]+t["target"])
                or text[:a].rstrip().endswith(tuple("=≤≥<>^∑±"))
                or text[b:].lstrip().startswith(tuple("=≤≥<>^∑±"))):
            continue
        token = "⟪T%d⟫" % (1 + len(mapping))
        mapping[token] = t["target"]
        parts.extend((text[last:a], token))
        last = b
    return "".join(parts) + text[last:], mapping


def audit_terms(unit, translation, terms):
    """Report absent or underrepresented terminology, without changing the translation."""
    hits = _source_hits(unit, terms)
    need = Counter(i for a,b,i in hits)
    found = Counter(i for a,b,i in _hits(translation, [(i,terms[i]) for i in need], True))
    flags = []
    for i,n in need.items():
        t = terms[i]
        if found[i] >= n:
            continue
        variants = [t["target"]] + t.get("accepted", [])
        a,b = next((a,b) for a,b,j in hits if j == i)
        missing = not found[i]
        # A shared target phrase or a pronoun warrants manual adjudication.
        shared = any(_pattern(v).search(_prose(translation)) for v in variants)
        flags.append(dict(code="term_missing" if missing else "term_count",
                          severity="error" if missing and t.get("lock") and not shared else "review",
                          detail=f"{unit['id']} {unit['source'][a:b]!r} → {' / '.join(variants)}. "
                                 f"Source occurrences {n}, matched translations {found[i]}.",
                          start=a, end=b, source=t["source"], expected=variants))
    return flags


# Discovery finds candidates, not authoritative translations. Preserve evidence
# from the actual unit, even if a normalized form merges line wraps and case.
_TOKEN = re.compile(r"[A-Za-zΑ-ωÀ-ÖØ-öø-ÿ][A-Za-z0-9Α-ωÀ-ÖØ-öø-ÿ]*(?:[-‐‑][A-Za-z0-9]+)*")
_STOP = set(("the a an and on or of as not in into to from for with by has have had could "
             "these this that those can may might will would it are is were was be been being "
             "our we they their which at between than but only also no did do does using "
             "et al fig figure table results showed show where when all such how each").split())
_CJK_PHRASE = re.compile(r"[\u3400-\u9fff]{2,}")
_PARTICLE = re.compile(r"的|和|与|及|为|将|于|在|由|是|了|用|对|或|中|该|其|而|可|通过|采用|表明|显示")
_DEF = re.compile(r"[（(]([^()（）\n]{2,100})[）)]")


def _short(s):
    return bool(_SHORT.fullmatch(s) and (sum(c.isupper() for c in s) >= 2 or
                                         any(c.isdigit() for c in s)))


def _expansions(text):
    for m in _DEF.finditer(text):
        inside, prefix = m[1].strip(), text[max(0,m.start()-135):m.start()].rstrip()
        words = list(_TOKEN.finditer(prefix))
        if _short(inside):
            initials = re.sub("[^a-z]", "", inside.lower())
            # Seek a matching suffix, never claim arbitrary preceding prose.
            for n in range(2, min(12,len(words))+1):
                tail = words[-n:]
                if not all(prefix[x.end():y.start()].strip() in ("","-") for x,y in zip(tail,tail[1:])):
                    break
                parts = [p for w in tail for p in w[0].lower().split("-")]
                if initials in ("".join(p[0] for p in parts),
                                "".join(p[0] for p in parts if p not in {"of","and","the","for"})):
                    yield inside, prefix[tail[0].start():]
                    break
            if re.search(r"[\u3400-\u9fff]$",prefix):
                phrase = _PARTICLE.split(re.search(r"[\u3400-\u9fff]+$",prefix)[0])[-1]
                if 2 <= len(phrase) <= 24:
                    yield inside, phrase
        elif words and _short(words[-1][0]) and words[-1].end() == len(prefix):
            parts = _TOKEN.findall(inside)
            if len(parts) > 1 and "".join(p[0] for p in parts).upper() == words[-1][0].upper():
                yield words[-1][0], inside


def candidates(units, limit=50):
    """Rank repeated phrases and abbreviation definitions, with zero-based offsets."""
    counts = Counter()
    evidence, ids, expansions = defaultdict(list), defaultdict(list), defaultdict(list)

    def add(unit, start, end):
        raw = unit["source"][start:end]
        key = _key(raw)
        counts[key] += 1
        uid = unit["id"]
        if uid not in ids[key] and len(ids[key]) < 12:
            ids[key].append(uid)
        if len(evidence[key]) < 3 and not any(x["id"]==uid for x in evidence[key]):
            evidence[key].append(dict(id=uid, start=start, end=end, quote=raw))

    for unit in units:
        if unit.get("kind") in _NO_TEXT | {"header","footer"}:
            continue
        text = _prose(unit["source"])
        for short, expanded in _expansions(text):
            defs = expansions[_key(short)]
            if not any(d["form"] == expanded for d in defs):
                defs.append(dict(id=unit["id"], form=expanded))
        run = []
        for m in _TOKEN.finditer(text):
            value = m[0]
            if run and text[run[-1].end():m.start()].strip():
                run = []
            if value.lower() in _STOP or len(value) == 1:
                run = []
                continue
            run = (run+[m])[-4:]
            if _short(value) or len(value) >= 6:
                add(unit, m.start(), m.end())
            for x in run[:-1]:
                if m.end()-x.start() <= 72:
                    add(unit, x.start(), m.end())
        for m in _CJK_PHRASE.finditer(text):
            pos = m.start()
            for split in _PARTICLE.finditer(text, m.start(), m.end()):
                if 2 <= split.start()-pos <= 14:
                    add(unit,pos,split.start())
                pos = split.end()
            if 2 <= m.end()-pos <= 14:
                add(unit,pos,m.end())
    def rank(key):
        score = min(counts[key], 50)*(1 + min(len(key[0]),30)/24 + .35*key[0].count(" "))
        return (-bool(expansions.get(key)), -score, key[0])
    results = []
    for key in sorted((k for k in counts if counts[k]>=2 or expansions.get(k)), key=rank):
        if len(results) >= limit:
            break
        item = dict(source=" ".join(evidence[key][0]["quote"].split()), count=counts[key],
                    unit_ids=ids[key], evidence=evidence[key], reason="repeated")
        if key in expansions:
            item.update(reason="possible_abbreviation", expansions=expansions[key])
        results.append(item)
    return results
