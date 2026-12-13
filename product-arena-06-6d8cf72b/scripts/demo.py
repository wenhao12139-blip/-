"""Mechanism test with an invented text. No runtime imports or official case data."""
import argparse
import copy
import os
import subprocess
import sys
import json
from pathlib import Path
from library import save, write, load
from evidence import resolve

PAPER="""# 午间遮阴与路面温度

同一条街上，树荫下与日照处的路面温度是否有差异？

## 沿街配对

研究者在一条街选取 12 对路面点位。每对点位的铺装材料相同。

在一个晴天的正午，研究者用同一台仪器依次测量树荫下和日照处的表面温度。

## 从读数到比较

树荫下的平均表面温度为 31.2 °C，日照处为 35.8 °C。

## 哪些解释仍然成立

就此次观测而言，树荫下的路面温度较低。

仅在一个晴天观测，点位也未随机分配，不能据此判定因果关系。
"""


def run(folder):
    if folder.exists() and any(folder.iterdir()):
        raise ValueError("Choose an empty directory for the synthetic demonstration")
    folder.mkdir(exist_ok=True,parents=True)
    w,out=folder/"work",folder/"out"
    script=Path(__file__).with_name("notes.py").resolve()
    def call(command,*args,rc=0):
        res=subprocess.run([sys.executable,"-B",str(script),command,"--work",str(w),*map(str,args)],
            capture_output=True,encoding="utf8",env={**os.environ,"PYTHONUTF8":"1"})
        if res.returncode!=rc:
            raise RuntimeError(f"{command} returned {res.returncode}: {res.stdout} {res.stderr}")
        return json.loads(res.stdout) if res.stdout else {}
    save(folder/"case.json",dict(case_id="illustration-shade",output_contract=dict(type="object",
        required=["case_id","status","sections","notes","sources","changes","uncertainty"],
        properties={"notes":{"type":"array","minItems":6,"items":{"type":"object","required":["id","text","role","evidence"]}}})))
    write(folder/"source.md",PAPER)
    call("prepare","--case",folder/"case.json","--input",folder/"source.md","--out",out)
    rec={r["id"]:r for r in (json.loads(s) for s in (w/"source.jsonl").read_text(encoding="utf8").splitlines())}
    def rid(number):
        return f"d1p{number:04d}"
    def note(uid,role,text,p,**fields):
        return dict(id=uid,role=role,text=text,evidence=[rid(p)],**fields)
    data=load(w/"draft.json")
    data["notes"]=[
        note("Q","question","同街配对点位的路面温度是否随遮阴状态而异？",2),
        note("D","data","一条街上的 12 对点位，每对铺装一致。",4),
        note("M","method","晴天正午，用同一台仪器依次测两种条件下的表面温度。",5,links=["D"]),
        note("F","finding","树荫下路面的平均表面温度为 31.2 °C，日照处为 35.8 °C。",7,
             tags=["路面温度"],aliases=["表面温度","surface temperature"],links=["M","L"],
             conditions="同街、同铺装配对，一个晴天正午。",
             metrics=[dict(name="平均表面温度",value=x,group=g,ref=rid(7))
                      for g,x in [("树荫","31.2 °C"),("日照","35.8 °C")]]),
        note("C","conclusion","本次观测中树荫下的路面较冷。",9,links=["F","L"]),
        note("L","limitation","仅一天观测，点位未随机分配，不能确定因果关系。",10)]
    data["notes"][3]["evidence"].extend([rid(4),rid(5)])
    summaries=[
        ("关注同街不同遮阴状态下的地表温度差异。",""),
        ("按铺装材料配对，固定观测时段和仪器。","把遮阴问题落实到可比较的点位。"),
        ("两组平均路面温度有差异，树荫下较低。","按前述配对方案读取两组均值。"),
        ("作者限定结论的时间范围和因果解释。","从观测差异回到设计局限。")]
    assert len(data["sections"])==len(summaries)
    for item,(text,bridge) in zip(data["sections"],summaries):
        item.update(summary=text,bridge=bridge)
    # Same excerpt and same measurements. A page-wide string search cannot
    # distinguish a wrong paragraph or a truncated numeric token.
    cases=[(7,"31.2 °C",True),(4,"31.2 °C",False),(7,"1.2 °C",False),(7,"31.2 °F",False)]
    naive=verified=0
    for n,quote,truth in cases:
        naive+=((quote in PAPER)==truth)
        try:
            resolve(dict(id=rid(n),quote=quote),rec)
            ok=True
        except ValueError:
            ok=False
        verified+=(ok==truth)
    assert verified==4 and naive==2
    bad=copy.deepcopy(data)
    bad["notes"][3]["metrics"][0]["value"]="31.2 °F"
    save(w/"draft.json",bad)
    failed=call("build",rc=1)
    assert not failed["exported"] and failed["summary"]["errors"]>=1
    data["changes"]=[f"F 的单位误写为 °F。依据 {rid(7)} 原句改回 °C。"]
    save(w/"draft.json",data)
    qa=call("build")
    assert qa["summary"]["errors"]==0
    result=load(out/"notebook.json")
    result["status"]="success"
    save(out/"result.json",result)
    checked=call("check")
    from views import search
    found=search(load(out/"index.json"),"surface temperature",role="finding")
    assert found["total"]==1 and found["hits"][0]["id"]=="F"
    print(json.dumps(dict(synthetic_only=True,anchor_tests=4,plain_substring_correct=naive,
            anchored_correct=verified,bad_unit_blocked=True,checks=qa["summary"],checked=checked,
            alias_hit="F"),ensure_ascii=False,indent=2))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    run(cli.parse_args().folder.resolve())
