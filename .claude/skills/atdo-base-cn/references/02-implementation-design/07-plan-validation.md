# Plan 校验

Agent 的输出不直接信任. 确定性地检查 `MappingPlan`, 把发现的问题追加为 `MappingIssue`, 返回新的 Plan. 不修改 agent 已给出的映射本身.

- **输入**: `MappingPlan`, Field Def Enum, 源列名列表, `ValidationConfig`.
- **输出**: 补充了 issue 的 `MappingPlan`. 只要 `is_resolved` 为 False, 就不执行.

```python
class ValidationConfig(BaseModel):
    review_threshold: float = 0.7          # 可被 FieldSpec.review_threshold 覆盖
```

## 检查项

| 检查 | 不满足时追加的 issue |
| --- | --- |
| 每个 `field_name` 都属于 Field Def Enum | `invalid_plan` |
| 每个字段恰好出现一次: 在 mappings 中, 或作为某条 issue 的 `field_name` | `invalid_plan` |
| 每个 `source_column` 都是真实存在的源列 | `invalid_plan` |
| 没有一个源列被两个字段使用 | `ambiguous`, candidates 为该源列 |
| required 字段的 `source_column` 不是 None | `no_candidate` |
| `confidence >= review_threshold` (字段覆盖值优先) | `ambiguous`, 原映射保留在 mappings 中供人参考 |
| identifier 字段映射到的列, 非空值确实唯一且无空值 | `duplicate_identifier`, 附重复样例 |

最后一项是唯一需要读数据的检查: 主键对后续所有定位都至关重要, 在执行前确认一次. 主键重复的处理方式仍由 `on_duplicate` 决定; 这里只在 `on_duplicate=ERROR` 时才追加 issue, 其他策略交给 Executor.
