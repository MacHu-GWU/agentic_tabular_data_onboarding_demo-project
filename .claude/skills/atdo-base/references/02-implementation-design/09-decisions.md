# Design Decisions and Experiment Log

## Decision log

Places with no single right answer, where a choice had to be made. Before overturning any of them, change it here and write down why. The experiments cited as reasons are in the next section.

| Decision | Choice | Rejected | Reason |
| --- | --- | --- | --- |
| What the agent outputs | A flat `AgentAnswer` (one decision per field) in a single structured output, converted by code into a `MappingPlan` | Returning the nested `MappingPlan` directly; writing the Plan step by step through a series of decision tools | Column matching is a global assignment problem; one answer is simpler and easier to test. Experiment E1 |
| Evidence of how two columns relate | A dedicated deterministic tool, `compare_columns`; the prompt requires every claim about a relation to cite its counts | Letting the agent compare with its own SQL, or relying on the prompt alone | Experiment E2; comparing `MM/DD/YYYY` strings in SQL is itself unreliable |
| Where candidate columns come from | Computed and ranked by deterministic code first | The agent explores from scratch | Curated context, fewer tool calls, steadier results |
| Parsing ambiguity (MDY / DMY and the like) | The schema author decides in the parser configuration | The parser exposes options and the agent picks | A business rule fixed by a person is more certain |
| Normalizing enum values | `value_map` fixed in the parser | The agent writes a value map on the spot | Same as above. A value that maps to nothing is a parse failure |
| Shape of a parser | A configurable Pydantic model | A bare function | Configuration is data: it can be serialized and rendered for the agent |
| Matching column names | Four tiers: exact, keyword token, fuzzy, none | One fuzzy score | Explainable, stable ordering |
| Workspace | In-memory SQLite, read-only connection | Handing over the DataFrame directly, or DuckDB | SQL is how LLMs explore best; no dependency; performance is not the bottleneck at this data size |
| Where state lives | An Onboarding Session object whose methods are the tools | agent.state, or subclassing Agent | Resources stay independent of the LLM framework; tools can be tested on their own |
| One agent or many | One agent | A sub-agent per field | It is a global assignment problem; splitting it up only adds coordination |
| Who triggers the final execution | The caller's code | The agent calls an execute tool | Correctness must not depend on how the agent behaves |
| What to do when unsure | Write an issue; the result is needs_review | Always pick the most likely one | A silent wrong mapping is the costliest outcome |
| Rules and policies | Declared separately | Declared together | The same rule is tolerated differently by different businesses |
| Default model | Amazon Nova 2 Lite (`us.amazon.nova-2-lite-v1:0`), injected by the caller | Claude Haiku 4.5 | Experiments E2, E5 |
| Naming | Mapping Plan | Parse Plan | The Plan holds only correspondences, no parsing logic |
| A fast path that skips the agent | None; the agent arbitrates every field every time | Skip the agent when name and value evidence are both perfect | Input data is very unpredictable; even a perfect-looking match needs a review of the whole |
| Granularity of thresholds | Global defaults that each field can override; the config object resolves the effective value | Global values only; every place that uses a threshold checks the override itself | Fields differ in how much dirt they tolerate and how hard they are to tell apart. Checking overrides everywhere once treated 0 as "not set" |
| Where tier 1 names come from | `field_name` and `display_name` count as tier 1 automatically, plus `candidate_columns` | Only `candidate_columns` count as tier 1 | A source column that uses the standard name deserves the top tier, and the schema author need not copy the names again |
| Hints for the agent | Fields carry only `description`; facts across fields go in `AgentConfig.cross_field_notes` | A separate playbook attribute; writing cross-field facts into one field's description | The fewer attributes the better, with each thing said once; a cross-field fact belongs to no single field, and the prompt asks the agent to verify such facts with tools first |
| Default failure policies | `DROP_ROW` for parse failures and empty non-nullable cells, `ERROR` for repeats | `WARN` or `SET_NULL` by default | Better to quarantine and stop than to let dirty data through; repeats usually mean something is fundamentally wrong with the mapping or the source data |
| Implied constraints of `is_identifier` | Written out explicitly (required, not nullable, distinct), enforced by the self-check | Implied by setting identifier | Whoever reads the schema sees every constraint |
| Where prompts live | Jinja2 Markdown template files, with variables from `AgentConfig`, `ValidationConfig`, `RankingConfig`, and the tool list; Jinja2 is therefore a core dependency | Python string constants | The prompt varies by use case (column reuse, confidence threshold, cross-field facts, extra tools), and Markdown files are easier to read and edit |
| Where the prompt's rules come from | Shared with plan validation through `ValidationConfig` | Hard-coded in the prompt | The rules the agent is told and the rules the checks enforce are always the same |
| Where the explanation of the input JSON comes from | Generated from the `Field(description=...)` and docstrings of the `MappingContext` models | Written by hand in the template | One source of truth, so code and prompt never tell two stories. Models an LLM reads use descriptions; other models use `#:` comments |
| When the agent forces a choice | Deterministic checks: a tie (same name tier and parse rate) becomes ambiguous; using or ignoring a column below the parse rate minimum becomes bad_values | Stronger prompt wording only; a stronger model | Experiments E3, E4. Prompts could not hold the line; rules can |
| A field with both a mapping and an issue | The issue wins, the mapping stays | Delete the overruled mapping during validation | A person can see which column the agent leaned toward; plan validation never changes a mapping it was given |
| Who writes issue evidence | Code computes it from the data, per issue kind | The agent describes it in the issue | The agent invents evidence (E2); counts and raw rows computed by code do not |
| Where the run cost goes | A separate `AgentRun` attached to the `OnboardingResult` | Inside the Mapping Plan | The Plan is about data and reusable; the cost belongs to one run |
| Where evaluation lives | The framework provides Golden Cases and metric computation; a use case only lists its own Golden Cases | Each use case writes its own comparison logic | The metric definitions (`../01-requirements/07`) do not depend on the business; computing them in one place is what makes models and prompts comparable |
| What to do with a few bad values | Map as usual and let the field's failure policies handle them; the prompt says so plainly | The agent reports bad_values for any bad value | Experiment E5 |

