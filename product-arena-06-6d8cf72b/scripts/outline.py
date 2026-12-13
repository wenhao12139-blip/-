"""Infer original section boundaries, preserving all source records in order."""
import re

_SKIP = {"header","footer","footnote","endnote","table","table_cell","figure_label",
         "equation","formula","caption","code","image","authors","affiliation","reference"}
_LABEL = re.compile(
    r"(?:abstract|summary|keywords?|introduction|background|motivation|related work|"
    r"research questions?|objectives?|literature review|theory|preliminaries|"
    r"(?:materials? (?:and|&) )?methods?|methodology|model|data(?: and methods)?|"
    r"experimental (?:design|setup|section)|experiments?|evaluation|analysis|"
    r"results?(?: (?:and|&) discussion)?|findings|discussion|limitations?|"
    r"threats to validity|implications|conclusions?(?: and future work)?|future work|"
    r"acknowledg(?:e)?ments?|data availability|references|bibliography|"
    r"supplementary (?:material|information)|appendix(?: [A-Z\d])?|"
    r"摘\s*要|关键词|引言|绪论|前言|背景|研究背景|文献综述|相关工作|研究问题|"
    r"材料与方法|研究方法|方法|方法与数据|数据与方法|数据来源|理论基础|实验设计|"
    r"实验|结果|结果与讨论|讨论|结论|总结|展望|结论与展望|局限(?:性)?|"
    r"研究局限(?:性)?|不足与展望|致谢|参考文献|附录(?:\s*[A-Z\d])?|补充材料)", re.I)
_DEC = re.compile(r"^((?:[A-Z]\.)?\d{1,2}(?:\.\d{1,2}){0,6})(?:[.、．:：]?\s+|[、．]|(?=[\u3400-\u9fff]))(.+)")
_CHNUM = r"[一二三四五六七八九十百零〇\d]+"
_TEX = re.compile(r"^\\(title|chapter|section|subsection|subsubsection|paragraph)\*?\s*\{(.+?)\}\s*(?:\\label\{[^}]+\})?$")


def _flat(text):
    return " ".join(text.split())


def _level(title):
    """Numbering can refine a PDF font-level guess. Avoid data, dates and prose."""
    if len(title)>130 or re.search(r"[;。；，!?！？.]$|\.{4}|[=≤≥±%]", title):
        return None
    if re.match("第"+_CHNUM+"章",title):
        return 1
    if re.match("第"+_CHNUM+"节", title) or re.match(r"^[（(]"+_CHNUM+r"[)）]",title):
        return 2
    if re.match("^"+_CHNUM+r"、\D", title) or re.match(r"^[IVX]+\.\s+\w", title):
        return 1
    if re.match(r"^(?:appendix\s+[A-Z\d]|附录\s*[A-Z\d])(?:[.．:：–—-]\s*|\s+)\w",title,re.I):
        return 1
    number = _DEC.match(title)
    if number:
        label, tail = number.groups()
        if _LABEL.fullmatch(tail) or re.match(r"[A-Z\u3400-\u9fff]",tail):
            return label.count(".")+1
    return None


