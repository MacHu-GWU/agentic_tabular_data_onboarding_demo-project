# 新业务场景 Runbook

在本框架上接入一种新的业务数据, 并证明它可靠, 按下面的步骤做. 每一步都以 `distributor_sales` 为范例: 文档在 `distributor_sales/`, 代码在 `agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/`, 测试在 `tests/use_cases/distributor_sales/` 和 `tests_int/use_cases/distributor_sales/`. 下文用 `<name>` 表示新场景的 snake_case 名字.

原则 9 是这份 runbook 的前提: 业务知识只写在 Target Schema 和配置里, 不改 `core/`, 不改提示词模板. 如果某一步发现非改 `core/` 不可, 先停下来, 按 `../02-implementation-design/09-decisions.md` 的方式记录这个决定.

```mermaid
flowchart LR
    fit[1 适用性检查] --> doc[2 场景文档]
    doc --> schema[3-5 Schema 和配置]
    schema --> data[6 Mock 数据]
    data --> golden[7 Golden Case]
    golden --> unit[8 单元测试]
    unit --> int[9 真实模型评测]
    int --> review[10 审阅报告]
    review -->|agent 出错| fix[11 修正]
    fix --> int
```

## 1. 适用性检查

逐条确认, 有一条不满足就不适合直接接入 (见 `../01-requirements/01-problem-and-scope.md`):

- 一次处理一个文件, 第一行是表头.
- 每个目标字段来自源文件的一列, 不需要拆列或合并列.
- 不需要和别的表 join.

## 2. 写场景文档

在 `03-use-cases/<name>/01-scenario.md` 写清楚: 谁上传, 为什么上传, 映射错了会造成什么后果, 以及影响 schema 设计的业务规则 (哪个字段是主键, 日期按什么顺序解读, 哪些值算有效). 后果决定了阈值和失败策略该多严, 规则决定了 parser 怎么配.

## 3. 建目录

```text
agentic_tabular_data_onboarding_demo/use_cases/<name>/
├── __init__.py      # 一句话说明这个场景
├── api.py           # 再导出 Field Def Enum, ONBOARDING_CONFIG, DATA_DIR, GOLDEN_CASES, get_golden_case
├── schema.py        # Field Def Enum
├── config.py        # ONBOARDING_CONFIG
├── golden.py        # DATA_DIR, GOLDEN_CASES, get_golden_case
└── data/            # mock 文件, 01-xxx.tsv ...
```

- 只从 `core/api.py` 导入框架的名字, 不导入 `core/mNN_*.py`.
- 在包的顶层 `api.py` 加一行 `from .use_cases.<name> import api as <name>`.
- `pyproject.toml` 的 package-data 已经包含 `use_cases/*/data/*.tsv`, `.gitignore` 已经忽略 `*-onboarded-*`, 不用改.
- 测试目录按 pywf 的映射规则: `tests/use_cases/<name>/test_use_cases_<name>_<module>.py` 加 `all.py`. 用 `pywf-oss-add-module` 或照抄 `distributor_sales` 的测试.

## 4. 写 Field Def Enum (`schema.py`)

每个字段一个 `FieldSpec`, 属性含义见 `../02-implementation-design/03-field-spec.md`. 逐个字段回答:

- **身份**: `field_name` (snake_case, 等于成员名), `display_name`.
- **parser 和它的容忍度**: 选类型; 日期的格式列表按优先级排, 顺序就是对 `03/04/2026` 这类歧义的裁决; 枚举的 `value_map` 写整个值的写法, `keyword_map` 写短语里的关键词. 一开始只接受确定合法的写法, 宁可让坏值失败.
- **存在性**: `required`, `is_nullable`, `is_distinct`; 恰好一个 `is_identifier`, 并显式写出它要求的三条.
- **名字线索**: `candidate_columns` 写真实文件中见过的完整列名 (字段名和显示名自动算 tier 1, 不用重复); `keywords` 写出现在列名里就可疑的词. 两个字段的 tier 1 名字不能撞.
- **失败策略**: 默认解析失败和空值隔离整行, 重复报错. 只在业务能接受时放宽, 比如 `status` 的无法识别值置空.
- **阈值覆盖**: 映射错了代价特别大的字段调高 `review_threshold` (如 `amount` 的 0.85); 脏值特别多的字段调低 `min_parse_rate`.

