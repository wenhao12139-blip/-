# SUBMISSION.md

本作品是一个可被 Agent 调用的 Skill：**Nanopublication 抽取器**（`nanopublication-extractor`）。它把科研论文结论拆成单条可独立判真的断言，为每条断言绑定最小充分证据与原文位置，记录来源元数据，并导出机器可读结构。

## 好任务

科研结论往往以整段长句呈现：一句里混着多个主体、因果链、条件限定与数值。当研究者需要「核验某条结论是否有据」「把某篇论文的结论入库检索」「判断一句话哪些有证据、哪些需要复核」时，现有通用阅读流程存在四个痛点：

1. **粒度粗**：整段摘要被当成一个结论，无法逐条判断真假；
2. **证据对不齐**：结论没有绑定支撑它的具体原文片段与位置；
3. **追不回**：断言、证据、论文、作者、年份之间的链路断裂；
4. **读不懂**：输出是自由文本，下游程序无法直接解析，需要人工清洗。

Nanopublication（微型出版物）正是为「把一条科学断言连同其出处、署名打包成一个可独立引用、可机器读取的知识单元」而设计的标准。本作品把该标准落到科研阅读场景：产出**拆得细、对得上、追得回、读得懂**的断言清单，让后来阅读的人能分辨哪句有证、哪句需要复核，也能直接汇入检索或知识系统。

## 好作品

### 方案怎么用

本 Skill 是纯文本/规则驱动的指令集，**无需额外安装依赖**：仅使用运行时预装的 `pdftotext`（文本层提取）与 OCR 工具（扫描版兜底）。Agent 加载 `SKILL.md` 后按固定八步流程执行：

1. 读 `/input/case.json` 与 `/input/task.md`，明确 `case_id`、论文路径、任务范围与 `output_contract`；
2. 用 `pdftotext` 解析论文（扫描版转 OCR 并标注）；
3. 采集文档元数据（标题/作者/年份/期刊/DOI/版本）；
4. 划定任务范围；
5. 按规则把结论拆成原子断言（单一主体 + 单一关系 + 单一客体，保留条件与模态）；
6. 为每条断言绑定最小充分证据片段与原文位置（页码/段落/图/表/公式）；
7. 按质量检查清单自查；
8. 导出结构化 JSON 到 `/app/output/result.json`（可选另导 TriG）。

### 关键设计

- **断言原子性判据**：一条断言 = 一个主体 + 一个受控关系 + 一个客体/数值，可独立判真。并列、因果、复合句均有明确拆分规则（`resources/extraction-rules.md`）。
- **证据最小充分性判据**：逐字引用、精确到页码/段落/图表、区分直接陈述与间接推论；找不到支撑就标 `unsupported`，不编造。
- **受控词表**：关系词归一为 8 类约 40 个受控词（因果/相关/比较/观察/分类/交互等），实体类型、模态、置信度依据、证据类型均为枚举值（`resources/relation-vocabulary.md`、`resources/field-dictionary.md`）。
- **完整来源链路**：断言 → 证据引文 → 位置 → 文档元数据，每条可回溯到原文。
- **诚实边界**：未报告、无法判断、材料冲突、字段缺失均显式标注，绝不把推测写成事实。

### 输入输出

- **输入**：一篇科研论文（PDF）+ 一个明确问题/范围；`/input/case.json` 提供 `case_id`、论文路径与 `output_contract`。
- **输出**：`/app/output/result.json`，含 `case_id`、`output_contract` 全部字段，以及 `document`/`nanopublications`/`unresolved`/`conflicts`/`change_log` 结构。字段定义见 `resources/output-schema.json` 与 `resources/field-dictionary.md`。

### 文件结构

```
SKILL.md                          # Skill 本体：用途、流程、规则、异常处理
SUBMISSION.md                     # 本说明
resources/output-schema.json      # 输出 JSON Schema
resources/field-dictionary.md     # 字段字典与实体类型词表
resources/relation-vocabulary.md  # 关系词受控词表
resources/extraction-rules.md     # 拆解/证据/溯源/导出规则（R1–R23）
resources/quality-checklist.md    # 导出前自查清单
resources/assertion-examples.md   # 12 条示意断言示例（覆盖各类关系与边界）
resources/validate_result.py      # 零依赖结果结构校验脚本
resources/minimal-example.md      # 最小调用示例（示意输出已标注）
```

### 适用条件与限制

- **适用**：有原生文本层或可 OCR 的论文 PDF；结论型任务（解析、问答、提取、核验、结构化）。
- **限制**：不处理跨文档知识融合与正式 RDF 发布网络；TriG 导出为可选辅助，默认以 JSON 为主交付格式。
- **失败处理**：扫描版转 OCR 并降置信度；原文不可用标 `unable`；证据不足标 `unsupported`；冲突标 `conflict`。每类异常在 SKILL.md「异常与边界」有对应处置。

## 好效果

- **质量增益**：相比基础 Agent 常见的「整段摘要塞进一个断言字段」，本 Skill 强制原子拆分 + 证据绑定 + 来源定位，显著提升断言粒度、证据对齐与可核验性。
- **效率增益**：受控词表与枚举字段把关系、实体类型、模态、置信度依据归一为机器可读值，减少人工拆分、回原文定位与字段补录的工作量；重复运行时相同输入产出稳定结构。
- **增益可验证**：关键结论可逐条回到原文（页码/段落/图表定位）；`unresolved`/`conflicts`/`change_log` 记录所有不确定与修改，他人可复核判定依据；`minimal-example.md` 提供可复现的完整调用示例。
