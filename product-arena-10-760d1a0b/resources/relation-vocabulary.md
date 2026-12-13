# 关系类型词表（Relation Vocabulary）

边的 `relation` 字段只允许取本词表内的值。原文表述先归一到最接近的受控词；无法归入时取 `relates_to` 并在 `change_log` 记录原始表述。

## 核心关系（题目点名）

| 受控词 | 含义 | 原文常见表述 |
|-|-|-|
| `uses` | 使用/采用 | uses, adopts, employs, applies, based on |
| `compares` | 比较 | compares, versus, compared with, vs. |
| `outperforms` | 优于 | outperforms, exceeds, beats, superior to, better than |
| `supports` | 支持/证实 | supports, confirms, corroborates, is consistent with |
| `contradicts` | 矛盾/反驳 | contradicts, conflicts with, inconsistent with, refutes |

## 因果 / 调控

| 受控词 | 含义 |
|-|-|
| `causes` | 导致/引起 |
| `increases` | 增加/上调 |
| `decreases` | 减少/下调 |
| `inhibits` | 抑制 |
| `induces` | 诱导 |
| `regulates` | 调控（方向不明或双向） |
| `mediates` | 介导 |

## 测量 / 生成

| 受控词 | 含义 |
|-|-|
| `measures` | 测量/评估（指标） |
| `produces` | 产生/得到（结果/数据） |
| `derives_from` | 来源于/基于 |

## 结构 / 分类

| 受控词 | 含义 |
|-|-|
| `is_a` | 是一种 |
| `part_of` | 是……的一部分 |
| `has_part` | 包含 |
| `belongs_to` | 属于 |

## 关联

| 受控词 | 含义 |
|-|-|
| `associated_with` | 关联（观察性，无因果方向） |
| `correlates_with` | 相关 |
| `relates_to` | 其他未归类关系（需在 change_log 说明） |

## 使用规则

1. **方向准确**：`source → target` 按原文主客体，不可颠倒；`outperforms` 的 source 是「更优者」。
2. **强弱匹配**：观察性关联用 `associated_with`，不写成 `causes`；综述转述/推测标 `evidence_strength = inference`。
3. **不把共现当关系**：两个名称同句出现不等于有关系；必须有动词或显式表述支撑。
4. **保留条件**：关系只在特定条件下成立时，写入 `conditions`（如 `on GLUE benchmark`、`in vitro`、`at 10 µM`）。
5. **数值走 metric 节点**：`X improved accuracy by 3 points` → 边 `X measures/improves accuracy`，数值保留在 `metric` 节点的表面形式或提及里，不丢在自由文本。
