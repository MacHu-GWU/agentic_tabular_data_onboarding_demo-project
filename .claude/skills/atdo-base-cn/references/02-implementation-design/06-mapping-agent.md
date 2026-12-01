# Mapping Step 与 Mapping Agent

Mapping Step 决定 Plan: 输入 Onboarding Session 和 `MappingContext`, 返回 `MappingPlan`. 默认的实现是 Mapping Agent, 唯一调用 LLM 的阶段: 借助只读的探索工具, 为每个字段给出一条决策 (`AgentAnswer`), 再由确定性代码转换成 `MappingPlan`. 测试时换成直接返回固定 Plan 的替身, 其余流程不变.

```mermaid
sequenceDiagram
    participant Caller as 调用方
    participant Agent as Mapping Agent
    participant Tools as 探索工具
    Caller->>Agent: system prompt + MappingContext (JSON) + 注入的 model
    loop 按需
        Agent->>Tools: run_sql / get_column_values / probe_field / compare_columns
        Tools-->>Agent: 截断后的小结果
    end
    Agent-->>Caller: AgentAnswer (structured output)
    Caller->>Caller: 确定性转换 -> MappingPlan
```

## 依赖注入

- model 由调用方传入, agent 不写死模型 ID 和云厂商. 测试时可注入假 model.
- 工具是 Onboarding Session 的方法, Session 持有 Field Def Enum, Raw Table, Workspace 和 `RankingConfig`. 工具用 Strands Agents 的工具装饰器包装, Session 实例化后把绑定的方法交给 agent. 不把资源放进 agent state, 也不继承 Agent 类.
- 用 Strands Agents 的 structured output 让 agent 返回 `AgentAnswer`, 并限制最多轮数. agent 用完轮数仍未回答, 或模型输出超出 token 上限时, 生成一条 `other` issue, 结果停在 needs_review, 不抛异常.
- 有一个 agent 工厂, 参数是: Session, model, 以及关键字参数 `AgentConfig`, `ValidationConfig`, 额外工具. Field Def Enum 从 Session 取, 不重复传. 额外工具 (Strands tool) 追加在 Session 的工具之后, 也自动出现在提示词的工具列表里, 用来接入业务特有的检查.

## 工具

全部只读. agent 没有任何写数据的工具, 也没有提交 Plan 的工具: 它的最终回答就是 `AgentAnswer`.

| 工具 | 作用 | 返回 |
| --- | --- | --- |
| `run_sql(query, limit)` | 只读查询 `raw` 表. `limit` 默认 50, 上限 200 | `SqlResult` |
| `get_column_values(column, field_name, only_failed, limit)` | 看某列更多的原始值和行号; 给了 `field_name` 且 `only_failed` 时只看该字段 parser 解析失败的值. `limit` 默认 30, 上限 100 | 值列表, 总数, 是否截断 |
| `probe_field(column, field_name)` | 对任意 (x, y) 重算证据, 包括被过滤掉的组合 | `CandidateEvidence` |
| `compare_columns(column_a, column_b, field_name)` | 用字段的 parser 解析两列并逐行比较 (`05` 的 `ColumnComparison`): 有序类型统计 a 小于 / 等于 / 大于 b 的行数, 其他类型统计相等 / 不等; 每种结果附 3 个样例 | `ColumnComparison` |

工具返回值小而结构化, 主动截断; 参数非法 (列名不存在等) 时返回错误信息而不是抛异常.

## 提示词

系统提示词和用户消息都是 Jinja2 模板 (Markdown 文件), 随框架发布, 调用方可以换成自己的模板. 写成文件而不是 Python 字符串, 是因为它们要随变量变化, 而且 Markdown 文件更容易读和改.

**系统提示词** 依次包含:

- 任务说明.
- `What you receive`: **由 `MappingContext` model 自动生成**: class docstring 作为开头一段 (含两块数据怎么对照着读), 每个字段的 `description` 变成嵌套列表, 递归进入嵌套的 model. 改说明只改 model.
- `Tools`: 由实际交给 agent 的工具自动生成 (名字 + docstring 第一段), 所以注入的额外工具也会出现.
- `How to decide`: 名字是先验, 值是确认; 源列复用规则; 两列关系必须引用 `compare_columns` 的计数; 拿不准就写 issue; 不编造; 少量值解析失败是正常的, 由各字段的失败策略处理, 照常映射, 不报 issue.
- `Facts about how fields relate` (有才出现): 跨字段的业务事实.
- `Confidence`: 用 review threshold 划分档位.
- `Your answer`: 怎么填 `AgentAnswer`.
- `Additional instructions` (有才出现).
- `Target fields`: 每个字段的 `render_for_agent()`, 字段覆盖了 review threshold 时一并写出.

