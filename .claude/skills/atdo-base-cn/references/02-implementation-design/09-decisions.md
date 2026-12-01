# 设计决策与实测记录

## 决策记录

没有唯一正确答案, 必须做出选择的地方. 推翻任何一条前先在这里改并写理由. 理由中引用的实测见下一节.

| 决策 | 选择 | 放弃的方案 | 理由 |
| --- | --- | --- | --- |
| Agent 输出什么 | 一次 structured output 返回扁平的 `AgentAnswer` (每字段一条决策), 代码转换成 `MappingPlan` | 直接返回嵌套的 `MappingPlan`; 通过一系列决策工具逐步写入 Plan | 列对应是整体分配问题, 一次返回更简单, 更好测. 实测 E1 |
| 两列关系的证据 | 专门的确定性工具 `compare_columns`, 提示词要求关系说法必须引用其计数 | 让 agent 自己写 SQL 比较, 或只靠提示词 | 实测 E2; 用 SQL 比较 `MM/DD/YYYY` 字符串本身也不可靠 |
| 候选列从哪来 | 确定性代码先算好并排序 | agent 从零探索 | 精调过的上下文, 工具调用更少, 结果更稳定 |
| 解析歧义 (MDY / DMY 等) | schema 作者在 parser 配置里决定 | parser 暴露 options 由 agent 选 | 业务规则由人写死更确定 |
| 枚举值归一 | value_map 写死在 parser 里 | agent 现场写 value map | 同上. 映射不到的值就是解析失败 |
| Parser 形态 | 可配置的 Pydantic model | 裸函数 | 配置是数据, 可序列化, 可渲染给 agent |
| 列名匹配 | 四级 tier: 完全匹配, keyword token, fuzzy, 无 | 单一 fuzzy 分数 | 可解释, 排序稳定 |
| 工作区 | 内存 SQLite, 只读连接 | 直接给 DataFrame, 或 DuckDB | SQL 是 LLM 最熟练的探索方式; 零依赖; 数据量下性能不是瓶颈 |
| 状态挂在哪里 | Onboarding Session 对象, 工具是其方法 | agent.state, 或继承 Agent | 资源与 LLM 框架解耦, 工具可单独测试 |
| 单 agent 还是多 agent | 单 agent | 每个字段一个子 agent | 全局分配问题, 拆开反而需要协调 |
| 最终执行由谁触发 | 调用方代码 | agent 调用执行工具 | 正确性不依赖 agent 的行为 |
| 不确定时怎么办 | 写 issue, 结果为 needs_review | 总是选最可能的一个 | 静默错误映射代价最大 |
| 规则与策略 | 分开声明 | 写在一起 | 同一规则在不同业务下容忍度不同 |
| 默认模型 | Amazon Nova 2 Lite (`us.amazon.nova-2-lite-v1:0`), 由调用方注入 | Claude Haiku 4.5 | 实测 E2, E5 |
| 命名 | Mapping Plan | Parse Plan | Plan 只有对应关系, 没有解析逻辑 |
| 是否有跳过 agent 的快速通道 | 没有, 每次都由 agent 仲裁全部字段 | 名字和值证据都完美时跳过 agent | 输入数据非常不可控, 看似完美的匹配也需要整体复核 |
| 阈值的粒度 | 全局默认值, 每个字段可单独覆盖; 由配置对象统一解析有效值 | 只有全局值; 每处用到时各自判断覆盖 | 不同字段的脏值容忍度和区分难度不同. 各自判断曾经把 0 当成 "未设置" |
| tier 1 名字来源 | `field_name`, `display_name` 自动算 tier 1, 加上 `candidate_columns` | 只有 `candidate_columns` 算 tier 1 | 源列直接用标准名时理应最高等级, 且 schema 作者不用重复抄写 |
| 给 agent 的提示 | 字段本身只用 `description`; 跨字段事实放 `AgentConfig.cross_field_notes` | 另设 playbook 属性; 把跨字段事实写进某个字段的描述 | 字段越少越好, 一处写清楚即可; 跨字段事实不属于任何一个字段, 提示词会单独要求 agent 先用工具验证 |
| 失败策略默认值 | 解析失败和非空字段遇空 `DROP_ROW`, 重复值 `ERROR` | 默认 `WARN` 或 `SET_NULL` | 宁可隔离和停下, 不放过脏数据; 重复往往意味着映射或源数据有根本问题 |
| `is_identifier` 的隐含约束 | 显式写出 required, 非 nullable, distinct, 自检保证 | 设了 identifier 自动推出 | 读 schema 的人能直接看到全部约束 |
| 提示词放在哪 | Jinja2 Markdown 模板文件, 变量来自 `AgentConfig`, `ValidationConfig`, `RankingConfig` 和工具列表; Jinja2 因此是核心依赖 | Python 字符串常量 | 提示词要随用例变化 (源列复用, 置信度阈值, 跨字段事实, 额外工具), Markdown 文件也更容易读和改 |
| 提示词里的规则从哪来 | 与 Plan 校验共用 `ValidationConfig` | 提示词单独写死 | agent 被告知的规则和确定性校验的规则永远一致 |
| 输入 JSON 的说明从哪来 | 由 `MappingContext` model 的 `Field(description=...)` 和 docstring 生成 | 在模板里手写 | 唯一的事实来源, 代码和提示词不会说两套话. 给 LLM 读的 model 用 description, 其他 model 用 `#:` 注释 |
| agent 硬选一列怎么办 | 确定性检查: 平局 (名字等级和解析率都相同) 转 ambiguous; 用了或忽略了低于解析率门槛的列转 bad_values | 只加强提示词; 换更强的模型 | 实测 E3, E4. 提示词约束不住, 规则能 |
| 同一字段既有映射又有 issue | issue 优先, 映射保留 | 校验时删掉被推翻的映射 | 人能看到 agent 倾向哪一列; Plan 校验从不改动已给出的映射 |
| 问题证据由谁写 | 代码按 issue 类型从数据计算 | 让 agent 在 issue 里描述 | agent 会编造证据 (E2); 代码算出的计数和原始行不会 |
| 运行成本放哪 | 单独的 `AgentRun`, 挂在 `OnboardingResult` 上 | 放进 Mapping Plan | Plan 关于数据, 可复用; 成本只属于一次运行 |
| 评测放在哪 | 框架提供 Golden Case 和指标计算; 业务场景只写自己的 Golden Case 列表 | 每个业务场景各写一套比较逻辑 | 指标定义 (`../01-requirements/07`) 与业务无关; 统一计算才能横向比较模型和提示词 |
| 少量坏值怎么办 | 照常映射, 由字段的失败策略处理; 提示词明确这样说 | agent 对任何坏值都报 bad_values | 实测 E5 |

