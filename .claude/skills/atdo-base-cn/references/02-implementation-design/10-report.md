# 报告 (可选)

把一次 onboarding 的 `OnboardingResult` 渲染成给人看的 Markdown 报告, 并把报告和 Normalized Table 写到参数化的路径. 这是框架的一部分, 与任何业务无关, 但是**可选**的: 核心流程 (读表到执行) 不依赖它.

```mermaid
flowchart LR
    result[OnboardingResult] --> render[render_report]
    tpl[Jinja2 模板] --> render
    render --> md[report.md]
    result --> tsv[Normalized Table .tsv]
    paths[ReportPaths] --> md
    paths --> tsv
```

## 可选依赖

- 用 Jinja2 渲染, 但 Jinja2 只在真正渲染报告时才导入. 没装 Jinja2 时, 框架其余部分照常工作, 只有调用渲染时报错, 并提示安装 `report` extra.
- 模板随框架一起发布, 调用方也可以传入自己的模板. 报告里的 Markdown 表格也由模板里的宏生成, 不在代码里拼字符串.

## 报告结构

| 部分 | 内容 |
| --- | --- |
| 标题 | 源文件名, 路径, 模型 ID (给了才显示), status |
| 1. Mapping Context | 每个字段的候选列表格, 全部源列的画像表格, 发给 agent 的完整 JSON |
| 2. Mapping Plan | status, 映射表格, issues 表格, findings 表格, quarantine 行数 |
| 3. Mapped Table | 抽样 (见下), 未产出时写明原因 |
| 4. Normalized Table | 同上 |

- 表格超过 3 段的行数 (默认每段 10 行) 时, 取开头, 中间, 结尾各一段, 段之间用一行 `...` 分隔; 否则全部显示.
- 数据单元格中, null 显示为 `*null*`, 空字符串显示为 `*empty*`, 以区分两者; 其他单元格的空值留空. 所有单元格都转义 `|`, 去掉换行.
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
