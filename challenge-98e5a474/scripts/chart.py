"""Draw raw series, preserving input order, original values and row addresses."""
from core import *
def rows(p,s):
    ext=p.suffix.lower()
    if ext in ('.xlsx','.xlsm'):
        import openpyxl
        wb=openpyxl.load_workbook(p,data_only=True,read_only=True)
        ws=wb[s['sheet']]
        data=list(ws.values)
        wb.close()
    elif ext=='.json':
        D=read(p)
        for k in s.get('path',[]): D=D[k]
        keys=list(D[0])
        need(all(set(r)==set(keys) for r in D),'ragged JSON records')
        return [(i,r) for i,r in enumerate(D)]
    else:
        data=list(csv.reader(io.StringIO(p.read_text(encoding=s.get('encoding','utf-8-sig'))),
             delimiter=s.get('delimiter','\t' if ext=='.tsv' else ',')))
    h=s.get('header',1)
    keys=[str(x) for x in data[h-1]]
    need(len(set(keys))==len(keys),'duplicate headers')
    out=[]
    for i,row in enumerate(data[h:],h+1):
        if all(c in ('',None) for c in row): continue
        need(len(keys)==len(row),'ragged row '+str(i))
        out.append((i,dict(zip(keys,row))))
    return out
def scale(v,limits=None):
    lo,hi=min(v),max(v)
    if limits is not None:
        a,b=map(num,limits)
        need(a<=lo and hi<=b and a<b,'scale clips data, error or zero')
    else:
        a,b=lo,hi
        if a==b:
            eps=abs(a)*.1 or 1
            a-=eps; b+=eps
    t=(b-a)/5
    u=10**math.floor(math.log10(t))
    step=next(i*u for i in (1,2,2.5,5,10,20) if i*u>=t-1e-10*u)
    if limits is None:
        a=math.floor(a/step)*step; b=math.ceil(b/step)*step
    ticks=[i*step for i in range(math.ceil(a/step-1e-7),math.floor(b/step+1e-7)+1)]
    return a,b,ticks
def marker(g,x,y,c,j):
    mode=j%4
    if mode==0: el(g,'circle',cx=x,cy=y,r=5.4,fill=c)
    elif mode==1: box(g,x-5,y-5,10,10,c)
    elif mode==2: el(g,'polygon',points=f'{x},{y-7} {x+7},{y} {x},{y+7} {x-7},{y}',fill=c)
    else: el(g,'polygon',points=f'{x},{y-7} {x+6},{y+5} {x-6},{y+5}',fill=c)
