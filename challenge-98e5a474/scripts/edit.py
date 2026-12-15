"""Minimal byte-range SVG edits. Each change is guarded by the old decoded value."""
import xml.parsers.expat as expat
from xml.sax.saxutils import escape
from core import *
def safe(raw):
    need(not re.search(br'<!ENTITY|<\?xml-stylesheet',raw,re.I),'external or active content')
    root=ET.fromstring(raw)
    need(tag(root)=='svg','expected SVG')
    for e in root.iter():
        need(tag(e).lower() not in ['script','foreignobject','iframe','animate','animatetransform','set'],'nonstatic SVG')
        for k,v in e.attrib.items():
            key=k.split('}')[-1].lower()
            need(not key.startswith('on'),'event handler')
            if key in ['href','src']:
                need(v.startswith(('#','data:image/png;base64,','data:image/jpeg;base64,')),'external reference, inspect dependencies')
    need(not re.search(br'''@import|url\s*\(\s*["']?(?![#"'])''',raw,re.I),'external styles or paint')
    check_ids(root)
    return root
def spans(raw):
    parser=expat.ParserCreate()
    nodes={}; stack=[]
    def start(k,d):
        first=parser.CurrentByteIndex
        name=d.get('id'); stack.append(name)
        if name:
            end=re.match(br"""(?:[^'">]|"[^"]*"|'[^']*')*>""",raw[first:]).end()+first
            nodes[name]=[first,end,None]
    def stop(k):
        name=stack.pop()
        if name: nodes[name][2]=parser.CurrentByteIndex
    parser.StartElementHandler=start; parser.EndElementHandler=stop
    parser.Parse(raw,True)
    return nodes
def edit(s,R):
    p=R.file(s['original']); raw=p.read_bytes(); raw.decode('utf-8-sig')
    root=safe(raw); loc=spans(raw)
    elems={e.get('id'):e for e in root.iter() if e.get('id')}
    edits=[]; guards=set(); log=[]
    for z in s.get('edits',[]):
        k=z['id']; field=z['field']; before=z['old']; after=z['new']
        need(k in loc and (k,field) not in guards,'unknown or repeated target '+k+' '+field)
        guards.add((k,field))
        e=elems[k]; i,j,l=loc[k]
        need(isinstance(after,str) and after!=before and z.get('reason'),'give changed string and reason')
        if field=='#text':
            need(not len(e) and e.text==before and b'<' not in raw[j:l] and j<l,'text differs or mixed content: target a leaf tspan')
            a,b=j,l
        else:
            need(field not in ('id','href','xlink:href') and e.get(field)==before and before is not None,'attribute differs or protected '+field)
            matches=[m for m in re.finditer(br"""([:\w.-]+)\s*=\s*(["'])(.*?)\2""",raw[i:j],re.S) if m[1].decode()==field]
            need(len(matches)==1,'cannot uniquely locate attribute')
            a,b=(i+n for n in matches[0].span(3))
        edits.append((a,b,escape(after,{'"':'&quot;',"'":'&apos;'}).encode()))
        R.bind('change-'+str(len(log)+1),z,byte_span=[a,b])
        log.append(z)
    need(edits,'no edits specified')
    cursor=0; out=[]; unchanged=hashlib.sha256()
    for a,b,v in sorted(edits):
        need(cursor<=a,'overlapping edits')
        out.extend([raw[cursor:a],v]); unchanged.update(raw[cursor:a]); cursor=b
    out.append(raw[cursor:]); unchanged.update(raw[cursor:])
    raw2=b''.join(out); new=safe(raw2)
    check={e.get('id'):e for e in new.iter() if e.get('id')}
    need(set(elems)==set(check),'IDs changed')
    for z in log:
        e=check[z['id']]
        need((e.text if z['field']=='#text' else e.get(z['field']))==z['new'],'edit roundtrip failed')
    R.data.update(original=s['original'],changes=log,preserved_ids=list(elems),
                  unchanged_byte_regions_sha256=unchanged.hexdigest(),original_bytes=len(raw))
    return raw2
