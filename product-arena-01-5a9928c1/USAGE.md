# 使用说明与最小示例

版本 1.0。入口见 [SKILL.md](SKILL.md)。调用者是负责译文的 Agent 或译者。工具不调用外部模型，不上传原文。文本与 DOCX 读取、分句、术语匹配、回填、审校及结果检查仅需 Python 3.9+ 标准库，实测 3.12。脚本均在 `scripts/` 下，按相邻文件导入，无本机绝对路径依赖。

## 从空目录复现

从本作品根目录运行。示例采用自编光学短文、示例术语和示意译句，不属于正式案例。`demo.py` 在一个新目录中生成输入，分批录入人为设错的译稿，再用示意修订演示回填、复核与按约定组装结果。真实任务的入口 `paper.py` 不导入演示脚本。

```sh
python3 -B scripts/demo.py demo-run
```

示例输入节选（`demo-run/sample.txt` 第 3 行）

> Only the blue channel showed a phase lag of 2.5 ms at 20 °C.

示例对应行，节选自 `demo-run/out/alignment.jsonl`

```json
{"id":"d1p0002s1","source":"Only the blue channel showed a phase lag of 2.5 ms at 20 °C.","translation":"仅蓝色通道在 20 °C 下出现了 2.5 ms 的相位滞后。","locator":{"line_start":3,"line_end":3,"paragraph":2},"terms":["phase lag"],"note":"温度作状语前置，only 限定蓝色通道。","review":"已核对温度和时差的归属。"}
```

运行时可检查 `demo-run/work/packet.json` 中的事实与术语映射、`demo-run/out/changes.json` 中的修订、`demo-run/out/audit.json` 中已复核的语序变化。示例是译者把温度状语前置。两个数值的顺序发生变化，数值与单位及所属对象仍相同。保留提示能帮助读者区分语序调整和数值错配。

## 新材料的操作顺序

以下为本地接口。把文件名替换为实际路径。在平台内按 SKILL.md 使用默认目录。若有多个案例，每个独立使用 `--work` 和 `--out`。长文在每个批次结束前将真实译文逐行写入 part.jsonl。重复 batch 和 apply，直到指定范围覆盖完毕。

```sh
P=scripts/paper.py
python3 -B "$P" prepare --case case.json --input article.md --target zh --work job --out out
python3 -B "$P" batch --work job --chars 5000
python3 -B "$P" apply part.jsonl --work job
python3 -B "$P" audit --work job
```

1. **定界**。读 `job/map.jsonl` 和 `job/paragraphs.jsonl`。需要子范围时在首次 apply 前执行 `scope --work job --ids d1p0002:d1p0004,d1p0007s1 --reason "指定段与单句"`。闭区间按原文排列。可加 `--kinds title,abstract,caption` 取交集，分类先看实际清单。未提取页、合法排除项、范围内缺译须分别统计。
2. **术语**。在第一次 batch 前读 `job/candidates.json`，审定后修改 `job/glossary.json`。也可在 prepare 时用 `--terms 词表.tsv` 或 JSON。TSV 首行至少为 source 和 target，两列之间用制表符。可选 aliases、accepted、scope 用 `|` 分隔，JSON 中用字符串数组。lock 为布尔，默认 false。note 说明定义、学科或出处。相同拼写的重叠词义报错，局部 scope 优先。长复合词先于子串，英文普通词忽略大小写，多种缩写区分大小写。术语发现只生成带原句偏移和短引的候选，不能替代定义。已译后改词表用 audit 复查全部，再用 batch --ids 取出受影响的句子、apply --revise 修订。
3. **翻译与续译**。job/units.jsonl 的 d1p0002s1 表示第一个文件、第二个提取段的第一句。start/end 是该段源字符串内从 0 起算的字符半开区间。字段 locator 保留真实上游位置。每条 `part.jsonl` 必含 id、translation。可选 note、review、uncertainty、reason、精确原串 source。跨句上下文只读。使用标记时必须对应最近一次 batch 的同一 ID 和同一版词表。改为完整明文时不混用部分标记。遇到多句合译需求，可对新工作区启用 `prepare --paragraphs`，保留原段一对一，再按任务标句间关系。
4. **修订**。先看 `out/audit.json` 中 missing_ids 和 flags，再核实原文。普通译文改变数字、公式、引文、引用类型或丢掉锁定词时会产生 error。语序、否定、指代和因果关系须结合上下文判断。`review` 仅能登记该句 review 类提醒的复核说明，不会消除 error。若多项同时触发，逐项写明。`python3 -B "$P" apply fixes.jsonl --work job --revise --reason "核实原图单位"` 将整条记录替换并保留前后版本。整批通过 ID、格式和标记检查才写入，重复提交完全相同的记录不产生新修订。不要直接编辑 ledger。最后重新 audit。
5. **交付**。`out/bilingual.md` 是可读逐句对照，`out/paragraphs.jsonl` 为段级重组。部分选段或缺句时该段 translation 留空，实际译文从 `out/alignment.jsonl` 按选中句取得。`out/glossary.json` 给出使用位置，`out/input_index.json` 给出文档与 SHA-256，`out/changes.json` 给出修订。保留句段证据。根据原契约把真实内容填入 `out/result.json`，不能照交 prepare 草稿。随后运行 `python3 -B "$P" check --work job --case case.json`。

