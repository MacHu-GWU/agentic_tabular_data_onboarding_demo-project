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
│   ├── m01_parsers.py ... m09_onboard.py
└── use_cases/
    └── distributor_sales/         # 03-test-use-case 的落地, 依赖 core
        ├── __init__.py
        ├── api.py
        ├── schema.py              # OrderFields
        ├── golden.py              # 每个 mock 文件的标答: 期望的 MappingPlan, status, finding 数
        └── data/01-clean.tsv ... data/05-broken.tsv
tests/
├── core/test_core_m01_parsers.py ... test_core_m09_onboard.py, all.py
└── use_cases/distributor_sales/test_use_cases_distributor_sales_*.py, all.py
tests_int/                         # 调用真实模型的端到端测试, 不进 CI
```

模板自带的 `example_module_1.py`, `example_package_1/` 及其测试和 api 导出, 在第一批真实代码落地时删除.

## 模块

| 模块 | 设计文档 | 主要名字 | 依赖 |
| --- | --- | --- | --- |
| `m01_parsers` | `02-value-parser.md` | `ParseResult`, `BaseParser`, `StrParser`, `IntParser`, `FloatParser`, `BoolParser`, `DateParser`, `DatetimeParser`, `EnumParser`, `AnyParser` | 无 |
| `m02_field_spec` | `03-field-spec.md` | `Policy`, `FieldSpec`, `check_field_def_enum`, `tokenize_name`, `compact_name` | m01 |
| `m03_read_table` | `04-raw-table-and-workspace.md` | `RawTable`, `read_table` | 无 |
| `m04_workspace` | `04-raw-table-and-workspace.md` | `SqlResult`, `Workspace` | m03 |
| `m05_candidates` | `05-candidate-ranking.md` | `RankingConfig`, `CandidateEvidence`, `FieldContext`, `ColumnProfile`, `MappingContext`, `compute_evidence`, `build_mapping_context` | m01, m02, m03 |
| `m06_mapping_plan` | `06-mapping-agent.md` (输出模型), `07-plan-validation.md` | `ColumnMapping`, `MappingIssue`, `MappingPlan`, `ValidationConfig`, `validate_plan` | m02, m03 |
| `m07_executor` | `08-executor-and-result.md` | `Finding`, `OnboardingResult`, `execute` | m01, m02, m03, m06 |
| `m08_agent` | `06-mapping-agent.md` | `OnboardingSession` (工具), `build_system_prompt`, `run_mapping_agent` | m02, m03, m04, m05, m06 |
| `m09_onboard` | `01-overview.md` | `OnboardingConfig`, `onboard` | 全部 |

```mermaid
flowchart LR
    m01 --> m02
    m03 --> m04
    m01 & m02 & m03 --> m05
    m02 & m03 --> m06
    m01 & m02 & m03 & m06 --> m07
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

四者都放 `dependencies`. 版本为 2026-11-30 时 PyPI 最新版, 都支持 Python 3.11+.

## 测试策略

只有 LLM 那一步不确定, 其余全部用标答做确定性测试:

- **m01 到 m07**: 普通单元测试, 每个模块 100% 覆盖.
- **m05 对 5 个 mock 文件**: 断言标答中每个字段的期望源列出现在候选集里, 且名字等级符合标答 (如 `02-renamed.tsv` 的 `Total ($)` 是 amount 的 tier 1).
- **m06 和 m07 对 5 个 mock 文件**: 把 `golden.py` 里的标答 Plan 喂给校验和执行器, 断言 issue 类型, status, quarantine 行数, finding 数量. 这等于测试 "agent 答对时, 系统其余部分全对".
- **m08**: 工具方法和系统提示词渲染做单元测试, 不启动模型. 真正调用模型的那一行标 `# pragma: no cover` (只在真实外部服务上运行, 符合覆盖率规则).
- **m09**: 注入一个直接返回标答 Plan 的替身代替 agent 那一步, 跑通全流程.
- **tests_int**: 用真实模型跑 5 个 mock 文件, 按 `01-requirements/07-risks-and-evaluation.md` 的指标对比标答. 手动运行.
    - 模型提供方是 AWS Bedrock: 测试里构造 Strands 的 `BedrockModel` 并注入, `core` 本身不出现任何 Bedrock 相关代码.
    - 默认值 (都可用环境变量覆盖):

| 项 | 默认值 | 覆盖用的环境变量 |
| --- | --- | --- |
| AWS profile | `esc_app_dev_us_east_1` | `ATDO_AWS_PROFILE` |
| region | `us-east-1` | `ATDO_AWS_REGION` |
| 模型 | Claude Haiku 4.5, `us.anthropic.claude-haiku-4-5-20251001-v1:0` (跨区域 inference profile, 2026-11-30 在该账号中确认为 ACTIVE) | `ATDO_BEDROCK_MODEL_ID` |

    - 凭证只来自 profile, 不写进代码. profile 不存在或拿不到凭证时跳过 tests_int, 不报错.

## 实现顺序

每一步写完代码, 测试跑到 100%, 再进行下一步.

1. 依赖加进 `pyproject.toml`, `mise run inst`. 删模板示例代码.
2. m01, m02, `use_cases/distributor_sales/schema.py` (用自检验证 schema).
3. m03, m04, 生成 5 个 mock TSV.
4. m05 及其 mock 文件测试.
5. m06, m07, `golden.py` 及标答测试.
6. m08, m09, tests_int.
