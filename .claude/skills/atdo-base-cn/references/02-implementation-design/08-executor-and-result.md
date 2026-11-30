# Executor 与 Onboarding Result

## Executor

- **输入**: Raw Table, 已 resolved 的 `MappingPlan`, Field Def Enum.
- **输出**: 干净表, quarantine 表, Finding 列表.
- 不调用 LLM. 尽量逐列向量化, 不写 Python 逐行循环可以避免的地方.

处理顺序:

1. 对每个已映射字段, 用其 parser 解析对应源列. 失败的单元格按 `on_parse_error` 处理.
2. 对 `is_nullable=False` 的字段, 空值按 `on_null` 处理.
3. 对 `is_distinct=True` 的字段, 重复值按 `on_duplicate` 处理. `KEEP_FIRST` 按 `_row_no` 保留最早的一行.
4. 已进 quarantine 的行不参与后续步骤的判断.
5. 未映射的 optional 字段整列为 null.
6. 输出列为 `_row_no` + Field Def Enum 的全部字段, 顺序同声明顺序, 类型同各字段的 parser.

每一次 `DROP_ROW`, `SET_NULL`, `KEEP_FIRST`, `WARN` 都按 (字段, 失败类型) 聚合产生一条 Finding. 任何 `ERROR` 让结果为 failed.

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
    message: str

class OnboardingResult(BaseModel):
    status: T.Literal["success", "partial", "needs_review", "failed"]
    plan: MappingPlan
    clean_df: pl.DataFrame | None       # 仅 success / partial
    quarantine_df: pl.DataFrame | None  # _row_no + 全部原始列 + reason
    findings: list[Finding]

    def render_report(self) -> str: ...  # Markdown: status, 映射表, issues, findings 摘要
```

Severity 由 policy 决定: `ERROR` -> error; `DROP_ROW`, `KEEP_FIRST`, `WARN` -> warning; `SET_NULL` 和读表阶段的提示 -> info. 注意 `SET_NULL` 是 info, 因此只有置空的结果仍可以是 success.
