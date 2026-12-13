# 质量检查清单（Quality Checklist）

导出 `result.json` 前逐条自查；不合格项立即修正并写入 `change_log`。

## 断言原子性（拆得细）

- [ ] 每条断言只含**一个主体 + 一个关系 + 一个客体/数值**？
- [ ] 并列结构（and/both/列表）已拆开？
- [ ] 因果结构已拆开，中介机制未塞进同一条？
- [ ] 条件与限定（物种/温度/时间/剂量/体外体内）已写入 `conditions`，未被丢弃？
- [ ] 模态（事实/假设/预测/建议/阴性结果）标注正确，推测未被写成事实？
- [ ] 数值与单位已进入 `object.value`/`object.unit`，未丢失在自由文本里？
- [ ] 断言「过宽」检查：是否还能再拆？过宽则拆。

## 证据对齐（对得上）

- [ ] `quote` 是否**逐字**来自原文（非转述）？
- [ ] 证据是否**最小充分**（非整段照抄、非不足以支撑）？
- [ ] `location` 的页码/段落/图/表是否可复核、是否与 `material_notes` 的页码偏移一致？
- [ ] `evidence_type` 是否正确区分了直接陈述/数据值/图表/公式/推论？
- [ ] 找不到支撑的断言是否标了 `unsupported` 而非硬凑引文？
- [ ] 转述他人结论的是否标了 `inference` + `derived_from_citation`？

## 来源追溯（追得回）

- [ ] `document` 元数据（标题/作者/年份/DOI/版本）是否全部来自文档本身、无编造？
- [ ] 缺失字段是否为 `null`（而非占位符）？
- [ ] 每条断言通过 `provenance.source_id` 正确引用文档？
- [ ] 断言 → 证据 → 位置 → 文档的链路是否完整、他人能否逐条回到原文？

## 关系正确性

- [ ] 主体与客体未张冠李戴（方向正确）？
- [ ] 关系词取自受控词表，且强弱/方向匹配原文（`causes` vs `associated_with`、`increases` vs `decreases`）？
- [ ] 否定关系用 `negation = true` 表达？

## 导出可用性（读得懂）

- [ ] 输出是合法 JSON，字段名与类型符合 `output-schema.json`？
- [ ] `case_id` 与 `output_contract` 全部字段已包含？
- [ ] 结构化信息在字段里，未用 markdown/表格/长自由文本代替？
- [ ] 断言/证据 `id` 唯一且稳定？

## 诚实与边界

- [ ] `run.status` 如实（`success`/`partial`/`unable`/`refused`），非 `success` 时 `status_reason` 已写原因与可人工接管位置？
- [ ] 未报告、无法判断、材料冲突是否显式记入 `unresolved`/`conflicts`，未被静默跳过或写成事实？
- [ ] 扫描版/OCR 情况已在 `material_notes` 说明，置信度已相应下调？

## 判定原则

任何一条不满足：**先修正再导出**。修正内容记入 `change_log`。宁可标 `unsupported`/`partial`/`unable`，也不编造证据、位置或元数据。
