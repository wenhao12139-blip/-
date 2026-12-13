---
name: literature-knowledge-graph
description: 从一批科研论文构建可查询、可回溯的文献知识图谱。抽取实体（研究者/材料/方法/任务/指标/结论等）与关系（使用/比较/优于/支持/矛盾等），为每个节点和边绑定 source_id、JATS 段落 ID 与原文片段，处理跨篇别名对齐与不得合并的冲突，输出机器可读图谱并执行至少 3 个真实查询。适用于文献实体关系抽取、证据绑定、跨篇对齐与图谱查询任务。
---

# 文献知识图谱构建器（科研阅读 Skill）

## 用途与适用条件

本 Skill 把一批科研论文转成**带证据、可查询、可回溯**的知识图谱。它解决四件事，对应四个硬性标准：

- **抽得准**：节点只对应论文里**真实出现**的科研对象，不靠模型常识补造；区分作者自述与他人转述。
- **连得对**：关系类型、方向、适用条件与原文一致；不把共现、综述转述或推测当成直接证据。
- **对得齐**：跨篇别名/缩写/大小写/同名冲突正确处理——既不产生重复节点，也不把不同对象错误合并。
- **查得到、回得去**：图谱能回答真实查询，每个节点和每条边都能回到论文的 `source_id` + 段落 ID + 原文片段。

**适用条件**：输入是一批论文材料（通常为 JSON 段落索引）+ 一个明确主题/任务；输出是结构化图谱 + 至少 3 个查询。**不要**在无原文处补造实体或关系，**不要**编造位置、引文或数据。

## 输入（先读，再动手）

运行时输入通常位于 `/input/`，本题目为 JSON 材料（**不是**需自行解析页码的 PDF）：

- `/input/corpus-manifest.json`：各论文的 DOI、作者、来源哈希、许可证。
- `/input/material.json`：两篇正文段落的汇总索引（每个段落有段落 ID、来源、正文）。
- `/input/primary-material.json`：第一篇（原）论文正文。
- `/input/secondary-material.json`：第二篇（新增）论文正文。
- 可能还有 `/input/secondary-publisher.xml`：第二篇的原始 XML，供核对线性化公式。

**第 0 步必须做**：先打开上述文件，确认实际字段名（段落 ID 字段、正文字段、来源字段分别叫什么），再按实际结构读取。**不要**假设字段名。

**关键边界**：

1. **根 DOI/标题/作者只属于第一篇**，第二篇用自己的元数据，不得把第一篇的信息套到第二篇。
2. **证据位置是 JATS 段落 ID（paragraph_id）**，不是 PDF 页码；本包无页码，禁止把自建「第 1 页」当成原 PDF 页码。
3. 正文行内公式/上下标已**线性化**；需要核对时看 `secondary-publisher.xml`。**不**从图片像素、补充附件、底层临床/实验数据推断数值。
4. 两篇是**不同论文**：相同通用方法/材料术语**不等于**两篇用了同一物理样品、模型实例、数据集或实验条件；不得把两篇的条件、样本、数值合成一条结论。
5. 同一篇的多种文件格式（material/primary-material）**不算**跨篇证据。

## 输出

最终结果写到 `/app/output/result.json`（工作目录 `/app/work` 放过程文件）。`result.json` **必须**包含：

1. `case_id`（来自输入）；
2. `output_contract` 中的**全部字段**（原字段名与类型）；
3. 本 Skill 定义的图谱结构（见 `resources/output-schema.json`）。核心结构：

```json
{
  "case_id": "…",
  "run": {"status": "success|partial|unable|refused", "status_reason": "…", "material_notes": "…"},
  "corpus": [
    {"source_id": "primary", "doi": "…", "title": "…", "authors": ["…"], "license": "…", "source_hash": "…", "material_file": "primary-material.json"},
    {"source_id": "secondary", "doi": "…", "title": "…", "authors": ["…"], "license": "…", "source_hash": "…", "material_file": "secondary-material.json"}
  ],
  "graph": {
    "nodes": [
      {
        "node_id": "n001",
        "canonical_label": "BERT",
        "entity_type": "method",
        "aliases": ["BERT", "Bidirectional Encoder Representations from Transformers"],
        "mentions": [
          {"source_id": "primary", "paragraph_id": "S3", "surface": "BERT", "quote": "…原文短引…"}
        ],
        "disambiguation": null,
        "status": "resolved|ambiguous"
      }
    ],
    "edges": [
      {
        "edge_id": "e001",
        "source": "n001",
        "target": "n002",
        "relation": "outperforms",
        "conditions": ["on GLUE benchmark"],
        "evidence": [
          {"source_id": "primary", "paragraph_id": "S5", "quote": "BERT outperformed previous models on GLUE"}
        ],
        "evidence_strength": "direct|inference",
        "status": "supported|conflict|unresolved"
      }
    ]
  },
  "alignment": [
    {"alignment_id": "al001", "nodes": ["n003", "n017"], "decision": "merged|kept_separate|ambiguous", "reason": "…", "evidence": ["…"]}
  ],
  "queries": [
    {"query_id": "q1", "question": "…", "result": {"nodes": ["…"], "edges": ["…"]}, "unresolved": ["…"]}
  ],
  "unresolved": ["…"],
  "conflicts": ["…"],
  "change_log": ["…"]
}
```

## 工作流程（按顺序执行）

### 第 0 步：读输入并确认结构
读 `/input/case.json` 与 `/input/task.md`（若有），确定 `case_id`、输入文件清单与 `output_contract`。然后打开 `corpus-manifest.json`、`material.json`、`primary-material.json`、`secondary-material.json`，**确认段落 ID 字段与正文字段的实际名称**。两篇论文的元数据分别记入 `corpus`，`source_id` 用 `primary` / `secondary`（或题目给定的标识）。