**模板变量** 来自三处, 让提示词和确定性代码说同一套规则:

| 变量 | 来源 | 影响 |
| --- | --- | --- |
| `allow_column_reuse` | `ValidationConfig` | 规则 2: 一列只能用一次, 还是可以给多个字段. Plan 校验按同一个开关检查 |
| `review_threshold` | `ValidationConfig` | Confidence 档位; Plan 校验按同一个阈值把低置信度映射转成 issue |
| `max_candidates` | `RankingConfig` | 告诉 agent 候选名单最多几个 |
| `cross_field_notes` | `AgentConfig` | 跨字段事实, 如 "order_date 不晚于 ship date". 写在这里, 不写进某个字段的 `description` |
| `extra_instructions` | `AgentConfig` | 任何额外要求 |
| `tools` | 工厂收到的工具 | 工具列表 |
| `specs` | Field Def Enum | 目标字段说明 |

```python
class AgentConfig(BaseModel):
    max_turns: int = 30
    cross_field_notes: list[str] = []
    extra_instructions: list[str] = []
    system_prompt_template: Path | None = None   # None 用默认模板
    user_prompt_template: Path | None = None
```

**用户消息** 只有 Mapping Context 的 JSON 和一句请求. 字段说明只在系统提示词里出现一次, JSON 里不重复.

新增业务只需要写 Field Def Enum, 需要时再给一份 Onboarding Config, 不改模板.

## 输出模型

agent 的输出是扁平的: 每个字段一条决策, 而不是 "mappings + issues" 两个嵌套列表. 原因见 `09-decisions.md`.

```python
class FieldDecision(BaseModel):
    field_name: str
    source_column: str | None = None   # 精确的源列名, 或 None
    confidence: float                  # 0 到 1
    rationale: str                     # 证据; 是 issue 时写给人看的原因
    issue_kind: T.Literal["none", "no_candidate", "ambiguous", "bad_values", "duplicate_identifier", "other"] = "none"
    issue_candidates: list[str] = []   # issue 涉及的源列
    suggestion: str = ""               # issue 时给数据提供方的修改建议

class AgentAnswer(BaseModel):
    decisions: list[FieldDecision]     # 每个字段恰好一条
```

两个列表字段收到 null 时按空列表处理 (有的模型会传 null). `issue_kind` 的取值就是 `MappingIssue.kind` 去掉 `invalid_plan` (只由 Plan 校验产生), 加上 `none`; 两处定义由测试保证一致.

`AgentAnswer` 确定性地转换成 `MappingPlan`:

- `issue_kind == "none"` -> `ColumnMapping`.
- optional 字段 + `source_column` 为 None + `no_candidate` -> 也视为 "无对应列" 的 `ColumnMapping`, 因为 optional 字段本来就允许没有列.
- 其余 -> `MappingIssue`, `rationale` 作为 message.

```python
class ColumnMapping(BaseModel):
    field_name: str
    source_column: str | None      # None 表示 optional 字段无对应列
    confidence: float              # 0 到 1
    rationale: str

class MappingIssue(BaseModel):
    field_name: str | None         # None 表示跨字段的问题, 如一列被两个字段使用
    kind: T.Literal["no_candidate", "ambiguous", "bad_values", "duplicate_identifier", "invalid_plan", "other"]
    candidates: list[str]          # 涉及的源列
    message: str                   # 为什么需要人决定
    suggestion: str                # 给数据提供方的修改建议
    evidence: IssueEvidence | None # 由代码附加的证据, 见 07

class MappingPlan(BaseModel):
    mappings: list[ColumnMapping]
    issues: list[MappingIssue]

    @property
    def is_resolved(self) -> bool: ...   # issues 为空
```

同一个字段可以既有映射又有 issue (如 Plan 校验推翻了 agent 的选择): issue 优先, 映射保留, 让人看到 agent 倾向哪一列.

## 运行统计

agent 的运行成本单独记录, 不放进 Mapping Plan: Plan 说的是数据, 可以复用和审计; 运行成本只属于这一次运行.

```python
class AgentRun(BaseModel):
    model_id: str | None
    stop_reason: str           # end_turn, tool_use, limit_turns, max_tokens 等
    turns: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    seconds: float
    tools: list[ToolUsage]     # 每个工具: name, calls, errors, seconds
    error: str | None          # 没有答案时的原因

class MappingOutcome(BaseModel):   # Mapping Step 的返回值
    plan: MappingPlan
    agent_run: AgentRun | None     # 替身 Mapping Step 没有 agent, 为 None
```

数据来自 Strands 的 event loop metrics. Mapping Step 也可以只返回 `MappingPlan`; 入口把 `agent_run` 挂到 `OnboardingResult` 上. 实测的成本见 `09-decisions.md`.
