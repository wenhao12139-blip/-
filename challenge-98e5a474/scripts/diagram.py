"""Editable graph drawing. Units in viewBox. A box is (left,top,right,bottom)."""
from core import *
import itertools
from collections import defaultdict
TYPES={'activate':('Activates','#147561','arrow'),'inhibit':('Inhibits','#B04135','bar'),
       'flow':('Flow','#255F8A','arrow'),'associate':('Association','#56647B','none'),
       'reversible':('Reversible','#545790','both'),'transport':('Transport','#207793','arrow'),
       'sequence':('Next','#334B6B','arrow'),'indirect':('Indirect','#785591','arrow')}
def inflate(b,m): return b[0]-m,b[1]-m,b[2]+m,b[3]+m
def hit(b,c): return b[0]<c[2] and c[0]<b[2] and b[1]<c[3] and c[1]<b[3]
def inside(b,c): return b[0]<=c[0] and b[1]<=c[1] and b[2]>=c[2] and b[3]>=c[3]
def seg(p,q): return min(p[0],q[0]),min(p[1],q[1]),max(p[0],q[0]),max(p[1],q[1])
def pairs(P): return list(zip(P,P[1:]))
def simplify(P):
    q=[]
    for p in P:
        if q and p==q[-1]: continue
        if len(q)>1 and any(p[1-i]==q[-1][1-i]==q[-2][1-i] and (p[i]-q[-1][i])*(q[-1][i]-q[-2][i])>0 for i in range(2)): q.pop()
        q.append(p)
    return q
def ports(b):
    x,y,r,d=b; u=(x+r)/2; v=(y+d)/2
    return [((r,v),(r+18,v)),((x,v),(x-18,v)),((u,d),(u,d+18)),((u,y),(u,y-18))]
def route(A,B,obstacles,used,via=None):
    best=float('inf'); winner=None
    for (a,p),(b,q) in itertools.product(ports(A),ports(B)):
        if a==b: continue
        x,y=p; u,v=q
        mids=[[(x,v)],[(u,y)], [((x+u)/2,y),((x+u)/2,v)],[(x,(y+v)/2),(u,(y+v)/2)]]
        for c in [min(A[0],B[0])-23,max(A[2],B[2])+23]:
            mids.append([(c,y),(c,v)])
        for c in [min(A[1],B[1])-23,max(A[3],B[3])+23]:
            mids.append([(x,c),(u,c)])
        if via: mids=[[tuple(z) for z in via]]
        for m in mids:
            P=simplify([a,p,*m,q,b])
            if any(i[0]!=j[0] and i[1]!=j[1] for i,j in pairs(P)): continue
            if any((j[0]-i[0])*(k[0]-j[0])+(j[1]-i[1])*(k[1]-j[1])<0 for i,j,k in zip(P,P[1:],P[2:])): continue
            score=23*len(P)
            for i,j in pairs(P):
                S=seg(i,j)
                score+=math.dist(i,j)+1e5*sum(hit(S,o) for o in obstacles)
                score+=sum(110 if hit(S,o) else 650 for o in used if hit(inflate(S,2),o))
            if score<best: winner,best=P,score
    need(winner,'No valid path. Use a continuous orthogonal via path between 18-unit port offsets.')
    return winner,best
def drawline(g,P,kind,color,dash):
    el(g,'polyline',points=' '.join(fmt(x)+','+fmt(y) for x,y in P),fill='none',
       stroke=color,stroke_width=2.7,stroke_linejoin='round',stroke_dasharray='7 5' if dash else None)
    def end(p,q,bar):
        dx,dy=q[0]-p[0],q[1]-p[1]; n=math.hypot(dx,dy); dx/=n; dy/=n
        x,y=q[0]-dx*2,q[1]-dy*2
        if bar:
            line(g,x+dy*10,y-dx*10,x-dy*10,y+dx*10,color,3.7)
        else:
            el(g,'polygon',points=' '.join(fmt(u)+','+fmt(v) for u,v in
                [(x,y),(x-dx*12+dy*6,y-dy*12-dx*6),(x-dx*12-dy*6,y-dy*12+dx*6)]),fill=color)
    if kind!='none': end(P[-2],P[-1],kind=='bar')
    if kind=='both': end(P[1],P[0],False)
