# Report

Render the `OnboardingResult` of one run as a Markdown report for people, and write the report and the Normalized Table to parameterized paths. This is part of the framework and does not depend on any business. The core flow (from reading the table to execution) never calls it; call it when a person needs to read the result.

```mermaid
flowchart LR
    result[OnboardingResult] --> render[Render]
    tpl[Jinja2 template] --> render
    render --> md[report.md]
    result --> tsv[Normalized Table .tsv]
    paths[ReportPaths] --> md
    paths --> tsv
```

## Template

- Rendered with Jinja2 (the same template tooling as the agent's prompts). The template ships with the framework, and a caller can pass in its own.
- Markdown tables in the report are produced by macros in the template, not by string concatenation in code.

## Report structure

The opening changes with the status, so a person sees first what most needs attention:

| Section | When it appears | Content |
| --- | --- | --- |
| Title and one-line verdict | Always | Such as "1 question needs your decision", "24 of 30 rows were loaded; 6 were set aside", or with only warnings "All 30 rows were loaded, with warnings"; below it, a small table: source file, model, agent run summary |
| What needs your decision | needs_review | One section per issue: a title by kind, the explanation, an evidence table, the one-sentence verdict of each column comparison, raw rows, repeated values, and what the data provider should change |
| What was set aside | partial, with quarantined rows | Findings that quarantined rows, and the quarantined raw rows |
| Why it failed | failed | ERROR-level Findings |
| Also noted | Any status, when there are Findings that quarantined no row | Cells set to null, warnings only, repeated column names, and so on. Principle 7: every change must be visible |
| How the columns were mapped | Always | Mapping table: field, source column, confidence, rationale |
| What code saw before the agent ran | Always (says "Not available." when there is no Mapping Context) | Field × source column evidence matrix (each cell `tier · parse rate`, parse rate as a percentage, the top candidate in bold, `—` for a column not on the shortlist), and a table centered on source columns |
| Result tables | When result tables were produced | Samples of the Mapped Table and Normalized Table |
| Agent run | When there was an agent run | Model, stop reason, turns, tokens, time, calls per tool |
| Appendix: Mapping Context JSON | When there is a Mapping Context | The full JSON sent to the agent, collapsed by default |

- Issue titles by kind: ambiguous "which column holds it?", no_candidate "no column holds it", bad_values "the values do not fit", duplicate_identifier "values repeat", invalid_plan "the plan is inconsistent", other "something else needs a decision".
- A table longer than 3 segments' worth of rows (10 rows per segment by default) shows a segment from the start, the middle, and the end, separated by a `...` row; otherwise every row is shown.
- Rates such as parse rate and null rate are shown as percentages; confidence with two decimals. In data cells, null shows as `*null*` and an empty string as `*empty*`, so the two can be told apart; empty values in other cells are left blank. Every cell escapes `|` and drops line breaks.
- The source file path and model ID come from the `OnboardingResult` itself (`source_path`, `agent_run.model_id`); the caller need not pass them.
- After rendering, blank lines are tidied (runs of blank lines collapse into one, and the text ends with exactly one newline), so the template can stay readable without fighting Jinja2's whitespace control.

## Data model

```python
class TableSample(BaseModel):
    header: list[str]
    segments: list[list[list[T.Any]]]  # 1 or 3 segments, in table order
    total_rows: int

    @property
    def shown_rows(self) -> int: ...

class ReportPaths(BaseModel):
    report: Path        # the Markdown report
    normalized: Path    # the Normalized Table, written only for success / partial
```

## Parameterized paths

- File names are format strings with `{stem}` (the source file name without its extension) and `{slug}`. Defaults: `{stem}-{slug}.report.md` and `{stem}-{slug}.tsv`.
- The slug defaults to `onboarded-<UTC timestamp>`, unique per second; the fixed prefix makes these generated files easy to git-ignore.
- The output directory defaults to the source file's directory and can be set.
- The Normalized Table is written as TSV, with null as an empty string. For needs_review or failed, only the report is written.