## 实测记录

2026-11-30 用 `tests_int` 在 AWS Bedrock 上的结果. 文件见 `../03-use-cases/distributor_sales/03-mock-files.md`.

| # | 现象 | 结论 |
| --- | --- | --- |
| E1 | Nova 2 Lite 对嵌套的 `MappingPlan` 反复传 `mappings: null`, 30 轮内交不出答案; 换成扁平的 `AgentAnswer` 后一次成功 | 结构化输出要扁平 |
| E2 | Haiku 4.5 在 `04-ambiguous` 上编造 "Date 1 始终更早" (实际 13 早 12 晚); 有了 `compare_columns` 的正确计数后仍静默选了 Date 1, 并在 `02-renamed` 上把状态列过度报成 issue | 关系证据要由工具计算; 换用 Nova 2 Lite |
| E3 | Nova 2 Lite 在 `04-ambiguous` 上 3 次里 3 次硬选 `Date 1` | 需要确定性的平局检查 |
| E4 | `08-large-threshold-edge` 里 `Order Date` 只有 75% 能解析. Nova 2 Lite 一次映射了它 (会悄悄隔离四分之一的订单), 一次改用 `Ship Date` 并声称 "订单日期都早于发货日期所以可以替代" | 需要确定性的低于门槛检查 |
| E5 | Nova 2 Lite 在 `07-large-sparse-errors` 上因为单个坏值就报 bad_values. 加了 "少量坏值是正常的" 规则后, 8 个文件全部通过 (58.8 秒) | 提示词要说明失败策略会处理少量坏值 |
| E6 | 成本: 不用工具时一轮约 6.5k token; 探索 7 到 12 轮约 50k 到 90k 输入 token. 同样干净的文件, 20 行的 `01` 和 100 行的 `06` 成本几乎相同 | LLM 成本不随行数增长 |

## 第一版不做

- 跨字段规则的确定性校验 (如 close_date >= open_date) 和数据集级规则 (如某字段非空率 >= 80%). 跨字段事实目前只作为提示交给 agent.
- Plan 复用与源文件指纹.
- 受控的转换原语 (split, concat, coalesce).
- 源列很多时的检索召回 (FTS5, 向量).
