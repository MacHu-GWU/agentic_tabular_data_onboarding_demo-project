# Mapping Agent

唯一调用 LLM 的阶段. 输入 `MappingContext`, 借助只读的探索工具, 输出一个 `MappingPlan`.

```mermaid
sequenceDiagram
    participant Caller as 调用方
    participant Agent as Mapping Agent
    participant Tools as 探索工具
    Caller->>Agent: system prompt + MappingContext (JSON) + 注入的 model
    loop 按需
        Agent->>Tools: run_sql / get_column_values / probe_field
        Tools-->>Agent: 截断后的小结果
    end
    Agent-->>Caller: MappingPlan (structured output)
```

## 依赖注入

- model 由调用方传入, agent 不写死模型 ID 和云厂商. 测试时可注入假 model.
- 工具是一个 Session 对象的方法, Session 持有 Workspace, Raw Table 和 Field Def Enum. 用 Strands Agents 的 `@tool` 装饰方法, 实例化后把绑定方法交给 Agent. 不把资源放进 agent state, 也不继承 Agent 类.
- 用 Strands Agents 的 structured output 让 agent 直接返回 `MappingPlan`. 具体 API 以所装版本的文档为准.

## 工具

全部只读. agent 没有任何写数据的工具, 也没有提交 Plan 的工具: 它的最终回答就是 Plan.

| 工具 | 作用 | 返回 |
| --- | --- | --- |
| `run_sql(query, limit)` | 只读查询 `raw` 表 | `SqlResult` |
| `get_column_values(column, field_name, only_failed, limit)` | 看某列更多的原始值; 给了 `field_name` 且 `only_failed` 时只看该字段 parser 解析失败的值 | 值列表和总数 |
| `probe_field(column, field_name)` | 对任意 (x, y) 重算证据, 包括被过滤掉的组合 | `CandidateEvidence` |

工具返回值小而结构化, 主动截断; 参数非法 (列名不存在等) 时返回错误信息而不是抛异常.

## 系统提示词

由两部分拼成. 新增业务只需要写 Field Def Enum, 不改提示词.

- **通用工作法** (固定文本): 任务是给每个字段选一个源列或声明拿不准; 名字只是先验, 值证据才是确认; 一个源列只能用一次, 要整体分配; 证据不够时用工具查; 不确定就写 issue, 不要猜; 置信度的含义 (>= 0.9 证据一致, 0.7 到 0.9 有小瑕疵, < 0.7 应写 issue); 不编造任何值.
- **业务说明**: 每个字段的 `render_for_agent()` 拼接.

## 输出模型

```python
class ColumnMapping(BaseModel):
    field_name: str
    source_column: str | None      # None 表示 optional 字段无对应列
    confidence: float              # 0 到 1
    rationale: str

class MappingIssue(BaseModel):
    field_name: str | None
    kind: T.Literal["no_candidate", "ambiguous", "bad_values", "duplicate_identifier", "invalid_plan", "other"]
    candidates: list[str]          # 涉及的源列
    message: str                   # 为什么拿不准
    suggestion: str                # 给数据提供方的修改建议

class MappingPlan(BaseModel):
    mappings: list[ColumnMapping]
    issues: list[MappingIssue]

    @property
    def is_resolved(self) -> bool: ...   # issues 为空
```

`invalid_plan` 只由 Plan 校验 (`07`) 产生, agent 不用.