文件末尾调用 `check_field_def_enum(...)`, 导入时就自检.

## 5. 字段描述和配置 (`config.py`)

- **`description`** 是 agent 判断时读的唯一业务说明. 写三件事: 这个字段是什么; 容易和哪些列混淆 (单价, 含税金额, 客户编号); 怎么区分. 不写失败策略和阈值, 它们不影响 "哪一列是这个字段".
- **跨字段事实** (如 "订单日期不晚于发货日期") 不属于任何一个字段, 写进 `ONBOARDING_CONFIG` 的 `AgentConfig.cross_field_notes`. 提示词会要求 agent 先用工具验证再使用.
- **全局阈值和开关** (`RankingConfig`, `ValidationConfig`) 一般保持默认. 只有业务上一列确实可以给多个字段时才开 `allow_column_reuse`.

所有 `onboard` 调用都传 `onboarding_config=ONBOARDING_CONFIG`, 包括测试.

## 6. 设计 Mock 数据

生成约定 (范例见 `distributor_sales/03-mock-files.md`):

- AI 生成, 固定入库, 不在测试时随机生成. UTF-8, 表头在第一行, 数据全部虚构.
- 值要像真的: 金额和数量的关系, 日期的先后, 干扰列的编号格式.
- 注入的问题行互不重叠, 期望的隔离行数才是确定的.
- 20 到 30 行的小文件, 加上 100 行的大文件 (测样本窗口外的问题, 解析率门槛的精确比例, 成本不随行数增长). 大文件用固定种子的一次性脚本生成.

覆盖矩阵: 至少覆盖下面 8 类, 每类一个文件.

| 类型 | 考什么 | 期望 status |
| --- | --- | --- |
| 干净 | 基准, 一轮答对 | success |
| 改名 | 同义词, 缩写, 列序, 干扰列 | success |
| 脏值 | 每种失败策略都触发一次 | partial |
| 歧义 | 两列名字和值都区分不了 | needs_review |
| 残缺 | 缺 required 列, 主键重复 | needs_review |
| 大而干净 | 成本基准 | success |
| 稀疏错误 | 问题都在样本窗口外, 解析率仍高于门槛 | partial |
| 门槛边缘 | 正确的列解析率略低于门槛, 只剩一个诱饵列 | needs_review |

在 `03-use-cases/<name>/03-mock-files.md` 写每个文件注入了什么, 考什么. 具体数字不写在文档里, 以 `golden.py` 为准.

## 7. 写 Golden Case (`golden.py`)

每个 mock 文件一个 `GoldenCase` (框架提供, 见 `core/api.py`):

- `path`: `DATA_DIR / "01-xxx.tsv"`, `DATA_DIR = Path(__file__).absolute().parent / "data"`.
- `sources`: 正确的 agent 会映射的字段 -> 源列; optional 字段没有列时写 `None`.
- `issue_fields`: 应当交给人的字段 -> issue 涉及的列. 每个字段要么在 `sources`, 要么在 `issue_fields`.
- `issue_kinds`: 默认有列时是 `ambiguous`, 没列时是 `no_candidate`; 其他类型 (如 `bad_values`) 在这里写.
- `expected_status`, `expected_issue_kinds` (Plan 校验之后, 排好序), `expected_quarantine`, `expected_warnings`, `expected_infos`.

手算期望值的方法: 按执行顺序 (解析失败, 非空字段遇空, 重复) 逐类数行, 已被隔离的行不再参与后面的检查; 每个 (字段, 失败类型) 一条 Finding; 隔离整行和只警告是 warning, 置空和重复列名是 info. 算不清时先写测试让它失败, 读实际结果, 确认每一行都说得通再填.

`get_golden_case(filename)` 用框架的 `get_golden_case(GOLDEN_CASES, filename)` 包一层.

## 8. 单元测试 (不调用模型)

