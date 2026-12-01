# Output Contract

The output of one run is an Onboarding Result. A caller usually looks at `status` first and takes the other parts as needed.

## status

| status | When | Mapped / Normalized / Typed Table |
| --- | --- | --- |
| success | The Plan has no issue, and execution produced no ERROR, no quarantined row, and no warning | Present |
| partial | The Plan has no issue and execution produced no ERROR, but there are quarantined rows or warnings | Present |
| needs_review | The Plan has unresolved Mapping Issues | Absent; nothing is executed |
| failed | Execution hit an ERROR-level failure | Absent |

## Mapping Plan

- Every target field appears in the Plan at least once: as a Column Mapping, in some Mapping Issue, or both. When both, the issue wins; the mapping stays so a person can see which column the agent leaned toward.
- Every Column Mapping carries a confidence (0 to 1) and a rationale a person can read.
- An optional field may explicitly declare "no matching column"; a required field may not.
- Even when there are issues, the settled mappings are kept, so a person only deals with what is left.
- Every Mapping Issue names the fields and source columns involved, why it could not be decided, and what the data provider should change.

## Result tables

- The Mapped Table, Normalized Table, and Typed Table are all provided, as required by `05-data-lifecycle.md`.

## Quarantine

- Keeps each quarantined row's source row number, all its raw values, and the reasons it was quarantined.

## Finding

- Every Finding has a severity, a kind, the fields and source columns involved, the affected row numbers (truncated when there are many, with the total given), a few raw example values, the action taken, and whether the rows were quarantined.
- Most Findings are produced by the Executor automatically, without an LLM.

## The report for people

- An Onboarding Result can be rendered as a Markdown report whose opening depends on the status: needs_review starts with the questions a person must decide, partial with what was set aside, failed with why it failed.
- Whatever the status, Findings that quarantined no row (cells set to null, repeated column names, and so on) are listed too (principle 7).
- Under needs_review, every question comes with evidence computed from the data (evidence of the columns involved, comparisons between columns, raw rows that show the problem), so a person can decide without opening the source file, and knows where in the file to fix it. Code computes this evidence; the agent does not write it.
- The result records the cost of the agent run: turns, tokens, time, and calls per tool. It is not part of the Mapping Plan.
