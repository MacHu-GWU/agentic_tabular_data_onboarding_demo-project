# Code Plan

How `02-implementation-design/` and `03-use-cases/` land in this repo's directories, modules, tests, and dependencies. It describes only what exists now. General package conventions (api.py, test path mapping, run_cov_test, coverage) follow `pywf-oss-base`; this page covers only what is specific to this project.

## Layout

```text
agentic_tabular_data_onboarding_demo/
├── api.py                         # top-level public API: the api modules of core and of each use case
├── core/                          # the general framework; imports nothing in the package outside core/
│   ├── api.py                     # every name a use case needs; the framework's internal helpers are not exported
│   ├── m01_parsers.py ... m13_evaluation.py
│   └── templates/                 # system_prompt.md.jinja, user_prompt.md.jinja (m10), onboarding_report.md.jinja (m12)
├── use_cases/
│   └── distributor_sales/         # the example use case; depends only on core/api.py
│       ├── api.py
│       ├── schema.py              # OrderFields
│       ├── config.py              # ONBOARDING_CONFIG
│       ├── golden.py              # DATA_DIR, GOLDEN_CASES, get_golden_case
│       └── data/                  # 01-clean.tsv ... 08-large-threshold-edge.tsv
└── tests/                         # test helpers, excluded from coverage
    ├── fixtures.py                # synthetic schemas, tables, and Plans for the core unit tests
    └── bedrock.py                 # make_bedrock_model, shared by tests_int and tests_manual
tests/
├── core/test_core_m01_parsers.py ... test_core_m13_evaluation.py, all.py
└── use_cases/distributor_sales/test_use_cases_distributor_sales_{api,schema,config,golden}.py, all.py
tests_int/use_cases/distributor_sales/  # evaluation with a real model, not in CI
tests_manual/onboard_file.py       # run one file by hand, write the report and Normalized Table (fire + rich)
```

## Modules

The numbers are the dependency order: a module only depends on modules before it. The first paragraph of each module's docstring says what it does; then `Entry point:` names the class or function to start reading from, and `Design:` points to its design document.

| Module | Design doc | Entry point | Other main names | Depends on |
| --- | --- | --- | --- | --- |
| `m01_parsers` | `02-value-parser.md` | `BaseParser`, `AnyParser` | `ParseResult`, the seven parsers, `contains_token_run` | none |
| `m02_field_spec` | `03-field-spec.md` | `FieldSpec`, `check_field_def_enum` | `Policy`, `FieldDefEnumError`, `iter_field_specs`, `tokenize_name`, `compact_name` | m01 |
| `m03_read_table` | `04-raw-table-and-workspace.md` | `read_table` | `ROW_NO_COLUMN`, `FileFormat`, `RawTable`, `detect_file_format` | none |
| `m04_workspace` | `04-raw-table-and-workspace.md` | `Workspace` | `TABLE_NAME`, `SqlResult`, `quote_identifier` | m03 |
| `m05_candidates` | `05-candidate-ranking.md` | `build_mapping_context` | `RankingConfig`, `CandidateEvidence`, `FieldContext`, `ColumnProfile`, `MappingContext`, `ColumnComparison`, `compare_columns`, `compute_evidence`, `match_name`, `rank_candidates`, `profile_column` | m01, m02, m03 |
| `m06_mapping_plan` | `06-mapping-agent.md`, `07-plan-validation.md` | `MappingPlan` | `IssueKind`, `IssueEvidence`, `ColumnMapping`, `MappingIssue`, `ToolUsage`, `AgentRun`, `MappingOutcome` | m05 |
| `m07_plan_validation` | `07-plan-validation.md` | `validate_plan`, `attach_issue_evidence` | `ValidationConfig` | m02, m03, m05, m06 |
| `m08_executor` | `08-executor-and-result.md` | `execute` | `REASON_COLUMN`, `Finding`, `OnboardingResult`, `needs_review_result`, `renamed_column_findings` | m01, m02, m03, m05, m06 |
| `m09_templating` | `06-mapping-agent.md`, `10-report.md` | `render_template` | `TEMPLATES_DIR`, `tidy_markdown`, `docstring_paragraph`, `describe_model` | none |
| `m10_agent` | `06-mapping-agent.md` | `run_mapping_agent` | `AgentConfig`, `DecisionIssueKind`, `FieldDecision`, `AgentAnswer`, `OnboardingSession`, `build_agent`, `build_system_prompt`, `build_user_prompt`, `plan_from_answer`, `plan_from_result`, `agent_run_from_metrics` | m02 to m07, m09 |
| `m11_onboard` | `01-overview.md` | `onboard` | `MappingStep`, `OnboardingConfig`, `agent_mapping_step`, `fixed_plan_step` | m02 to m08, m10 |
| `m12_report` | `10-report.md` | `write_report` | `render_report`, `make_report_paths`, `ReportPaths`, `TableSample`, `sample_table` | m08, m09 |
| `m13_evaluation` | `../01-requirements/07-risks-and-evaluation.md`, `03-use-cases/00-new-use-case-runbook.md` | `GoldenCase`, `score_case`, `summarize_scores` | `get_golden_case`, `CaseScore`, `EvaluationSummary` | m02, m06, m08 |