def _boundary(r):
    kind, loc = r.get("kind"),r.get("locator",{})
    if kind in _SKIP:
        return None
    text=r["source"].strip()
    if not text:
        return None
    lines=text.splitlines()
    first=lines[0].strip()
    md=re.match(r"^(#{1,6})\s+(.+?)\s*$",first)
    if md:
        return re.sub(r"\s+#+$","",md[2]),len(md[1]),"markdown"
    if len(lines)==2 and re.fullmatch(r"=+|-{3,}",lines[1].strip()):
        return first,1 if "=" in lines[1] else 2,"setext"
    tex=_TEX.match(first)
    if tex:
        return tex[2],{"title":1,"chapter":1,"section":1,"subsection":2,
                       "subsubsection":3,"paragraph":4}[tex[1]],"tex"
    style=re.fullmatch(r"(?:heading|标题)[ _-]?(\d)",str(loc.get("style","")),re.I)
    if style:
        return _flat(text),max(1,int(style[1])),"docx_style"
    if kind in {"title","heading"}:
        title=_flat(text)
        depth=len(re.findall(r"/sections/\d+(?=/)",str(loc.get("pointer",""))))
        level=_level(title) or loc.get("level") or depth or 1
        return title,int(level),"source_"+kind
    if kind in {"paragraph","list_item","abstract","keywords",None}:
        first=first.strip("*_ ")
        label=re.split(r"[:：—]",first,maxsplit=1)[0].strip("*_ ")
        if _LABEL.fullmatch(label):
            return label,1,"source_label"
        if kind not in {"abstract","keywords"}:
            depth=_level(first)
            # Unmarked numbered lists should not each become their own section.
            if depth and (kind!="list_item" or depth>1):
                return first,depth,"numbering"
            if kind=="list_item" and re.match(r"^\d+[.)]\s+",first):
                if _LABEL.fullmatch(re.sub(r"^\d+[.)]\s+","",first)):
                    return first,1,"numbered_label"
    return None


def _manual(record,rule):
    if rule is None:
        return None
    msg="Invalid section override at "+record["id"]
    if not isinstance(rule,dict) or not isinstance(rule.get("title"),str):
        raise ValueError(msg)
    text,level=_flat(rule["title"]),rule.get("level")
    if type(level) is not int or not 1<=level<=12 or not text:
        raise ValueError(msg)
    if text not in _flat(record["source"]) and text!=_flat(str(record.get("locator",{}).get("section",""))):
        raise ValueError(msg+". Use a literal heading from the source or its section field.")
    return text,level,"override"


def outline(records,doc,overrides=None):
    """Return exclusive contiguous sections, assigning section and path in place.

    overrides maps source IDs to {title, level}, or null to suppress a split.
    Unlabelled ranges keep their original record IDs and never supply a heading
    to descendants. Explicit Markdown and DOCX levels take priority over guesses.
    """
    overrides={} if overrides is None else overrides
    ids={row["id"] for row in records}
    if len(ids)!=len(records) or any(row.get("doc",doc)!=doc for row in records):
        raise ValueError("Duplicate record ID or mixed source documents")
    if not isinstance(overrides,dict) or set(overrides)-ids:
        raise ValueError("Invalid section overrides or unknown record IDs")
    boundaries=[]
    last_label=None
    for i,r in enumerate(records):
        loc=r.get("locator",{})
        explicit=loc.get("section")
        name=_flat(str(explicit)) if explicit is not None else ""
        item=_boundary(r)
        if r["id"] in overrides:
            item=_manual(r,overrides[r["id"]])
        elif name and name!=last_label and not item and r.get("kind") not in {"header","footer"}:
            item=(name,1,"source_section_field")
        if name:
            last_label=name
        if item:
            title,level,reason=item
            # PDF page boundaries can repeat a running heading. No text is removed.
            if reason in {"source_label","source_heading"} and boundaries and title==boundaries[-1][1]:
                continue
            boundaries.append((i,title,level,reason))
            last_label=name or title
    if records and (not boundaries or boundaries[0][0]):
        boundaries.insert(0,(0,"",1,"range_only"))
    sections,stack=[],[]
    for i,(first,title,level,reason) in enumerate(boundaries):
        stop=boundaries[i+1][0] if i+1<len(boundaries) else len(records)
        lo,hi=records[first]["id"],records[stop-1]["id"]
        if not title:
            title=lo if lo==hi else lo+"–"+hi
        while stack and stack[-1]["level"]>=level:
            stack.pop()
        path=(stack[-1]["path"] if stack else [])+[title]
        entry=dict(id=f"{doc}s{i+1:03d}",doc=doc,title=title,level=level,
                   parent=stack[-1]["id"] if stack else None,path=path,
                   start=lo,end=hi,count=stop-first,reason=reason)
        sections.append(entry)
        if reason!="range_only":
            stack.append(entry)
        for row in records[first:stop]:
            row["section"]=entry["id"]
            row["path"]=path.copy()
    return sections
