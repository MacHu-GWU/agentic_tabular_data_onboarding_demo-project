# 代码方案

把 `02-implementation-design/` 和 `03-use-cases/` 落到本 repo 的目录, 模块, 测试和依赖上. 只描述现状; 包内通用约定 (api.py, 测试路径映射, run_cov_test, 覆盖率) 以 `pywf-oss-base` 为准, 这里只写本项目特有的部分.

## 目录

```text
agentic_tabular_data_onboarding_demo/
├── api.py                         # 顶层公共 API: core 和各业务场景的 api 模块
├── core/                          # 通用框架, 不依赖包内 core/ 以外的模块
│   ├── api.py                     # 业务场景需要的全部名字; 框架内部的辅助函数不导出
│   ├── m01_parsers.py ... m13_evaluation.py
│   └── templates/                 # system_prompt.md.jinja, user_prompt.md.jinja (m10), onboarding_report.md.jinja (m12)
├── use_cases/
│   └── distributor_sales/         # 范例业务场景, 只依赖 core/api.py
│       ├── api.py
│       ├── schema.py              # OrderFields
│       ├── config.py              # ONBOARDING_CONFIG
│       ├── golden.py              # DATA_DIR, GOLDEN_CASES, get_golden_case
│       └── data/                  # 01-clean.tsv ... 08-large-threshold-edge.tsv
└── tests/                         # 测试辅助代码, 不计入覆盖率
    ├── fixtures.py                # core 单元测试用的合成 schema, 表和 Plan
    └── bedrock.py                 # make_bedrock_model, tests_int 和 tests_manual 共用
tests/
├── core/test_core_m01_parsers.py ... test_core_m13_evaluation.py, all.py
└── use_cases/distributor_sales/test_use_cases_distributor_sales_{api,schema,config,golden}.py, all.py
tests_int/use_cases/distributor_sales/  # 调用真实模型的评测, 不进 CI
tests_manual/onboard_file.py       # 手动跑一个文件, 输出报告和 Normalized Table (fire + rich)
```

## 模块

编号体现依赖顺序: 后面的模块只依赖前面的模块. 每个模块的 docstring 第一段说做什么, 然后用 `Entry point:` 指出读者该从哪个类或函数读起, 用 `Design:` 指向对应的设计文档.

| 模块 | 设计文档 | Entry point | 其他主要名字 | 依赖 |
| --- | --- | --- | --- | --- |
| `m01_parsers` | `02-value-parser.md` | `BaseParser`, `AnyParser` | `ParseResult`, 七种 parser, `contains_token_run` | 无 |
| `m02_field_spec` | `03-field-spec.md` | `FieldSpec`, `check_field_def_enum` | `Policy`, `FieldDefEnumError`, `iter_field_specs`, `tokenize_name`, `compact_name` | m01 |
| `m03_read_table` | `04-raw-table-and-workspace.md` | `read_table` | `ROW_NO_COLUMN`, `FileFormat`, `RawTable`, `detect_file_format` | 无 |
| `m04_workspace` | `04-raw-table-and-workspace.md` | `Workspace` | `TABLE_NAME`, `SqlResult`, `quote_identifier` | m03 |
| `m05_candidates` | `05-candidate-ranking.md` | `build_mapping_context` | `RankingConfig`, `CandidateEvidence`, `FieldContext`, `ColumnProfile`, `MappingContext`, `ColumnComparison`, `compare_columns`, `compute_evidence`, `match_name`, `rank_candidates`, `profile_column` | m01, m02, m03 |
| `m06_mapping_plan` | `06-mapping-agent.md`, `07-plan-validation.md` | `MappingPlan` | `IssueKind`, `IssueEvidence`, `ColumnMapping`, `MappingIssue`, `ToolUsage`, `AgentRun`, `MappingOutcome` | m05 |
| `m07_plan_validation` | `07-plan-validation.md` | `validate_plan`, `attach_issue_evidence` | `ValidationConfig` | m02, m03, m05, m06 |
| `m08_executor` | `08-executor-and-result.md` | `execute` | `REASON_COLUMN`, `Finding`, `OnboardingResult`, `needs_review_result`, `renamed_column_findings` | m01, m02, m03, m05, m06 |
| `m09_templating` | `06-mapping-agent.md`, `10-report.md` | `render_template` | `TEMPLATES_DIR`, `tidy_markdown`, `docstring_paragraph`, `describe_model` | 无 |
| `m10_agent` | `06-mapping-agent.md` | `run_mapping_agent` | `AgentConfig`, `DecisionIssueKind`, `FieldDecision`, `AgentAnswer`, `OnboardingSession`, `build_agent`, `build_system_prompt`, `build_user_prompt`, `plan_from_answer`, `plan_from_result`, `agent_run_from_metrics` | m02 到 m07, m09 |
| `m11_onboard` | `01-overview.md` | `onboard` | `MappingStep`, `OnboardingConfig`, `agent_mapping_step`, `fixed_plan_step` | m02 到 m08, m10 |
| `m12_report` | `10-report.md` | `write_report` | `render_report`, `make_report_paths`, `ReportPaths`, `TableSample`, `sample_table` | m08, m09 |
| `m13_evaluation` | `../01-requirements/07-risks-and-evaluation.md`, `03-use-cases/00-new-use-case-runbook.md` | `GoldenCase`, `score_case`, `summarize_scores` | `get_golden_case`, `CaseScore`, `EvaluationSummary` | m02, m06, m08 |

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

