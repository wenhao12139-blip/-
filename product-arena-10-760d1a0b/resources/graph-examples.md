# 图谱构建示例集（Illustrative Graph Examples）

> 以下全部为**示意示例**，用于说明实体/关系/对齐/查询的写法，不来自任何正式案例，也不是预制答案。对象、数值、段落 ID 均为虚构。

## 1. 实体节点（含别名与多篇提及）

```json
{
  "node_id": "n001",
  "canonical_label": "Bidirectional Encoder Representations from Transformers",
  "entity_type": "method",
  "aliases": ["BERT", "Bidirectional Encoder Representations from Transformers"],
  "mentions": [
    {"source_id": "primary", "paragraph_id": "S3", "surface": "BERT", "quote": "we use BERT for sentence encoding", "origin": "stated"},
    {"source_id": "secondary", "paragraph_id": "S12", "surface": "Bidirectional Encoder Representations from Transformers", "quote": "the Bidirectional Encoder Representations from Transformers (BERT) model", "origin": "stated"}
  ],
  "disambiguation": null,
  "status": "resolved"
}
```

## 2. 关系边（方向 + 条件 + 证据强度）

```json
{
  "edge_id": "e001",
  "source": "n001",
  "target": "n002",
  "relation": "outperforms",
  "conditions": ["on the GLUE benchmark"],
  "evidence": [
    {"source_id": "primary", "paragraph_id": "S5", "quote": "BERT outperformed previous models on GLUE"}
  ],
  "evidence_strength": "direct",
  "status": "supported"
}
```

## 3. 转述/推测降级为 inference

原文（示意）：「Previous studies suggested that compound X reduces inflammation [12].」

```json
{
  "edge_id": "e002",
  "source": "n003",
  "target": "n004",
  "relation": "decreases",
  "conditions": [],
  "evidence": [
    {"source_id": "secondary", "paragraph_id": "S8", "quote": "Previous studies suggested that compound X reduces inflammation [12]"}
  ],
  "evidence_strength": "inference",
  "status": "supported"
}
```

## 4. 跨篇对齐：合并（merged）

```json
{
  "alignment_id": "al001",
  "nodes": ["n005", "n021"],
  "decision": "merged",
  "reason": "primary 的 'GPT-3' 与 secondary 的 'Generative Pre-trained Transformer 3' 指同一模型，全称与简称一致",
  "evidence": ["primary S6: 'GPT-3'", "secondary S15: 'Generative Pre-trained Transformer 3 (GPT-3)'"]
}
```

## 5. 跨篇对齐：不得合并（kept_separate）

```json
{
  "alignment_id": "al002",
  "nodes": ["n006", "n022"],
  "decision": "kept_separate",
  "reason": "两篇各用自己的 'control group'，样本与实验条件不同，不是同一物理对象",
  "evidence": ["primary S9: 'control group (n=30)'", "secondary S18: 'control group (n=45)'"]
}
```

## 6. 跨篇对齐：待定（ambiguous）

```json
{
  "alignment_id": "al003",
  "nodes": ["n007", "n023"],
  "decision": "ambiguous",
  "reason": "两篇都提到 'standard baseline'，但均未说明具体实现，无法确认是否同一对象",
  "evidence": ["primary S11", "secondary S20"]
}
```

## 7. 查询（真实执行，引用 graph 中存在的 id）

```json
{
  "query_id": "q1",
  "question": "哪些方法在材料中被报告为 outperforms 其他方法？",
  "result": {"nodes": ["n001", "n002"], "edges": ["e001"], "evidence": ["primary S5: 'BERT outperformed previous models on GLUE'"]},
  "unresolved": ["primary S7 提到 'competitive performance' 但未给出明确比较对象，未建边"]
}
```

## 使用说明

- 字段与 `output-schema.json` 一致；实体类型见 `entity-types.md`，关系词见 `relation-vocabulary.md`。
- 段落 ID 用 JATS 段落 ID，不用页码；短引逐字来自原文。
- 覆盖：别名归一、方向/条件/证据强度、转述降级、合并/不合并/待定、真实查询等场景，可作编写新规则时的参照。
