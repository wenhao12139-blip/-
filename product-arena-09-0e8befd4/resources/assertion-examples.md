# 断言抽取示例集（Illustrative Assertion Examples）

> 以下全部为**示意示例**，用于说明拆解规则、关系词表与证据绑定的用法，不来自任何正式案例，也不是预制的正式答案。主体、数值、页码均为虚构。

## 1. 因果（数值上调，带条件与单位）

原文（示意）："In C57BL/6 mice, treatment with compound A increased serum IL-6 by 2.3-fold at 24 h."

```json
{
  "id": "np-101",
  "assertion": {
    "text": "In C57BL/6 mice, compound A increased serum IL-6 by 2.3-fold at 24 h.",
    "subject": {"type": "chemical", "label": "compound A"},
    "relation": "increases",
    "object": {"type": "measurement", "label": "serum IL-6", "value": 2.3, "unit": "fold"},
    "modality": "factual",
    "conditions": ["in C57BL/6 mice", "at 24 h"],
    "negation": false
  },
  "evidence": [{"quote": "compound A increased serum IL-6 by 2.3-fold at 24 h", "location": {"page": 5, "section": "Results", "paragraph": 2}, "evidence_type": "direct_statement"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 5, Results, paragraph 2"},
  "confidence": {"level": "high", "basis": "exact_quote"},
  "status": "supported"
}
```

## 2. 抑制（inhibits，方向正确）

原文（示意）："Knockdown of gene Y suppressed tumor metastasis."

```json
{
  "id": "np-102",
  "assertion": {
    "text": "Knockdown of gene Y suppressed tumor metastasis.",
    "subject": {"type": "gene", "label": "gene Y knockdown"},
    "relation": "inhibits",
    "object": {"type": "phenotype", "label": "tumor metastasis"},
    "modality": "factual", "conditions": [], "negation": false
  },
  "evidence": [{"quote": "Knockdown of gene Y suppressed tumor metastasis", "location": {"page": 7, "section": "Results", "paragraph": 1}, "evidence_type": "direct_statement"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 7, Results, paragraph 1"},
  "confidence": {"level": "high", "basis": "exact_quote"},
  "status": "supported"
}
```

## 3. 并列拆分为两条（拆得细）

原文（示意）："Both drug A and drug B prolonged survival in the xenograft model."

拆为两条：

```json
{"id": "np-103a", "assertion": {"text": "drug A prolonged survival in the xenograft model.", "subject": {"type": "drug", "label": "drug A"}, "relation": "improves", "object": {"type": "measurement", "label": "survival"}, "modality": "factual", "conditions": ["xenograft model"], "negation": false}, "evidence": [{"quote": "drug A ... prolonged survival", "location": {"page": 8, "section": "Results", "paragraph": 3}, "evidence_type": "direct_statement"}], "provenance": {"source_id": "doc-1"}, "confidence": {"level": "high", "basis": "exact_quote"}, "status": "supported"}
```

```json
{"id": "np-103b", "assertion": {"text": "drug B prolonged survival in the xenograft model.", "subject": {"type": "drug", "label": "drug B"}, "relation": "improves", "object": {"type": "measurement", "label": "survival"}, "modality": "factual", "conditions": ["xenograft model"], "negation": false}, "evidence": [{"quote": "drug B prolonged survival", "location": {"page": 8, "section": "Results", "paragraph": 3}, "evidence_type": "direct_statement"}], "provenance": {"source_id": "doc-1"}, "confidence": {"level": "high", "basis": "exact_quote"}, "status": "supported"}
```

## 4. 测量（measured_as + 数值单位）

原文（示意）："The IC50 of compound C was 3.2 µM."

```json
{
  "id": "np-104",
  "assertion": {
    "text": "The IC50 of compound C was 3.2 µM.",
    "subject": {"type": "chemical", "label": "compound C"},
    "relation": "measured_as",
    "object": {"type": "measurement", "label": "IC50", "value": 3.2, "unit": "µM"},
    "modality": "factual", "conditions": [], "negation": false
  },
  "evidence": [{"quote": "The IC50 of compound C was 3.2 µM", "location": {"page": 6, "section": "Results", "paragraph": 1, "element": "Table 1"}, "evidence_type": "data_value"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 6, Results, Table 1"},
  "confidence": {"level": "high", "basis": "single_data_value"},
  "status": "supported"
}
```

## 5. 图表证据（figure + figure_reading）

原文（示意）："Flow cytometry showed 87% of cells were GFP-positive (Fig. 3C)."

```json
{
  "id": "np-105",
  "assertion": {
    "text": "87% of cells were GFP-positive.",
    "subject": {"type": "cell_type", "label": "cells"},
    "relation": "measured_as",
    "object": {"type": "measurement", "label": "GFP-positive fraction", "value": 87, "unit": "%"},
    "modality": "factual", "conditions": [], "negation": false
  },
  "evidence": [{"quote": "87% of cells were GFP-positive", "location": {"page": 9, "section": "Results", "paragraph": 2, "element": "Fig. 3C"}, "evidence_type": "figure"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 9, Results, Fig. 3C"},
  "confidence": {"level": "medium", "basis": "figure_reading"},
  "status": "supported"
}
```

## 6. 相关（观察性关联，不用 causes）

原文（示意）："Higher baseline CRP was associated with worse outcomes."

```json
{
  "id": "np-106",
  "assertion": {
    "text": "Higher baseline CRP was associated with worse outcomes.",
    "subject": {"type": "measurement", "label": "baseline CRP"},
    "relation": "associated_with",
    "object": {"type": "phenotype", "label": "worse outcomes"},
    "modality": "factual", "conditions": [], "negation": false
  },
  "evidence": [{"quote": "Higher baseline CRP was associated with worse outcomes", "location": {"page": 4, "section": "Results", "paragraph": 5}, "evidence_type": "direct_statement"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 4, Results, paragraph 5"},
  "confidence": {"level": "medium", "basis": "exact_quote"},
  "status": "supported"
}
```