def chart(s,R):
    d=s['table']; p=R.file(d['file']); data=rows(p,d)
    mode=s['plot']; need(mode in ['bar','scatter','line'],'unknown plot')
    X=d['x']; Y=d['y']; K=d.get('series'); E=d.get('error')
    need(not (K and isinstance(Y,list)),'choose long or wide table')
    def ref(i):
        return ('/'.join(map(str,d.get('path',[])))+'/'+str(i) if p.suffix.lower()=='.json'
               else (d.get('sheet','')+'!' if d.get('sheet') else '')+f'row {i}')
    series={}; cats=[]; xv=[]; yv=[]; seen=set()
    for i,r in data:
        if any(str(r[k])!=str(v) for k,v in d.get('where',{}).items()): continue
        need(r[X] not in (None,''),'missing x '+ref(i))
        x=str(r[X]) if mode=='bar' else num(r[X])
        if mode=='bar' and x not in cats: cats.append(x)
        xv.append(x)
        for col in (Y if isinstance(Y,list) else [Y]):
            name=str(r[K]) if K else col
            need(name.strip() and (not K or r[K] is not None),'empty series')
            ec=E.get(col) if isinstance(E,dict) else E
            if (name,x) in seen and mode!='scatter': raise ValueError(f'duplicate {name}/{x}, check grouping')
            seen.add((name,x))
            err=num(r[ec]) if ec else 0.
            need(err>=0,'negative uncertainty '+ref(i))
            y=num(r[col])
            yv.extend([y-err,y+err])
            series.setdefault(name,[]).append((i,x,y,err,col,ec,str(r[X]),str(r[col])))
    need(series,'no matching rows')
    keys=s.get('order',list(series))
    need(set(series)==set(keys) and len(keys)==len(series),'legend/data class mismatch')
    colors=s.get('colors')
    if colors is None:
        need(len(keys)<=len(PALETTE),'supply distinct colors')
        colors=dict(zip(keys,PALETTE))
    need(set(colors)==set(keys) and len(set(c.lower() for c in colors.values()))==len(keys)
        and all(re.fullmatch('#[0-9a-fA-F]{6}',c) for c in colors.values()),'invalid or incomplete palette')
    if mode=='bar': yv.append(0)
    ya,yb,yt=scale(yv,s.get('ylim'))
    xa,xb,xt=scale(xv,s.get('xlim')) if mode!='bar' else (0,len(cats),cats)
    need(s.get('xlabel') and s.get('ylabel'),'give both axis labels with any source units')
    W=s.get('width',1000); H=s.get('height',615); L=max(104,65+max(tw(f'{i:g}',17) for i in yt))
    U=W-54; D=H-88; lx=L; ly=80 if s.get('title') else 38
    r=page(s,W,H)
    leg=group(r,'legend',True)
    for j,k in enumerate(keys):
        length=tw(k,18)+65
        if lx+length>U and lx!=L: ly+=32; lx=L
        g=group(leg,f'key-{j}',data_series=k)
        if mode=='bar': box(g,lx,ly-11,20,14,colors[k])
        else:
            if mode=='line': line(g,lx,ly-4,lx+30,ly-4,colors[k],2.5)
            marker(g,lx+15,ly-4,colors[k],j)
        txt(g,lx+38,ly+2,k,18,a='start',id=f'key-{j}-label'); lx+=length
    T=ly+36
    need(U>L and D-T>90,'increase canvas')
    def xx(x): return L+((cats.index(x)+.5) if mode=='bar' else (x-xa))/(xb-xa)*(U-L)
    def yy(y): return D-(y-ya)/(yb-ya)*(D-T)
    axis=group(r,'axes',True)
    for y in yt:
        line(axis,L,yy(y),U,yy(y),'#93A7B6' if y==0 else '#DCE4EA')
        txt(axis,L-13,yy(y)+6,f'{y:g}',17,a='end')
    for x in xt:
        line(axis,xx(x),D,xx(x),D+6)
        txt(axis,xx(x),D+28,x if mode=='bar' else f'{x:g}',17)
    line(axis,L,D,U,D); line(axis,L,T,L,D)
    txt(axis,(L+U)/2,H-20,s['xlabel'],20,b=600,id='x-label')
    txt(axis,0,0,s['ylabel'],20,b=600,id='y-label',transform=f'translate(29 {(D+T)/2}) rotate(-90)')
    R.data.update(table=d,legend=colors,axis={'x':[xa,xb,L,U],'y':[ya,yb,D,T],'categories':cats,
        'xlabel':s['xlabel'],'ylabel':s['ylabel'],'scale':'linear' if mode!='bar' else 'categorical/linear'})
    R.data['mapping']=[]
    for j,k in enumerate(keys):
        c=colors[k]; g=group(r,'series-'+str(j),True,data_series=k)
        points=series[k]
        if mode=='line':
            if s.get('sort_x'): points=sorted(points,key=lambda a:a[1])
            if any(b[1]<=a[1] for a,b in zip(points,points[1:])): R.warnings.append('non-increasing x: check order '+k)
            el(g,'polyline',points=' '.join(fmt(xx(z[1]))+','+fmt(yy(z[2])) for z in points),
               fill='none',stroke=c,stroke_width=2.6)
        if mode=='bar' and len(points)!=len(cats): R.warnings.append('check missing category '+k+' (left blank)')
        for n,(i,x,y,err,col,ec,rx,ry) in enumerate(points):
            u=xx(x); v=yy(y)
            ident=f'mark-{j}-{n}'
            a=group(g,ident,data_row=ref(i),data_column=col,data_series=k,data_value=ry)
            el(a,'title').text=f'{k} | {rx} | {ry} | {ref(i)}'
            if mode=='bar':
                bw=(U-L)*.76/len(cats)/len(keys)
                u+=(j-(len(keys)-1)/2)*bw
                box(a,u-bw*.44,min(v,yy(0)),bw*.88,abs(yy(0)-v),c)
            if err:
                line(a,u,yy(y-err),u,yy(y+err),sw=1.8)
                for t in (y-err,y+err): line(a,u-5,yy(t),u+5,yy(t),sw=1.8)
            if mode!='bar': marker(a,u,v,c,j)
            if s.get('values'): txt(a,u,yy(y+err)-10 if y>=0 else yy(y-err)+20,ry,15)
            R.data['mapping'].append(dict(id=ident,locator=ref(i),x_column=X,y_column=col,series=k,
                raw_x=rx,raw_y=ry,error_column=ec,error=err if ec else None,color=c,svg_xy=[u,v]))
    return r
