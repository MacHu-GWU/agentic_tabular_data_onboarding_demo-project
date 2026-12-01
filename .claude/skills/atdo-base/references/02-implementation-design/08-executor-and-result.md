# Executor and Onboarding Result

## Executor

- **Input**: Field Def Enum, Raw Table, a resolved `MappingPlan`.
- **Output**: the Mapped Table, Normalized Table, Typed Table, a quarantine table, and a list of Findings. The four data shapes are defined in `../01-requirements/05-data-lifecycle.md`.
- No LLM is called. Every cell passes through a parser (plain Python), so cells are parsed column by column. This step takes time in proportion to the number of rows, but has nothing to do with LLM cost. Data larger than one machine's memory is out of scope.

Order of processing:

1. For each mapped field, parse its source column with the field's parser, giving a `ParseResult` for every cell. Cells that fail to parse are handled by `on_parse_error`.
2. For each field with `is_nullable=False`, empty cells are handled by `on_null`.
3. For each field with `is_distinct=True`, repeated values are handled by `on_duplicate`. `KEEP_FIRST` keeps the row with the smallest `_row_no`.
4. Rows already in quarantine take no part in later steps.
5. What is left are the accepted rows, which make up the three result tables. Their columns are `_row_no` + every field of the Field Def Enum, in declaration order; an unmapped optional field is entirely null:
    - **Typed Table**: the parsed values, with each column of its parser's `dtype()`.
    - **Normalized Table**: each value of the Typed Table passed through `to_canonical()`.
    - **Mapped Table**: the raw strings from the mapped source columns, untouched.

Cell-level failure policies only affect the Normalized and Typed Tables: `SET_NULL`, and `WARN` on a parse failure, both make the cell null in those two tables while the Mapped Table keeps the original value. `WARN` on repeated values keeps every repeated row.

Every `DROP_ROW`, `SET_NULL`, `KEEP_FIRST`, and `WARN` produces Findings aggregated per (field, kind of failure), one Finding each; Findings from `DROP_ROW` and `KEEP_FIRST` state that the rows were quarantined. Any `ERROR` makes the result failed.

## Deciding the status

```mermaid
flowchart TD
    start[Plan validation done] --> resolved{Plan has no issues?}
    resolved -->|no| nr[needs_review]
    resolved -->|yes| exec[Execute]
    exec --> err{Any ERROR?}
    err -->|yes| failed[failed]
    err -->|no| q{Quarantined rows<br/>or warning Findings?}
    q -->|yes| partial[partial]
    q -->|no| success[success]
```

## Data model

```python
class Finding(BaseModel):
    severity: T.Literal["error", "warning", "info"]
    kind: T.Literal["parse_failure", "null_value", "duplicate_value", "duplicate_column_name", "other"]
    field_name: str | None
    source_column: str | None
    row_nos: list[int]              # at most 20
    affected_count: int
    examples: list[str]             # at most 5 raw values
    action_taken: str               # e.g. "rows quarantined", "cells set to null"
    rows_quarantined: bool          # whether the affected rows moved to quarantine
    message: str

class OnboardingResult(BaseModel):
    status: T.Literal["success", "partial", "needs_review", "failed"]
    source_path: str                    # path of the source file, for the report and audit
    plan: MappingPlan                   # the validated Plan, with evidence on its issues
    mapped_df: pl.DataFrame | None      # these three only for success / partial
    normalized_df: pl.DataFrame | None
    typed_df: pl.DataFrame | None
    quarantine_df: pl.DataFrame | None  # _row_no + every raw column + _reason (such as "quantity: parse_failure"; several reasons joined by "; ")
    findings: list[Finding]
    context: MappingContext | None      # the Mapping Context the agent saw, filled in by the entry point, for the report and audit
    agent_run: AgentRun | None          # the agent's turns, tokens, time, and tool calls, filled in by the entry point (see 06)
```

The report for people is not a method of this model but a separate step; see `10-report.md`.

Under needs_review nothing is executed, and the result carries only the Plan and the info Findings from reading the table (repeated column names).

Severity follows the policy: `ERROR` -> error; `DROP_ROW`, `KEEP_FIRST`, `WARN` -> warning; `SET_NULL` and notes from reading the table -> info. Because `SET_NULL` is info, a run whose only changes are cells set to null can still be success.
