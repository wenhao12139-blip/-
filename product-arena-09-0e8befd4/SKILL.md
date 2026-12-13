---
name: nanopublication-extractor
description: 从科研论文抽取可机器读取的微型出版物（Nanopublication）。把结论拆成单条可独立判真的断言，为每条断言绑定最小充分证据与原文位置（页码/段落/图表/公式），记录论文、作者、年份、版本等来源元数据，输出结构化 JSON（可另导出 TriG），并对证据不足、无法判断、来源缺失与材料冲突显式标注。适用于论文结论解析、证据核验与知识结构化等科研阅读任务。
---

# Nanopublication 抽取器（科研阅读 Skill）

## 用途与适用条件

本 Skill 用于把一篇科研论文中的**关键结论**转成可机器读取的微型出版物（Nanopublication）。它解决四件事，对应四个硬性标准：

- **拆得细**：一段结论被拆成若干条各自可独立判断真假的**原子断言**，而不是把整段话塞进一个字段。
- **对得上**：每条断言绑定**最小充分证据片段**，并能指出片段在原文中的位置。
- **追得回**：断言 → 证据 → 位置 → 文档元数据（论文/作者/年份/版本/DOI）的链路完整，他人可逐条回到原文。
- **读得懂**：导出符合约定字段与序列化形态的结构，下游程序可直接解析，无需人工清洗。

**使用条件**：输入是一篇（或一组）科研论文材料 + 一个明确的问题/范围说明；输出是结构化的断言与证据清单。**不要**在没有原文的情况下作答，**不要**编造引文、页码、DOI 或数据。

## 输入

运行时输入通常位于：

- `/input/case.json`：含 `case_id`、论文文件路径、任务要求（问题/范围/目标）、`output_contract`（输出字段契约）。
- `/input/task.md`（若存在）：更详细的任务说明与边界。
- 论文材料：通常为 PDF（路径来自 `case.json` 或 `environment/resources.yaml`）。**PDF 解析拿到的是原始 PDF，没有预提取的答案层；必须读真实文件，不能根据文件名或标签臆测内容。**

先读 `case.json`，明确三件事再动手：`case_id`；论文文件在哪；`output_contract` 里要求哪些输出字段。

## 输出

最终结果写到 `/app/output/result.json`（工作目录 `/app/work` 只放过程文件）。`result.json` **必须**包含：

1. `case_id`：来自输入；
2. `output_contract` 中的**全部字段**：逐字段保留原契约的字段名与类型，不得遗漏或改名；
3. 本 Skill 定义的结构（见下）。

完整 JSON Schema 见 `resources/output-schema.json`，字段字典见 `resources/field-dictionary.md`。核心结构如下：

```json
{
  "case_id": "…",
  "run": {
    "status": "success|partial|unable|refused",
    "status_reason": "…",
    "material_notes": "扫描版OCR/无文本层/页码偏移等说明"
  },
  "document": {
    "id": "doc-1",
    "title": "…",
    "authors": ["…"],
    "year": 2024,
    "venue": "…",
    "doi": "…",
    "version": "…",
    "document_type": "research_article|review|preprint|…",
    "source_file": "…",
    "text_layer": "native|ocr|none",
    "page_count": 12
  },
  "scope": "本次拆解覆盖的任务范围与边界",
  "nanopublications": [
    {
      "id": "np-001",
      "assertion": {
        "text": "单条可独立判真的断言（保留条件与限定）",
        "subject": {"type": "…", "label": "…"},
        "relation": "受控关系词，见 resources/relation-vocabulary.md",
        "object": {"type": "…", "label": "…", "value": 3.2, "unit": "µM"},
        "modality": "factual|hypothesis|prediction|recommendation|negative_result|opinion",
        "conditions": ["in C57BL/6 mice", "at 24 h"],
        "negation": false
      },
      "evidence": [
        {
          "id": "ev-001-1",
          "quote": "逐字引自原文的最小充分片段",
          "location": {"page": 3, "section": "Results", "paragraph": 2, "element": "Fig. 2B"},
          "evidence_type": "direct_statement|data_value|figure|table|formula|inference"
        }
      ],
      "provenance": {
        "source_id": "doc-1",
        "reference_locator": "page 3, Results, paragraph 2",
        "derived_from_citation": null
      },
      "confidence": {
        "level": "high|medium|low",
        "basis": "exact_quote|single_data_value|multiple_observations|author_inference|figure_reading"
      },
      "status": "supported|partial|unsupported|conflict"
    }
  ],
  "unresolved": ["无法判断/未报告项的说明"],
  "conflicts": ["断言与证据冲突项"],
  "change_log": ["关键修改记录"]
}
```

## 工作流程（按顺序执行）

### 第 0 步：读输入
读 `/input/case.json` 与 `/input/task.md`（若有），确定 `case_id`、论文路径、任务问题/范围、`output_contract`。

### 第 1 步：解析材料
1. 用 `pdftotext` 提取文本层。若输出为空或乱码（扫描版），改用 OCR 工具，并在 `run.material_notes` 注明「扫描版，OCR 提取，置信度受限」。
2. 用换页符 `\f` 定位页码。若 PDF 页码与印刷页码存在偏移，记录「PDF 第 n 页 = 印刷第 m 页」的映射，证据定位以印刷页码为准并在 `material_notes` 说明。
3. 采集文档元数据：标题、作者、年份、期刊/会议、DOI、版本、页数。**只写文档里真实出现的元数据**；缺失项写 `null`，绝不补造。

