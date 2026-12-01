# Design Principles

No implementation or change may break these principles. If you need to break one, change this document first and write down why.

1. **The LLM judges, deterministic code executes.** The LLM answers exactly one question: which source column does each target field come from. Parsing, checking, and handling failures are all deterministic code.
2. **The agent produces a declarative Plan and never touches the data.** The agent has no tool that can change a cell. The Plan can be audited and replayed, and more rows never mean more LLM cost.
3. **A column name is a prior; value evidence is the confirmation.** Whether a column's values pass the field's parsing rules says more than what the column is called.
4. **Narrow the field with deterministic code before the agent sees it.** Code computes and ranks the candidate columns of every field first, so the agent starts from curated context, not from scratch.
5. **A source column feeds at most one target field.** Matching columns is a global assignment problem. It must be solved as a whole, not field by field in isolation.
6. **When unsure, stop and ask a person.** A silent wrong mapping costs far more than stopping to ask. A low-confidence judgment must become a Mapping Issue, never a guess.
7. **Never change data silently.** Every cell set to null and every row quarantined or dropped as a duplicate must leave a Finding.
8. **Correctness does not depend on how the agent behaves.** The agent's output goes through deterministic checks, and the final execution is triggered by code, not called by the agent.
9. **Business knowledge lives in one place: the Target Schema.** Parsing rules, name hints, and failure policies are all written in the Field Specs. A new kind of business data needs one new Target Schema, not a new prompt or new code.
10. **No model lock-in.** Changing the model or the model provider changes no code. Every step except the one that calls the LLM can be tested without a model, the agent's exploration tools included.