照抄 `tests/use_cases/distributor_sales/`:

- **`_schema` 测试**: 自检通过; 每个容忍的写法和每个拒绝的写法各一条断言, mock 文件里出现的每种枚举写法都要测到.
- **`_config` 测试**: 跨字段事实出现在系统提示词里.
- **`_golden` 测试**, 都通过 `onboard(..., mapping_step=fixed_plan_step(plan), onboarding_config=ONBOARDING_CONFIG)` 跑完整流程:
    - Golden Case 覆盖了 `data/` 下每个文件 (跳过 `-onboarded-` 输出) 和每个字段.
    - 候选列排序: 每个期望源列排第一; 应成为 ambiguous 的字段, 最高名字等级上打平的正是标答里的列; `bad_values` 的列不在候选名单里.
    - 标答 Plan 端到端: status, issue 类型, 隔离行数, Finding 数都等于标答, 且 `score_case` 给出全对, 没有静默错误.
    - 场景测试: 对歧义和门槛边缘文件, 把标答里的一个字段换成 agent 可能给的错误答案, 断言 Plan 校验把它转成了 issue.
    - 报告: 每种 status 至少一份, 断言关键的几行.

`mise run cov` 要求 100% 覆盖.

## 9. 真实模型评测 (`tests_int`)

照抄 `tests_int/use_cases/distributor_sales/`: 对每个 Golden Case 用真实模型跑 `onboard`, 用 `score_case` 打分, 断言没有静默错误且 status 正确, 最后用 `summarize_scores` 打印 `../01-requirements/07-risks-and-evaluation.md` 的指标.

```bash
.venv/bin/pytest tests_int/use_cases/<name> -s
```

- 模型和凭证来自 `agentic_tabular_data_onboarding_demo/tests/bedrock.py`, 可用环境变量 `ATDO_AWS_PROFILE`, `ATDO_AWS_REGION`, `ATDO_BEDROCK_MODEL_ID` 覆盖. 凭证不可用时自动跳过.
- LLM 不是确定的: 至少跑 3 次. 一次通过不代表稳定; 偶尔失败的文件要当成真实问题处理.
- 关注 silent error rate (必须为 0) 和 review rate (太高说明 agent 过于保守, 或 schema 的名字线索不够).

## 10. 手动运行并审阅报告

`tests_manual/onboard_file.py` 用真实模型跑一个文件, 写出报告和 Normalized Table. 它目前用 `distributor_sales` 的 schema 和配置, 新场景改这两处导入即可.

```bash
.venv/bin/python tests_manual/onboard_file.py --file <path-to-file>
```

逐项看报告:

- 开头一句话结论和 status 符合预期.
- needs_review 时, 每个问题的证据够不够一个不看源文件的人做决定; 修改建议是否可执行.
- partial 时, 被隔离的行和原因与注入的问题一一对应; "Also noted" 列出了每一个被置空的值.
- 证据矩阵里, 期望的源列是否加粗 (排第一).
- Agent run 的轮数和 token: 干净文件应当一轮左右; 成本不应随行数增长.

## 11. agent 出错时怎么修

按这个顺序尝试, 前一步能解决就不走下一步:

1. **Schema**: 补名字线索, 把描述写清楚 (容易混淆的列, 区分方法), 收紧或放宽 parser.
2. **配置**: 加跨字段事实, 调整字段的阈值覆盖.
3. **确定性规则**: 如果是一类 agent 反复犯, 提示词约束不住的错误 (像平局和低于门槛), 加一条 Plan 校验. 这会改 `core/`, 必须在 `../02-implementation-design/09-decisions.md` 记录决定和实测证据.

不要为单个场景改提示词模板 (原则 9). 每次修正后回到第 9 步重跑评测.

## 12. 完成标准

- 场景文档三份: `01-scenario.md`, `02-target-schema.md`, `03-mock-files.md`.
- Golden Case 覆盖每个 mock 文件, 单元测试 100% 覆盖, `mise run lint` 通过.
- `tests_int` 连续 3 次没有静默错误, status 全部正确.
- `SKILL.md` 的索引列出新场景的文档.
