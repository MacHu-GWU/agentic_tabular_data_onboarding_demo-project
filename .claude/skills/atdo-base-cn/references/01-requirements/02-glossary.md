# 术语表

所有 atdo 文档和代码统一使用下列术语. 记 X 为 Target Schema 的字段集合, Y 为源表的列集合. 只在实现设计中出现的术语 (Field Def Enum, Mapping Step 等) 见 `../02-implementation-design/01-overview.md`.

| 术语 | 含义 | 业内对应说法 |
| --- | --- | --- |
| Target Schema | 我们想要的最终表结构, 由一组 Field Spec 组成 | canonical schema, data contract |
| Field Spec | 单个目标字段 (X 中一个) 的完整声明 | column schema, template column |
| Source Column | 源文件里的一列 (Y 中一个) | source attribute |
| Raw Table | 数据形态 1: 源文件原样读成的全字符串表, 不做任何类型推断 | staging table |
| Mapped Table | 数据形态 2: 选好目标字段和被接受的行, 值仍是原始字符串 | |
| Normalized Table | 数据形态 3: 同 2 的行列, 值为解析后的规范字符串 | canonical form |
| Typed Table | 数据形态 4: 同 2 的行列, 值为内存中的原生类型. 即 "干净表" | clean data |
| Value Parser | 把一个原始字符串变成目标类型的值, 或说明为什么不行. 承载业务上可容忍的脏值规则 | parser, coercion |
| Name Tier | 源列名与字段名字线索的匹配等级 (完全匹配, 关键词, fuzzy, 无) | schema-based evidence |
| Candidate Evidence | 某个 (字段, 源列) 组合的量化证据: 名字等级, 解析成功率, 空值率, 唯一率, 失败样例 | instance-based evidence |
| Column Profile | 一个源列的统计摘要和样本值 | data profiling |
| Mapping Context | 确定性代码为 agent 准备的全部上下文: 每个字段的候选列排序 + 每个源列的画像 | |
| Column Mapping | 一个目标字段到一个源列的对应, 带置信度和依据 | correspondence, match |
| Mapping Issue | 需要人来决定的一个点: 涉及的字段和源列, 原因, 建议. 由 agent 提出, 或由 Plan 校验在推翻 agent 时追加 | |
| Issue Evidence | 附在 Mapping Issue 上, 由代码从数据算出的证据: 相关列的证据, 列之间的比较, 原始行, 重复值. 让人不打开源文件就能决定 | |
| Mapping Plan | 映射这一步的产物: 已确定的 Column Mapping + 需要人决定的 Mapping Issue | schema mapping |
| Agent Run | 一次 agent 运行的成本和经过: 轮数, token, 耗时, 工具调用. 与 Mapping Plan 分开记录 | |
| Executor | 不含 LLM, 按 Mapping Plan 和 Field Spec 由 Raw Table 生成 Mapped, Normalized, Typed Table 的确定性步骤 | ETL transform step |
| Failure Policy | 某类校验失败后怎么办: 报错, 隔离整行, 置空, 保留第一条, 只警告 | error handling strategy |
| Quarantine | 被隔离的行, 保留原始值和失败原因. 给人看的报告里叫 "set aside" | dead letter queue, reject file |
| Finding | 一个具体问题: 位置, 严重程度, 影响行数, 样例, 采取的动作 | data quality issue |
| Workspace | 装着 Raw Table 的只读 SQL 库, 供 agent 探索 | staging area |
| Onboarding Result | 一次处理的最终输出: 状态, Plan, 三张结果表, quarantine, findings, 以及 Mapping Context 和 Agent Run | |
| Golden Case | 一个评测样本: 源文件, 以及正确的处理结果 (每个字段的源列或 issue, 期望的 status 和 Finding 数量) | ground truth, gold standard |

## 命名说明

- 不叫 "schema resolution": resolution 在数据领域常指实体消解, 容易误导.
- 用 mapping 而不是 matching: 学术上 matching 只找对应关系, mapping 还包含怎么转换. 本方案的转换方式由 Field Spec 决定, Plan 本身只记录对应关系, 但整件事两者都做.
- 不叫 "Parse Plan": Plan 里没有解析逻辑, 解析完全由 Field Spec 决定.
- Quarantine 在代码和设计文档里用这个词; 面向数据提供方的报告和 agent 提示词里说 "set aside", 因为它更直白.
