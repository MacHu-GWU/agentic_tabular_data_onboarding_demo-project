# Data Lifecycle

During one onboarding run, data passes through four shapes in turn. The shapes do not depend on the business: every Target Schema produces the same four.

```mermaid
flowchart LR
    raw["1. Raw Table<br/>raw strings"] --> mapped["2. Mapped Table<br/>columns and rows chosen, still raw strings"]
    mapped --> norm["3. Normalized Table<br/>canonical strings after parsing"]
    norm --> typed["4. Typed Table<br/>typed values in memory"]
    raw --> q[Quarantine<br/>excluded rows, raw strings]
```

| # | Name | Columns | Rows | Values | Who it is for |
| --- | --- | --- | --- | --- | --- |
| 1 | Raw Table | Every column of the source file | Every row | Strings exactly as written. TSV is text to begin with; Excel cells are all turned into strings | Input, traceability |
| 2 | Mapped Table | Every field of the Target Schema | Accepted rows | The raw strings from the mapped source columns, not parsed at all | People: "this is what your data looked like, and I consider it valid" |
| 3 | Normalized Table | Same as 2 | Same as 2 | The canonical string of each parsed value, such as `2026-10-05` for a date or the standard value of an enum | People: "this is what I parsed", comparable cell by cell with 2, and exportable to a file |
| 4 | Typed Table | Same as 2 | Same as 2 | Native in-memory types (integers, floats, dates, enums, and so on), not convenient to print | Downstream programs. When people say "the clean table", they mean this one |

## Requirements

- **How they are made.** 2, 3, and 4 are all generated deterministically from (Raw Table, Target Schema, Mapping Plan) with no further LLM call. The same inputs always give the same outputs. So the Mapping Plan is the only thing the agent needs to produce: with it and the raw data, 2 to 4 can be rebuilt at any time, for replay and audit.
- **Same rows and columns.** 2, 3, and 4 have exactly the same columns: the source row number column, then every field of the Target Schema, in declaration order. They also have exactly the same rows, matched one to one by row number, and each traceable to 1.
- **Accepted rows.** Quarantined rows (parse failures, empty required values, repeated primary keys, and so on, according to each field's failure policies) do not enter 2 to 4. They go to the quarantine with their raw strings and the reasons.
- **Unmapped optional fields.** Entirely null in 2, 3, and 4.
- **Cells set to null.** Under the set-null policy, 2 keeps the raw string while 3 and 4 hold null. That is why 2 and 3 both exist: so a person can see the change.
- **3 and 4 convert losslessly.** Each value type has exactly one canonical string format. Parsing 3 by that format gives 4, and serializing 4 by that format gives 3, losing nothing either way.
- **Null.** Null in 2 and 3 is null, written as an empty string when exported to a file.
