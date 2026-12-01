# Risks and Evaluation

## Main risks

- **Confident wrong mappings.** Two columns with the same format that both parse (such as open_date and close_date) cannot be told apart by value evidence. Mitigation: name hints that separate them, and requiring the agent to raise an issue for any low-confidence mapping.
- **Hidden Excel conversions.** Dates become serial numbers, long numbers become scientific notation, leading zeros disappear. These losses cannot be repaired. They can only be detected, with advice asking the provider to export as text.
- **A Plan that cannot express enough.** Splitting one column into two fields, or merging two columns into one, cannot be written as "field <- source column". Controlled transformation primitives (split, concat, coalesce) can be added when needed; the agent will not be allowed to write arbitrary code.
- **Cost and latency.** One run may involve many tool calls. Mitigation: deterministic preprocessing narrows the problem, and tool results are truncated on purpose.
- **Data leaving the boundary.** Sample values enter the model's context. Later, Field Specs could mark sensitive fields so that only the shape of their values is exposed, never the values themselves.

## Evaluation

Without an evaluation set there is no way to tell whether a change to the prompt or the model made things better. Each evaluation sample is a Golden Case: a source file, plus the correct outcome confirmed by a person (the source column of each field, or the issue that should go to a person), the expected status, and the expected number of Findings. Each use case brings its own Golden Cases; the metrics do not depend on the business and are computed by the framework.

| Metric | Definition |
| --- | --- |
| Mapping accuracy | Share of fields handled as the golden answer says: mapped to the golden column (an extra issue on it still counts), or carrying an issue when the golden answer hands it to a person. Required fields are also counted separately |
| Silent error rate | Share of fields handled wrongly without an issue: mapped to the wrong column, or mapped directly when the golden answer hands it to a person. The most important metric |
| Review rate | Share of fields carrying an issue. Too high means too cautious |
| Status accuracy | Share of runs whose final status matches the expected one |
| Cost | Tokens and time per file |

Evaluation data can be synthesized from clean data: rename columns at random, shuffle the column order, mix date formats, inject nulls and duplicates. Synthetic data comes with its own answers, which makes it good for regression tests.
