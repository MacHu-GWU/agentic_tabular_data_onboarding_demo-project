# Glossary

Every atdo document and all code use these terms. Write X for the set of fields in the Target Schema and Y for the set of columns in the source table. Terms that only appear in the implementation design (Field Def Enum, Mapping Step, and others) are in `../02-implementation-design/01-overview.md`.

| Term | Meaning | Common name elsewhere |
| --- | --- | --- |
| Target Schema | The table we want in the end, made of a set of Field Specs | canonical schema, data contract |
| Field Spec | The full declaration of one target field (one member of X) | column schema, template column |
| Source Column | One column of the source file (one member of Y) | source attribute |
| Raw Table | Data shape 1: the source file read as is, every cell a string, no type inference | staging table |
| Mapped Table | Data shape 2: the target fields and accepted rows chosen, values still the raw strings | |
| Normalized Table | Data shape 3: same rows and columns as 2, values are the canonical strings after parsing | canonical form |
| Typed Table | Data shape 4: same rows and columns as 2, values are native in-memory types. This is "the clean table" | clean data |
| Value Parser | Turns one raw string into a value of the target type, or says why it cannot. It holds the rules for which dirty values the business tolerates | parser, coercion |
| Name Tier | How well a source column name matches a field's name hints (exact, keyword, fuzzy, none) | schema-based evidence |
| Candidate Evidence | Measured evidence for one (field, source column) pair: name tier, parse rate, null rate, distinct rate, failed examples | instance-based evidence |
| Column Profile | Summary statistics and sample values of one source column | data profiling |
| Mapping Context | Everything deterministic code prepares for the agent: the ranked candidate columns of each field, plus a profile of each source column | |
| Column Mapping | The correspondence of one target field to one source column, with a confidence and a rationale | correspondence, match |
| Mapping Issue | One point a person has to decide: the fields and source columns involved, the reason, and a suggestion. Raised by the agent, or added by plan validation when it overrules the agent | |
| Issue Evidence | Attached to a Mapping Issue and computed from the data by code: evidence of the columns involved, comparisons between columns, raw rows, repeated values. It lets a person decide without opening the source file | |
| Mapping Plan | What the mapping step produces: the Column Mappings that are settled, plus the Mapping Issues a person must decide | schema mapping |
| Agent Run | The cost and course of one agent run: turns, tokens, time, tool calls. Recorded apart from the Mapping Plan | |
| Executor | The deterministic step, with no LLM, that builds the Mapped, Normalized, and Typed Tables from the Raw Table according to the Mapping Plan and Field Specs | ETL transform step |
| Failure Policy | What happens when a check fails: raise an error, quarantine the row, set the cell to null, keep the first occurrence, or only warn | error handling strategy |
| Quarantine | The rows set aside, with their raw values and the reasons. Reports for people call them "set aside" | dead letter queue, reject file |
| Finding | One concrete problem: where it is, how severe, how many rows it touches, examples, and the action taken | data quality issue |
| Workspace | A read-only SQL database holding the Raw Table, for the agent to explore | staging area |
| Onboarding Result | The final output of one run: status, Plan, the three result tables, quarantine, findings, plus the Mapping Context and Agent Run | |
| Golden Case | One evaluation sample: a source file and its correct outcome (the source column or issue for each field, the expected status, the expected number of findings) | ground truth, gold standard |

## Why these names

- Not "schema resolution": in data work, resolution usually means entity resolution, which would mislead.
- Mapping, not matching: in the literature, matching only finds correspondences, while mapping also covers how to transform. Here the transformation is fixed by the Field Spec and the Plan only records correspondences, but the job as a whole does both.
- Not "Parse Plan": the Plan contains no parsing logic. Parsing is decided entirely by the Field Spec.
- Code and design docs say quarantine. Reports for data providers and the agent's prompt say "set aside", because it is plainer.
