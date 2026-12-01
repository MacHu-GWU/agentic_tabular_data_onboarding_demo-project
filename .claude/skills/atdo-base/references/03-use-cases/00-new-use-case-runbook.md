# New Use Case Runbook

Follow these steps to bring a new kind of business data onto the framework and prove that it works. Every step uses `distributor_sales` as the example: its docs are in `distributor_sales/`, its code in `agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/`, its tests in `tests/use_cases/distributor_sales/` and `tests_int/use_cases/distributor_sales/`. Below, `<name>` is the snake_case name of the new use case.

Principle 9 is the premise of this runbook: business knowledge goes only into the Target Schema and the config, with no change to `core/` or to the prompt templates. If a step turns out to need a change to `core/`, stop first and record the decision the way `../02-implementation-design/09-decisions.md` does.

```mermaid
flowchart LR
    fit[1 Fit check] --> doc[2 Scenario doc]
    doc --> schema[3-5 Schema and config]
    schema --> data[6 Mock data]
    data --> golden[7 Golden Cases]
    golden --> unit[8 Unit tests]
    unit --> int[9 Real-model evaluation]
    int --> review[10 Review reports]
    review -->|agent gets it wrong| fix[11 Fix]
    fix --> int
```

## 1. Fit check

Confirm each item. If any one fails, the use case does not fit as is (see `../01-requirements/01-problem-and-scope.md`):

- One file per run, with the header on the first row.
- Each target field comes from one column of the source file, with no splitting or merging of columns.
- No join with another table is needed.

## 2. Write the scenario doc

In `03-use-cases/<name>/01-scenario.md`, write down: who uploads, why they upload, what a wrong mapping would cost, and the business rules that shape the schema (which field is the primary key, how dates are read, which values count as valid). The cost decides how strict the thresholds and failure policies should be; the rules decide how the parsers are configured.

## 3. Create the directories

```text
agentic_tabular_data_onboarding_demo/use_cases/<name>/
├── __init__.py      # one sentence about the use case
├── api.py           # re-exports the Field Def Enum, ONBOARDING_CONFIG, DATA_DIR, GOLDEN_CASES, get_golden_case
├── schema.py        # Field Def Enum
├── config.py        # ONBOARDING_CONFIG
├── golden.py        # DATA_DIR, GOLDEN_CASES, get_golden_case
└── data/            # mock files, 01-xxx.tsv ...
```

- Import framework names only from `core/api.py`, never from `core/mNN_*.py`.
- Add one line to the package's top-level `api.py`: `from .use_cases.<name> import api as <name>`.
- The package-data of `pyproject.toml` already includes `use_cases/*/data/*.tsv`, and `.gitignore` already ignores `*-onboarded-*`; neither needs a change.
- The test directory follows the pywf mapping rule: `tests/use_cases/<name>/test_use_cases_<name>_<module>.py` plus an `all.py`. Use `pywf-oss-add-module`, or copy the tests of `distributor_sales`.

## 4. Write the Field Def Enum (`schema.py`)

One `FieldSpec` per field; what each attribute means is in `../02-implementation-design/03-field-spec.md`. Answer these for each field:

- **Identity**: `field_name` (snake_case, equal to the member name), `display_name`.
- **Parser and its tolerance**: pick the type. Date formats are listed by priority, and that order is the ruling on ambiguities like `03/04/2026`. For an enum, `value_map` holds spellings of the whole value, and `keyword_map` holds keywords found inside phrases. Start by accepting only spellings that are certainly valid; it is better for bad values to fail.
- **Presence**: `required`, `is_nullable`, `is_distinct`; exactly one `is_identifier`, with its three required settings written out.
- **Name hints**: `candidate_columns` lists full column names seen in real files (the field name and display name count as tier 1 automatically, so do not repeat them); `keywords` lists words that make a column name suspect. Two fields' tier 1 names must not collide.
- **Failure policies**: by default, parse failures and empty cells quarantine the row, and repeats raise an error. Loosen only where the business can accept it, such as setting an unrecognized `status` to null.
- **Threshold overrides**: raise `review_threshold` for fields where a wrong mapping is especially costly (such as 0.85 for `amount`); lower `min_parse_rate` for fields with especially dirty values.

