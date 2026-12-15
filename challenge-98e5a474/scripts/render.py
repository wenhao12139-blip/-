"""Render the actual SVG, then inspect its exports independently."""
from core import *
from edit import safe
import struct,zlib,tempfile
def geometry(root,s):
    vb=[num(t) for t in re.split(r'[,\s]+',root.get('viewBox','').strip()) if t]
    def mm(key):
        m=re.fullmatch(r'\s*([0-9.eE+-]+)\s*(px|pt|in|cm|mm|pc|)\s*',root.get(key,''))
        if m: return num(m[1])*{'mm':1,'cm':10,'pt':25.4/72,'px':25.4/96,'in':25.4,'pc':25.4/6,'':25.4/96}[m[2]]
    w,h=mm('width'),mm('height')
    ratio=w/h if w and h else vb[2]/vb[3] if vb else None
    W=num(s.get('width_mm',w or (vb[2]*25.4/96 if vb else 0)))
    H=num(s.get('height_mm',W/ratio if ratio else h or 0))
    need(W>0 and H>0 and ratio and abs(W/H/ratio-1)<.002,'specify valid SVG dimensions, preserve aspect ratio')
    dpi=num(s.get('dpi',300)); x,y=(round(z*dpi/25.4) for z in (W,H))
    need(dpi>0 and x>0 and y>0 and x*y<=90000000 and max(x,y)<30000,'raster dimensions out of range')
    return W,H,x,y,dpi
def run(args):
    p=subprocess.run(list(map(str,args)),capture_output=True,timeout=65)
    need(p.returncode==0,p.stderr.decode('utf8','replace')[:350])
    return p.stdout
def chrome(svg,pdf,png,dim,report):
    from playwright.sync_api import sync_playwright
    W,H,x,y,dpi=dim
    with sync_playwright() as pw:
        path=os.getenv('FIG_BROWSER') or next((shutil.which(z) for z in ['chromium','google-chrome','chromium-browser'] if shutil.which(z)),None)
        b=pw.chromium.launch(executable_path=path,headless=True,timeout=20000)
        try:
            page=b.new_page(viewport={'width':x,'height':y},offline=True)
            page.route('**/*',lambda r:r.abort())
            page.set_default_timeout(20000)
            page.set_content('<!DOCTYPE html><style>*{box-sizing:border-box}body,html{margin:0;padding:0}svg{display:block}'+
                f'@page{{size:{W}mm {H}mm;margin:0}} body{{print-color-adjust:exact;-webkit-print-color-adjust:exact}}</style><body></body>')
            page.evaluate("""s=>{let root=new DOMParser().parseFromString(s,'image/svg+xml').documentElement;
            if (root.localName!='svg')throw Error(root.textContent);document.body.appendChild(document.importNode(root,true))}""",svg.read_text(encoding='utf-8-sig'))
            def size(w,h):
                page.evaluate("""async ([w,h])=>{let s=document.querySelector('svg');
                if (!s.hasAttribute('viewBox')) s.setAttribute('viewBox','0 0 '+s.width.baseVal.value+' '+s.height.baseVal.value);
                s.style.width=w;s.style.height=h;await document.fonts.ready}""",[w,h])
            size(str(x)+'px',str(y)+'px')
            report['dom']=page.evaluate("""() => {
            let ts=Array.from(document.querySelectorAll('svg text')).filter(e=>e.getClientRects().length),
            boxes=ts.map(t=>{let b=t.getBoundingClientRect(),st=getComputedStyle(t);
            return {id:t.id||t.parentNode.id,text:t.textContent,box:[b.x,b.y,b.right,b.bottom],font:st.fontFamily,
            em_px:parseFloat(st.fontSize)*Math.hypot(t.getScreenCTM().a,t.getScreenCTM().b)}});
            let warnings=[];
            boxes.forEach(({box:[x,y,r,d],text,id},i)=>{
            if(x<-1||y<-1||r>innerWidth+1||d>innerHeight+1)warnings.push('clipped? '+id+' '+text);
            if (ts[i].closest('#entities')){let n=ts[i].parentNode.querySelector('rect');
            if(n){let b=n.getBoundingClientRect();if(x<b.x||y<b.y||r>b.right||d>b.bottom)warnings.push('outside node '+id)}}
            for(let j=0;j<i&&warnings.length<100;j++){let [X,Y,R,D]=boxes[j].box;
            if(Math.min(r,R)-Math.max(x,X)>2&&Math.min(d,D)-Math.max(y,Y)>.12*Math.min(d-y,D-Y))
            warnings.push('text overlap? '+text+' / '+boxes[j].text)}});
            let strokes=Array.from(document.querySelectorAll('svg *')).filter(e=>getComputedStyle(e).stroke!='none'&&e.getScreenCTM)
            .map(e=>parseFloat(getComputedStyle(e).strokeWidth)*Math.hypot(e.getScreenCTM().a,e.getScreenCTM().b)).filter(n=>n>0);
            return {boxes,warnings,min_stroke_px:strokes.length?Math.min(...strokes):null}}""")
            page.screenshot(path=str(png),animations='disabled',omit_background=True)
            size(str(W)+'mm',str(H)+'mm')
            page.pdf(path=str(pdf),print_background=True,prefer_css_page_size=True,display_header_footer=False)
            report['engine']='Chromium '+b.version
        finally: b.close()