def auto(nodes,edges):
    rank={}; todo=set(nodes)
    for _ in nodes:
        ready=[k for k in nodes if k in todo and all(e['from'] not in todo for e in edges if e['to']==k and e['type'] not in ('associate','reversible'))]
        if not ready and todo: ready=[next(k for k in nodes if k in todo)]
        for k in ready:
            rank[k]=max([rank[e['from']]+1 for e in edges if e['to']==k and e['from'] in rank]+[0])
            todo.remove(k)
    cols=defaultdict(list)
    for k,r in rank.items(): cols[r].append(k)
    return {k:(48+310*r,100+140*j+70*(max(map(len,cols.values()))-len(C))) for r,C in cols.items() for j,k in enumerate(C)}
def graph(s,R):
    nodes={n['id']:n for n in s['nodes']}; edges=s.get('edges',[]); groups=s.get('groups',[])
    need(nodes and len(nodes)==len(s['nodes']),'empty or duplicate nodes')
    signs=defaultdict(set)
    for e in edges:
        a,b,t=e['from'],e['to'],e['type']
        need(a in nodes and b in nodes and t in TYPES,'check endpoints/type '+str(e))
        signs[a,b,e.get('context','')].add(t)
    need(all(not {'activate','inhibit'}<=v for v in signs.values()),'conflicting signs: resolve evidence or label distinct contexts')
    pos=auto(nodes,edges); boxes={}; F=num(s.get('size',19)); types=list(dict.fromkeys(e['type'] for e in edges))
    for k,n in nodes.items():
        x,y=n.get('xy',pos[k]); w=n.get('w',186)
        lines=cut(n['label'],w-20,F)
        h=n.get('h',max(66,len(lines)*1.24*F+24))
        need(lines and w>0 and h>0,'check node '+k)
        if any(tw(l,F)>w-15 for l in lines) or len(lines)*F*1.24>h-10: R.warnings.append('check node fit '+k)
        boxes[k]=(x,y,x+w,y+h)
        R.bind(k,n,bounds=boxes[k],lines=lines)
    for a,b in itertools.combinations(boxes,2):
        need(not hit(boxes[a],boxes[b]),f'node overlap {a}/{b}')
    regions={}; captions=[]
    for z in reversed(groups):
        k=z['id']
        need(k not in regions and k not in nodes,'duplicate group '+k)
        need(z['members'],'empty group '+k)
        B=[{**boxes,**regions}[m] for m in z['members']]
        x=min(b[0] for b in B)-19; y=min(b[1] for b in B)-48
        r=max(b[2] for b in B)+19; d=max(b[3] for b in B)+19
        regions[k]=(x,y,r,d)
        captions.append((x,y,x+tw(z['label'],17)+30,y+32))
        R.bind(k,z,bounds=regions[k])
    def members(k):
        z=next(t for t in groups if t['id']==k)
        return set().union(*(members(m) if m in regions else {m} for m in z['members']))
    for k,b in regions.items():
        for j,c in boxes.items():
            if j not in members(k) and hit(b,c): R.warnings.append('unintended group overlap '+k+'/'+j)
    for a,b in itertools.combinations(regions,2):
        if hit(regions[a],regions[b]) and not (inside(regions[a],regions[b]) or inside(regions[b],regions[a])):
            R.warnings.append('overlapping compartments '+a+'/'+b)
    allboxes=list(boxes.values())+list(regions.values())
    W=max(s.get('width',0),max(b[2] for b in allboxes)+50)
    bottom=max(b[3] for b in allboxes)+45
    if s.get('title'): W=max(W,tw(s['title'],25)+60)
    legend=[]; lx=32; ly=bottom+22
    for t in types if s.get('legend',True) else []:
        label=s.get('keys',{}).get(t,TYPES[t][0])
        need(label.strip(),'empty relation key')
        size=82+tw(label,16)
        W=max(W,size+64)
        if lx+size>W-15: lx=32; ly+=35
        legend.append((lx,ly,t,label)); lx+=size
    H=max(s.get('height',0),ly+30 if legend else bottom)
    r=page(s,W,H)
    for k,b in {**regions,**boxes}.items():
        if not inside((0,54 if s.get('title') else 0,W,H),b): R.warnings.append('boundary/title conflict '+k)
    gg=group(r,'regions',True)
    for z in groups:
        k=z['id']; x,y,u,v=regions[k]
        g=group(gg,k,data_src=' '.join(R.objects[k]['src']))
        box(g,x,y,u-x,v-y,z.get('fill','#F1F6FA'),z.get('stroke','#A6BBCC'),16,stroke_width=1.6)
        txt(g,x+14,y+24,z['label'],17,a='start',b=700,id=k+'-label')
    gn=group(r,'entities',True)
    for k,n in nodes.items():
        x,y,u,v=boxes[k]; w=u-x; h=v-y; c=n.get('stroke','#236C89')
        g=group(gn,k,data_src=' '.join(R.objects[k]['src']))
        box(g,x,y,w,h,n.get('fill','white'),c,n.get('radius',10),stroke_width=2.2)
        L=R.objects[k]['lines']
        for i,l in enumerate(L):
            txt(g,x+w/2,y+h/2+F*(.34+1.24*(i-(len(L)-1)/2)),l,F,n.get('color',INKTEXT),b=600,
                id=k+'-label'+('' if i==0 else '-'+str(i+1)))
    ge=group(r,'connections',True); gl=group(r,'annotations',True)
    used=[]; obstacles=captions+list(boxes.values()); labels=[]
    for e in edges:
        k=e['id']; a,b,t=e['from'],e['to'],e['type']
        P,cost=route(boxes[a],boxes[b],obstacles,used,e.get('via'))
        if cost>=1e5: R.warnings.append('route obstructed '+k)
        if any(x<5 or x>W-5 or y<5 or y>bottom for x,y in P): R.warnings.append('route near margin '+k)
        segments=[seg(i,j) for i,j in pairs(P)]
        if any(hit(S,o) for S in segments for o in used): R.warnings.append('edge crossing '+k)
        elif any(hit(inflate(S,1),o) for S in segments for o in used): R.warnings.append('shared port or segment '+k)
        used.extend(segments)
        src=R.bind(k,e,points=P)
        g=group(ge,k,data_src=src,data_from=a,data_to=b,data_type=t)
        _,color,kind=TYPES[t]
        drawline(g,P,kind,color,t=='indirect')
        if e.get('label') or e.get('context'): labels.append((e,P,color))
    taken=obstacles+[inflate(o,2) for o in used]
    for e,P,c in labels:
        text=' · '.join(t for t in (e.get('label'),e.get('context')) if t)
        w=tw(text,16)+12
        cand=[]
        for i,j in sorted(pairs(P),key=lambda p:-math.dist(*p)):
            x=(i[0]+j[0])/2; y=(i[1]+j[1])/2
            cand.extend([(x,y-18),(x,y+18)] if i[1]==j[1] else [(x+w/2+7,y),(x-w/2-7,y)])
        if 'label_xy' in e: cand=[e['label_xy']]
        for x,y in cand:
            B=(x-w/2,y-11,x+w/2,y+11)
            if inside((0,52 if s.get('title') else 0,W,bottom),B) and not any(hit(B,o) for o in taken): break
        else: R.warnings.append('place label manually '+e['id'])
        taken.append(B)
        txt(gl,x,y+5,text,16,c,id=e['id']+'-label',b=600)
    if legend:
        g=group(r,'legend',True)
        line(g,28,bottom-10,W-28,bottom-10,'#CFDCE3')
        for x,y,t,label in legend:
            _,c,end=TYPES[t]
            key=group(g,'key-'+t,data_type=t)
            drawline(key,[(x,y),(x+44,y)],end,c,t=='indirect')
            txt(key,x+53,y+5,label,16,a='start',id='key-'+t+'-label')
    R.data['legend']={t:{'key':key,'stroke':TYPES[t][1],'end':TYPES[t][2]} for _,_,t,key in legend}
    return r
