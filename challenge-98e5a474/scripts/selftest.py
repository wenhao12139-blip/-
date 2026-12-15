"""Synthetic invariants only. Run with python3 -B scripts/selftest.py."""
import tempfile
from copy import deepcopy
from core import *
from diagram import graph
from chart import chart
from edit import edit

def rejected(fn):
    try: fn()
    except (ValueError,KeyError,FileNotFoundError): return
    raise AssertionError('accepted an invalid input')

def tests(folder):
    src=Path(__file__).resolve().parent.parent/'examples'
    for p in src.iterdir():
        if p.is_file(): shutil.copyfile(p,folder/p.name)
    spec=read(folder/'network.json')
    def draw(s):
        r=Record(folder,s)
        return graph(s,r),r
    root,R=draw(spec)
    idx={e.get('id'):e for e in root.iter()}
    need(R.objects['bc-stop']['points'][-1][0]==R.objects['c']['bounds'][0],'wrong receiving boundary')
    need([tag(e) for e in idx['bc-stop']]==['polyline','line'],'missing terminal bar')
    need([tag(e) for e in idx['ab-flow']]==['polyline','polygon'],'missing arrow')
    need(not R.warnings and ET.tostring(draw(spec)[0])==ET.tostring(root),'rerun differs')
    need(idx['a-label'].text=='A','missing stable label')
    bent=deepcopy(spec)
    bent['nodes'][2]['xy']=[542,235]
    need(not any('shared port' in v for v in draw(bent)[1].warnings),'detected self-crossing in a bend')
    xml=ET.tostring(root,encoding='utf-8')
    (folder/'base.svg').write_bytes(xml)
    revision={'original':'base.svg','evidence':spec['evidence'],'edits':[
        {'id':'a-label','field':'#text','old':'A','new':'A revised','reason':'fixture','src':'ab'}]}
    need(edit(revision,Record(folder,revision))==xml.replace(b'>A</text>',b'>A revised</text>'),'roundtrip graph edit')
    bad=deepcopy(spec); bad['evidence']['ab']['quote']='unknown'
    rejected(lambda:draw(bad))
    bad=deepcopy(spec); bad['evidence']['ab']['file']='missing.txt'
    rejected(lambda:draw(bad))
    bad=deepcopy(spec); bad['edges'][0]['from']='missing'
    rejected(lambda:draw(bad))
    bad=deepcopy(spec); bad['edges'].append(dict(bad['edges'][1],type='activate',id='reversed-sign'))
    rejected(lambda:draw(bad))
    bad=deepcopy(spec); bad['nodes'][0]['xy']=bad['nodes'][1]['xy']
    rejected(lambda:draw(bad))
    print('graph: direction, polarity, rerun, missing source, false quote, dangling endpoint, conflict and overlap OK')
    s=read(folder/'plot.json')
    def plot(s):
        r=Record(folder,s); root=chart(s,r)
        return root,r.data
    _,a=plot(s)
    p=folder/'series.csv'
    p.write_text(p.read_text().replace('Right','Other').replace('1,Left,5','1,Left,3'),encoding='utf8')
    root,b=plot(s)
    need(set(b['legend'])=={'Left','Other'} and len(b['mapping'])==6,'series mismatch')
    need(a['files']!=b['files'] and a['mapping'][1]['svg_xy']!=b['mapping'][1]['svg_xy'],'source change lost')
    for mark in b['mapping']:
        v0,v1,p0,p1=b['axis']['y']
        y=v0+(v1-v0)*(mark['svg_xy'][1]-p0)/(p1-p0)
        need(abs(y-float(mark['raw_y']))<1e-8,'scale inversion')
        node=next(e for e in root.iter() if e.get('id')==mark['id'])
        need(node[-1].get('fill')==b['legend'][mark['series']],'wrong ink')
    rejected(lambda:plot(dict(s,order=['Left','Right'])))
    rejected(lambda:plot(dict(s,ylim=[0,1])))
    for mode in ['bar','scatter']: need(len(plot(dict(s,plot=mode))[1]['mapping'])==6,'dropped points')
    print('chart: row update, class rename, axis inversion, palette, clipped range, bar and scatter OK')
    s=read(folder/'revision.json')
    orig=(folder/'original.svg').read_bytes()
    def revise(s): return edit(s,Record(folder,s))
    after=revise(s)
    need(after==orig.replace(b'Run 1',b'Run 2') and (folder/'original.svg').read_bytes()==orig,'unrequested edit')
    s['edits'][0]['old']='other'
    rejected(lambda:revise(s))
    s['edits']=[dict(s['edits'][0],id='dot',field='fill',old='#148173',new='#445D79')]
    need(revise(s)==orig.replace(b'#148173',b'#445D79'),'attribute edit')
    print('edit: byte preservation, changed request precondition and attribute diff OK')
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp: tests(Path(tmp))
