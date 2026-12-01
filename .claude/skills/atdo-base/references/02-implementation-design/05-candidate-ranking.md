# Candidate Ranking and Mapping Context

A fully deterministic step: for every field x, find and rank the candidate columns among the source columns Y; for every source column y, build a profile and samples; pack it all into a `MappingContext` for the agent.

```mermaid
flowchart LR
    pairs["every (x, y)"] --> ev[Compute Candidate Evidence]
    ev --> filter{"parse_rate high enough<br/>and y not all empty?"}
    filter -->|no| drop[Excluded]
    filter -->|yes| sort["Sort by (name_tier, name_score, parse_rate, distinct_rate)"]
    sort --> top[Keep the top N per x]
    top --> ctx[MappingContext]
    prof[Column Profile of every y] --> ctx
```

## Evidence

For each (x, y), parse every value of y with x's parser:

- `parse_rate`: the share of non-null values that parse. 0 when y is entirely empty.
- `null_rate`: the share of all rows that are null (by the null rules of x's parser).
- `distinct_rate`: the share of distinct values among non-null values. Only computed when x `is_distinct`, otherwise None.
- `failed_examples`: up to 5 raw values that failed to parse, without repeats.

## Name tiers

Source column names and name hints are both normalized by the rules in `03-field-spec.md`.

| `name_tier` | Condition | `name_score` |
| --- | --- | --- |
| 1 | y's compact form equals the compact form of a tier 1 name (`field_name`, `display_name`, `candidate_columns`) | 1.0 |
| 2 | A keyword's tokens form a contiguous run within y's tokens | 1.0 |
| 3 | The highest similarity between y's compact form and the compact forms of the tier 1 names is >= `fuzzy_threshold` | That similarity |
| 4 | None of the above | 0.0 |

Keywords match by token, not by substring, so that `id` does not hit `paid`. Similarity is the ratio of the standard library's `difflib.SequenceMatcher`.

## Filtering and sorting

1. Exclude every y with `parse_rate < min_parse_rate`, and every y that is entirely empty. What remains is x's candidate set.
2. Sort by `name_tier` ascending, `name_score` descending, `parse_rate` descending. For a distinct field, `distinct_rate` descending is the last key, so that a unique column (such as a primary key) comes first when no name matches. Remaining ties keep the source column order.
3. Keep the first `max_candidates`. The candidate set may be empty.

A `StrParser` field parses almost any column, so its value evidence barely discriminates. It relies mostly on name tiers and the agent's judgment.

## Column Profile

Computed once per y, independent of x (the same column can appear among the candidates of several fields and is referenced by name):

- `null_count`, counted with the default null spellings. `distinct_count`. `top_values`: the 5 most frequent non-null values with their counts.
- `samples`: every row when there are no more than `sample_size` rows. Otherwise `sample_size` rows, at most 2 of them null and the rest non-null, padded with nulls when there are not enough non-null values. The random seed is derived from the global seed and the column name, so samples are reproducible. Results are sorted by row number.

## Data model

`min_parse_rate` and `fuzzy_threshold` are global defaults; when a field's FieldSpec sets the same attribute to something other than None, the field's value wins. Every place that uses them (ranking, exploration tools, plan validation, issue evidence) gets a field's effective value through `RankingConfig` instead of deciding on its own. The other parameters are global only.

```python
class RankingConfig(BaseModel):
    min_parse_rate: float = 0.8            # FieldSpec can override
    fuzzy_threshold: float = 0.75          # FieldSpec can override
    max_candidates: int = 5
    sample_size: int = 20
    random_seed: int = 42

    def min_parse_rate_for(self, spec: FieldSpec) -> float: ...   # the field's override wins
    def fuzzy_threshold_for(self, spec: FieldSpec) -> float: ...

class CandidateEvidence(BaseModel):
    column: str
    name_tier: int
    name_score: float
    parse_rate: float
    null_rate: float
    distinct_rate: float | None
    failed_examples: list[str]

class FieldContext(BaseModel):
    field_name: str
    candidates: list[CandidateEvidence]    # sorted, may be empty

class ColumnProfile(BaseModel):
    column: str
    null_count: int
    distinct_count: int
    top_values: list[tuple[str, int]]
    samples: list[str | None]

class MappingContext(BaseModel):
    n_rows: int
    fields: list[FieldContext]             # in Field Def Enum order
    columns: list[ColumnProfile]           # every source column, not only candidates
```

## Column comparison

Parse two source columns with the same field's parser and compare them row by row. Both an agent tool (`06`) and the issue evidence (`07`) use it. It lives on this page because, like Candidate Evidence, it is a deterministic measurement of source columns.

```python
class ColumnComparison(BaseModel):
    column_a: str
    column_b: str
    field_name: str
    value_kind: str            # the parser's kind; int, float, date, datetime are ordered
    compared_rows: int         # rows where both sides parse and are non-null
    not_comparable: int
    counts: dict[str, int]     # ordered: a_less_than_b, a_equal_b, a_greater_than_b; unordered: a_equal_b, a_differs_from_b
    examples: dict[str, list[ComparisonExample]]   # up to 3 rows (row_no, a, b) per outcome

    def summary(self) -> str: ...  # one sentence for people: earlier / later for dates, smaller / larger for numbers
```

## How field descriptions are written

The agent reads the `MappingContext` model tree (as well as `ColumnComparison` and `SqlResult`), so every field carries a description for the agent in `Field(description=...)`, and the class docstring gives the overall picture. The "What you receive" section of the system prompt is generated from these descriptions (`06`), so code and prompt can never tell two different stories. Any count in a description either comes from a constant ("up to five" matches the at most 5 failed examples) or is left out (the number of samples depends on `sample_size`, so the description names no number).
