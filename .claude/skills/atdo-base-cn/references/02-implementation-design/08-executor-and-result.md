# Executor 与 Onboarding Result

## Executor

- **输入**: Field Def Enum, Raw Table, 已 resolved 的 `MappingPlan`.
- **输出**: Mapped Table, Normalized Table, Typed Table, quarantine 表, Finding 列表. 四种数据形态的定义见 `../01-requirements/05-data-lifecycle.md`.
- 不调用 LLM. 每个单元格都要经过 parser (纯 Python), 所以按列逐格解析; 这一步的耗时与行数成正比, 但与 LLM 成本无关. 超出单机内存的数据量不在范围内.

处理顺序:

1. 对每个已映射字段, 用其 parser 解析对应源列, 得到每个单元格的 `ParseResult`. 解析失败的单元格按 `on_parse_error` 处理.
2. 对 `is_nullable=False` 的字段, 空值按 `on_null` 处理.
3. 对 `is_distinct=True` 的字段, 重复值按 `on_duplicate` 处理. `KEEP_FIRST` 按 `_row_no` 保留最早的一行.
4. 已进 quarantine 的行不参与后续步骤的判断.
5. 剩下的就是被接受的行, 由它们生成三张结果表, 列都是 `_row_no` + Field Def Enum 的全部字段, 顺序同声明顺序, 未映射的 optional 字段整列为 null:
    - **Typed Table**: 解析后的值, 列类型为各 parser 的 `dtype()`.
    - **Normalized Table**: Typed Table 的每个值经 `to_canonical()` 得到的字符串.
    - **Mapped Table**: 映射到的源列中的原始字符串, 不做任何处理.

单元格级的失败策略只影响 Normalized 和 Typed Table: `SET_NULL` 和解析失败时的 `WARN` 都让该单元格在这两张表中为 null, 而 Mapped Table 保留原值. 重复值的 `WARN` 保留所有重复行.

每一次 `DROP_ROW`, `SET_NULL`, `KEEP_FIRST`, `WARN` 都按 (字段, 失败类型) 聚合产生一条 Finding, `DROP_ROW` 和 `KEEP_FIRST` 的 Finding 标明行已被隔离. 任何 `ERROR` 让结果为 failed.

## Status 判定

```mermaid
flowchart TD
    start[Plan 校验结束] --> resolved{Plan 无 issue?}
    resolved -->|否| nr[needs_review]
    resolved -->|是| exec[执行]
    exec --> err{有 ERROR?}
    err -->|是| failed[failed]
    err -->|否| q{有 quarantine 行<br/>或 warning Finding?}
    q -->|是| partial[partial]
    q -->|否| success[success]
```

## 数据模型

```python
class Finding(BaseModel):
    severity: T.Literal["error", "warning", "info"]
    kind: T.Literal["parse_failure", "null_value", "duplicate_value", "duplicate_column_name", "other"]
    field_name: str | None
    source_column: str | None
    row_nos: list[int]              # 最多 20 个
    affected_count: int
    examples: list[str]             # 最多 5 个原值
    action_taken: str               # 例: "rows quarantined", "cells set to null"
    rows_quarantined: bool          # 受影响的行是否被移入 quarantine
    message: str

class OnboardingResult(BaseModel):
    status: T.Literal["success", "partial", "needs_review", "failed"]
    source_path: str                    # 源文件路径, 报告和审计用
    plan: MappingPlan                   # 校验后的 Plan, issue 上带证据
    mapped_df: pl.DataFrame | None      # 以下三张仅 success / partial 有
    normalized_df: pl.DataFrame | None
    typed_df: pl.DataFrame | None
    quarantine_df: pl.DataFrame | None  # _row_no + 全部原始列 + _reason (如 "quantity: parse_failure", 多个原因用 "; " 连接)
    findings: list[Finding]
    context: MappingContext | None      # agent 看到的 Mapping Context, 由入口填入, 用于报告和审计
    agent_run: AgentRun | None          # agent 的轮数, token, 耗时, 工具调用, 由入口填入 (见 06)
```

给人看的报告不是这个 model 的方法, 而是单独的一步, 见 `10-report.md`.

needs_review 时不执行, 结果只带 Plan 和读表阶段的 info Finding (重复列名).

Severity 由 policy 决定: `ERROR` -> error; `DROP_ROW`, `KEEP_FIRST`, `WARN` -> warning; `SET_NULL` 和读表阶段的提示 -> info. 注意 `SET_NULL` 是 info, 因此只有置空的结果仍可以是 success.
