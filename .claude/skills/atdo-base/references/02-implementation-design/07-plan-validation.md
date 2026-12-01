# Plan Validation and Issue Evidence

What the Mapping Step returns is never trusted as is. The `MappingPlan` is checked deterministically, every problem found is appended as a `MappingIssue`, and a new Plan is returned. The mappings already given are never changed. A field that already has an issue of the same kind does not get a second one.

- **Input**: Field Def Enum, Raw Table, `MappingPlan`, the `MappingContext` that produced the Plan, plus `ValidationConfig` and the `RankingConfig` used to build the Context.
- **Output**: the `MappingPlan` with issues added. As long as `is_resolved` is False, nothing is executed.

```python
class ValidationConfig(BaseModel):
    review_threshold: float = 0.7          # FieldSpec.review_threshold can override
    allow_column_reuse: bool = False       # whether one source column may feed several fields; the prompt follows it too
    review_ties: bool = True               # tie check, see below
    review_rejected_columns: bool = True   # check for columns below the parse rate minimum, see below

    def review_threshold_for(self, spec: FieldSpec) -> float: ...   # the field's override wins
```

## Checks

In the order of the table. For each mapping, in turn: does a required field have a column; is the confidence high enough, and if not, stop checking it; is the column below the minimum, and if so, skip the tie check; is there a tie.

| Check | Issue added when it fails | Reads data |
| --- | --- | --- |
| Every `field_name` belongs to the Field Def Enum | `invalid_plan` | No |
| Every `source_column` is a real source column | `invalid_plan` | No |
| Each field appears in mappings at most once; a field missing from mappings must be the `field_name` of some issue | `invalid_plan` | No |
| No source column is used by two fields (skipped when `allow_column_reuse` is True) | `ambiguous`, with `field_name` None and the source column as candidate | No |
| A required field's `source_column` is not None | `no_candidate` | No |
| `confidence >= review_threshold` (the field's override wins) | `ambiguous`; the mapping stays for reference | No |
| The chosen column's parse rate is not below the field's `min_parse_rate`; and when a column with exactly the field's name was excluded for its parse rate, another column may not be used instead | `bad_values` | Yes |
| The chosen column is not tied with another candidate: same name tier (1 to 3) and same parse rate, and that other column is not taken by another field | `ambiguous`, listing the tied columns | No; reads the Mapping Context |
| The column mapped to the identifier field has no repeated non-null values | `duplicate_identifier`, with examples of the repeats | Yes |

The primary key check only adds an issue when the identifier's `on_duplicate=ERROR`. Other policies, and nulls in the primary key, are left to the Executor, which applies the field's failure policies. The primary key matters for locating every row afterward, so it is confirmed once before execution.

The below-minimum and tie checks exist to stop the agent's "confident wrong mappings"; the measured cases are in `09-decisions.md`:

- **Columns below the minimum.** `min_parse_rate` is the tolerance the schema author set, and the agent may not overrule it. Mapping a column where a quarter of the values fail to parse would quietly quarantine a quarter of the rows; switching to some other column that does parse would be a silent wrong mapping.
- **Ties.** When neither names nor values tell two columns apart, which one comes first does not reveal what it means either (the other column might be a ship date, or the date an item was added to the cart). Columns with name tier 4 (no name match at all) are not checked for ties: their names offered no evidence to begin with.

## Issue evidence

When the Plan has issues, the entry point, without executing anything, attaches evidence computed from the data to each issue according to its kind, so a person can decide without opening the source file. Code computes the evidence; the agent only writes the judgment.

| Issue kind | Evidence |
| --- | --- |
| ambiguous | Candidate Evidence of each column involved; pairwise column comparisons (comparing at most the first 4 columns); raw rows that show the difference (first the example rows from the comparisons, then rows spread evenly across the file, at most 8 rows) |
| no_candidate, bad_values | The evidence of every source column for this field, sorted by name tier and parse rate |
| duplicate_identifier | Each repeated value with its row numbers, plus the full raw values of those rows (at most 16 rows) |
| Others, or `field_name` is None | None |

```python
class IssueEvidence(BaseModel):
    columns: list[CandidateEvidence]
    comparisons: list[ColumnComparison]
    sample_columns: list[str]                  # _row_no + the source columns involved
    sample_rows: list[list[str | int | None]]
    duplicate_values: dict[str, list[int]]     # repeated value -> row numbers
```