def fallback(engine,svg,pdf,png,dim):
    W,H,x,y,dpi=dim
    if engine=='inkscape':
        for p in (png,pdf):
            run(['inkscape',svg,'--export-area-page','--export-filename='+str(p)]+(['--export-width='+str(x),'--export-height='+str(y)] if p==png else []))
    elif engine=='rsvg-convert':
        for p in (png,pdf):
            run([engine,'-f',p.suffix[1:],'-w',x if p==png else str(W)+'mm','-h',y if p==png else str(H)+'mm','-o',p,svg])
    elif engine=='cairosvg':
        import cairosvg
        data=svg.read_bytes()
        cairosvg.svg2pdf(bytestring=data,write_to=str(pdf),output_width=W*96/25.4,output_height=H*96/25.4)
        cairosvg.svg2png(bytestring=data,write_to=str(png),output_width=x,output_height=y)
    else:
        fitz=pdf_module()
        with fitz.open(stream=svg.read_bytes(),filetype='svg') as src,fitz.open() as out:
            with fitz.open('pdf',src.convert_to_pdf()) as temp:
                page=out.new_page(width=W*72/25.4,height=H*72/25.4)
                page.show_pdf_page(page.rect,temp,0)
                out.save(pdf)
                page.get_pixmap(matrix=fitz.Matrix((x-.01)/page.rect.width,(y-.01)/page.rect.height)).save(png)
def pngmeta(path,dpi):
    raw=path.read_bytes()
    need(raw[:8]==b'\x89PNG\r\n\x1a\n','invalid PNG')
    ppm=round(dpi/.0254)
    phys=b'pHYs'+struct.pack('>IIB',ppm,ppm,1)
    i=8; out=[raw[:8]]; last=None
    while i<len(raw):
        n=struct.unpack_from('>I',raw,i)[0]
        kind=raw[i+4:i+8]; crc=struct.unpack_from('>I',raw,i+8+n)[0]
        need(zlib.crc32(raw[i+4:i+8+n])==crc,'PNG CRC')
        if kind!=b'pHYs': out.append(raw[i:i+n+12])
        if kind==b'IHDR': out.append(struct.pack('>I',9)+phys+struct.pack('>I',zlib.crc32(phys)))
        i+=n+12; last=kind
    need(last==b'IEND','PNG truncated')
    path.write_bytes(b''.join(out))
    with path.open('rb') as f: header=f.read(54)
    return {'pixels':list(struct.unpack_from('>II',header,16)),'dpi':round(struct.unpack_from('>I',header,41)[0]*.0254,3),
        'bit_depth':header[24],'mode':{0:'L',2:'RGB',3:'indexed',4:'LA',6:'RGBA'}[header[25]]}
