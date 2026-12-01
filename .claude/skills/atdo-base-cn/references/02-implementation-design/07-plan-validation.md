# Plan 校验与问题证据

Mapping Step 的输出不直接信任. 确定性地检查 `MappingPlan`, 把发现的问题追加为 `MappingIssue`, 返回新的 Plan. 不修改已给出的映射本身. 同一字段已经有同类 issue 时不重复追加.

- **输入**: Field Def Enum, Raw Table, `MappingPlan`, 产生这个 Plan 的 `MappingContext`, 以及 `ValidationConfig` 和构建 Context 用的 `RankingConfig`.
- **输出**: 补充了 issue 的 `MappingPlan`. 只要 `is_resolved` 为 False, 就不执行.

```python
class ValidationConfig(BaseModel):
    review_threshold: float = 0.7          # 可被 FieldSpec.review_threshold 覆盖
    allow_column_reuse: bool = False       # 一个源列能否给多个字段; 提示词也按它写
    review_ties: bool = True               # 平局检查, 见下
    review_rejected_columns: bool = True   # 低于解析率门槛的列检查, 见下

    def review_threshold_for(self, spec: FieldSpec) -> float: ...   # 字段覆盖值优先
```

## 检查项

按下表顺序检查. 对每条映射依次查: required 字段有没有列; 置信度, 不够就不再往下查; 低于门槛的列, 命中就不再查平局; 平局.

| 检查 | 不满足时追加的 issue | 读数据 |
| --- | --- | --- |
| 每个 `field_name` 都属于 Field Def Enum | `invalid_plan` | 否 |
| 每个 `source_column` 都是真实存在的源列 | `invalid_plan` | 否 |
| 每个字段在 mappings 中最多一次; 不在 mappings 中时必须是某条 issue 的 `field_name` | `invalid_plan` | 否 |
| 没有一个源列被两个字段使用 (`allow_column_reuse` 为 True 时跳过) | `ambiguous`, `field_name` 为 None, candidates 为该源列 | 否 |
| required 字段的 `source_column` 不是 None | `no_candidate` | 否 |
| `confidence >= review_threshold` (字段覆盖值优先) | `ambiguous`, 原映射保留供人参考 | 否 |
| 所选列的解析率不低于字段的 `min_parse_rate`; 有字段完全同名的列因解析率不够被排除时, 不能改用别的列 | `bad_values` | 是 |
| 所选列没有和另一个候选列打平: 名字等级相同 (1 到 3) 且解析率相同, 且那一列没被别的字段用掉 | `ambiguous`, 列出打平的列 | 否, 读 Mapping Context |
| identifier 字段映射到的列, 非空值没有重复 | `duplicate_identifier`, 附重复样例 | 是 |

主键检查只在 identifier 的 `on_duplicate=ERROR` 时追加 issue; 其他策略, 以及主键的空值, 交给 Executor 按字段的失败策略处理. 主键对后续所有定位都至关重要, 所以在执行前确认一次.

低于门槛和打平两项是为了拦住 agent 的 "自信的错误映射", 实测案例见 `09-decisions.md`:

- **低于门槛的列.** `min_parse_rate` 是 schema 作者定下的容忍度, agent 不能推翻. 映射一个四分之一解析失败的列, 会悄悄隔离四分之一的行; 改用另一个能解析的列, 则是静默的错误映射.
- **打平.** 名字和值都给不出区分时, 先后顺序也不能说明语义 (另一列可能是发货日期, 也可能是加入购物车的日期). 名字等级为 4 (名字完全对不上) 的列之间不查平局: 名字本来就没有提供证据.

## 问题证据

Plan 有 issue 时, 入口在不执行的情况下, 按 issue 类型给每个 issue 附上从数据里算出的证据, 让人不用打开源文件就能决定. 证据由代码计算, agent 只写判断性的文字.

| issue 类型 | 证据 |
| --- | --- |
| ambiguous | 涉及各列的 Candidate Evidence; 两两的列比较 (最多比较前 4 列); 能说明差别的原始行 (先取比较的样例行, 再在全文件均匀补足, 最多 8 行) |
| no_candidate, bad_values | 每个源列对这个字段的证据, 按名字等级和解析率排序 |
| duplicate_identifier | 每个重复值及其行号, 以及这些行的完整原始值 (最多 16 行) |
| 其他, 或 `field_name` 为 None | 无 |

```python
class IssueEvidence(BaseModel):
    columns: list[CandidateEvidence]
    comparisons: list[ColumnComparison]
    sample_columns: list[str]                  # _row_no + 涉及的源列
    sample_rows: list[list[str | int | None]]
    duplicate_values: dict[str, list[int]]     # 重复值 -> 行号
```
