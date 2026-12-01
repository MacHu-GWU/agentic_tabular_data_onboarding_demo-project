# What a Target Schema Must Be Able to Say

A business's Target Schema is a set of Field Specs. Each Field Spec must be able to express the five kinds of information below, plus threshold overrides. The concrete attribute names are in `../02-implementation-design/03-field-spec.md`.

## 1. Identity

- Standard field name: snake_case, and also the column name in the result table.
- A name for people.
- Business meaning: what the field is, what it is easily confused with, and how to tell them apart. This is rendered for the agent.

## 2. Value rules

- One Value Parser, whose type is one of string, integer, float, boolean, date, datetime, enum.
- The parser holds the dirty values the business tolerates (thousands separators, currency symbols, several date formats, many spellings of an enum value). These differ from business to business, so they must be configurable.
- A parser is a pure function: it takes a raw string and returns the parsed value or the reason it failed. It never raises and reads no global state.
- All the ways of writing "nothing" are recognized as null. Whether null is allowed is decided by the presence rules below, not by the parser.
- Parsing ambiguities (such as `03/04/2025`) are settled by the schema author in the parser configuration, never handed to the agent.

## 3. Presence and uniqueness

- Must have a column: a matching column must be found in the source table, or the run cannot finish.
- May be null: once a column is found, whether its cells may be empty. This is independent of the rule above; a field can require a column and still allow empty cells.
- Distinct: non-null values must be unique.
- Primary key: exactly one per schema, and it must have a column, never be null, and be distinct.

## 4. Name hints

- Candidate column names: names that, after normalization (ignoring case, whitespace, and separators), should equal the source column name exactly.
- Keywords: words whose presence in a source column name makes it a suspect.
- Name hints are priors, not hard matches.

## 5. Failure policies

Each of three kinds of failure declares its own policy: a value that fails to parse, an empty cell in a field that may not be null, and a repeated value in a distinct field.

| Policy | Meaning | Restriction |
| --- | --- | --- |
| error | The whole run fails | |
| drop row | The whole row moves to quarantine | |
| set null | The cell becomes null, the row stays | Only valid for nullable fields |
| keep first | Keep the first occurrence, quarantine the rest | Only for repeated values |
| warn | The row stays and a Finding is recorded. On a parse failure the original value survives only in the Mapped Table | For parse failures, only valid for nullable fields |

## Threshold overrides

The thresholds for "is the value evidence good enough" and "is the confidence high enough" have global defaults, and each field can override them.

A Target Schema must pass a consistency self-check before use. Breaking any constraint above is an immediate error.
