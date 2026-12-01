---
name: atdo-base-cn
description: "atdo (Agentic Tabular Data Onboarding) 系列 skill 的共享知识库: 需求, 术语, 设计原则, Target Schema, 输出契约, 以及各处理阶段的 Pydantic 数据模型和行为设计. 在本 repo 里设计, 实现, 测试或讨论 agentic data onboarding 方案时先加载它, 或者不确定该用哪个 atdo-*-cn skill 时加载它."
---

atdo 是 Agentic Tabular Data Onboarding 的缩写. 本 repo (`agentic_tabular_data_onboarding_demo`) 实现一个 demo: 把 "基本靠谱但有小毛病" 的表格文件转换成符合预定义 schema 的干净 Polars DataFrame, 并给出 Mapping Plan, quarantine 和 findings; 拿不准时给出让人修正数据的报告. 核心原则: **LLM 负责判断, 确定性代码负责执行.**

本 skill 只存放整个 atdo 系列共享的知识, 不绑定任何单一动作.

## References

两个目录, 编号越小越稳定, 越是后面文件的依赖. 只回答某一个问题时, 只读覆盖它的那个文件.

### `references/01-requirements/`: 确定的, 不太会变的要求

- `01-problem-and-scope.md`: 要解决什么问题, 输入输出, 对源数据的假设, 不在范围内的事.
- `02-glossary.md`: 全部术语及命名理由. 遇到不认识的名词先查这里.
- `03-principles.md`: 十条设计原则. 任何改动都不能违反.
- `04-target-schema.md`: 一个字段的声明必须能表达什么, 以及失败策略的语义.
- `05-data-lifecycle.md`: 数据的四种形态 Raw, Mapped, Normalized, Typed Table, 各自的含义和相互关系.
- `06-output-contract.md`: status 的含义, Plan, 结果表, quarantine, Finding, 报告必须满足的条件.
- `07-risks-and-evaluation.md`: 主要风险, 评测指标, 如何合成评测数据.
- `08-related-work.md`: 业内相关工作和链接.

### `references/02-implementation-design/`: 各阶段的数据模型和行为

只写 Pydantic 数据模型和文字描述的行为, 不涉及代码放在哪个目录或模块.

- `01-overview.md`: 流程图, 每个阶段的输入输出, 文档顺序. 先读它.
- `02-value-parser.md`: `ParseResult`, 各类可配置的值解析器, 每种类型的规范字符串格式.
- `03-field-spec.md`: `Policy`, `FieldSpec` 每个属性的含义和使用方, Field Def Enum, 自检规则, 列名归一化.
- `04-raw-table-and-workspace.md`: 全字符串读表, 只读 SQLite 工作区.
- `05-candidate-ranking.md`: 证据, 名字等级, 过滤排序, Column Profile, `MappingContext`.
- `06-mapping-agent.md`: 依赖注入和 agent 工厂, 探索工具, 提示词模板及其变量, agent 输出与 `MappingPlan`.
- `07-plan-validation.md`: 对 agent 输出的确定性校验.
- `08-executor-and-result.md`: 执行顺序, status 判定, `Finding`, `OnboardingResult`.
- `09-decisions.md`: 决策记录, 第一版不做的事. 改设计前先读.
- `10-report.md`: Markdown 报告: 字段 × 源列证据矩阵, 报告结构, 表格抽样, 输出路径参数化.

### `references/03-test-use-case/`: demo 和测试共用的模拟业务

- `01-scenario.md`: 经销商月度销售回报场景, 外部用户为什么上传, 影响 schema 的业务规则.
- `02-target-schema.md`: 5 个字段的完整 FieldSpec 声明和设计意图. 写业务 schema 代码时照抄.
- `03-mock-files.md`: 5 个 mock TSV 的生成约定, 列, 注入的问题, 标答. 生成 TSV 和写测试断言时读.

### `references/04-code-plan.md`: 设计落到本 repo

目录结构, `core/m01..m09` 每个模块对应哪份设计文档和导出哪些名字, 依赖及版本约束, 测试策略, 实现顺序. 写任何代码之前读.

## 本 repo 的实现约定

- 核心代码放在 `agentic_tabular_data_onboarding_demo/core/`, 文件按 `m01_xxx.py`, `m02_xxx.py` ... 编号, 编号体现依赖顺序: 后面的模块只能依赖前面的模块. `core/` 不依赖本包 `core/` 以外的模块.
- 数据模型统一用 Pydantic. Strands Agents 的 model 由调用方注入.
- 字段文档: 会被 LLM 读到的 Pydantic model (agent 的输入 JSON, 结构化输出) 用 `Field(description=...)` 和 class docstring, 它们会被生成进提示词; 其他 model 用行尾 `#:` 注释. 规则见 `pywf-oss-base` 的 `09-code-style.md` 第 7 节.
- 测试用的 use case 和 3-5 个 mock TSV 文件全部由 AI 生成, 字段尽可能少, 每个文件模拟一类脏数据.
- 除 `.claude/skills/atdo-*-cn/` 下的 skill 文件用中文外, 代码, 注释, docstring, 文档, `pyproject.toml` 一律用英文.
- 通用的代码风格, 测试, 文档约定来自 `pywf-oss-base` skill, 本系列不重复.

## Invokers

暂无. 新增 invoker 时在这里列出它, 以及它要读的 base 文件.