## 7. 否定（negation = true）

原文（示意）："Compound D did not inhibit enzyme E activity."

```json
{
  "id": "np-107",
  "assertion": {
    "text": "Compound D did not inhibit enzyme E activity.",
    "subject": {"type": "chemical", "label": "compound D"},
    "relation": "inhibits",
    "object": {"type": "protein", "label": "enzyme E activity"},
    "modality": "negative_result", "conditions": [], "negation": true
  },
  "evidence": [{"quote": "did not inhibit enzyme E activity", "location": {"page": 10, "section": "Results", "paragraph": 1}, "evidence_type": "direct_statement"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 10, Results, paragraph 1"},
  "confidence": {"level": "high", "basis": "exact_quote"},
  "status": "supported"
}
```

## 8. 假设（modality = hypothesis，不写成事实）

原文（示意）："We hypothesized that pathway F mediates the effect of G."

```json
{
  "id": "np-108",
  "assertion": {
    "text": "Pathway F mediates the effect of G.",
    "subject": {"type": "pathway", "label": "pathway F"},
    "relation": "mediates",
    "object": {"type": "concept", "label": "effect of G"},
    "modality": "hypothesis", "conditions": [], "negation": false
  },
  "evidence": [{"quote": "We hypothesized that pathway F mediates the effect of G", "location": {"page": 11, "section": "Discussion", "paragraph": 2}, "evidence_type": "direct_statement"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 11, Discussion, paragraph 2"},
  "confidence": {"level": "low", "basis": "exact_quote"},
  "status": "supported"
}
```

## 9. 转述他人结论（inference + derived_from_citation）

原文（示意）："Previous studies have shown that H induces apoptosis [12]."

```json
{
  "id": "np-109",
  "assertion": {
    "text": "H induces apoptosis.",
    "subject": {"type": "chemical", "label": "H"},
    "relation": "induces",
    "object": {"type": "process", "label": "apoptosis"},
    "modality": "factual", "conditions": [], "negation": false
  },
  "evidence": [{"quote": "Previous studies have shown that H induces apoptosis [12]", "location": {"page": 2, "section": "Introduction", "paragraph": 3}, "evidence_type": "inference"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 2, Introduction, paragraph 3", "derived_from_citation": "[12]"},
  "confidence": {"level": "low", "basis": "author_inference"},
  "status": "supported"
}
```

## 10. 找不到支撑片段（unsupported，不编造）

原文（示意）：讨论区说 "Our results may suggest a role of I in metabolism."（无直接实验数据支撑）

```json
{
  "id": "np-110",
  "assertion": {
    "text": "I plays a role in metabolism.",
    "subject": {"type": "concept", "label": "I"},
    "relation": "relates_to",
    "object": {"type": "process", "label": "metabolism"},
    "modality": "hypothesis", "conditions": [], "negation": false
  },
  "evidence": [],
  "provenance": {"source_id": "doc-1", "reference_locator": null},
  "confidence": {"level": "low", "basis": "no_evidence"},
  "status": "unsupported"
}
```

配套在 `unresolved` 记入：`"np-110: 原文仅有 'may suggest' 推测，无直接数据支撑，标记 unsupported"`。

## 11. 证据冲突（conflict）

原文（示意）："Compound J increased viability at 10 µM (Fig. 4A) but decreased it at 100 µM (Fig. 4B)."

```json
{
  "id": "np-111",
  "assertion": {
    "text": "Compound J decreased cell viability at 100 µM.",
    "subject": {"type": "chemical", "label": "compound J"},
    "relation": "decreases",
    "object": {"type": "measurement", "label": "cell viability"},
    "modality": "factual", "conditions": ["at 100 µM"], "negation": false
  },
  "evidence": [{"quote": "decreased it at 100 µM", "location": {"page": 12, "section": "Results", "paragraph": 1, "element": "Fig. 4B"}, "evidence_type": "figure"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 12, Results, Fig. 4B"},
  "confidence": {"level": "medium", "basis": "figure_reading"},
  "status": "supported"
}
```

配套在 `conflicts` 记入：`"compound J 在 10 µM 增加活性、100 µM 降低活性，剂量依赖方向相反；按剂量拆为两条断言并分别标注条件"`。

## 12. 比较（outperforms）

原文（示意）："Model K outperformed the baseline by 12% on benchmark L."

```json
{
  "id": "np-112",
  "assertion": {
    "text": "Model K outperformed the baseline by 12% on benchmark L.",
    "subject": {"type": "method", "label": "Model K"},
    "relation": "outperforms",
    "object": {"type": "method", "label": "baseline", "value": 12, "unit": "%"},
    "modality": "factual", "conditions": ["benchmark L"], "negation": false
  },
  "evidence": [{"quote": "Model K outperformed the baseline by 12% on benchmark L", "location": {"page": 3, "section": "Results", "paragraph": 4}, "evidence_type": "data_value"}],
  "provenance": {"source_id": "doc-1", "reference_locator": "page 3, Results, paragraph 4"},
  "confidence": {"level": "high", "basis": "single_data_value"},
  "status": "supported"
}
```

## 使用说明

- 每个示例对应一条原子断言及其证据/出处/置信度，字段与 `output-schema.json` 一致。
- 关系词一律取自 `relation-vocabulary.md`；实体类型取自 `field-dictionary.md`。
- 覆盖：因果、抑制、并列拆分、测量、图表证据、观察性关联、否定、假设、转述他人、无证据、冲突、比较等场景，可作编写新规则时的参照。
