# Plan 校验

Agent 的输出不直接信任. 确定性地检查 `MappingPlan`, 把发现的问题追加为 `MappingIssue`, 返回新的 Plan. 不修改 agent 已给出的映射本身.

- **输入**: `MappingPlan`, Field Def Enum, 源列名列表, `ValidationConfig`.
- **输出**: 补充了 issue 的 `MappingPlan`. 只要 `is_resolved` 为 False, 就不执行.

```python
class ValidationConfig(BaseModel):
    review_threshold: float = 0.7          # 可被 FieldSpec.review_threshold 覆盖
    allow_column_reuse: bool = False       # 一个源列能否给多个字段; 提示词也按它写
    review_ties: bool = True               # 平局检查, 见下
    review_rejected_columns: bool = True   # 低于解析率门槛的列检查, 见下
```

## 检查项

| 检查 | 不满足时追加的 issue |
| --- | --- |
| 每个 `field_name` 都属于 Field Def Enum | `invalid_plan` |
| 每个字段恰好出现一次: 在 mappings 中, 或作为某条 issue 的 `field_name` | `invalid_plan` |
| 每个 `source_column` 都是真实存在的源列 | `invalid_plan` |
| 没有一个源列被两个字段使用 (`allow_column_reuse` 为 True 时跳过) | `ambiguous`, candidates 为该源列 |
| required 字段的 `source_column` 不是 None | `no_candidate` |
| `confidence >= review_threshold` (字段覆盖值优先) | `ambiguous`, 原映射保留在 mappings 中供人参考 |
| identifier 字段映射到的列, 非空值确实唯一且无空值 | `duplicate_identifier`, 附重复样例 |
| 所选列的解析率不低于字段的 `min_parse_rate`; 有字段完全同名的列因解析率不够被排除时, agent 不能改用别的列 | `bad_values` |
| 所选列没有和另一个候选列打平: 名字等级相同 (1 到 3) 且解析率相同, 且那一列没被别的字段用掉. 需要 Mapping Context | `ambiguous`, 列出打平的列 |

最后一项是唯一需要读数据的检查: 主键对后续所有定位都至关重要, 在执行前确认一次. 主键重复的处理方式仍由 `on_duplicate` 决定; 这里只在 `on_duplicate=ERROR` 时才追加 issue, 其他策略交给 Executor.

后两项是为了拦住 agent 的 "自信的错误映射":

- **低于门槛的列.** `min_parse_rate` 是 schema 作者定下的容忍度, agent 不能推翻. 2026-11-30 实测: `08-large-threshold-edge.tsv` 里 `Order Date` 只有 75% 能解析, Nova 2 Lite 一次映射了它 (会悄悄隔离四分之一的订单), 一次改用 `Ship Date` 并声称 "订单日期都早于发货日期所以可以替代".
- **打平.** 名字和值都给不出区分时, 先后顺序也不能说明语义 (另一列可能是发货日期, 也可能是加入购物车的日期). 实测 Nova 2 Lite 在 `04-ambiguous.tsv` 上 3 次里 3 次硬选 `Date 1`.

## 问题证据

Plan 有 issue 时, 入口在不执行之前, 按 issue 类型给每个 issue 附上从数据里算出的证据 (`attach_issue_evidence`), 让人不用打开源文件就能决定. 证据由代码计算, agent 只写判断性的文字.

| issue 类型 | 证据 |
| --- | --- |
| ambiguous | 涉及各列的 Candidate Evidence; 两两的列比较 (`05` 的 `ColumnComparison`); 能说明差别的原始行 (先取比较的样例行, 再均匀补足, 最多 8 行) |
| no_candidate, bad_values | 每个源列对这个字段的证据, 按名字等级和解析率排序 |
| duplicate_identifier | 每个重复值及其行号, 以及这些行的完整原始值 |

```python
class IssueEvidence(BaseModel):
    columns: list[CandidateEvidence]
    comparisons: list[ColumnComparison]
    sample_columns: list[str]
    sample_rows: list[list[str | int | None]]
    duplicate_values: dict[str, list[int]]
```

`MappingIssue` 多一个字段 `evidence: IssueEvidence | None`.
