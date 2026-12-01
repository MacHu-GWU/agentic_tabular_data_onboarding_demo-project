# Related Work

Nothing here is new as a single technique. What is new is putting them together as one engineering shape: "deterministic preprocessing + agent judgment + declarative Plan + deterministic execution".

| Area | Representative work | Relation to this design |
| --- | --- | --- |
| Schema matching | Rahm & Bernstein (2001); Magneto (small-model retrieval + LLM reranking); Matchmaker; LLMatch | Matching columns is schema matching. We borrow "retrieve candidates first, then rerank" and "sample column contents and serialize them for the LLM" |
| Semantic column type annotation | Sherlock (column values only); Sato (adds whole-table context) | A single column alone is ambiguous; the table's context is needed |
| LLM data cleaning | AutoDCWorkflow, CleanAgent, LLMClean | Have the LLM produce an executable plan instead of editing data directly |
| DataFrame validation libraries | Pandera, Great Expectations, Deequ | Useful references for the rule layer. They assume the column names are known, so they do not solve column matching |
| Data onboarding products | Flatfile, OneSchema, Dromo | Their flow is "upload, auto-match columns, validate, fix by hand". This design is an agent version that can be embedded in a pipeline |

## Three conclusions that shaped the design

1. Column matching needs both kinds of evidence, names and values. Either one alone is not enough.
2. Having the LLM produce an executable plan is more reliable than having it edit data row by row, and much easier to evaluate.
3. Every commercial product keeps a human confirmation step. Low-confidence matches should be handed to a person explicitly.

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
