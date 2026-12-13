"""Standalone regression with invented bilingual examples. Never used by paper.py."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from segments import read_json,save_rows,save,load_rows,write


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path,help="New or empty directory, outside the real case")
    d=cli.parse_args().directory.resolve()
    if d.exists() and any(d.iterdir()):
        cli.error("Use an empty demo directory")
    d.mkdir(parents=True,exist_ok=True)
    w,out=d/"work",d/"out"
    save(d/"case.json",dict(case_id="synthetic-optics",output_contract={
        "type":"object","required":["case_id","pairs","status","sources","terms","uncertainty","changes"],
        "properties":{"case_id":{"type":"string"},"pairs":{"type":"array","minItems":5,
        "items":{"type":"object","required":["id","source","translation"]}}}}))
    source="""Phase lag in two channels

Only the blue channel showed a phase lag of 2.5 ms at 20 °C.
The phase lag did not exceed 4.0 ms [3].

The association may reflect clock drift, not a causal effect.

Figure 2. Phase lag predicted by $y = a + bt$ [4–6].
"""
    write(d/"sample.txt",source)
    save(d/"terms.json",[dict(source="phase lag",target="相位滞后",lock=True,
                          note="示例约定，指通道之间的相位滞后。")])
    def run(command,*args,expect=0):
        result=subprocess.run([sys.executable,"-B",str(Path(__file__).with_name("paper.py").resolve()),
                               command,"--work",str(w),*map(str,args)],capture_output=True,
                               encoding="utf8",env=dict(__import__("os").environ,PYTHONUTF8="1"))
        if result.returncode!=expect:
            raise RuntimeError(f"{command}: {result.stdout} {result.stderr}")
        return json.loads(result.stdout) if result.stdout else {}
    run("prepare","--case",d/"case.json","--out",out,"--input",d/"sample.txt",
        "--terms",d/"terms.json","--target","zh")
    p=run("batch","--limit",3)
    ids=[u["id"] for u in load_rows(w/"units.jsonl")]
    assert len(ids)==5 and [r["id"] for r in p["items"]]==ids[:3]
    # Deliberately damaging this fixture measures detection, not performance against an agent.
    faults=["双通道的相位差","蓝色通道在 20 °C 下出现了 2.5 s 的相位滞后。",
            "相位滞后超过了 4.0 ms [8]。","这种关联反映时钟漂移，是因果效应。"]
    save_rows(d/"faults.jsonl",[dict(id=uid,translation=t) for uid,t in zip(ids,faults)])
    run("apply",d/"faults.jsonl")
    before=run("audit",expect=1)["summary"]
    assert {"unit","missing","term_missing","citation","negation","hedge","scope"}<=set(before["flags_by_code"])
    assert run("batch")["items"][0]["id"]==ids[-1]
    run("batch","--ids",ids[0]+":"+ids[-1])
    corrected=[
        ("双通道的⟪T1⟫","标题和正文采用同一术语。"),
        ("仅蓝色通道在 ⟦F2⟧ 下出现了 ⟦F1⟧ 的⟪T1⟫。","温度作状语前置，only 限定蓝色通道。"),
        ("⟪T1⟫未超过 ⟦F1⟧ ⟦F2⟧。","保留否定、上限与引文。"),
        ("这种关联可能反映时钟漂移，而非因果效应。","保留 may 的不确定性及对因果解释的否定。"),
        ("图 ⟦F1⟧。由 ⟦F2⟧ 预测的⟪T1⟫ ⟦F3⟧。","按题注保留图号、公式和引文。")]
    save_rows(d/"corrected.jsonl",[dict(id=uid,translation=t,note=note,
        review="已核对温度和时差的归属。" if i==1 else "",reason=note)
        for i,(uid,(t,note)) in enumerate(zip(ids,corrected))])
    run("apply",d/"corrected.jsonl","--revise")
    after=run("audit")["summary"]
    pairs=list(load_rows(out/"alignment.jsonl"))
    assert after["translated"]==5 and after["errors"]==0 and after["open_reviews"]==0
    assert pairs[1]["translation"]=="仅蓝色通道在 20 °C 下出现了 2.5 ms 的相位滞后。"
    result=dict(case_id="synthetic-optics",status="success",pairs=pairs,
                sources=read_json(out/"input_index.json")["documents"],
                terms=read_json(out/"glossary.json"),changes=read_json(out/"changes.json"),uncertainty=[])
    save(out/"result.json",result)
    checked=run("check","--case",d/"case.json")
    print(json.dumps(dict(example_only=True,before=before,after=after,validation=checked),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
