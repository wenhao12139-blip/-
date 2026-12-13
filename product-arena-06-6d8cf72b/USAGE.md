# 使用与维护

版本 1.0。由 Agent 或研究者读原文并撰写笔记，程序在本地完成分段、定位、整理与核验。运行步骤见 [SKILL.md](SKILL.md)。无需在线服务。提交目录只放源码和说明，示例输出由本地运行产生。

## 最小示例

从本目录执行。下列命令在新的空目录生成自编的短文、示例任务、笔记输入和示意结果。演示脚本不参与正式运行。

```sh
python3 -B scripts/demo.py demo-run
python3 -B scripts/notes.py read --work demo-run/work --ids d1p0007
python3 -B scripts/views.py --out demo-run/out --query "surface temperature" --role finding
python3 -B scripts/notes.py check --work demo-run/work
```

输入示例节选，来自 `demo-run/source.md` 第 13 行。

> 树荫下的平均表面温度为 31.2 °C，日照处为 35.8 °C。

示例输出节选。原始数据、方法和局限由别的笔记或引文补充。完整示例在运行产生的 `out/notebook.json` 中。

```json
{
  "id": "F",
  "section": "d1s003",
  "role": "finding",
  "text": "树荫下路面的平均表面温度为 31.2 °C，日照处为 35.8 °C。",
  "conditions": "同街、同铺装配对，一个晴天正午。",
  "status": "reported",
  "metrics": [
    {"name":"平均表面温度","group":"树荫","value":"31.2 °C","ref":"d1p0007"},
    {"name":"平均表面温度","group":"日照","value":"35.8 °C","ref":"d1p0007"}
  ],
  "links": ["M","L"]
}
```

## 新文献的操作

工作目录和结果目录应按案例独立。除示例以外，命令中的文件、ID 和目录均应替换为实际值。平台上默认参数与题设路径一致。本地演示真实操作可采用以下路径。

```sh
P=scripts/notes.py
python3 -B "$P" prepare --case case.json --input paper.md --work job --out out
python3 -B "$P" read --work job --section d1s001
python3 -B "$P" read --work job --role data --limit 10
```

1. 核实 `out/materials.json` 的文档、指纹、异常和读取范围。对照 `job/outline.json` 和 `job/map.jsonl`，回看 `job/source.jsonl` 原段或运行 read。长文用 `--offset` 和 `--limit` 逐节推进。`--query` 用竖线分隔字面备选词，`--context 1` 同时给出前后各一条。`--doc d2` 和 `--kind table_cell` 可限定材料和对象。`--role` 仅按中英文提示词缩小搜索范围，可能漏掉没有明显词形的结果。
2. 自动边界依据原始标题、编号、样式和上游字段。PDF 页眉可能在题名前形成独立区间，无标题范围使用真实段号。每节的 start/end 包含首、末段，正文记录只计入最深一节，path 可查祖先标题。若误判，先写 `{"d1p0003":null,"d1p0005":{"title":"观测方法","level":2}}` 这样的 JSON 修订表，在新目录 prepare 时用 `--overrides 文件`。null 抑制误切，给定标题必须能在该段或其 section 字段中找到。核实重排后的 ID。
3. 编辑 `job/draft.json`。它含 sections、notes、changes、uncertainty 四个数组。摘录要短，能独立支持判断。按节反复 build，保留未完成部分及原因。修订笔记时尽量保留已有 ID，在 changes 记录修订原因和新旧值。不要改写原文清单。
4. 完成一轮笔记后，执行下列命令，查看所有硬错误和人工复核提醒。点击 Markdown 中的笔记编号可从卡片跳至对应证据，检索可用别名和原段编号。

```sh
python3 -B "$P" build --work job
python3 -B scripts/views.py --out out --query "研究术语|缩写" --limit 8
```

5. 在 `out/result.json` 填入原始案例要求的结果。build 会写 partial 草稿，已有人工编辑的结果会保留，重建后需同步更新。可从 `out/notebook.json` 复制所需结构，按原始契约改字段名、字数和状态。`job/result-draft.json` 仅列出常见契约要求。不要让未填的 null、示意文字或链接替代答案。最后执行 `python3 -B "$P" check --work job`，复读引文对结论的实际支持程度。

## 字段字典

