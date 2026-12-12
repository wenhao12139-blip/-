"""Reproducible synthetic layout diagnostic, independent of platform grading."""
import argparse
import json
import sys
import subprocess
from pathlib import Path
import pdfplumber
from example import L, R, make_example

def order(text):
    pos = [text.find(line) for line in L+R]
    return {"intact_lines":sum(i>=0 for i in pos),
            "ordered_pairs":sum(0<=a<b for i,a in enumerate(pos) for b in pos[i+1:]),
            "pairs_total":len(pos)*(len(pos)-1)//2}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path,help="new empty directory")
    args = parser.parse_args()
    d = args.work
    if d.is_dir() and any(d.iterdir()):
        parser.error("choose an empty test directory")
    d.mkdir(parents=True,exist_ok=True)
    pdf = d/"example.pdf"
    make_example(pdf)
    with pdfplumber.open(pdf) as src:
        baseline = src.pages[0].extract_text()
    scripts = Path(__file__).resolve().parent
    subprocess.run([sys.executable,"-B",str(scripts/"parse.py"),"--pdf",str(pdf),
                    "--engine","pdfplumber","--out",str(d/"out")], check=True)
    subprocess.run([sys.executable,"-B",str(scripts/"check.py"),"--out",str(d/"out"),
                    "--evidence-only"],check=True)
    p,q = [json.loads(line) for line in (d/"out/doc01/pages.jsonl").read_text(encoding="utf8").splitlines()]
    text = "\n".join(b["text"] for b in p["blocks"])
    a,b = order(baseline),order(text)
    cells = {(x["row"],x["col"]):x for x in p["tables"][0]["cells"]}
    tests = {"reading_order":b["intact_lines"]==16 and b["ordered_pairs"]==120,
             "grid":len(cells)==13 and cells[1,1]["rowspan"]==2 and cells[1,2]["colspan"]==2
                    and cells[4,3]["text"]=="31" and cells[1,4]["rowspan"]==2,
             "scripts":"H₂O" in text and "1 cm² = 100 mm² (1)" in text,
             "margins":all({"header","footer"}<={v["type"] for v in page["blocks"]} for page in (p,q)),
             "figure_caption":bool(q["figures"]) and not q["tables"]}
    print(json.dumps({"synthetic_only":True,"pdfplumber_version":pdfplumber.__version__,
                      "default_extract_text":a,"ordered_blocks":b,"checks":tests},indent=2))
    return int(not all(tests.values()))

if __name__ == "__main__":
    raise SystemExit(main())