The `Design:` line of every module docstring currently points to the Chinese edition, `atdo-base-cn/references/...`. The relative paths under `references/` are the same in both editions.

```mermaid
flowchart LR
    m01 --> m02
    m03 --> m04
    m01 & m02 & m03 --> m05
    m05 --> m06
    m02 & m03 & m05 & m06 --> m07
    m01 & m02 & m03 & m05 & m06 --> m08
    m02 & m03 & m04 & m05 & m06 & m07 & m09 --> m10
    m02 & m03 & m04 & m05 & m06 & m07 & m08 & m10 --> m11
    m08 & m09 --> m12
    m02 & m06 & m08 --> m13
```

Interface conventions:

- One argument order everywhere: Field Def Enum, Raw Table (or file path), Plan, Context. Every config is a keyword argument whose name says its type (`ranking_config`, `validation_config`, `agent_config`, `onboarding_config`).
- A field's threshold overrides are resolved only through `RankingConfig.min_parse_rate_for` / `fuzzy_threshold_for` and `ValidationConfig.review_threshold_for`, never checked separately where they are used.
- Pydantic models with a `pl.DataFrame` field (`RawTable`, `OnboardingResult`) need `arbitrary_types_allowed`.
- Models an LLM reads (the `MappingContext` family, `ColumnComparison`, `SqlResult`, `FieldDecision`, `AgentAnswer`) use `Field(description=...)`; other models use `#:` comments.
- `onboard(field_def_enum, path, *, model=..., mapping_step=..., onboarding_config=..., file_format=..., extra_tools=...)` takes exactly one of `model` and `mapping_step`; `extra_tools` only go with `model`.

## Dependencies

| Package | Constraint | Used for |
| --- | --- | --- |
| `pydantic` | `>=2.14.4,<3.0.0` | All data models |
| `polars` | `>=2.2.0,<3.0.0` | The Raw Table and the three result tables |
| `fastexcel` | `>=0.21.0,<0.22.0` | The engine polars uses to read Excel |
| `strands-agents` | `>=1.68.0,<2.0.0` | The Mapping Agent |
| `jinja2` | `>=3.1.6,<4.0.0` | Prompt and report templates |

All of the above are in `dependencies`. In addition:

- test extra: `xlsxwriter` (to write .xlsx files in tests).
- dev extra: `rich`, `fire` (for the tests_manual script).

## Test strategy

Only the LLM step is nondeterministic; everything else is tested with fixed inputs:

- **Core unit tests** (`tests/core/`): use only the synthetic schemas in `agentic_tabular_data_onboarding_demo/tests/fixtures.py` and small tables written to `tmp_path`, and depend on no use case, so changing a use case's data never breaks a core test. Each module is 100% covered.
- **m10**: tool methods, prompt rendering, agent building, and result parsing are all tested offline. Only `run_mapping_agent` and the step inside `agent_mapping_step` really call a model; they are marked `# pragma: no cover` and covered by tests_int.
- **m11**: runs the whole flow with `fixed_plan_step` in place of the agent.
- **Use case tests** (`tests/use_cases/<name>/`): use the real mock files and Golden Cases, and through `onboard(..., mapping_step=fixed_plan_step(...))` test ranking, end-to-end results, scenarios (wrong answers caught by plan validation), and reports. Together this tests "when the agent is right, the rest of the system is right; when the agent is wrong, validation stops it".
- **tests_int** (`tests_int/use_cases/<name>/`, run with `.venv/bin/pytest tests_int -s`): runs every Golden Case with a real model, uses `score_case` to assert no silent errors and the right status, and prints the metrics from `summarize_scores` at the end. Run by hand, not in CI.
    - The model provider is AWS Bedrock: `make_bedrock_model()` builds a Strands `BedrockModel`, which is then injected into `onboard()`. `core` itself contains no Bedrock code at all.
    - Defaults (each can be overridden by an environment variable); why the model was changed is in `02-implementation-design/09-decisions.md`:

| Item | Default | Environment variable |
| --- | --- | --- |
| AWS profile | `esc_app_dev_us_east_1` | `ATDO_AWS_PROFILE` |
| region | `us-east-1` | `ATDO_AWS_REGION` |
| model | Amazon Nova 2 Lite, `us.amazon.nova-2-lite-v1:0` (cross-region inference profile) | `ATDO_BEDROCK_MODEL_ID` |

- Credentials come only from the profile and never appear in code. When the profile does not exist or yields no credentials, tests_int is skipped instead of failing.

## tests_manual

`tests_manual/onboard_file.py` runs one `distributor_sales` file with a real model. It only parses arguments and prints; rendering and writing files are done by `m12_report`:

```bash
.venv/bin/python tests_manual/onboard_file.py --file agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/data/03-dirty-values.tsv
```

- `--file`: an absolute path, or a path relative to the repo root. Optional: `--slug` (default `onboarded-<UTC timestamp>`), `--output_dir` (default the source file's directory), `--model_id`, `--profile`, `--region`.
- Writes `<stem>-<slug>.report.md`, plus `<stem>-<slug>.tsv` (the Normalized Table) for success / partial, then prints the report in the terminal with rich.
- With the default slug, every file name contains `-onboarded-`, so `.gitignore` ignores them and they are never packed into the wheel. Use case tests skip them when listing `data/`.
