# 实现总览

本目录描述实现层面的设计: 处理分几个阶段, 每个阶段的输入输出是什么 Pydantic model, 行为用文字说明. 不涉及代码放在哪个目录或模块, 也不写业务逻辑代码. 需求和原则见 `../01-requirements/`.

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
    ctx --> agent[Mapping Agent]
    ws -. 探索工具 .-> agent
    agent --> plan[Mapping Plan]
    plan --> validate[Plan 校验]
    validate -->|有 issue| review[needs_review<br/>给人看的报告]
    validate -->|无 issue| exec[Executor]
    exec --> result[Onboarding Result]
    review --> result
    review -. 人修正源文件后重新上传 .-> file
```

## 阶段契约

| 阶段 | 输入 | 输出 | 含 LLM | 文档 |
| --- | --- | --- | --- | --- |
| Schema 自检 | Field Def Enum | 通过或报错 | 否 | `03-field-spec.md` |
| 读表 | 文件路径 | Raw Table | 否 | `04-raw-table-and-workspace.md` |
| 建 Workspace | Raw Table | 只读 SQL 连接 | 否 | `04-raw-table-and-workspace.md` |
| 候选列排序 | Raw Table, Field Def Enum | `MappingContext` | 否 | `05-candidate-ranking.md` |
| Mapping Agent | `MappingContext`, Workspace, Field Def Enum, 注入的 model | `MappingPlan` | 是 | `06-mapping-agent.md` |
| Plan 校验 | `MappingPlan`, Field Def Enum, 源列名 | 补充了 issue 的 `MappingPlan` | 否 | `07-plan-validation.md` |
| 执行 | Raw Table, `MappingPlan`, Field Def Enum | `OnboardingResult` | 否 | `08-executor-and-result.md` |
| 报告 (可选) | `OnboardingResult`, 输出路径 | Markdown 报告, Normalized Table TSV | 否 | `10-report.md` |

只有 Mapping Agent 一个阶段调用 LLM. 其余阶段都可以脱离模型单独测试.

## 文档顺序

编号越小越底层: 值解析器 (`02`) 不依赖任何东西; Field Spec (`03`) 依赖值解析器; 之后各阶段按流程顺序排列. 设计决策集中在 `09-decisions.md`. 可选的报告在 `10-report.md`, 核心流程不依赖它.
