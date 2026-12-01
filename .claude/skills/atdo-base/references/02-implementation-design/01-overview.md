# Implementation Overview

This directory describes the design at the implementation level: which stages there are, which Pydantic model each stage takes and returns, and how each behaves, in prose. It does not say which directory or module the code lives in, names no functions, and contains no business logic code. Requirements and principles are in `../01-requirements/`; how the design maps onto code is in `../04-code-plan.md`.

## Flow

```mermaid
flowchart TD
    file[Source file] --> read[Read table]
    schema[Target Schema<br/>Field Def Enum] --> check[Schema self-check]
    read --> raw[Raw Table<br/>all strings]
    raw --> ws[Workspace<br/>read-only SQL]
    raw --> rank[Candidate ranking]
    check --> rank
    rank --> ctx[Mapping Context]
    ctx --> step[Mapping Step<br/>the Mapping Agent by default]
    ws -. exploration tools .-> step
    step --> plan[Mapping Plan]
    plan --> validate[Plan validation]
    validate -->|has issues| evidence[Attach issue evidence]
    evidence --> review[needs_review]
    validate -->|no issues| exec[Executor]
    exec --> result[Onboarding Result]
    review --> result
    result -. optional .-> report[Markdown report]
    review -. a person fixes the file and uploads again .-> file
```

## Stage contracts

| Stage | Input | Output | Calls an LLM | Document |
| --- | --- | --- | --- | --- |
| Schema self-check | Field Def Enum | Passes, or raises | No | `03-field-spec.md` |
| Read table | File path | Raw Table | No | `04-raw-table-and-workspace.md` |
| Build Workspace | Raw Table | Read-only SQL connection | No | `04-raw-table-and-workspace.md` |
| Candidate ranking | Field Def Enum, Raw Table, `RankingConfig` | `MappingContext` | No | `05-candidate-ranking.md` |
| Mapping Step | Onboarding Session, `MappingContext` | `MappingPlan`, or a `MappingOutcome` with an `AgentRun` | The default Mapping Agent does | `06-mapping-agent.md` |
| Plan validation | Field Def Enum, Raw Table, `MappingPlan`, `MappingContext`, `ValidationConfig`, `RankingConfig` | `MappingPlan` with any issues added | No | `07-plan-validation.md` |
| Attach issue evidence | Field Def Enum, Raw Table, `MappingPlan` with issues | `MappingPlan` with an `IssueEvidence` on each issue | No | `07-plan-validation.md` |
| Execute | Field Def Enum, Raw Table, `MappingPlan` without issues | `OnboardingResult` | No | `08-executor-and-result.md` |
| Report (optional) | `OnboardingResult`, output paths | Markdown report, Normalized Table TSV | No | `10-report.md` |

Only the Mapping Agent calls an LLM. Every other stage can be tested on its own without a model. Swap the Mapping Step for a stand-in that returns a fixed Plan and the whole flow runs offline.

Every stage takes its arguments in the same order: Field Def Enum, Raw Table (or file), Plan, and everything else as keyword arguments.

## Design-level terms

Requirements-level terms are in `../01-requirements/02-glossary.md`. The ones below only appear in the implementation design.

| Term | Meaning |
| --- | --- |
| Field Def Enum | How a Target Schema is written in code: an `enum.Enum` whose member names are the field names and whose member values are `FieldSpec`s. See `03` |
| Onboarding Session | The object that holds the Field Def Enum, Raw Table, Workspace, and ranking settings for one run. The agent's tools are its methods. See `06` |
| Mapping Step | The step that decides the Plan: it takes an Onboarding Session and a Mapping Context and returns a Plan. The Mapping Agent implements it by default; tests replace it with a stand-in that returns a fixed Plan (the Fixed Plan Step). See `06` |
| Mapping Outcome | What a Mapping Step returns: the Plan, plus the Agent Run when an agent was involved. See `06` |
| Column Comparison | The result of parsing two source columns with the same field's parser and comparing them row by row. Used by both an agent tool and the issue evidence. See `05` |
| Ranking / Validation / Agent Config | The global settings of candidate ranking, plan validation, and the Mapping Agent. Field Specs can override the thresholds of the first two; the config object resolves the effective value |
| Onboarding Config | The three configs above together: every setting of one run. A use case usually defines one |

## Reading order

Lower numbers are lower layers. The value parsers (`02`) depend on nothing; the Field Spec (`03`) depends on the value parsers; after that the stages follow the flow. Design decisions and experiment results are collected in `09-decisions.md`. The optional report is in `10-report.md`; the core flow does not depend on it. The evaluation design is in `../01-requirements/07-risks-and-evaluation.md` and `../03-use-cases/00-new-use-case-runbook.md`.
