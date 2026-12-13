# 最小调用示例（Minimal Call Example）

> 以下输入与输出均为**示意示例**，用于说明接口与完整使用流程，不是任何正式案例的结果。正式案例的论文、任务与输出由平台提供。

## 输入（示意）

`/input/case.json`（示意）：

```json
{
  "case_id": "demo-001",
  "task": {
    "question": "从摘要与 Results 中提取该化合物对肿瘤生长的所有可验证结论。",
    "scope": "摘要 + Results 第 2 节"
  },
  "paper": "/input/reference/paper.pdf",
  "output_contract": {
    "answer": {"type": "string", "required": true},
    "claim_count": {"type": "integer", "required": true}
  }
}
```

## 调用方式

1. Agent 加载本 Skill（`/skills/weekly-skill/SKILL.md`）。
2. 按 SKILL.md 流程读 `/input/case.json` → 用 `pdftotext` 解析 `/input/reference/paper.pdf` → 拆解断言 → 绑定证据 → 质量自查 → 写 `/app/output/result.json`。
3. 单独导出正式 Nanopublication（可选）时，写 `/app/output/demo-001.trig`。

## 示意输出（节选，标记为示例）

`/app/output/result.json`（节选）：

```json
{
  "case_id": "demo-001",
  "answer": "（output_contract 要求的答案字段，示意）",
  "claim_count": 2,
  "run": {
    "status": "success",
    "status_reason": null,
    "material_notes": null
  },
  "document": {
    "id": "doc-1",
    "title": "Example: Compound X inhibits tumor growth (示意)",
    "authors": ["A. Author", "B. Author"],
    "year": 2024,
    "venue": "Journal of Example",
    "doi": null,
    "version": null,
    "document_type": "research_article",
    "source_file": "/input/reference/paper.pdf",
    "text_layer": "native",
    "page_count": 8
  },
  "scope": "摘要 + Results 第 2 节中关于 Compound X 对肿瘤生长的结论",
  "nanopublications": [
    {
      "id": "np-001",
      "assertion": {
        "text": "Compound X reduced tumor volume in mice.",
        "subject": {"type": "chemical", "label": "Compound X"},
        "relation": "decreases",
        "object": {"type": "measurement", "label": "tumor volume", "value": null, "unit": null},
        "modality": "factual",
        "conditions": ["in mice"],
        "negation": false
      },
      "evidence": [
        {
          "id": "ev-001-1",
          "quote": "Compound X significantly reduced tumor volume in mice.",
          "location": {"page": 2, "section": "Abstract", "paragraph": 1, "element": null},
          "evidence_type": "direct_statement"
        }
      ],
      "provenance": {"source_id": "doc-1", "reference_locator": "page 2, Abstract, paragraph 1", "derived_from_citation": null},
      "confidence": {"level": "high", "basis": "exact_quote"},
      "status": "supported"
    }
  ],
  "unresolved": [],
  "conflicts": [],
  "change_log": []
}
```

## 示意 TriG（可选导出，标记为示例）

```trig
@prefix np: <http://www.nanopub.org/nschema#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix dct: <http://purl.org/dc/terms/> .
@prefix this: <https://w3id.org/np/RAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx/> .

this:Head {
  this: a np:Nanopublication ;
    np:hasAssertion this:assertion ;
    np:hasProvenance this:provenance ;
    np:hasPublicationInfo this:pubinfo .
}
this:assertion {
  ex:compoundX ex:decreases ex:tumorVolume .
}
this:provenance {
  this:assertion prov:wasDerivedFrom <https://example.org/demo-001/paper> ;
    prov:wasAttributedTo ex:authorA .
}
this:pubinfo {
  this: dct:creator ex:extractor ;
    dct:created "2026-12-13T00:00:00Z"^^xsd:dateTime .
}
```