def inspect_pdf(pdf,rep,warn,root):
    need(pdf.read_bytes().startswith(b'%PDF-'),'invalid PDF')
    try:
        fitz=pdf_module()
    except ImportError:
        if shutil.which('pdfinfo'):
            meta=run(['pdfinfo',pdf]).decode('utf8','replace')
            m=re.search(r'Page size:\s+([\d.]+) x ([\d.]+)',meta)
            if m: rep['mm']=[round(float(v)*25.4/72,3) for v in m.groups()]
            pages=re.search(r'Pages:\s+(\d+)',meta)
            if pages: rep['pages']=int(pages[1])
        if shutil.which('pdffonts'):
            rep['pdffonts']=run(['pdffonts',pdf]).decode('utf8','replace')
            if re.search(r'\sno\s+(yes|no)\s+(yes|no)\s+\d+\s+\d+',rep['pdffonts']): warn.append('font not embedded')
        else: warn.append('font embedding unverified')
        if shutil.which('pdftoppm'):
            run(['pdftoppm','-f','1','-l','1','-scale-to','640','-singlefile','-png',pdf,pdf.with_suffix('.proof')])
        return
    with fitz.open(pdf) as doc:
        page=doc[0]; rep.update(pages=len(doc),mm=[round(x*25.4/72,3) for x in (page.rect.width,page.rect.height)])
        fonts={}
        for f in page.get_fonts(full=True):
            try: embedded=bool(doc.extract_font(f[0])[-1])
            except Exception: embedded=None
            fonts[f[3]]={'type':f[2],'embedded':embedded}
        rep['fonts']=fonts
        declared=sorted({e.get('font-family') for e in root.iter() if e.get('font-family')})
        rep['svg_font_stacks']=declared
        simplify_font=lambda t:re.sub('[^a-z0-9]','',t.casefold())
        if fonts and declared:
            names=[simplify_font(f.split('+')[-1]) for f in fonts]
            for stack in declared:
                wanted=[simplify_font(f) for f in stack.split(',') if simplify_font(f) not in
                        ('sansserif','serif','monospace','cursive','fantasy','systemui')]
                if wanted and not any(f and f in name for f in wanted for name in names):
                    warn.append('possible PDF font substitution: '+stack)
        if any(not a['embedded'] for a in fonts.values()): warn.append('inspect embedded fonts incl. Type3')
        text=page.get_text(); rep['characters']=len(text)
        if '\ufffd' in text: warn.append('replacement glyph in extracted PDF text')
        labels=[norm(''.join(e.itertext())) for e in root.iter() if tag(e)=='text']
        rep['unmatched_text']=[v for v in labels if v.replace(' ','') not in norm(text).replace(' ','')][:30]
        if rep['unmatched_text']: warn.append('inspect PDF text extraction / glyphs')
        sizes=[t['size'] for b in page.get_text('dict',flags=0)['blocks'] for line in b.get('lines',[]) for t in line['spans']]
        if sizes: rep['min_font_pt']=round(min(sizes),2)
        rep['vector_paths']=len(page.get_drawings())
        rep['image_count']=len(page.get_images())
        rep['observed_vector_channels']=sorted({len(i[k]) for i in page.get_drawings() for k in ('color','fill') if i.get(k)})
        pix=page.get_pixmap(matrix=fitz.Matrix(800/page.rect.width,800/page.rect.width))
        pix.save(pdf.with_suffix('.proof.png'))
        if len(set(pix.samples))<2: warn.append('flat PDF preview')
def render(svg,s,R):
    root=safe(svg.read_bytes()); dim=geometry(root,s); W,H,x,y,dpi=dim
    report=R.data['export']={'requested_mm':[W,H],'requested_dpi':dpi,'attempts':[]}
    warn=R.warnings
    for kind in s.get('engines',['chrome','inkscape','rsvg-convert','cairosvg','fitz']):
        if kind in ['inkscape','rsvg-convert'] and not shutil.which(kind): continue
        need(kind in ['chrome','inkscape','rsvg-convert','cairosvg','fitz'],'unknown renderer')
        try:
            with tempfile.TemporaryDirectory(dir=svg.parent) as tmp:
                pdf=Path(tmp)/'proof.pdf'; png=Path(tmp)/'preview.png'
                result={}; alerts=[]
                if kind=='chrome': chrome(svg,pdf,png,dim,result)
                else:
                    fallback(kind,svg,pdf,png,dim); result['engine']=kind
                result['png']=info=pngmeta(png,dpi)
                need(info['pixels']==[x,y],'PNG size mismatch')
                try:
                    from PIL import Image
                    with Image.open(png) as im:
                        im.load()
                        info['range']=im.getextrema()
                        need(any(a!=b for a,b in info['range']),'blank PNG')
                except ImportError: info['decode']='CRC only'
                result['pdf']=meta={}
                inspect_pdf(pdf,meta,alerts,root)
                if 'mm' in meta:
                    need(all(abs(a-b)<.6 for a,b in zip(meta['mm'],[W,H])),'wrong PDF media box')
                else: alerts.append('PDF page dimensions not verified')
                if 'pages' in meta: need(meta['pages']==1,'PDF pagination error')
                else: alerts.append('page count unverified')
                if 'dom' in result:
                    alerts.extend(result['dom']['warnings'])
                    stroke=result['dom']['min_stroke_px']
                    if stroke: result['min_stroke_pt']=round(stroke*72/dpi,3)
                    sizes=[b['em_px']*72/dpi for b in result['dom']['boxes']]
                    if sizes: result['min_font_pt']=round(min(sizes),2)
                for field,default in [('min_font_pt',7),('min_stroke_pt',.35)]:
                    value=result.get(field,meta.get(field))
                    if value is not None and value<s.get(field,default): alerts.append(f'{field}: {value}, verify at final size')
                if not result.get('dom'): result['layout_check']='no DOM measurement, inspect proof'
                if s.get('required_font'):
                    key=lambda t:re.sub('[^a-z0-9]','',t.casefold())
                    if not any(key(s['required_font']) in key(f) for f in meta.get('fonts',{})):
                        alerts.append('required font not confirmed: '+s['required_font'])
                for file in (pdf,png,pdf.with_suffix('.proof.png')):
                    if file.exists(): file.replace(svg.with_name(svg.stem+file.name[file.name.index('.'):]))
                report.update(result); warn.extend(alerts)
                return
        except Exception as e:
            report['attempts'].append([kind,str(e)[:500]])
    raise RuntimeError('no verified export '+str(report['attempts']))