示例中的 `pairs` 契约可用如下方式组装，其他任务按原字段逐一调整。status 与 uncertainty 要依据审读结果填入。若键名、直接内联或附件要求不同，按实际任务处理。

```python
import json
from pathlib import Path
work, out = Path("job"), Path("out")
result = json.loads((work / "draft.json").read_text(encoding="utf8"))
result["pairs"] = [json.loads(s) for s in (out / "alignment.jsonl").read_text(encoding="utf8").splitlines()]
result["terms"] = json.loads((out / "glossary.json").read_text(encoding="utf8"))
# 此时仍标为部分完成。定稿前必须核实范围、语义、状态和不确定性。
(out / "result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
```

## 材料、依赖和失败处理

| 输入 | 处理与复核 |
|---|---|
| TXT、Markdown、TeX | UTF-8 或带 BOM 的 UTF-16。保留行号和段内换行。识别常见标题、题注、表格和公式。复杂宏或嵌套表按原件复核。TXT 行尾句点可能被判为段界。 |
| JSON、JSONL | 指定 `--field documents.paragraphs.text` 一类的原文字段。数组可自动遍历，数字下标从 0 开始。保留 JSON Pointer、上游 ID 和可用的页码。现有译稿单独按原 ID 对齐，不能混入原文。 |
| DOCX | 标准库读取 XML，以 part、段号、表格行列定位，保留表格跨度线索。页码取决于渲染，不能从段号推断。图像、Office 数学和修订痕迹回看原件。 |
| PDF | 优先使用 PyPI 的 pdfplumber 0.11.9，其次 PyMuPDF（实测 2.2）或系统 Poppler 的 pdfinfo 与 pdftotext。默认 `--engine auto`，可选 pdfplumber、pymupdf、poppler。物理页从 1 起算，bbox 以左上为原点，顺序为左、上、右、下，单位为点。列、跨页续接和公式上下标为候选。 |
| 无文字、图片或乱码 | 可用系统 Tesseract 5、实际安装语言包及 Poppler 的 pdftoppm、PyMuPDF 或 pypdfium2 与 Pillow。运行 `tesseract --list-langs` 后选 `--lang chi_sim+eng` 等。`--ocr auto` 仅对稀疏或可疑文字层触发，always 和 off 可控制。对照清晰原图检查负号、上下标和小数点。 |
| 缺少软件或材料 | 在允许安装的本地环境可执行 `python3 -m pip install pdfplumber==0.11.9`。平台优先使用预装依赖。仅有扫描件且 OCR 不可用时保留无法确认范围，有权限的解密副本缺失时说明原因。不得用题名推算正文。 |

PDF 仅需指定页时可用 `--pages 1,3-6`，每份 PDF 的 `--seconds 200` 是页间软上限。用 `pdftoppm -f 3 -l 3 -r 210 -png -singlefile article.pdf page3` 可在工作目录核对第 3 页。多文件、有不同语言或时间非常紧时按问题范围优先处理。原文有误时保留原串，说明疑点及修订依据。

## 核验边界与维护

- 退出码 0 表示当前命令完成。audit 和 check 的 1 表示有错误待解决，2 表示参数、输入、状态或材料读取有问题。先看具体输出，部分可用证据仍会保存。初次 prepare 之后状态保存在工作目录，续译不要重复初始化。
- check 检查原件摘要、清单一致性、常见 JSON Schema 顶层字段及嵌套类型、部分行内证据、未修订草稿和过期导出。不会解析全部自然语言契约。它不能判定译文科学含义是否正确。若契约要求改变数值格式或单位，给原值、换算、理由和原文位置，明示规则提示与所做判断。
- 数字比较保留符号和单位配对。未覆盖的特殊单位、同值错配、作者别名、公式二维语义、跨句否定及隐含因果可能漏检。词表算法可能将普通词识别为候选，需检查定义。非中英语对主要受益于对齐、术语和事实比对，语气需另行核验。词表命中率不代表译文准确率。
- `sources.py`、`segments.py` 管原文和索引。`terms.py`、`fidelity.py` 管术语、标记和提醒。`paper.py`、`deliver.py` 管续译与交付。PDF 读取、分栏及表格代码来自同一作者的[科研 PDF 解析作品](https://github.com/wenhao12139-blip/-/tree/main/product-arena-08-3027d350)，已随包提供，可离线复用。换学科时优先维护有来源的词表，再补充针对性规则并用新目录运行 demo 回归。
