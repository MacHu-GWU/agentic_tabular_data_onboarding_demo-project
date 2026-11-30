# 设计决策

## 决策记录

没有唯一正确答案, 必须做出选择的地方. 推翻任何一条前先在这里改并写理由.

| 决策 | 选择 | 放弃的方案 | 理由 |
| --- | --- | --- | --- |
| Agent 输出什么 | 一次 structured output 返回 `MappingPlan` | 通过一系列决策工具逐步写入 Plan | 列对应是整体分配问题, 一次返回更简单, 更好测 |
| 候选列从哪来 | 确定性代码先算好并排序 | agent 从零探索 | 精调过的上下文, 工具调用更少, 结果更稳定 |
| 解析歧义 (MDY / DMY 等) | schema 作者在 parser 配置里决定 | parser 暴露 options 由 agent 选 | 业务规则由人写死更确定 |
| 枚举值归一 | value_map 写死在 parser 里 | agent 现场写 value map | 同上. 映射不到的值就是解析失败 |
| Parser 形态 | 可配置的 Pydantic model | 裸函数 | 配置是数据, 可序列化, 可渲染给 agent |
| 列名匹配 | 四级 tier: 完全匹配, keyword token, fuzzy, 无 | 单一 fuzzy 分数 | 可解释, 排序稳定 |
| 工作区 | 内存 SQLite, 只读连接 | 直接给 DataFrame, 或 DuckDB | SQL 是 LLM 最熟练的探索方式; 零依赖; 数据量下性能不是瓶颈 |
| 状态挂在哪里 | Session 对象, 工具是其方法 | agent.state, 或继承 Agent | 资源与 LLM 框架解耦, 工具可单独测试 |
| 单 agent 还是多 agent | 单 agent | 每个字段一个子 agent | 全局分配问题, 拆开反而需要协调 |
| 最终执行由谁触发 | 调用方代码 | agent 调用执行工具 | 正确性不依赖 agent 的行为 |
| 不确定时怎么办 | 写 issue, 结果为 needs_review | 总是选最可能的一个 | 静默错误映射代价最大 |
| 规则与策略 | 分开声明 | 写在一起 | 同一规则在不同业务下容忍度不同 |
| 命名 | Mapping Plan | Parse Plan | Plan 只有对应关系, 没有解析逻辑 |
| 是否有跳过 agent 的快速通道 | 没有, 每次都由 agent 仲裁全部字段 | 名字和值证据都完美时跳过 agent | 输入数据非常不可控, 看似完美的匹配也需要整体复核 |
| 阈值的粒度 | 全局默认值, 每个字段可单独覆盖 | 只有全局值 | 不同字段的脏值容忍度和区分难度不同 |
| tier 1 名字来源 | `field_name`, `display_name` 自动算 tier 1, 加上 `candidate_columns` | 只有 `candidate_columns` 算 tier 1 | 源列直接用标准名时理应最高等级, 且 schema 作者不用重复抄写 |
| 给 agent 的提示 | 只用 `description` | 另设 playbook 属性 | 字段越少越好, 一处写清楚即可 |
| 失败策略默认值 | 解析失败和非空字段遇空 `DROP_ROW`, 重复值 `ERROR` | 默认 `WARN` 或 `SET_NULL` | 宁可隔离和停下, 不放过脏数据; 重复往往意味着映射或源数据有根本问题 |
| `is_identifier` 的隐含约束 | 显式写出 required, 非 nullable, distinct, 自检保证 | 设了 identifier 自动推出 | 读 schema 的人能直接看到全部约束 |

## 第一版不做

- 跨字段规则 (如 close_date >= open_date) 和数据集级规则 (如某字段非空率 >= 80%).
- Plan 复用与源文件指纹.
- 受控的转换原语 (split, concat, coalesce).
- 源列很多时的检索召回 (FTS5, 向量).