End the file with a call to `check_field_def_enum(...)`, so the schema checks itself on import.

## 5. Field descriptions and config (`config.py`)

- **`description`** is the only business explanation the agent reads when deciding. Write three things: what the field is; which columns it is easily confused with (unit price, amount including tax, customer number); how to tell them apart. Leave out failure policies and thresholds; they do not affect "which column is this field".
- **Facts across fields** (such as "the order date is never later than the ship date") belong to no single field. Put them in `AgentConfig.cross_field_notes` of `ONBOARDING_CONFIG`. The prompt asks the agent to verify them with tools before relying on them.
- **Global thresholds and switches** (`RankingConfig`, `ValidationConfig`) usually stay at their defaults. Turn on `allow_column_reuse` only when, in this business, one column really can feed several fields.

Every `onboard` call passes `onboarding_config=ONBOARDING_CONFIG`, tests included.

## 6. Design the mock data

Conventions (example in `distributor_sales/03-mock-files.md`):

- Generated by AI and committed to the repo, never generated at random during tests. UTF-8, header on the first row, all data fictional.
- Values must look real: amounts consistent with quantities, dates in a sensible order, distractor columns with realistic ID formats.
- Injected problem rows do not overlap, so the expected number of quarantined rows is exact.
- Small files of 20 to 30 rows, plus 100-row files (to test problems outside the sample window, exact ratios near the parse rate minimum, and that cost does not grow with rows). Generate the large files with a one-off script and a fixed seed.

Coverage matrix: cover at least these 8 kinds, one file each.

| Kind | What it tests | Expected status |
| --- | --- | --- |
| Clean | Baseline, right in one turn | success |
| Renamed | Synonyms, abbreviations, column order, distractor columns | success |
| Dirty values | Each failure policy triggered once | partial |
| Ambiguous | Two columns that neither names nor values can tell apart | needs_review |
| Broken | A missing required column, repeated primary keys | needs_review |
| Large and clean | Cost baseline | success |
| Sparse errors | Every problem outside the sample window, parse rate still above the minimum | partial |
| Threshold edge | The right column's parse rate just below the minimum, leaving only a decoy column | needs_review |

In `03-use-cases/<name>/03-mock-files.md`, write what each file injects and what it tests. Do not put concrete numbers in the doc; `golden.py` is the source of truth.

## 7. Write the Golden Cases (`golden.py`)

One `GoldenCase` (provided by the framework, see `core/api.py`) per mock file:

- `path`: `DATA_DIR / "01-xxx.tsv"`, with `DATA_DIR = Path(__file__).absolute().parent / "data"`.
- `sources`: field -> source column for every field a correct agent would map; `None` for an optional field with no column.
- `issue_fields`: field -> the columns its issue names, for every field that should go to a person. Each field is in either `sources` or `issue_fields`.
- `issue_kinds`: by default `ambiguous` when columns are named and `no_candidate` when none are; write any other kind (such as `bad_values`) here.
- `expected_status`, `expected_issue_kinds` (after plan validation, sorted), `expected_quarantine`, `expected_warnings`, `expected_infos`.

How to work out the expected values by hand: follow the execution order (parse failures, empty non-nullable cells, repeats) and count rows kind by kind; a row already quarantined takes no part in later checks. Each (field, kind of failure) gives one Finding. Quarantining rows and warning only are warnings; setting null and repeated column names are info. If you cannot get it right, write the test first and let it fail, read the actual result, and fill it in only once every row makes sense.

`get_golden_case(filename)` wraps the framework's `get_golden_case(GOLDEN_CASES, filename)`.