接口约定:

- 参数顺序统一: Field Def Enum, Raw Table (或文件路径), Plan, Context; 各种配置一律是关键字参数, 名字带类型 (`ranking_config`, `validation_config`, `agent_config`, `onboarding_config`).
- 字段的阈值覆盖只通过 `RankingConfig.min_parse_rate_for` / `fuzzy_threshold_for` 和 `ValidationConfig.review_threshold_for` 解析, 不在用到的地方各自判断.
- 带 `pl.DataFrame` 字段的 Pydantic model (`RawTable`, `OnboardingResult`) 需要 `arbitrary_types_allowed`.
- 会被 LLM 读到的 model (`MappingContext` 一族, `ColumnComparison`, `SqlResult`, `FieldDecision`, `AgentAnswer`) 用 `Field(description=...)`, 其他 model 用 `#:` 注释.

## 依赖

| 包 | 约束 | 用途 |
| --- | --- | --- |
| `pydantic` | `>=2.14.4,<3.0.0` | 全部数据模型 |
| `polars` | `>=2.2.0,<3.0.0` | Raw Table 和三张结果表 |
| `fastexcel` | `>=0.21.0,<0.22.0` | polars 读 Excel 的引擎 |
| `strands-agents` | `>=1.68.0,<2.0.0` | Mapping Agent |
| `jinja2` | `>=3.1.6,<4.0.0` | 提示词和报告模板 |

以上都放 `dependencies`. 另外:

- test extra: `xlsxwriter` (测试里生成 .xlsx).
- dev extra: `rich`, `fire` (tests_manual 脚本).

## 测试策略

只有 LLM 那一步不确定, 其余全部用确定的输入测试:

- **core 单元测试** (`tests/core/`): 只用 `agentic_tabular_data_onboarding_demo/tests/fixtures.py` 里的合成 schema 和 `tmp_path` 里写的小表, 不依赖任何业务场景, 所以改业务场景的数据不会让 core 的测试失败. 每个模块 100% 覆盖.
- **m10**: 工具方法, 提示词渲染, agent 构建和结果解析都离线测试. 真正调用模型的只有 `run_mapping_agent` 和 `agent_mapping_step` 内部的 step, 标 `# pragma: no cover`, 由 tests_int 覆盖.
- **m11**: 用 `fixed_plan_step` 代替 agent 跑通全流程.
- **业务场景测试** (`tests/use_cases/<name>/`): 用真实的 mock 文件和 Golden Case, 通过 `onboard(..., mapping_step=fixed_plan_step(...))` 测排序, 端到端结果, 场景 (错误答案被 Plan 校验拦下) 和报告. 这等于测试 "agent 答对时, 系统其余部分全对; agent 答错时, 校验能拦住".
- **tests_int** (`tests_int/use_cases/<name>/`, 运行: `.venv/bin/pytest tests_int -s`): 用真实模型跑每个 Golden Case, 用 `score_case` 断言没有静默错误且 status 正确, 结束时打印 `summarize_scores` 的指标. 手动运行, 不进 CI.
    - 模型提供方是 AWS Bedrock: `make_bedrock_model()` 构造 Strands 的 `BedrockModel`, 再注入 `onboard()`. `core` 本身不出现任何 Bedrock 相关代码.
    - 默认值 (都可用环境变量覆盖), 换模型的理由见 `02-implementation-design/09-decisions.md`:

| 项 | 默认值 | 覆盖用的环境变量 |
| --- | --- | --- |
| AWS profile | `esc_app_dev_us_east_1` | `ATDO_AWS_PROFILE` |
| region | `us-east-1` | `ATDO_AWS_REGION` |
| 模型 | Amazon Nova 2 Lite, `us.amazon.nova-2-lite-v1:0` (跨区域 inference profile) | `ATDO_BEDROCK_MODEL_ID` |

- 凭证只来自 profile, 不写进代码. profile 不存在或拿不到凭证时跳过 tests_int, 不报错.

## tests_manual

`tests_manual/onboard_file.py` 用真实模型跑一个 `distributor_sales` 的文件, 只做参数解析和打印; 渲染和写文件都由 `m12_report` 完成:

```bash
.venv/bin/python tests_manual/onboard_file.py --file agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/data/03-dirty-values.tsv
```

- `--file`: 绝对路径, 或相对 repo 根目录的路径. 可选 `--slug` (默认 `onboarded-<UTC 时间戳>`), `--output_dir` (默认源文件所在目录), `--model_id`, `--profile`, `--region`.
- 写出 `<stem>-<slug>.report.md`, success / partial 时再写出 `<stem>-<slug>.tsv` (Normalized Table), 然后用 rich 在终端打印报告.
- 默认 slug 的文件名都含 `-onboarded-`, 已被 `.gitignore` 忽略, 也不会被打进 wheel. 业务场景的测试在列 `data/` 时跳过它们.