## Experiment log

Results of `tests_int` on AWS Bedrock on 2026-11-30. The files are described in `../03-use-cases/distributor_sales/03-mock-files.md`.

| # | What happened | Conclusion |
| --- | --- | --- |
| E1 | Nova 2 Lite kept passing `mappings: null` for the nested `MappingPlan` and gave no answer within 30 turns; after switching to the flat `AgentAnswer` it succeeded on the first try | Structured output should be flat |
| E2 | On `04-ambiguous`, Haiku 4.5 claimed "Date 1 is always earlier" (in fact 13 earlier, 12 later); once it had correct counts from `compare_columns`, it still silently chose Date 1, and on `02-renamed` it over-reported the status column as an issue | Relation evidence must be computed by a tool; switch to Nova 2 Lite |
| E3 | On `04-ambiguous`, Nova 2 Lite forced a choice of `Date 1` in 3 of 3 runs | A deterministic tie check is needed |
| E4 | In `08-large-threshold-edge`, only 75% of `Order Date` parses. Nova 2 Lite once mapped it (which would quietly quarantine a quarter of the orders), and once switched to `Ship Date`, claiming "every order date is earlier than its ship date, so it can stand in" | A deterministic below-minimum check is needed |
| E5 | On `07-large-sparse-errors`, Nova 2 Lite reported bad_values because of a single bad value. After adding the rule "a few bad values are normal", all 8 files passed (58.8 seconds) | The prompt must say that failure policies handle a few bad values |
| E6 | Cost: about 6.5k tokens for one turn without tools; 7 to 12 turns of exploration take about 50k to 90k input tokens. For equally clean files, the 20-row `01` and the 100-row `06` cost almost the same | LLM cost does not grow with the number of rows |

## Not in the first version

- Deterministic checks of cross-field rules (such as close_date >= open_date) and dataset-level rules (such as a field being at least 80% non-null). Cross-field facts are for now only hints given to the agent.
- Reusing Plans, and fingerprinting source files.
- Controlled transformation primitives (split, concat, coalesce).
- Retrieval when there are very many source columns (FTS5, vectors).
