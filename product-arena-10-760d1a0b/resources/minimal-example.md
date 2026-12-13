# 最小调用示例（Minimal Call Example）

> 以下输入与输出均为**示意示例**，用于说明接口与完整使用流程，不是任何正式案例的结果。正式案例的材料、任务与输出由平台提供。

## 输入（示意）

`/input/case.json`（示意）：

```json
{
  "case_id": "kg-demo-001",
  "task": {"question": "构建两篇论文的知识图谱并回答至少 3 个查询"},
  "files": ["corpus-manifest.json", "material.json", "primary-material.json", "secondary-material.json"],
  "output_contract": {"graph_summary": {"type": "string", "required": true}}
}
```

`/input/corpus-manifest.json`（示意，两篇各带自己的元数据）：

```json
[
  {"source_id": "primary", "doi": "10.1/demo1", "title": "Paper One (示意)", "authors": ["A", "B"], "license": "CC BY", "source_hash": "hash1"},
  {"source_id": "secondary", "doi": "10.2/demo2", "title": "Paper Two (示意)", "authors": ["C", "D"], "license": "CC BY", "source_hash": "hash2"}
]
```

## 调用方式

1. Agent 加载本 Skill（`/skills/weekly-skill/SKILL.md`）。
2. 按 SKILL.md 流程：读 `case.json` → 确认 `material.json`/`primary-material.json`/`secondary-material.json` 的段落字段名 → 抽取实体与关系 → 跨篇对齐 → 证据绑定 → 执行查询 → 写 `/app/output/result.json`。
3. 结构自检（若有 Python）：`python resources/validate_result.py /app/output/result.json`。

## 示意输出（节选，标记为示例）

`/app/output/result.json`（节选）：

```json
{
  "case_id": "kg-demo-001",
  "graph_summary": "（output_contract 要求的字段，示意）",
  "run": {"status": "success", "status_reason": null, "material_notes": null},
  "corpus": [
    {"source_id": "primary", "doi": "10.1/demo1", "title": "Paper One (示意)", "authors": ["A", "B"], "license": "CC BY", "source_hash": "hash1", "material_file": "primary-material.json"},
    {"source_id": "secondary", "doi": "10.2/demo2", "title": "Paper Two (示意)", "authors": ["C", "D"], "license": "CC BY", "source_hash": "hash2", "material_file": "secondary-material.json"}
  ],
  "graph": {
    "nodes": [
      {
        "node_id": "n001",
        "canonical_label": "BERT",
        "entity_type": "method",
        "aliases": ["BERT"],
        "mentions": [{"source_id": "primary", "paragraph_id": "S3", "surface": "BERT", "quote": "we use BERT", "origin": "stated"}],
        "disambiguation": null,
        "status": "resolved"
      }
    ],
    "edges": [
      {
        "edge_id": "e001",
        "source": "n001",
        "target": "n002",
        "relation": "outperforms",
        "conditions": ["on GLUE"],
        "evidence": [{"source_id": "primary", "paragraph_id": "S5", "quote": "BERT outperformed previous models on GLUE"}],
        "evidence_strength": "direct",
        "status": "supported"
      }
    ]
  },
  "alignment": [
    {"alignment_id": "al001", "nodes": ["n003", "n017"], "decision": "merged", "reason": "…（示意）", "evidence": ["primary S6", "secondary S15"]}
  ],
  "queries": [
    {"query_id": "q1", "question": "哪些方法被报告为 outperforms 其他方法？", "result": {"nodes": ["n001", "n002"], "edges": ["e001"], "evidence": ["primary S5"]}, "unresolved": []}
  ],
  "unresolved": [],
  "conflicts": [],
  "change_log": []
}
```

（另两个查询 `q2`、`q3` 按 `query-template.md` 补足，此处省略。）
