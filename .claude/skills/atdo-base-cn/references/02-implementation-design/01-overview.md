# 实现总览

本目录描述实现层面的设计: 处理分几个阶段, 每个阶段的输入输出是什么 Pydantic model, 行为用文字说明. 不涉及代码放在哪个目录或模块, 不写函数名, 也不写业务逻辑代码. 需求和原则见 `../01-requirements/`, 落到代码的对照见 `../04-code-plan.md`.

## 流程

```mermaid
flowchart TD
    file[源文件] --> read[读表]
    schema[Target Schema<br/>Field Def Enum] --> check[Schema 自检]
    read --> raw[Raw Table<br/>全字符串]
    raw --> ws[Workspace<br/>只读 SQL]
    raw --> rank[候选列排序]
    check --> rank
    rank --> ctx[Mapping Context]
    ctx --> step[Mapping Step<br/>默认是 Mapping Agent]
    ws -. 探索工具 .-> step
    step --> plan[Mapping Plan]
    plan --> validate[Plan 校验]
    validate -->|有 issue| evidence[附加问题证据]
    evidence --> review[needs_review]
    validate -->|无 issue| exec[Executor]
    exec --> result[Onboarding Result]
    review --> result
    result -. 可选 .-> report[Markdown 报告]
    review -. 人修正源文件后重新上传 .-> file
```

## 阶段契约

| 阶段 | 输入 | 输出 | 含 LLM | 文档 |
| --- | --- | --- | --- | --- |
| Schema 自检 | Field Def Enum | 通过或报错 | 否 | `03-field-spec.md` |
| 读表 | 文件路径 | Raw Table | 否 | `04-raw-table-and-workspace.md` |
| 建 Workspace | Raw Table | 只读 SQL 连接 | 否 | `04-raw-table-and-workspace.md` |
| 候选列排序 | Field Def Enum, Raw Table, `RankingConfig` | `MappingContext` | 否 | `05-candidate-ranking.md` |
| Mapping Step | Onboarding Session, `MappingContext` | `MappingPlan`, 或带 `AgentRun` 的 `MappingOutcome` | 默认的 Mapping Agent 调用 | `06-mapping-agent.md` |
| Plan 校验 | Field Def Enum, Raw Table, `MappingPlan`, `MappingContext`, `ValidationConfig`, `RankingConfig` | 补充了 issue 的 `MappingPlan` | 否 | `07-plan-validation.md` |
| 附加问题证据 | Field Def Enum, Raw Table, 有 issue 的 `MappingPlan` | 每个 issue 带 `IssueEvidence` 的 `MappingPlan` | 否 | `07-plan-validation.md` |
| 执行 | Field Def Enum, Raw Table, 无 issue 的 `MappingPlan` | `OnboardingResult` | 否 | `08-executor-and-result.md` |
| 报告 (可选) | `OnboardingResult`, 输出路径 | Markdown 报告, Normalized Table TSV | 否 | `10-report.md` |

只有 Mapping Agent 调用 LLM. 其余阶段都可以脱离模型单独测试; Mapping Step 换成返回固定 Plan 的替身, 整个流程也能离线跑通.

所有阶段的参数按同一个顺序: Field Def Enum, Raw Table (或文件), Plan, 其余配置作为关键字参数.

## 设计中的术语

需求层面的术语见 `../01-requirements/02-glossary.md`. 下面这些只在实现设计中出现.

| 术语 | 含义 |
| --- | --- |
| Field Def Enum | Target Schema 在代码中的写法: 一个 `enum.Enum`, 成员名是字段名, 成员值是 `FieldSpec`. 见 `03` |
| Onboarding Session | 一次处理中持有 Field Def Enum, Raw Table, Workspace 和排序配置的对象. agent 的工具是它的方法. 见 `06` |
| Mapping Step | 决定 Plan 的那一步: 输入 Onboarding Session 和 Mapping Context, 返回 Plan. 默认由 Mapping Agent 实现, 测试时换成返回固定 Plan 的替身 (Fixed Plan Step). 见 `06` |
| Mapping Outcome | Mapping Step 的返回值: Plan, 以及有 agent 时的 Agent Run. 见 `06` |
| Column Comparison | 两个源列用同一个字段的 parser 解析后逐行比较的结果. agent 的工具和问题证据都用它. 见 `05` |
| Ranking / Validation / Agent Config | 候选列排序, Plan 校验, Mapping Agent 三个阶段各自的全局设置. 前两个的阈值可被 Field Spec 覆盖, 由配置负责解析覆盖值 |
| Onboarding Config | 上面三个配置的组合, 一次处理的全部设置. 一个业务场景通常定义一份 |

## 文档顺序

编号越小越底层: 值解析器 (`02`) 不依赖任何东西; Field Spec (`03`) 依赖值解析器; 之后各阶段按流程顺序排列. 设计决策和实测记录集中在 `09-decisions.md`. 可选的报告在 `10-report.md`, 核心流程不依赖它. 评测的设计见 `../01-requirements/07-risks-and-evaluation.md` 和 `../03-use-cases/00-new-use-case-runbook.md`.
