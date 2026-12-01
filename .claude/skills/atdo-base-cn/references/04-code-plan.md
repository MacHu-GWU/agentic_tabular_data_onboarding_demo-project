# 代码规划

把 `02-implementation-design/` 和 `03-test-use-case/` 落到本 repo 的目录, 模块, 测试和依赖上. 包内通用约定 (api.py, 测试路径映射, run_cov_test, 覆盖率) 以 `pywf-oss-base` 为准, 这里只写本项目特有的部分.

## 目录

```text
agentic_tabular_data_onboarding_demo/
├── api.py                         # 顶层公共 API, 再导出 core 的主要名字
├── paths.py                       # 新增 use case 数据目录的路径
├── core/                          # 通用框架, 不依赖包内 core/ 以外的模块
│   ├── __init__.py
│   ├── api.py
│   ├── m01_parsers.py ... m10_report.py
│   └── templates/                  # Jinja2 模板: system_prompt.md.jinja, user_prompt.md.jinja (m08), onboarding_report.md.jinja (m10)
└── use_cases/
    └── distributor_sales/         # 03-test-use-case 的落地, 依赖 core
        ├── __init__.py
        ├── api.py
        ├── schema.py              # OrderFields
        ├── golden.py              # 每个 mock 文件的标答 (GoldenCase): 期望的源列, 应成为 issue 的字段, status, issue 类型, quarantine 行数, finding 数; plan() 给出标答 Plan
        └── data/01-clean.tsv ... data/08-large-threshold-edge.tsv
tests/
├── core/test_core_m01_parsers.py ... test_core_m09_onboard.py, all.py
└── use_cases/distributor_sales/test_use_cases_distributor_sales_*.py, all.py
tests_int/                         # 调用真实模型的端到端测试, 不进 CI
tests_manual/onboard_file.py       # 手动跑一个文件, 输出报告和 Normalized Table (fire + rich)
```

模板自带的 `example_module_1.py`, `example_package_1/` 及其测试和 api 导出, 在第一批真实代码落地时删除.

## 模块

| 模块 | 设计文档 | 主要名字 | 依赖 |
| --- | --- | --- | --- |
| `m01_parsers` | `02-value-parser.md` | `ParseResult`, `BaseParser`, `StrParser`, `IntParser`, `FloatParser`, `BoolParser`, `DateParser`, `DatetimeParser`, `EnumParser`, `AnyParser` | 无 |
| `m02_field_spec` | `03-field-spec.md` | `Policy`, `FieldSpec`, `FieldDefEnumError`, `check_field_def_enum`, `iter_field_specs`, `tokenize_name`, `compact_name` | m01 |
| `m03_read_table` | `04-raw-table-and-workspace.md` | `ROW_NO_COLUMN`, `FileFormat`, `RawTable`, `detect_file_format`, `read_table` | 无 |
| `m04_workspace` | `04-raw-table-and-workspace.md` | `TABLE_NAME`, `SqlResult`, `Workspace` | m03 |
| `m05_candidates` | `05-candidate-ranking.md` | `RankingConfig`, `CandidateEvidence`, `FieldContext`, `ColumnProfile`, `MappingContext`, `ComparisonExample`, `ColumnComparison`, `compare_columns`, `match_name`, `compute_evidence`, `rank_candidates`, `profile_column`, `build_mapping_context` | m01, m02, m03 |
| `m06_mapping_plan` | `06-mapping-agent.md` (输出模型, 运行统计), `07-plan-validation.md` | `IssueKind`, `ColumnMapping`, `IssueEvidence`, `MappingIssue`, `MappingPlan`, `ToolUsage`, `AgentRun`, `MappingOutcome`, `ValidationConfig`, `validate_plan`, `attach_issue_evidence` | m02, m03, m05 |
| `m07_executor` | `08-executor-and-result.md` | `Severity`, `FindingKind`, `Status`, `Finding`, `OnboardingResult`, `renamed_column_findings`, `execute`, `needs_review_result` | m01, m02, m03, m05, m06 |
| `m08_agent` | `06-mapping-agent.md` | `OnboardingSession` (工具), `TEMPLATES_DIR`, `DEFAULT_SYSTEM_PROMPT_TEMPLATE`, `DEFAULT_USER_PROMPT_TEMPLATE`, `tidy_markdown`, `render_template`, `docstring_paragraph`, `describe_model`, `AgentConfig`, `tool_summary`, `agent_run_from_metrics`, `model_id_of`, `FieldDecision`, `AgentAnswer`, `plan_from_answer`, `build_system_prompt`, `build_user_prompt`, `build_agent`, `plan_from_result`, `no_plan_returned`, `run_mapping_agent` | m02, m03, m04, m05, m06 |
| `m10_report` | `10-report.md` | `TableSample`, `ReportPaths`, `sample_table`, `default_slug`, `make_report_paths`, `markdown_cell`, `markdown_text`, `render_report`, `write_report` | m07, m08 (模板工具) |
| `m09_onboard` | `01-overview.md` | `MappingStep`, `OnboardingConfig`, `agent_mapping_step`, `onboard` (给 `model` 或 `mapping_step` 二选一) | 全部 |

