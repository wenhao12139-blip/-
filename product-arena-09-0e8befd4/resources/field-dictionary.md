# 字段字典（Field Dictionary）

本文档定义 `result.json` 中每个字段的含义、取值与填写规则。字段名固定，下游程序按此解析，不得改名或复用为其他含义。凡标注「可空」的字段在缺失时写 `null`，不写占位文本、不补造。

## 顶层

| 字段 | 类型 | 必需 | 说明 |
|-|-|-|-|
| `case_id` | string | 是 | 来自 `/input/case.json`，原样保留 |
| `run` | object | 是 | 运行状态，见下 |
| `document` | object | 是 | 文档元数据，见下 |
| `scope` | string/null | 否 | 本次拆解覆盖的范围与边界，用一句话写清 |
| `nanopublications` | array | 是 | 原子断言数组，见下 |
| `unresolved` | array<string> | 否 | 无法判断/未报告项 |
| `conflicts` | array<string> | 否 | 断言与证据冲突项 |
| `change_log` | array<string> | 否 | 关键修改记录 |

除上述字段外，`result.json` 还**必须**包含 `output_contract` 要求的所有字段（保留原字段名与类型）。

## `run`

| 字段 | 说明 |
|-|-|
| `status` | `success` / `partial` / `unable` / `refused`。全部完成用 `success`；缺材料、部分结论无法判断用 `partial`；材料不可用用 `unable`；任务超范围拒答用 `refused` |
| `status_reason` | 非 `success` 时必填，写清原因与可人工接管位置 |
| `material_notes` | OCR、无文本层、页码偏移、缺页等材料层面说明 |

## `document`（来源元数据）

| 字段 | 说明 |
|-|-|
| `id` | 文档内部标识，如 `doc-1`；断言通过 `provenance.source_id` 引用它 |
| `title` | 论文标题，照抄原文 |
| `authors` | 作者名数组，照抄原文 |
| `year` | 发表年份，整数；缺失写 `null` |
| `venue` | 期刊/会议/预印本平台名；缺失写 `null` |
| `doi` | 文档真实出现的 DOI；无则 `null`，**不编造** |
| `version` | 版本号（如预印本 `v2`、`version 1.8`）；无则 `null` |
| `document_type` | `research_article` / `review` / `preprint` / `conference_paper` / `report` / `thesis` / `book_chapter` / `other` |
| `source_file` | 论文文件路径 |
| `text_layer` | `native`（原生文本层）/ `ocr`（OCR 提取）/ `none`（无文本层且未 OCR） |
| `page_count` | 页数 |

## `nanopublications[]`（微型出版物数组）

每条对应「一个可独立判断真假的断言 + 它的证据与出处」。

### `assertion`（断言）

| 字段 | 说明 |
|-|-|
| `text` | 单条可独立判真的断言，自然语言，**保留条件与限定**（如 `At 24 h, X increased Y in mice.`） |
| `subject` | 断言主体：`{type, label}`。`type` 用受控实体类型，`label` 写原文用名 |
| `relation` | 受控关系词，见 `relation-vocabulary.md` |
| `object` | 断言客体：`{type, label, value, unit}`。数值类客体填 `value`+`unit`；概念类客体填 `label` |
| `modality` | `factual`（事实陈述）/ `hypothesis`（假设/推测）/ `prediction`（预测）/ `recommendation`（建议）/ `negative_result`（阴性结果）/ `opinion`（观点） |
| `conditions` | 条件与限定数组，如 `["in C57BL/6 mice", "at 24 h", "in vitro"]` |
| `negation` | 是否否定命题，默认 `false` |

### 实体类型（`subject.type` / `object.type`）受控词表

`chemical`（化合物）、`drug`（药物）、`gene`（基因）、`protein`（蛋白）、`disease`（疾病）、`phenotype`（表型）、`organism`（物种）、`cell_type`（细胞类型）、`tissue`（组织）、`pathway`（通路/信号）、`method`（方法）、`measurement`（测量/指标）、`process`（过程）、`location`（位置）、`concept`（其他概念）。

### `evidence[]`（证据片段）

| 字段 | 说明 |
|-|-|
| `id` | 证据标识，如 `ev-001-1` |
| `quote` | **逐字引自原文**的最小充分片段。不得转述；图表证据写「图表中读到的数值 + 图表说明」 |
| `location` | `{page, section, paragraph, element}`。`page` 用印刷页码（有偏移时在 `material_notes` 说明）；`element` 填 `Fig. 2B` / `Table 1` / `Eq. (3)` |
| `evidence_type` | `direct_statement`（原文直接陈述）/ `data_value`（数据值）/ `figure` / `table` / `formula` / `inference`（间接推论） |

### `provenance`（出处）

| 字段 | 说明 |
|-|-|
| `source_id` | 引用 `document.id` |
| `reference_locator` | 可复核定位串，如 `page 3, Results, paragraph 2, Fig. 2B` |
| `derived_from_citation` | 断言来自本文引用他人文献时的被引文献标识（如 `[12]`）；否则 `null` |

### `confidence`（置信度依据）

| 字段 | 说明 |
|-|-|
| `level` | `high` / `medium` / `low` |
| `basis` | `exact_quote`（原文直接引述）/ `single_data_value`（单一数据点）/ `multiple_observations`（多处/多实验一致）/ `author_inference`（作者推断或转述他人）/ `figure_reading`（图表读数）/ `no_evidence`（无证据，仅用于 `unsupported`） |

### `status`（断言状态）

`supported`（有充分证据）/ `partial`（证据不完整）/ `unsupported`（找不到支撑片段）/ `conflict`（与证据冲突）。

## 与 Nanopublication 标准的对应

本结构对齐 Nanopublication 规范的「断言 / 出处 / 发布信息」三图：

- `assertion` ↔ assertion graph（断言图）
- `evidence` + `provenance` ↔ provenance graph（出处图，`prov:wasDerivedFrom`、`prov:wasAttributedTo`）
- `document` + `run` + `case_id` ↔ publication info（发布信息图，`dct:creator`、`dct:created` 等）

若需导出正式 Nanopublication（TriG），用四图结构：head 图链接 `assertion`/`provenance`/`pubinfo` 三图，并用 Trusty URI（以 `RA` 开头、由内容哈希生成的 45 字符标识）命名。
