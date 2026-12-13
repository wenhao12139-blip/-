# 抽取规则（Extraction Rules）

本文档给出实体、关系、对齐、证据的判定规则，保证跨论文、跨重复运行结果稳定。

## 1. 实体识别（抽得准）

- **R1 只抽真实出现的对象**：节点必须能指回某个 `paragraph_id` 里的原文表面形式；不靠常识补全实体。
- **R2 表面形式保留**：`mentions[].surface` 写原文用名（含大小写、缩写），`canonical_label` 写规范化主名，`aliases` 收全称/简称/缩写。
- **R3 区分自述与转述**：实体来自「previous studies / 综述转述」时 `origin = transferred`；来自本文方法/结果时 `origin = stated`。
- **R4 同名消歧**：同名但指向不同对象（如两篇各自的「baseline model」）必须拆成不同节点或标 `ambiguous`，用 `disambiguation` 写差异依据。
- **R5 位置用段落 ID**：每个提及带 `source_id` + `paragraph_id`（JATS 段落 ID），**不写自造页码**。
- **R6 数值入 metric**：指标、测量值、统计量抽成 `metric` 节点，表面形式含数值与单位；正文线性化的公式以线性形式为准，不据图片推断。

## 2. 关系抽取（连得对）

- **R7 有证据才建边**：每条边至少一条原文证据；找不到支撑就不建边，记入 `unresolved`。
- **R8 不把共现当关系**：同句共现但无动词/显式关系表述 → 不建边。
- **R9 转述与推测降级**：综述转述、作者推测（may/suggest）、由数据推导 → `evidence_strength = inference`；原文直接陈述 → `direct`。
- **R10 方向准确**：`source → target` 按原文主客体；`outperforms`/`supports`/`contradicts` 主客体不可颠倒。
- **R11 条件入 conditions**：关系只在特定条件成立时，条件写进 `conditions`（物种/剂量/数据集/温度等），不丢。
- **R12 不合成跨篇结论**：两篇的条件/样本/数值不同，不得合成一条边；各自保留各自的边与来源。

## 3. 实体对齐（对得齐）

- **R13 逐对判定**：跨篇疑似同一概念，逐对记录到 `alignment`，decision 取 `merged` / `kept_separate` / `ambiguous`。
- **R14 合并依据**：仅当别名/全称缩写/定义/DOI/标识符明确指向同一对象时 `merged`，写清依据（如「primary 的 GPT 与 secondary 的 GPT 均指 OpenAI GPT-3」）。
- **R15 不得误并**：仅同名或通用术语、但指向不同实例/样本/数据集/条件 → `kept_separate`，写清差异（如「两篇各用自己的『control group』，样本不同」）。
- **R16 不强迫合并**：证据不足 → `ambiguous`，保留各自节点，不强行并。
- **R17 合并后归一**：合并的节点统一 `node_id`，`aliases` 保留各篇表面形式；`mentions` 保留各篇提及。

## 4. 来源绑定（查得到、回得去）

- **R18 独立来源**：每个实质节点/边用独立 `source_id` + `paragraph_id` + 短引；短引逐字来自原文。
- **R19 元数据分篇**：根 DOI/标题/作者只属第一篇；第二篇用 `corpus` 里自己的元数据，不得套用第一篇。
- **R20 同篇多格式不算跨篇**：`material.json` 与 `primary-material.json` 是同一篇的不同格式，不算跨篇证据；跨篇证据必须来自 `primary` 与 `secondary` 两个不同 `source_id`。

## 5. 查询（查得到）

- **R21 至少 3 个真实查询**：查询必须在图谱数据上实际执行，结果（节点/边）与 `graph` 一致，带证据与 `unresolved`。
- **R22 覆盖维度**：查询应覆盖不同维度（关系/指标/对齐），见 `query-template.md`。
- **R23 无结果如实报**：查询无结果写「无结果」+ 原因，不编造子图。

## 6. 确定性（重复运行稳定）

- **R24 顺序确定**：节点按首次出现顺序编号；边按发现顺序编号；对齐按节点对顺序。
- **R25 判定可复现**：抽不抽、连不连、并并不并，依据本规则给出；边界情况在 `change_log` 记录理由。
- **R26 相同输入相同输出**：同一材料同一任务重复运行，节点/边/对齐应一致，不得引入随机性。