## 8. Unit tests (no model)

Copy `tests/use_cases/distributor_sales/`:

- **`_schema` tests**: the self-check passes; one assertion for each tolerated spelling and each rejected one. Every enum spelling that appears in the mock files must be tested.
- **`_config` tests**: the cross-field facts appear in the system prompt.
- **`_golden` tests**, all running the full flow through `onboard(..., mapping_step=fixed_plan_step(plan), onboarding_config=ONBOARDING_CONFIG)`:
    - The Golden Cases cover every file under `data/` (skipping `-onboarded-` outputs) and every field.
    - Candidate ranking: each expected source column ranks first; for a field that should become ambiguous, the columns tied at the top name tier are exactly the golden ones; a `bad_values` column is not on the shortlist.
    - The golden Plan end to end: status, issue kinds, number of quarantined rows, and number of Findings all match the golden case, and `score_case` gives a perfect score with no silent errors.
    - Scenario tests: for the ambiguous and threshold-edge files, replace one field of the golden answer with a wrong answer the agent might give, and assert that plan validation turns it into an issue.
    - Reports: at least one per status, asserting the key lines.

`mise run cov` requires 100% coverage.

## 9. Real-model evaluation (`tests_int`)

Copy `tests_int/use_cases/distributor_sales/`: for each Golden Case, run `onboard` with a real model, score it with `score_case`, assert there are no silent errors and the status is right, and finish by printing the metrics of `../01-requirements/07-risks-and-evaluation.md` with `summarize_scores`.

```bash
.venv/bin/pytest tests_int/use_cases/<name> -s
```

- The model and credentials come from `agentic_tabular_data_onboarding_demo/tests/bedrock.py` and can be overridden with the environment variables `ATDO_AWS_PROFILE`, `ATDO_AWS_REGION`, `ATDO_BEDROCK_MODEL_ID`. Without credentials the tests skip themselves.
- The LLM is not deterministic: run at least 3 times. One pass does not prove stability; treat a file that fails now and then as a real problem.
- Watch the silent error rate (must be 0) and the review rate (too high means the agent is too cautious, or the schema's name hints are not enough).

## 10. Run by hand and review the reports

`tests_manual/onboard_file.py` runs one file with a real model and writes the report and the Normalized Table. It currently uses the schema and config of `distributor_sales`; for a new use case, change those two imports.

```bash
.venv/bin/python tests_manual/onboard_file.py --file <path-to-file>
```

Check the report item by item:

- The one-line verdict and the status are what you expect.
- Under needs_review, the evidence for each question is enough for someone who never opens the source file to decide, and the suggested fix is actionable.
- Under partial, the quarantined rows and their reasons match the injected problems one to one, and "Also noted" lists every value set to null.
- In the evidence matrix, the expected source column is in bold (ranked first).
- The turns and tokens of the agent run: a clean file should take about one turn, and cost should not grow with the number of rows.

## 11. When the agent gets it wrong

Try these in order, and stop at the first one that works:

1. **Schema**: add name hints, sharpen the description (which columns are easily confused, how to tell them apart), tighten or loosen the parser.
2. **Config**: add cross-field facts, adjust the field's threshold overrides.
3. **Deterministic rules**: if the agent makes the same kind of mistake again and again and the prompt cannot stop it (as with ties and below-minimum columns), add a plan validation check. That changes `core/`, so record the decision and the experimental evidence in `../02-implementation-design/09-decisions.md`.

Never change the prompt templates for a single use case (principle 9). After each fix, go back to step 9 and run the evaluation again.

## 12. Definition of done

- Three scenario docs: `01-scenario.md`, `02-target-schema.md`, `03-mock-files.md`.
- Golden Cases cover every mock file, unit tests cover 100%, `mise run lint` passes.
- `tests_int` runs 3 times in a row with no silent errors and every status right.
- The index in `SKILL.md` lists the new use case's docs.