### 第 2 步：划定范围
从任务要求识别要拆解的对象（可能是摘要结论、某一节结论、或针对具体问题如「该药是否有效」）。只处理范围内的结论，范围写进 `scope`。

### 第 3 步：拆解断言（拆得细）
对范围内的每段结论：
1. 拆成**单一主体 + 单一关系 + 单一客体/数值**的原子断言，每条可独立判断真假。
2. 拆并列：`A and B`、`both X and Y`、并列列表 → 多条断言。
3. 拆因果：`X causes Y` → 主体 X、关系 `causes`、客体 Y；`X causes Y via Z` 拆成「X causes Y」+「Z mediates」等，不塞进一条。
4. 保留条件与限定：`in mice`、`at 37 °C`、`in vitro`、剂量、时间窗等写入 `conditions`，不并入主体或客体。
5. 保留模态：事实、假设、预测、建议用 `modality` 区分。
6. 保留数值与单位：数值写入 `object.value` + `object.unit`，不要只留在自由文本里。
7. 关系词必须映射到受控词表（`resources/relation-vocabulary.md`），不要照抄自由短语。

### 第 4 步：绑定证据（对得上）
对每条断言：
1. 在原文中找**最小充分证据片段**：恰好能支撑该断言的最短原文引文（一句或关键短语）。
2. 记录位置：`page`、`section`、`paragraph`（段落序号）、`element`（图/表/公式编号，如 `Fig. 2B`、`Table 1`、`Eq. (3)`）。
3. 区分证据类型：`direct_statement`（原文直接陈述）、`data_value`（数据值）、`figure`（图）、`table`（表）、`formula`（公式）、`inference`（间接推论）。
4. 图表证据：引用图/表编号，并把从图表读到的具体数值/描述写入 `quote` 或 `evidence` 说明，`confidence.basis` 标 `figure_reading`。
5. 找不到支撑片段 → `status = "unsupported"`，`evidence` 为空，并记入 `unresolved`。**绝不编造引文。**
6. 断言来自本文引用他人文献（如「previous studies showed…」）→ 在 `provenance.derived_from_citation` 记录被引文献，`evidence_type = "inference"`，并在 `confidence.basis` 标 `author_inference`。

### 第 5 步：记录来源（追得回）
- 文档级元数据只在 `document` 记录一次；每条断言通过 `provenance.source_id` 引用。
- `provenance.reference_locator` 写可复核的定位串（如 `page 3, Results, paragraph 2, Fig. 2B`）。
- 保证链路完整：断言 → `evidence.quote` → `evidence.location` → `document`。

### 第 6 步：质量自查
逐条过 `resources/quality-checklist.md`：原子性、引文逐字、位置可复核、主体不混淆、关系方向正确、来源真实、未报告/冲突已标注。拆解与关系映射拿不准时对照 `resources/assertion-examples.md` 的同类示例。不合格的条目立即修正并在 `change_log` 记录。

### 第 7 步：导出（读得懂）
1. 按 `resources/output-schema.json` 生成 `result.json`，写到 `/app/output/result.json`。
2. 确保是**合法 JSON**：字段名固定、类型正确、不把结构信息塞进自由文本、不用 markdown 或表格代替结构化字段。
3. 用零依赖校验脚本做结构自检（若环境有 Python）：`python resources/validate_result.py /app/output/result.json`；脚本只查结构契约，不查科学正确性，报错就修正。
4. 可选：另导出 TriG（遵循 Nanopublication 四图结构：head/assertion/provenance/publication info），写到 `/app/output/<case_id>.trig`。

### 第 8 步：写状态与变更记录
- `run.status`：`success`（全部完成）、`partial`（部分完成，注明缺什么）、`unable`（无法执行，注明原因）、`refused`（拒答，注明原因）。
- `change_log` 记录关键修改（拆了哪条、合并了哪条、因何改关系/证据）。

## 异常与边界（必须显式处理，不得静默跳过）

| 情况 | 处置 |
|-|-|
| 扫描版无文本层 | 走 OCR；`material_notes` 注明 OCR、`text_layer = "ocr"`，置信度整体下调 |
| 原文无法访问/损坏/缺页 | `status = "unable"`，`status_reason` 写清原因，不补造内容 |
| 证据跨图表 | 引用图/表编号 + 图表中读到的数值，`evidence_type` 标 `figure`/`table`，`confidence.basis` 标 `figure_reading` |
| 断言找不到支撑片段 | `status = "unsupported"`，记入 `unresolved`，不编造 |
| 断言与证据冲突 | 记入 `conflicts`，断言 `status = "conflict"` |
| 字段缺失（无 DOI/无年份等） | 字段为 `null`，不补造 |
| 任务范围外内容 | 不拆解，可在 `scope` 说明 |

核心原则一句话：**材料里有就写、材料里没有就不写；能回到原文就写位置，回不到就标「无法判断」；每处存疑都有明确标注与可人工接管的位置。**
