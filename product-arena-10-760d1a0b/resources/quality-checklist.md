# 质量检查清单（Quality Checklist）

导出 `result.json` 前逐条自查；不合格项立即修正并写入 `change_log`。

## 实体（抽得准）

- [ ] 每个节点都能指回某个 `paragraph_id` 里的原文表面形式（非模型脑补）？
- [ ] `entity_type` 取自受控词表，且与对象性质一致？
- [ ] 表面形式、主名、别名齐全，缩写/全称未丢失？
- [ ] 作者自述与他人转述已用 `origin = stated / transferred` 区分？
- [ ] 同名不同对象是否已拆开或标 `ambiguous` 并写 `disambiguation`？
- [ ] 指标/数值是否保留在 `metric` 节点（含单位），未丢在自由文本？

## 关系（连得对）

- [ ] 每条边都有原文证据（source_id + paragraph_id + quote）？
- [ ] 关系类型取自受控词表，方向（source→target）与原文一致？
- [ ] `outperforms`/`supports`/`contradicts` 主客体未颠倒？
- [ ] 共现未误建为关系？
- [ ] 转述/推测标了 `evidence_strength = inference`？
- [ ] 条件（物种/剂量/数据集/温度）写进 `conditions` 未丢？
- [ ] 未把两篇的条件/样本/数值合成一条边？

## 对齐（对得齐）

- [ ] 跨篇疑似同一概念逐对记录到 `alignment`？
- [ ] `merged` 有明确合并依据，`kept_separate` 写清为何不同对象，`ambiguous` 保留待定？
- [ ] 未强迫合并、未误并同名不同对象？
- [ ] 合并后节点/别名/提及已归一？

## 来源（查得到、回得去）

- [ ] 每个节点/边用独立 `source_id` + `paragraph_id`（JATS ID，非页码）+ 逐字短引？
- [ ] 根 DOI/标题/作者只属第一篇，第二篇元数据未套用？
- [ ] 同篇多格式未误当跨篇证据？

## 查询（查得到）

- [ ] 至少 3 个真实查询，且结果与 `graph` 的节点/边一致？
- [ ] 每个查询带结果、证据与 `unresolved`（无法确定的关系）？
- [ ] 无结果如实报，未编造子图？

## 诚实与边界

- [ ] `run.status` 如实；非 `success` 时 `status_reason` 已写原因与可人工接管位置？
- [ ] 未报告、无法判断、源内冲突已显式记入 `unresolved`/`conflicts`？
- [ ] 线性化公式歧义已回查 `secondary-publisher.xml` 或标 `unresolved`？
- [ ] 未从图片/补充材料/底层数据推断数值？
- [ ] 输出是合法 JSON，含 `case_id` 与 `output_contract` 全部字段，字段名与 `output-schema.json` 一致？

## 判定原则

任何一条不满足：**先修正再导出**，修正记入 `change_log`。宁可标 `ambiguous`/`unresolved`/`partial`，也不编造实体、关系、位置或数据。
