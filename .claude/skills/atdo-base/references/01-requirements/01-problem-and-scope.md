# Problem and Scope

## Goal

Given a predefined Target Schema and a tabular file from a user, produce a clean table that matches the schema (the Typed Table), and account for every value: where it came from, and how every problem along the way was handled. The whole job is called **Agentic Data Onboarding**. Its central step is called **Agentic Schema Mapping**.

## Inputs

- **Target Schema**: a set of fields. Each one declares its type, whether it is required, its parsing rules, hints about its name, and its failure policies. See `04-target-schema.md`.
- **Source file**: one two-dimensional table (CSV, TSV, or an Excel sheet). Every cell is treated as the raw string it is.

## Outputs

- **Result table**: column names, column order, and types exactly as the Target Schema says, with every row traceable to its row number in the source file. It comes in three shapes: the raw text, the canonical string, and the in-memory type. See `05-data-lifecycle.md`.
- **Mapping Plan**: which source column each target field comes from, and the evidence behind each choice.
- **Quarantine and findings**: the rows that were set aside, the problems found, and advice for the data provider. Both are empty when the data is perfect.
- **When it cannot be sure**: no result table. Instead, a structured explanation for a person: which field is uncertain, why, and what to change.

## What we assume about the source data

The source data is "semi-trusted": it really is the business data we expect, but its form is inconsistent. Typical problems:

- **Column names**: different case, spacing, or separators; synonyms or abbreviations; any column order; extra columns.
- **Values**: mixed date formats; numbers with thousands separators or currency symbols; enum values spelled many ways; stray whitespace; many ways to write nothing (`N/A`, `-`, `null`).
- **Structure**: duplicate or missing primary keys; missing required fields.

## What makes it hard

The hard part is deciding which column is which. Column names alone, however clever the fuzzy matching, are not enough for a reliable answer. The decision has to weigh the names, whether the values pass the field's parsing rules, how the values are distributed, and the context of the whole table. Deterministic rules cannot enumerate all of that, but an LLM with tools handles it well.

## Out of scope

- Joining several tables, entity resolution, extracting from non-tabular documents (PDF, free text), and data larger than one machine's memory.
- One source column feeding several target fields, or one target field computed from several source columns. Problems like these should be designed away in the schema.
- A header that is not on the first row (a title row above it, a totals row below the data). The first row of a source file is always the header.
