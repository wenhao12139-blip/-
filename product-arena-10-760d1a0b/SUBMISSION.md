# SUBMISSION.md

本作品是一个可被 Agent 调用的 Skill：**文献知识图谱构建器**（`literature-knowledge-graph`）。它把一批科研论文转成带证据、可查询、可回溯的知识图谱：抽取实体（节点）与关系（边），绑定 `source_id` + JATS 段落 ID + 原文片段，处理跨篇实体对齐，并执行至少 3 个真实查询。

## 好任务

科研人员面对多篇论文时，常需要回答「谁用了什么方法、谁优于谁、两篇对同一指标的结论是否一致、某个名称在两篇里是不是同一个东西」。现有通用阅读流程的痛点：

1. **抽得不准**：模型凭常识补全论文里并不存在的实体，或把综述转述当成论文自己的结论；
2. **连得不对**：把共现当关系、关系方向颠倒、把推测当直接证据；
3. **对得不齐**：同一对象因别名/缩写/大小写产生重复节点，或因同名把不同对象错误合并；
4. **查不到、回不去**：图谱无法回答真实查询，节点和边也回不到原文位置与片段。

本作品把「实体识别 + 关系抽取 + 跨篇对齐 + 来源绑定 + 图谱查询」串成一个可运行、可复核的最小工作流，让图谱的每个节点和每条边都能沿回原文证据。

## 好作品

### 方案怎么用

本 Skill 是纯文本/规则驱动的指令集，**无需额外安装依赖**（仅用到运行时预装的 Python 做可选结构校验，`json` 标准库即可）。Agent 加载 `SKILL.md` 后按固定流程执行：

1. 读 `/input/case.json` 与 `/input/task.md`，确认 `case_id`、输入文件清单、`output_contract`；
2. 打开 `corpus-manifest.json` / `material.json` / `primary-material.json` / `secondary-material.json`，**确认段落 ID 字段与正文字段的实际名称**（不假设字段名）；
3. 逐段抽取实体（研究者/材料/方法/任务/指标/结论等），保留表面形式、主名、别名与 `source_id + paragraph_id + quote`；
4. 抽取关系（使用/比较/优于/支持/矛盾/因果/测量等），只建有证据的边，标注方向、条件与证据强度；
5. 跨篇实体对齐：合并给依据、不合并写清差异、证据不足标待定；
6. 来源绑定：每个节点/边回到 `source_id` + JATS 段落 ID + 逐字短引；
7. 执行至少 3 个真实查询；
8. 导出 `/app/output/result.json`。

### 关键设计

- **实体词表**：11 类受控实体类型，强制区分作者自述与他人转述（`origin = stated / transferred`）。
- **关系词表**：约 25 个受控关系词，覆盖题目点名的 `uses / compares / outperforms / supports / contradicts` 及因果/测量/结构/关联。
- **跨篇对齐规则**：`merged / kept_separate / ambiguous` 三态判定，明确「同名≠同对象」「相同方法术语≠相同样本/模型/数据集/条件」，不强迫合并。
- **证据定位用 JATS 段落 ID**：本包无 PDF 页码，禁止自造页码；两篇元数据分开，根 DOI/标题/作者只属第一篇。
- **查询模板**：4 类查询维度（关系路径/指标一致性/实体对齐/来源回溯），至少 3 个真实执行。

### 输入输出

- **输入**：`/input/` 下的 `corpus-manifest.json`、`material.json`、`primary-material.json`、`secondary-material.json`（及可选的 `secondary-publisher.xml`）+ 任务范围。
- **输出**：`/app/output/result.json`，含 `case_id`、`output_contract` 全部字段，以及 `corpus`/`graph`/`alignment`/`queries`/`unresolved`/`conflicts`/`change_log`。字段定义见 `resources/output-schema.json`。

### 文件结构

```
SKILL.md                          # Skill 本体：用途、流程、规则、异常处理
SUBMISSION.md                     # 本说明
resources/output-schema.json      # 图谱 JSON Schema
resources/entity-types.md         # 实体类型受控词表
resources/relation-vocabulary.md  # 关系类型受控词表
resources/extraction-rules.md     # 实体/关系/对齐/证据/查询规则（R1–R26）
resources/quality-checklist.md    # 导出前自查清单
resources/query-template.md       # 查询模板与维度
resources/graph-examples.md       # 示意节点/边/对齐/查询示例
resources/validate_result.py      # 零依赖图谱结构校验脚本
resources/minimal-example.md      # 最小调用示例（示意输出已标注）
```

### 适用条件与限制

- **适用**：输入为含段落 ID 的论文 JSON 材料（JATS 风格）；实体关系抽取、跨篇对齐、图谱查询任务。
- **限制**：不推断图片像素/补充附件/底层数据中的数值；线性化公式歧义回查 `secondary-publisher.xml` 或标 `unresolved`；不合成跨篇条件/样本/数值。
- **失败处理**：字段缺失标 `partial`；关系无证据不建边；同名不同对象 `kept_separate`；冲突记 `conflicts`；查询无结果如实报。

## 好效果

- **质量增益**：受控词表 + 逐字证据 + 段落 ID 定位 + 三态对齐，相比基础 Agent 常见的「实体脑补、共现当关系、同名全并」显著提升图谱正确性与可核验性。
- **效率增益**：枚举字段与对齐规则减少逐篇摘录、人工比对、重复合并与查询返工；重复运行时相同输入产出稳定图谱。
- **增益可验证**：每个节点/边可沿 `source_id + paragraph_id + quote` 回到原文；对齐与冲突在 `alignment`/`conflicts` 记录判定依据；`minimal-example.md` 提供可复现调用示例。
