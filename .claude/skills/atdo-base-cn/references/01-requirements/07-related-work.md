# 业内现状与相关工作

本方案的新意不在单个技术, 而在把它们组合成 "确定性预处理 + agent 判断 + 声明式 Plan + 确定性执行" 的工程形态.

| 方向 | 代表工作 | 与本方案的关系 |
| --- | --- | --- |
| Schema Matching | Rahm & Bernstein (2001); Magneto (小模型召回 + LLM 重排); Matchmaker; LLMatch | 列对应就是 schema matching. 借鉴 "先召回候选再精排" 和 "列内容采样序列化给 LLM" |
| Semantic Column Type Annotation | Sherlock (只看列值); Sato (加入整表上下文) | 只看单列有歧义, 必须结合表上下文 |
| LLM 数据清洗 | AutoDCWorkflow, CleanAgent, LLMClean | 让 LLM 生成可执行的计划, 而不是直接改数据 |
| DataFrame 校验库 | Pandera, Great Expectations, Deequ | 规则层可参考. 它们假设列名已知, 解决不了列对应 |
| Data Onboarding 产品 | Flatfile, OneSchema, Dromo | 流程是 "上传, 自动列匹配, 校验, 人工修正". 本方案是可嵌入流水线的 agent 版本 |

## 对设计有影响的三条结论

1. 列对应要同时使用列名和列值两类证据, 只用一种都不够.
2. 让 LLM 产出可执行的计划, 比让它逐行改数据更可靠, 也更容易评测.
3. 商业产品都保留了人工确认环节, 低置信度的对应应该显式交给人.

## Sources

- Magneto: https://arxiv.org/abs/2412.08194
- Matchmaker: https://arxiv.org/abs/2410.24105
- LLMatch: https://arxiv.org/abs/2507.10897
- Sherlock: https://arxiv.org/abs/1905.10688
- Sato: https://arxiv.org/abs/1911.06311
- AutoDCWorkflow: https://arxiv.org/abs/2412.06724
- Pandera (Polars): https://pandera.readthedocs.io/en/latest/polars.html
- Strands Agents custom tools: https://strandsagents.com/docs/user-guide/concepts/tools/custom-tools/
- Dromo column matching: https://dromo.io/blog/improving-data-import-accuracy-with-dromos-ai-powered-column-matching
- OneSchema column mapping: https://www.oneschema.co/blog/product-update-september-22
