# 输出契约

一次处理的输出是一个 Onboarding Result. 调用方通常只看 `status`, 再按需取其他部分.

## status

| status | 条件 | Mapped / Normalized / Typed Table |
| --- | --- | --- |
| success | Plan 无 issue, 执行无 ERROR, 无 quarantine 行, 无 warning | 有 |
| partial | Plan 无 issue, 执行无 ERROR, 但有 quarantine 行或 warning | 有 |
| needs_review | Plan 有未解决的 Mapping Issue | 无, 不执行 |
| failed | 执行中有 ERROR 级失败 | 无 |

## Mapping Plan

- 每个目标字段在 Plan 中至少出现一次: 一条 Column Mapping, 或某条 Mapping Issue, 或两者都有. 两者都有时以 issue 为准, 映射留着让人看到 agent 倾向哪一列.
- 每条 Column Mapping 带置信度 (0 到 1) 和人能读懂的依据.
- Optional 字段可以明确声明 "无对应列"; required 字段不行.
- 即使有 issue, 已确定的映射也要保留, 让人只处理剩下的部分.
- 每条 Mapping Issue 说明涉及的字段和源列, 拿不准的原因, 以及给数据提供方的修改建议.

## 结果表

- Mapped Table, Normalized Table, Typed Table 三者都给出, 要求见 `05-data-lifecycle.md`.

## Quarantine

- 保留被隔离行的源文件行号, 全部原始值, 以及导致隔离的原因.

## Finding

- 每条 Finding 有严重程度, 类型, 涉及的字段和源列, 受影响的行号 (过多时截断并给出总数), 少量原始值样例, 采取的动作, 以及行是否被隔离.
- 大部分 Finding 由 Executor 自动生成, 不经过 LLM.

## 给人看的报告

- Onboarding Result 能渲染成一份 Markdown 报告, 开头按 status 不同: needs_review 先列要人决定的问题, partial 先列被隔离的内容, failed 先列失败原因.
- 无论什么 status, 没有隔离任何行的 Finding (如被置空的单元格, 重复的列名) 也都要列出 (原则 7).
- needs_review 时, 每个问题都带上从数据里算出来的证据 (相关列的证据, 列之间的比较, 能说明问题的原始行), 人不用打开源文件就能做决定, 也知道该改源文件的哪里. 证据由代码计算, 不由 agent 书写.
- 结果里记录这次 agent 运行的成本: 轮数, token 数, 耗时, 每个工具的调用次数. 它不属于 Mapping Plan.
