# 关系词受控词表（Relation Vocabulary）

断言的 `relation` 字段只允许取本词表内的词，不得照抄论文里的自由短语。原文表述先归一到最接近的受控词。若原文关系无法归入本表，取最接近项并在 `change_log` 记录原始表述；若确无合适项，用 `relates_to` 并在 `change_log` 说明。

## 因果 / 调控（causal / regulatory）

| 受控词 | 含义 | 原文常见表述 |
|-|-|-|
| `increases` | 增加/上调 | increases, upregulates, elevates, enhances |
| `decreases` | 减少/下调 | decreases, downregulates, reduces, lowers, attenuates |
| `induces` | 诱导产生 | induces, triggers, elicits |
| `inhibits` | 抑制 | inhibits, blocks, suppresses, abolishes |
| `promotes` | 促进（非数值上调） | promotes, facilitates, drives |
| `activates` | 激活 | activates, stimulates |
| `inactivates` | 失活 | inactivates, deactivates |
| `regulates` | 调控（方向不明或双向） | regulates, modulates, controls |
| `mediates` | 介导 | mediates, is mediated by |
| `contributes_to` | 贡献于/参与 | contributes to, is involved in, participates in |
| `required_for` | 为……所必需 | is required for, is necessary for, is essential for |
| `causes` | 导致（疾病/结果，强因果） | causes, leads to, results in |
| `prevents` | 预防/阻止 | prevents, protects against |
| `treats` | 治疗 | treats, is effective against |
| `improves` | 改善（临床/表型） | improves, ameliorates |
| `worsens` | 恶化 | worsens, aggravates, exacerbates |

## 相关 / 预测（correlation / prediction）

| 受控词 | 含义 |
|-|-|
| `correlates_with` | 相关（正/负在 `object` 或 `negation` 中体现） |
| `associated_with` | 关联（观察性，无方向） |
| `predicts` | 预测/预示 |
| `depends_on` | 依赖于 |

## 比较（comparison）

| 受控词 | 含义 |
|-|-|
| `outperforms` | 优于（性能/效果） |
| `exceeds` | 超过（数值/阈值） |
| `greater_than` | 大于 |
| `less_than` | 小于 |
| `comparable_to` | 相当/可比 |
| `differs_from` | 不同于 |

## 观察 / 测量（observation / measurement）

| 受控词 | 含义 |
|-|-|
| `measured_as` | 测得为（带 `object.value`+`unit`） |
| `observed_in` | 在……中观察到 |
| `detected_in` | 在……中检测到 |
| `expressed_in` | 在……中表达 |
| `localized_to` | 定位于 |
| `present_in` | 存在于 |
| `absent_in` | 不存在于 |
| `has_value` | 具有某数值（通用测量） |

## 分类 / 构成（classification / composition）

| 受控词 | 含义 |
|-|-|
| `is_a` | 是一种 |
| `instance_of` | 是……的实例 |
| `part_of` | 是……的一部分 |
| `has_part` | 包含/由……组成 |
| `belongs_to` | 属于 |
| `consists_of` | 由……组成 |

## 交互 / 转化（interaction / transformation）

| 受控词 | 含义 |
|-|-|
| `binds_to` | 结合 |
| `interacts_with` | 相互作用 |
| `phosphorylates` | 磷酸化 |
| `dephosphorylates` | 去磷酸化 |
| `cleaves` | 切割 |
| `converts_to` | 转化为 |

## 其他

| 受控词 | 含义 |
|-|-|
| `is_indicated_for` | 适用于（适应证） |
| `relates_to` | 其他未归类关系（需在 `change_log` 说明） |

## 使用规则

1. **方向准确**：`X inhibits Y` 与 `Y inhibits X` 主体客体不可颠倒；`increases` 与 `decreases` 不可混淆。
2. **强弱匹配**：`causes`（强因果）不用来描述弱关联；观察性研究用 `associated_with` 而非 `causes`。
3. **数值走 object**：`X increased by 30%` 用 `relation = increases`，`object.value = 30`，`object.unit = "%"`，不要在 `text` 里丢数值。
4. **否定走 negation**：`X did not inhibit Y` 用 `relation = inhibits`，`negation = true`。
