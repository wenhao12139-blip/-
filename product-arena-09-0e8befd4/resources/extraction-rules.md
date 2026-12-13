# 抽取规则（Extraction Rules）

本文档给出从论文到断言/证据的具体判定规则，保证跨论文、跨重复运行结果稳定。

## 1. 断言原子性（拆得细）

**原子断言 = 一个主体 + 一个关系 + 一个客体/数值，构成一个可独立判断真假的命题。**

### 拆解规则

- **R1 并列拆分**：`A and B both increased` → `A increased`、`B increased` 两条。`both X and Y`、`X, Y, and Z`、列表列举同理。
- **R2 因果拆分**：`X causes Y` → 主体 X、关系 `causes`、客体 Y。若 `X causes Y via Z`，拆为「X causes Y」+「Z mediates X→Y」，中介不塞进同一条。
- **R3 复合句拆分**：一句含多个主谓结构时，按主谓关系拆开，各自成条。
- **R4 保留条件**：`in mice`、`at 37 °C`、`in vitro`、`in a dose-dependent manner`、时间窗、剂量范围等移入 `conditions`，不并入主体或客体、不丢掉。
- **R5 保留模态**：作者明确用 `may`、`suggests`、`hypothesized`、`likely` 时，`modality` 取 `hypothesis`/`prediction`，不写成事实。
- **R6 数值归一**：数值与单位写入 `object.value`+`object.unit`；百分比、倍数、浓度、时间、温度等都要带单位。

### 反例（不要这样写）

| 错误写法 | 问题 | 正确拆法 |
|-|-|-|
| `Drug A and B both reduced tumor size in mice.` | 两条断言混在一起 | `A reduced tumor size` + `B reduced tumor size`，条件 `in mice` |
| `X activates Y, leading to apoptosis.` | 因果未拆 | `X activates Y` + `X causes apoptosis`（或 `Y mediates apoptosis`，视原文） |
| `p < 0.05` 只写在 text | 数值/统计量丢失 | 保留显著性判断，关系与数值进结构化字段 |

## 2. 证据最小充分性（对得上）

**最小充分证据 = 恰好能支撑该断言的、从原文逐字引用的最短片段。**

- **R7 逐字引用**：`quote` 必须逐字来自原文，不转述、不改写、不补词。图表证据写「图表编号 + 从图表读到的数值」。
- **R8 最小片段**：优先引「恰好包含主体、关系、客体」的最短原文片段；整段长引用只在确实需要上下文时使用，并在 `location` 精确到段落。
- **R9 位置可复核**：每条证据带 `page`（印刷页码）、`section`、`paragraph`、`element`（图/表/公式编号）。他人按此能回到原文对应位置。
- **R10 证据类型区分**：
  - 原文直接陈述 → `direct_statement`
  - 具体测量数值（如 `IC50 = 3.2 µM`）→ `data_value`
  - 图表支撑 → `figure`/`table`，`confidence.basis = figure_reading`
  - 由数据推导、原文未直接说 → `inference`，`confidence.basis = author_inference`
- **R11 找不到就不写**：断言找不到支撑片段 → `status = unsupported`，`evidence = []`，记入 `unresolved`。绝不编造引文或页码。
- **R12 转述他人结论**：原文「previous studies showed X」且本文未重复验证 → 记 `evidence_type = inference`，`derived_from_citation = [12]`，`confidence.basis = author_inference`。

## 3. 来源可追溯（追得回）

- **R13 文档元数据一次性记录**：`document` 记录标题/作者/年份/期刊/DOI/版本，只写文档真实出现的值。
- **R14 断言引用文档**：断言通过 `provenance.source_id` 引用 `document.id`，不重复内联全部元数据。
- **R15 定位串规范**：`reference_locator` 用「page X, <section>, paragraph Y[, Fig. Z]」格式。
- **R16 页码偏移**：PDF 页码与印刷页码不一致时，在 `material_notes` 记录映射，证据定位用印刷页码。

## 4. 机器可读导出（读得懂）

- **R17 合法 JSON**：输出是合法 JSON，字段名与类型按 `output-schema.json`，不把结构塞进自由文本。
- **R18 稳定标识**：断言 `id` 与证据 `id` 在单次运行内稳定且唯一（`np-001`、`ev-001-1`）。
- **R19 覆盖 output_contract**：`result.json` 包含 `output_contract` 的全部字段（原字段名与类型）。
- **R20 不用 markdown/表格代替结构**：结构化信息一律进字段，正文说明另放 `status_reason`/`change_log`/`unresolved`。

## 5. 确定性（重复运行稳定）

- **R21 顺序确定**：断言按原文出现顺序编号；同一段落内按文本先后排序。
- **R22 判定可复现**：拆与不拆、支持与不支持，依据本规则给出；边界情况在 `change_log` 记录理由。
- **R23 相同输入相同输出**：同一论文同一任务重复运行，断言集合、证据、关系词应一致；不得引入随机性。
