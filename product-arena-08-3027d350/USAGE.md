# 安装、示例与复核

版本 1.0，按 `SKILL.md` 调用。此目录整体可移植，脚本只按相邻文件导入。主流程适合可复制文字、从左到右横排的期刊论文。它能提出扫描与异常页的复查位置。复杂二维公式、手写内容、竖排和右到左文字需要专门复核。

## 本地准备

Python 3.9 或更高。优先使用已安装的软件。下列安装仅限允许安装的本地环境。平台运行时不访问网络。依赖来自 PyPI 对应同名发行包，外部命令来自操作系统软件源。示例和版面规则均在本目录源码中。

```sh
python3 -m pip install pdfplumber==0.11.9 Pillow reportlab==4.4.9
```

| 用途 | 工具与条件 |
|---|---|
| 原生词、字形、网格 | 首选 pdfplumber 0.11.9。备用 PyMuPDF 1.23+，实测 2.2。两者都没有时尝试 Poppler 的 pdfinfo 与 pdftotext -bbox-layout，后者不提供完整字体和表格线元数据 |
| 页图和裁剪 | 优先 Poppler 的 pdftoppm，实测 26.11.0。备选 PyMuPDF 或 pypdfium2。裁剪需要 Pillow |
| 扫描页 | 可选 Tesseract 5 及对应语言包。命令应在 PATH 中。用 `tesseract --list-langs` 检查。需要能渲染原页。默认 eng |
| 生成与对比示例 | reportlab 4.x 和 pdfplumber 0.11.9。正式解析无须 reportlab |
| 安装外部命令 | 在允许安装的 Debian 环境可用 `apt install poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-chi-sim`。请确认所用发行包许可符合部署场景 |

## 最小调用

从本目录运行。使用一个新的示例目录。示例 PDF 在运行时生成，数值仅供排版测试。为简单起见，这里只给一份 PDF。正式评测请传原始 `--case` 并完成案例答案。

```sh
python3 -B scripts/example.py demo/paper.pdf
python3 -B scripts/parse.py --pdf demo/paper.pdf --out demo/out
python3 -B scripts/inspect_page.py --out demo/out --id p1t1 --cell 4,3 --pdf demo/paper.pdf --png demo/observation.png
python3 -B scripts/check.py --out demo/out --evidence-only
```

示例输出节选，来自上面自制页的单元格定位。坐标为左、上、右、下。第 4 行、第 3 列的读数依赖两层表头 `Depth (mm)` 和 `10 min`。

```json
{"page":1,"row":4,"col":3,"rowspan":1,"colspan":1,"bbox":[312,461,432,491],"text":"31"}
```

以这个例子演示一个最小的**自定义本地契约**。以下命令仅用于示例，按坐标现场读取原表，不写入正式案例目录。真实任务应逐项适配自己的原始契约。

```sh
python3 - <<'PY'
import json
from pathlib import Path
out = Path("demo/out")
case = {"case_id":"example","output_contract":{"required":["reading","sources","status","uncertainty","changes"]}}
Path("demo/case.json").write_text(json.dumps(case), encoding="utf8")
PY
python3 -B scripts/parse.py --case demo/case.json --pdf demo/paper.pdf --out demo/case-out
python3 - <<'PY'
import json
from pathlib import Path
out = Path("demo/case-out")
page = json.loads((out/"doc01/pages.jsonl").read_text(encoding="utf8").splitlines()[0])
t = page["tables"][0]
at = {(c["row"],c["col"]):c for c in t["cells"]}
source = [dict(doc="doc01",page=1,table_id=t["id"],row=r,col=c,bbox=at[r,c]["bbox"],quote=at[r,c]["text"])
          for r,c in [(1,2),(2,3),(4,1),(4,3)]]
result = dict(case_id="example",status="success",reading=[s["quote"] for s in source],
              sources=source,uncertainty=[],changes=["Copied table headers, label and value without conversion."])
(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
PY
python3 -B scripts/check.py --case demo/case.json --out demo/case-out
```

## 证据结构与诊断

- `parse.py` 先写 `result.json` 草稿和 `evidence.json` 清单。后者给出 PDF SHA-256、所选页、实际读取页、来源、引擎、警告、表格形状和分块计数。`status=indexed` 仅表示有文字进入索引。案例状态由调用者按任务填写。仅传 PDF 时 `case_id` 可空。旧 `result.json` 不会被覆盖。
- 每文档一个 `docNN`。`pages.jsonl` 中 `words` 保存词框、字体、字号或识别置信度，重复同位字形的移除数量单列。`blocks` 有行、词索引、类型、栏、段落框、章节路径。`column=0` 表示通栏或页边。`layout.gutters` 提供分隔位置和成对行数。`word_ids` 的精确覆盖只证明分块没有丢失已提取的词，原 PDF 也可能存在不可见或未解码的字符。
- `tables` 记录原矩阵、物理单元格、方法及可信度。网格用实际边界判断跨度，首格外的被覆盖位置为 `null`，实体空格为 `""`。无线表依据重复水平位置对齐，数值稀少或边界不完整时仅供复核。`continued_by`、`continues` 是可撤销的跨页候选。`figures` 将题注和邻近图像或轴标签关联，`content_bbox_hint` 可能为空。公式、作者等标签是版式推断。
- `reading.md` 不展示页眉页脚，页内仍能查到。分页输出保留行尾连字，读数和引文以原图与原始证据为准。示例中的 `p1b16` 可以用 `inspect_page.py --out demo/out --id p1b16` 查看字符基线推断。更换引擎或选页可能改变块号，应重新引用。页裁图会先比对源文件哈希。明显旋转、非默认裁切框时要检查整页与局部是否一致。
- `--pages 1,4-6` 表示物理页子集。离散页不要推断续接。`--seconds 420` 是页间软上限，不保证截断单个复杂页面。长文先按问题定位。处理中断时已提取的原始页可能仍在 `docNN/raw.partial.jsonl`。复核恢复后把临时文件放回工作目录。
- `--ocr auto` 对无词、少字带图或大比例乱码页尝试识别。`--ocr always` 可用于有残缺文字层的目标页，会把识别前的词另存为 `native_backup`。有可用文字层但疑似内嵌图表时另查图像区域。OCR 数字低置信、公式或表格均须回看原图。`--ocr off` 可保留纯文字层。切勿把软件不可用记成论文未报告。
- 解析程序返回 2 表示材料不可用、缺失或无文字等情况，检查各文件和页级状态。加密文件需有权限的解密副本。返回 0 时也要查看缺页、超时与警告。检查器返回 1 表示检测到错误，返回 0 仍需审查警告。引文查找只折叠空白。遇到修订引文，保留提取原串和图像定位，另列更正值与理由。检查器不会验证全部 JSON Schema 或科学解释。
- 维护时用 `python3 -B scripts/benchmark.py demo/regression` 对新建空目录运行回归。`reader.py` 负责输入与坐标，`layout.py` 管分栏与标签，`tables.py` 管单元格与续表，`check.py` 管证据检查。修改阈值后同时检查误切单栏、串栏、页边、错行错列、符号和可复核性。保留发生失败的页段特征，避免针对单个样本硬编码修正。