```mermaid
flowchart LR
    m01 --> m02
    m03 --> m04
    m01 & m02 & m03 --> m05
    m02 & m03 & m05 --> m06
    m01 & m02 & m03 & m05 & m06 --> m07
    m02 & m03 & m04 & m05 & m06 --> m08
    m05 & m07 & m08 --> m09
```

带 `pl.DataFrame` 字段的 Pydantic model (`RawTable`, `OnboardingResult`) 需要 `arbitrary_types_allowed`.

## 依赖

| 包 | 约束 | 用途 |
| --- | --- | --- |
| `pydantic` | `>=2.14.4,<3.0.0` | 全部数据模型 |
| `polars` | `>=2.2.0,<3.0.0` | Raw Table 和三张结果表 |
| `fastexcel` | `>=0.21.0,<0.22.0` | polars 读 Excel 的引擎 |
| `strands-agents` | `>=1.68.0,<2.0.0` | Mapping Agent |
| `jinja2` | `>=3.1.6,<4.0.0` | 提示词和报告模板 |

以上都放 `dependencies`. 另外:

- test extra: `xlsxwriter>=3.3.5,<4.0.0` (测试里生成 .xlsx).
- dev extra: `rich`, `fire` (tests_manual 脚本). 版本为 2026-11-30 时 PyPI 最新版, 都支持 Python 3.11+.

## 测试策略

只有 LLM 那一步不确定, 其余全部用标答做确定性测试:

- **m01 到 m07**: 普通单元测试, 每个模块 100% 覆盖.
- **m05 对 5 个 mock 文件**: 断言标答中每个字段的期望源列出现在候选集里, 且名字等级符合标答 (如 `02-renamed.tsv` 的 `Total ($)` 是 amount 的 tier 1).
- **m06 和 m07 对 5 个 mock 文件**: 把 `golden.py` 里的标答 Plan 喂给校验和执行器, 断言 issue 类型, status, quarantine 行数, finding 数量. 这等于测试 "agent 答对时, 系统其余部分全对".
- **m08**: 工具方法和系统提示词渲染做单元测试, 不启动模型. 真正调用模型的只有 `run_mapping_agent` 和 `agent_mapping_step` 内部的 step 两个函数, 整体标 `# pragma: no cover` (只在真实外部服务上运行, 符合覆盖率规则). 构建 agent 和解析结果都可离线测试.
- **m09**: 注入一个直接返回标答 Plan 的替身代替 agent 那一步, 跑通全流程.
- **tests_int** (`tests_int/core/test_core_m09_onboard.py`, 运行: `.venv/bin/pytest tests_int -s`): 用真实模型跑 5 个 mock 文件, 按 `01-requirements/07-risks-and-evaluation.md` 的指标对比标答. 手动运行.
    - 模型提供方是 AWS Bedrock: `agentic_tabular_data_onboarding_demo/tests/bedrock.py` 的 `make_bedrock_model()` 构造 Strands 的 `BedrockModel`, tests_int 和 tests_manual 共用, 再注入 `onboard()`. `core` 本身不出现任何 Bedrock 相关代码.
    - 默认值 (都可用环境变量覆盖):

| 项 | 默认值 | 覆盖用的环境变量 |
| --- | --- | --- |
| AWS profile | `esc_app_dev_us_east_1` | `ATDO_AWS_PROFILE` |
| region | `us-east-1` | `ATDO_AWS_REGION` |
| 模型 | Amazon Nova 2 Lite, `us.amazon.nova-2-lite-v1:0` (跨区域 inference profile, 2026-11-30 在该账号中确认为 ACTIVE). 换模型的理由见 `02-implementation-design/09-decisions.md` | `ATDO_BEDROCK_MODEL_ID` |

    - 凭证只来自 profile, 不写进代码. profile 不存在或拿不到凭证时跳过 tests_int, 不报错.

## 实现顺序

每一步写完代码, 测试跑到 100%, 再进行下一步.

1. 依赖加进 `pyproject.toml`, `mise run inst`. 删模板示例代码.
2. m01, m02, `use_cases/distributor_sales/schema.py` (用自检验证 schema).
3. m03, m04, 生成 5 个 mock TSV.
4. m05 及其 mock 文件测试.
5. m06, m07, `golden.py` 及标答测试.
6. m08, m09, tests_int.

## tests_manual

`tests_manual/onboard_file.py` 用真实模型跑一个文件, 只做参数解析和打印; 报告的渲染和写文件都由 `core/m10_report` 完成 (设计见 `02-implementation-design/10-report.md`):

```bash
.venv/bin/python tests_manual/onboard_file.py --file agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/data/03-dirty-values.tsv
```

- `--file`: 绝对路径, 或相对 repo 根目录的路径. 可选 `--slug` (默认 `onboarded-<UTC 时间戳>`), `--output_dir` (默认源文件所在目录), `--model_id`, `--profile`, `--region`.
- 写出 `<stem>-<slug>.report.md`, success / partial 时再写出 `<stem>-<slug>.tsv` (Normalized Table), 然后用 rich 在终端打印报告.
- 默认 slug 的文件名都含 `-onboarded-`, 已被 `.gitignore` 忽略, 也不会被打进 wheel.
