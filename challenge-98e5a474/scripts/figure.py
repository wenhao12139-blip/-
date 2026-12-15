"""Thin CLI. No network or model API. A successful render never sets scientific status."""
from core import *
import argparse,sys
from diagram import graph
from chart import chart,rows
from edit import edit,safe
from render import render

def scan(root,work):
    work.mkdir(parents=True,exist_ok=True)
    inventory={}
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.is_symlink() or work.resolve() in p.resolve().parents: continue
        k=p.relative_to(root).as_posix()
        row=inventory[k]={'bytes':p.stat().st_size,'sha256':sha(p)}
        ext=p.suffix.lower()
        try:
            if ext=='.pdf':
                text=pdftext(p)
                dest=work/(k+'.txt'); dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_text('\n'.join(f'\n===== PDF PAGE {i} =====\n{t}' for i,t in enumerate(text.split('\f'),1) if t.strip()),encoding='utf8')
                row.update(text=str(dest),chars=len(text.strip()))
                if len(text.strip())<60: row['warning']='inspect rendered page / OCR'
            elif ext=='.svg':
                r=ET.parse(p).getroot()
                row['svg']=[dict(tag=tag(e),attrs=e.attrib,text=''.join(e.itertext()) if tag(e) in ['text','tspan','title'] else '')
                            for e in r.iter() if e.get('id') or tag(e) in ('text','tspan')]
            elif ext in ('.csv','.tsv'):
                row['first_records']=rows(p,{})[:3]
            elif ext in ('.xlsx','.xlsm'):
                import openpyxl
                wb=openpyxl.load_workbook(p,read_only=True,data_only=True)
                row['sheets']={ws.title:[list(map(str,a)) for a in ws.iter_rows(max_row=3,values_only=True)] for ws in wb}
                wb.close()
        except Exception as e: row['inspect_error']=str(e)
    save(work/'inventory.json',inventory)
    print(json.dumps({k:{f:v for f,v in z.items() if f not in ['svg','sheets','sha256']} for k,z in inventory.items()},ensure_ascii=False)[:4000])
    if (root/'case.json').is_file():
        case=read(root/'case.json')
        print('case_id',case.get('case_id'),'output_contract',json.dumps(case.get('output_contract'),ensure_ascii=False)[:5000])
    print('probes', {k:shutil.which(k) for k in ['inkscape','rsvg-convert','chromium','pdftotext','pdffonts','fc-match','tesseract']})
def build(p,root,out,only):
    s=read(p)
    name=s.get('name','figure')
    need(re.fullmatch(r'[\w.-]+',name) and name not in ['.','..'],'unsafe stem')
    out.mkdir(exist_ok=True,parents=True)
    svg=out/(name+'.svg'); audit=out/(name+'.audit.json')
    mode=s['mode']; R=Record(root,s)
    source=out/(name+'.source.json')
    R.data.update(mode=mode,stem=name,build='in progress')
    if mode in ('graph','chart'):
        r=(graph if mode=='graph' else chart)(s,R)
        raw=ET.tostring(r,encoding='utf-8',xml_declaration=True)
    elif mode=='edit': raw=edit(s,R)
    elif mode=='custom':
        raw=R.file(s['svg']).read_bytes()
        for v in s.get('elements',[]): R.bind(v['id'],v)
        need(R.objects,'custom needs element bindings')
    else: raise ValueError('select graph/chart/edit/custom')
    r=safe(raw)
    ids={e.get('id') for e in r.iter() if e.get('id')}
    if mode=='custom': need(set(R.objects)<=ids,'unbound custom ids '+str(set(R.objects)-ids))
    R.data.update(svg_id_count=len(ids),editable_text_count=sum(tag(t)=='text' for t in r.iter()),
                  raster_count=sum(tag(t)=='image' for t in r.iter()),build='source only')
    if not R.data['editable_text_count']: R.warnings.append('no editable text in source')
    for f in R.files:
        need((R.root/f).resolve() not in [svg.resolve(),source.resolve(),audit.resolve()],'keep input separate from output')
    svg.write_bytes(raw); save(source,s)
    files=[svg,source]
    try:
        if not only:
            render(svg,s,R)
            files.extend([out/(name+ext) for ext in ('.pdf','.png','.proof.png') if (out/(name+ext)).is_file()])
            R.data['build']='rendered'
        R.data['verification']='scientific and visual review required'
    except Exception as e:
        R.data.update(build='export failed',failure=str(e))
        raise
    finally:
        R.data['artifacts']={p.name:sha(p) for p in files}
        save(audit,R.data)
        print(name,R.data['build'],R.data.get('export',{}).get('engine'),R.warnings[:20])
def fields(c):
    if isinstance(c,list):
        return [u if isinstance(u,str) else u.get('name',u.get('field',u.get('key'))) for u in c if isinstance(u,(str,dict))]
    if not isinstance(c,dict): return []
    if 'properties' in c: return list(c['properties'])
    for k in ['required_fields','fields','required','output_fields']:
        if isinstance(c.get(k),(list,dict)): return fields(c[k])
    return list(c)
def check(root,out):
    case=read(root/'case.json'); result=read(out/'result.json')
    need('case_id' in case and result.get('case_id')==case['case_id'],'case_id mismatch')
    c=case.get('output_contract'); required=[k for k in fields(c) if k]
    missing=[k for k in required if k not in result]
    print('Contract candidates absent (review original descriptions, nesting and types):',missing)
    if isinstance(c,dict) and ('properties' in c or 'required' in c and isinstance(c['required'],list) and all(isinstance(x,str) for x in c['required'])):
        for k in c.get('required',[]): need(k in result,'missing required field '+k)
        if c.get('type')=='object' and 'properties' in c:
            try:
                import jsonschema
                if '$ref' not in json.dumps(c): jsonschema.validate(result,c)
            except ImportError: print('check nested schema manually')
    audits=list(out.rglob('*.audit.json'))
    for p in audits:
        a=read(p)
        for f,h in a['artifacts'].items():
            need(sha(p.parent/f)==h,'stale export or source '+f)
        for f,v in a['files'].items(): need(sha(root/f)==v['sha256'],'input changed '+f)
        print(p.name,a['build'],a['warnings'][:15])
        if a['build']!='rendered': print('Incomplete export, disclose or rebuild')
    print('Rechecked',len(audits),'audit(s). Compare actual paths, contract, visual proof and primary sources manually.')
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['scan','build','check'])
    parser.add_argument('spec',nargs='*',type=Path)
    parser.add_argument('--input',type=Path,default=Path('/input'))
    parser.add_argument('--work',type=Path,default=Path('/app/work'))
    parser.add_argument('--out',type=Path,default=Path('/app/output'))
    parser.add_argument('--source-only',action='store_true')
    a=parser.parse_args()
    if a.action=='scan': return scan(a.input,a.work)
    if a.action=='check': return check(a.input,a.out)
    need(a.spec,'pass a JSON drawing spec')
    for p in a.spec: build(p,a.input,a.out,a.source_only)
if __name__=='__main__':
    try: main()
    except Exception as e:
        print(type(e).__name__+': '+str(e),file=sys.stderr)
        sys.exit(2)