| 对象 | 字段及含义 |
|---|---|
| 文献 | doc 是本次输入序号，input 是实际文件名，sha256 标识原件。title 无可靠题名时暂用文件名标识。fields 按角色列出笔记 ID。若任务要求书目信息，逐项查证作者、年份、期刊和 DOI，不能从文件名推断。 |
| 章节 | id 如 d1s003。填写 summary、bridge 和可选 note_ids。直属笔记会自动关联，汇总子节时可明确指定子节笔记。skip_reason 仅用于有依据的排除。 |
| 笔记 | id 全局唯一，字母或数字开头，可含点、下划线和短横线。必填 role、text。section 默认取第一条引文所在节。conditions 写样本范围、时间、方法设置和比较基准。tags 为规范术语列表，aliases 为局部别名，links 为其他笔记 ID 列表。 |
| 角色 | question 研究问题，data 数据与样本，method 方法，finding 直接发现，conclusion 作者结论，limitation 局限，concept 概念，other 其他。术语多义时写清所属论域并分别建条目。 |
| 判断状态 | reported 为原文明确报告。inferred 用 reason 和 derivation 写明推断与计算。uncertain 写待核内容、原因和位置。conflict 至少给两处不同证据及原因。not_reported 用 searched 逐一列出已查章节 ID 并说明 reason，不能填数值。 |
| 证据 | evidence 数组可填段 ID 字符串，或 `{"id":"d1p0007","quote":"31.2 °C"}`。超过 600 字符的长段要求显式短引。只折叠空白，不允许改写引文。重复片段给 start 消歧，start/end 指向抽取段原串，字符从 0 起算，含首不含尾。 |
| 位置 | locator 随引文自动附加。PDF 用物理页、块和左上原点的点坐标 [左,上,右,下]。文本用行号和段号，JSON 用指针和可用的上游编号，DOCX 用部件名及段号。页、行、列与段从 1 起算。 |
| 度量值 | metrics 数组每项包含 name、value 原串、ref 原段 ID 和可选 group。value 保留单位、正负号、比较符、精度和分母。原文未直接写明的推算结果不填为原始度量。单元格只有数字时仅填原值，另引表头单位和行名。 |
| 全案记录 | changes 和 uncertainty 是字符串数组。未能确认的位置请标出文件、页段、具体疑点和复核方法。 |

**表格举例。** 若 `d1p0023` 为读数，`d1p0021` 为行名，`d1p0013` 和 `d1p0016` 为两层表头，应将四个 ID 都放进 evidence。对应的指标可以写成下列示意记录。

```json
{"name":"深度（mm）","group":"Amber，10 min","value":"31","ref":"d1p0023","row_ref":"d1p0021","column_refs":["d1p0013","d1p0016"]}
```

给出 row_ref 和 column_refs 后，核验器要求行名和表头来自同表，并覆盖读数所在行或列，考虑 rowspan 和 colspan。group 需包含引用的行名。若使用翻译后的组名，另给 group_source 原串。已绑定列头中的单一明确单位可用于复核。表格跨页时先按物理页保留各片段，分别引续表的单位说明。不要把上一页的表头当成当前页的实体单元格。

## 输出与核验

- `notebook.json` 保留文献卡、章节、笔记、完整引文和修订记录。`notes.md` 提供原序阅读和页内跳转。超过 300 字的引文在 Markdown 中节选，完整原串在 JSON 中。
- `comparison.csv` 每个度量一行，保留组别、条件和位置。疑似表格公式前缀会加单引号，数值分析以 JSON 原值为准。`index.json` 支持离线查询。多文献按各自 d1、d2 等隔离，不自动汇总不同口径。
- `audit.json` 记录指标原串差异、来源和章节缺口、限定、否定、因果、比较方向、组别及同条件异值等提醒。硬错误会阻止本轮导出。旧文件可能来自上一次成功运行，务必检查本轮退出码。0 表示该步骤通过，1 表示检查发现错误，2 表示材料或参数、引文等有问题。修正后再次运行。
- check 重算原件和证据，检查输出是否过期、草稿是否已替换、常见 JSON Schema 类型和字段、已识别的行内引文与笔记一致性。它不能完整解释自由文本要求，不能证明节摘要准确、引文蕴含主张或研究设计足以推断因果。数值核对对翻译、拆分量纲、术语同形和复杂公式可能误报或漏报。

## 依赖与异常

Python 3.9+，实测 3.12。正文处理、DOCX、JSON、导出和检索只需标准库。支持 UTF-8 或带 BOM 的 UTF-16 文本、Markdown、常见 TeX、JSON/JSONL、DOCX 和 PDF。用 `--field documents.paragraphs.text` 指定 JSON 路径，避开任务说明和背景元数据。

PDF 优先使用 PyPI 的 pdfplumber 0.11.9，可在允许安装的本机运行 `python3 -m pip install pdfplumber==0.11.9`。备选 PyMuPDF（实测 2.2）或系统 Poppler 的 pdfinfo、pdftotext。`--engine auto` 可改 pdfplumber、pymupdf 或 poppler。`--pages 1,3-6` 选择物理页。`--seconds 240` 是每份 PDF 的页间软上限，计时不截断单一复杂页面。

扫描件需系统 Tesseract 5、相应语言包和 pdftoppm、PyMuPDF 或 pypdfium2 配合 Pillow。先用 `tesseract --list-langs` 确认可用语言，再用 `--lang chi_sim+eng` 等。默认 `--ocr auto` 对少字、无文字、乱码等页尝试识别，另有 always 和 off。纯图片表格、公式、图例、错栏与 OCR 低置信数字应查看原件。可用 `pdftoppm -f 2 -l 2 -r 210 -png -singlefile paper.pdf page2` 单独核对第 2 页。无法访问加密文件时记录具体障碍和所需授权副本。材料不足时交付可核实部分并说明缺口。

本包复用了同一作者的 [PDF 版面读取](https://github.com/wenhao12139-blip/-/tree/main/product-arena-08-3027d350) 和[多格式原文读取](https://github.com/wenhao12139-blip/-/tree/main/product-arena-01-5a9928c1)代码，文件随包提供，无需拉取其他仓库。维护时优先为新学科补充 library.py 的检索词，在 outline.py 复核标题边界，在 evidence.py 维护单位和语气规则。改动后在新目录运行 demo，并用本领域材料验证表格、续页、反例和术语歧义。
