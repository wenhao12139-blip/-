"""Shared SVG vocabulary and auditable source bindings. Python >=3.9."""
import csv, hashlib, io, json, math, os, re, subprocess, shutil, unicodedata
from pathlib import Path
import xml.etree.ElementTree as ET

V='1.0.0'
SVG='http://www.w3.org/2000/svg'
INK='http://www.inkscape.org/namespaces/inkscape'
ET.register_namespace('',SVG)
ET.register_namespace('inkscape',INK)
INKTEXT='#192E44'
PALETTE=['#176A91','#C05728','#148173','#7A569E','#AA4169','#947000','#445D79','#477D38']
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for block in iter(lambda:f.read(1<<20),b''): h.update(block)
    return h.hexdigest()
def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,d):
    p=Path(p)
    t=p.with_suffix(p.suffix+'.tmp')
    t.write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf8')
    t.replace(p)
def norm(s): return ' '.join(unicodedata.normalize('NFC',s).split())
def num(v):
    x=float(v)
    need(math.isfinite(x),'non-finite value '+str(v))
    return x
def fmt(x): return f'{x:.5f}'.rstrip('0').rstrip('.') if isinstance(x,float) else str(x)
def tag(x): return x.tag.split('}')[-1] if isinstance(x.tag,str) else ''
def el(g,t,**kw):
    return ET.SubElement(g,'{'+SVG+'}'+t,{k.replace('_','-'):fmt(v) for k,v in kw.items() if v is not None})
def group(g,i,layer=False,**kw):
    a=el(g,'g',id=i,**kw)
    if layer:
        a.set('{'+INK+'}groupmode','layer')
        a.set('{'+INK+'}label',i)
    return a
def box(g,x,y,w,h,fill='white',stroke='none',r=0,**kw):
    return el(g,'rect',x=x,y=y,width=w,height=h,fill=fill,stroke=stroke,rx=r,**kw)
def line(g,x,y,u,v,c=INKTEXT,sw=1.5,**kw):
    return el(g,'line',x1=x,y1=y,x2=u,y2=v,stroke=c,stroke_width=sw,**kw)
def tw(s,f):
    return f*sum(1.04 if unicodedata.east_asian_width(c) in 'WF' else .33 if c in "iIl.,' :;" else .88 if c in 'WM@%m' else .64 for c in s)
def txt(g,x,y,s,f=17,c=INKTEXT,a='middle',b=400,**kw):
    t=el(g,'text',x=x,y=y,font_size=f,font_weight=b,text_anchor=a,fill=c,**kw)
    t.text=str(s)
    return t
def cut(s,width,f):
    lines=[]
    for para in s.split('\n'):
        buf=''
        for word in re.findall(r'[^\s\u3000-\u9fff]+|[\u3000-\u9fff]|\s',para):
            if buf.strip() and tw(buf+word,f)>width:
                lines.append(buf.strip()); buf=''
            buf+=word
        if buf.strip(): lines.append(buf.strip())
    return lines
def page(s,w,h):
    mm=num(s.get('width_mm',180))
    need(mm>0 and w>0 and h>0,'invalid page size')
    if 'height_mm' in s:
        target=num(s['height_mm'])
        need(target>0,'invalid height_mm')
        w2=max(w,h*mm/target); h2=w2*target/mm
    else: w2,h2=w,h
    r=ET.Element('{'+SVG+'}svg',{'width':fmt(mm)+'mm','height':fmt(mm*h2/w2)+'mm',
        'viewBox':' '.join(map(fmt,[(w-w2)/2,(h-h2)/2,w2,h2])),
        'font-family':s.get('font','DejaVu Sans, Noto Sans CJK SC, Arial, sans-serif')})
    el(r,'title').text=s.get('title') or s.get('name','Figure')
    if s.get('description'): el(r,'desc').text=s['description']
    box(group(r,'paper',True),(w-w2)/2,(h-h2)/2,w2,h2,s.get('background','#FFFFFF'))
    if s.get('title'): txt(group(r,'heading',True),28,40,s['title'],25,a='start',b=700,id='heading-label')
    return r
def pdf_module():
    try: import pymupdf as lib
    except ImportError: import fitz as lib
    return lib
def pdftext(p,pageno=None):
    if shutil.which('pdftotext'):
        args=['pdftotext','-layout','-enc','UTF-8']
        if pageno: args+=['-f',str(pageno),'-l',str(pageno)]
        return subprocess.check_output(args+[str(p),'-'],timeout=45).decode('utf8','replace')
    fitz=pdf_module()
    with fitz.open(p) as d:
        return '\f'.join(d[i].get_text() for i in ([pageno-1] if pageno else range(len(d))))
class Record:
    def __init__(self,root,s):
        self.root=Path(root).resolve()
        self.s=s
        self.warnings=[]
        self.files={}
        self.objects={}
        self.sources={}
        self.cache={}
        self.data={'version':V,'files':self.files,'evidence':self.sources,'elements':self.objects,
                   'warnings':self.warnings,'uncertainty':s.get('uncertainty',[]),
                   'human_confirmation':s.get('human_confirmation','not recorded'),
                   'changes':s.get('changes',[])}
        for k,v in s.get('evidence',{}).items():
            need(isinstance(v,dict) and v.get('locator'),f'{k}: supply file + locator')
            p=self.file(v['file'])
            self.sources[k]=dict(v,check='locator only / review')
            if v.get('quote'):
                key=(p,v.get('page'))
                if key not in self.cache:
                    if p.suffix.lower()=='.pdf': text=pdftext(*key)
                    elif p.suffix.lower()=='.json':
                        text=p.read_text(encoding='utf-8-sig')+'\n'+json.dumps(read(p),ensure_ascii=False)
                    else: text=p.read_text(encoding='utf-8-sig')
                    self.cache[key]=norm(text)
                need(norm(v['quote']) and norm(v['quote']) in self.cache[key],
                     f'{k}: quote mismatch, inspect locator/encoding or use visual locator')
                self.sources[k]['check']='text located / interpretation requires review'
    def file(self,name):
        p=(self.root/name).resolve()
        need(p.is_file(),f'missing source {p}')
        if name not in self.files: self.files[name]={'sha256':sha(p),'bytes':p.stat().st_size}
        return p
    def bind(self,k,o,**extra):
        need(k and re.fullmatch(r'[^\s]+',k) and k not in self.objects,'missing or duplicate element ID '+k)
        src=o.get('src',[])
        if isinstance(src,str): src=[src]
        need(src and all(t in self.sources for t in src),f'{k}: unresolved evidence {src}')
        self.objects[k]=dict(o,**extra)
        self.objects[k]['src']=src
        return ' '.join(src)
def check_ids(r):
    ids=[e.get('id') for e in r.iter() if e.get('id')]
    need(len(ids)==len(set(ids)),'duplicate SVG ids (including layer ids)')
    return len(ids)
