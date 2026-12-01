# 报告

把一次 onboarding 的 `OnboardingResult` 渲染成给人看的 Markdown 报告, 并把报告和 Normalized Table 写到参数化的路径. 这是框架的一部分, 与任何业务无关. 核心流程 (读表到执行) 不调用它, 需要给人看时再调用.

```mermaid
flowchart LR
    result[OnboardingResult] --> render[渲染]
    tpl[Jinja2 模板] --> render
    render --> md[report.md]
    result --> tsv[Normalized Table .tsv]
    paths[ReportPaths] --> md
    paths --> tsv
```

## 模板

- 用 Jinja2 渲染 (和 agent 提示词共用同一套模板工具). 模板随框架一起发布, 调用方也可以传入自己的模板.
- 报告里的 Markdown 表格由模板里的宏生成, 不在代码里拼字符串.

## 报告结构

开头随 status 变化, 让人先看到最需要处理的东西:

| 部分 | 出现条件 | 内容 |
| --- | --- | --- |
| 标题和一句话结论 | 总是 | 如 "1 question needs your decision", "24 of 30 rows were loaded; 6 were set aside", 只有 warning 时 "All 30 rows were loaded, with warnings"; 下面一张小表: 源文件, 模型, agent 运行摘要 |
| What needs your decision | needs_review | 每个 issue 一节: 问题标题 (按类型), 说明, 证据表, 列比较的一句话结论, 原始行, 重复值, 给数据提供方的修改建议 |
| What was set aside | partial 且有行被隔离 | 隔离了行的 Finding, 被隔离的原始行 |
| Why it failed | failed | ERROR 级的 Finding |
| Also noted | 有不隔离行的 Finding 时, 任何 status | 置空, 只警告, 重复列名等 Finding. 原则 7: 每个改动都要看得见 |
| How the columns were mapped | 总是 | 映射表: 字段, 源列, 置信度, 依据 |
| What code saw before the agent ran | 总是 (没有 Mapping Context 时写 "Not available.") | 字段 × 源列证据矩阵 (每格 `tier · parse rate`, 解析率用百分比, 首选候选加粗, 不在名单里写 `—`), 以源列为中心的表 |
| Result tables | 产出了结果表时 | Mapped Table 和 Normalized Table 的抽样 |
| Agent run | 有 agent 运行时 | 模型, 停止原因, 轮数, token, 耗时, 每个工具的调用次数 |
| Appendix: Mapping Context JSON | 有 Mapping Context 时 | 发给 agent 的完整 JSON, 默认折叠 |

- issue 标题按类型: ambiguous "which column holds it?", no_candidate "no column holds it", bad_values "the values do not fit", duplicate_identifier "values repeat", invalid_plan "the plan is inconsistent", other "something else needs a decision".
- 表格超过 3 段的行数 (默认每段 10 行) 时, 取开头, 中间, 结尾各一段, 段之间用一行 `...` 分隔; 否则全部显示.
- 解析率, 空值率等比例一律显示为百分比, 置信度显示为两位小数. 数据单元格中, null 显示为 `*null*`, 空字符串显示为 `*empty*`, 以区分两者; 其他单元格的空值留空. 所有单元格都转义 `|`, 去掉换行.
- 源文件路径和模型 ID 从 `OnboardingResult` 本身取 (`source_path`, `agent_run.model_id`), 调用方不用再传.
- 渲染后统一整理空行 (连续空行合并为一个, 结尾恰好一个换行), 让模板可以保持易读, 不必和 Jinja2 的空白控制较劲.

## 数据模型

```python
class TableSample(BaseModel):
    header: list[str]
    segments: list[list[list[T.Any]]]  # 1 段或 3 段, 按表内顺序
    total_rows: int

    @property
    def shown_rows(self) -> int: ...

class ReportPaths(BaseModel):
    report: Path        # Markdown 报告
    normalized: Path    # Normalized Table, 仅 success / partial 时写出
```

## 路径参数化

- 文件名是带 `{stem}` (源文件名去掉后缀) 和 `{slug}` 的格式串. 默认 `{stem}-{slug}.report.md` 和 `{stem}-{slug}.tsv`.
- slug 默认 `onboarded-<UTC 时间戳>`, 每秒唯一; 固定前缀让这些生成文件容易被 git 忽略.
- 输出目录默认是源文件所在目录, 可以指定.
- Normalized Table 写成 TSV, null 写成空字符串. needs_review 或 failed 时只写报告.