### 第 1 步：实体识别（抽得准）
逐段阅读正文，抽取实体。规则见 `resources/extraction-rules.md`：

1. 只抽论文里**真实出现**的对象；不靠常识补全（例如论文只说「一种新模型」，不抽「GPT-4」）。
2. 实体类型用受控词表（`resources/entity-types.md`）：`researcher`、`material`、`method`、`task`、`metric`、`conclusion`、`dataset`、`organism`、`disease`、`gene_protein` 等。
3. 每个提及记录 `source_id` + `paragraph_id` + 表面形式（surface）+ 短引（quote）。
4. **区分作者自述与他人转述**：实体若来自「previous work / 综述转述」，在 `mentions` 或 `disambiguation` 标注 `transferred`（转述），不当作本文直接结论。
5. 每个实体节点先在本篇内用同一 `canonical_label` 归并；跨篇对齐单独在 `alignment` 记录。

### 第 2 步：关系抽取（连得对）
只建立**有原文证据支撑**的关系：

1. 关系类型用受控词表（`resources/relation-vocabulary.md`）：`uses`、`compares`、`outperforms`、`supports`、`contradicts`、`causes`、`measures`、`produces`、`is_a`、`part_of`、`associated_with` 等。
2. 每条边记录：方向（source→target）、关系类型、适用条件（conditions）、证据（source_id + paragraph_id + quote）、证据强度（`direct` 直接陈述 / `inference` 间接推论）。
3. **不把共现当关系**：两名称同句出现不等于有关系；必须有动词/显式表述支撑。
4. **不把综述转述或推测当直接证据**：转述标 `inference` 并在证据里注明「转述自 [ref]」。
5. 方向不可颠倒；`outperforms`、`supports`、`contradicts` 的主客体要按原文。

### 第 3 步：跨篇实体对齐（对得齐）
对跨篇疑似同一概念，在 `alignment` 逐条记录：

1. 判定依据：别名/全称缩写/定义描述/DOI 或标识符一致 → `merged`（合并，写清合并依据）；仅是同名或通用术语但指向不同对象 → `kept_separate`（保持分离，写清为何是不同对象）；证据不足 → `ambiguous`。
2. **不得强迫合并**：不能因为名称相同就合并；两篇的「同一方法名」可能指向不同实现/样本/数据集。
3. 合并后在 `nodes` 中统一 `node_id`，`aliases` 保留各篇表面形式；不合并时保留各自节点。
4. 冲突或不同对象必须在 `conflicts` / `alignment.kept_separate` 明确记录。

### 第 4 步：来源绑定（查得到、回得去）
1. 每个实质节点/边用**独立** `source_id` + `paragraph_id` + 原文短引。
2. 短引逐字来自原文，段落 ID 用 JATS ID，不写自造页码。
3. 证据强度标注：直接陈述 = `direct`，跨篇推断/转述/由数据推导 = `inference`。

### 第 5 步：质量自查
逐条过 `resources/quality-checklist.md`：实体是否真实出现、关系方向/条件是否一致、对齐是否误并/漏并、证据是否可回查、转述/冲突是否标注。不合格立即修正并记 `change_log`。

### 第 6 步：导出（机器可读）
1. 按 `resources/output-schema.json` 生成 `result.json`，写到 `/app/output/result.json`；确保合法 JSON、字段名固定、含 `output_contract` 全部字段。
2. 用 `python resources/validate_result.py /app/output/result.json` 做结构自检（若有 Python）。
3. 可选：另导出可读图谱文件（`graph.json` / `graph.ttl`）到 `/app/output/`。

### 第 7 步：执行查询（≥3 个真实查询）
1. 从图谱上**实际执行**至少 3 个查询（模板见 `resources/query-template.md`），覆盖不同维度（如「某方法在哪些论文中被比较/优于」「两篇对某指标的结论是否一致」「某实体的别名跨篇如何对齐」）。
2. 每个查询写清：问题、结果节点/边、支撑证据、无法确定的关系（`unresolved`）。
3. 查询**必须真的在图谱数据上跑**，结果与节点/边/证据一致，不是凭空叙述。

### 第 8 步：写状态与变更记录
- `run.status`：`success` / `partial`（缺材料/部分无法判断）/ `unable`（材料不可用）/ `refused`。
- `change_log` 记录关键修改（拆/并了哪些节点、因何改关系或对齐、因何标 unresolved）。

## 异常与边界（必须显式处理，不得静默跳过）

| 情况 | 处置 |
|-|-|
| 输入 JSON 缺字段/结构不明 | 先记录实际字段名，缺关键字段标 `partial` + `status_reason` |
| 段落 ID 缺失 | 用「material 文件 + 段落序号」定位并在 `material_notes` 说明，不造 JATS ID |
| 公式/上下标线性化后歧义 | 回查 `secondary-publisher.xml`；无法确定则标 `unresolved` |
| 图片/补充材料里有数值 | 不推断；标「不在文本层，无法核验」 |
| 同名不同对象 | `kept_separate` + 写明差异，不强行合并 |
| 关系证据冲突 | 记入 `conflicts`，边标 `conflict` |
| 查询无结果 | 如实写「无结果」+ 原因，不编造子图 |
| 两篇条件/样本不同 | 分别保留，不合成一条结论 |

核心原则一句话：**材料里有就写、没有就不写；能回到段落 ID 就写位置，回不到就标「无法判断」；跨篇能合并就给依据，不能合并就写明为什么是不同对象。**
