# Use Case: Monthly Sales Reports from Distributors

This directory defines the simulated business shared by the demo and the tests. It is also the example for new use cases (steps in `../00-new-use-case-runbook.md`). Every company, person, and number here is fictional, made up by AI.

## Background

BrightLeaf Tea is a fictional tea brand that supplies retail stores through dozens of regional distributors. The brand runs a sales data platform (this demo) that collects the sales detail of all its distributors.

## Why outside users upload

- The contract says so: every month, each distributor reports the previous month's sales detail, and the brand settles a **rebate** based on it. A distributor that does not report, or whose report cannot be checked, gets no rebate.
- Each distributor exports from its own ERP or Excel, so column names, column order, date formats, and status spellings all differ. The brand cannot make dozens of distributors change their systems; it can only say "send it in your format, and we will line it up".
- The rebate is computed from amounts, so mapping one column wrong means paying the wrong amount. When in doubt, it is better to send the file back to the distributor to fix than to guess.

## Upload flow

```mermaid
sequenceDiagram
    participant D as Distributor
    participant P as Sales data platform
    participant B as Brand rebate team
    D->>P: Upload monthly sales detail (TSV)
    P->>P: Agentic Data Onboarding
    alt success / partial
        P->>B: Clean table + findings
        P->>D: Receipt: rows set aside and why
    else needs_review
        P->>D: Report: which columns are uncertain, how to fix
        D->>P: Upload again after fixing
    end
```

## Business rules that shape the schema

- Each row is one order, identified uniquely by the distributor's own order number. Order number formats differ from distributor to distributor.
- Rebates count only orders whose status is COMPLETED. A missing or unrecognizable status is set to null, and the rebate team checks it by hand.
- The amount is the order amount before tax, in US dollars, not the unit price.
- All data for this period is in October 2026. Slashed dates from US distributors are always read as month/day/year.
- The order date is never later than the ship date. This is a fact across fields (the ship date is not a target field), so it is given to the agent as a hint rather than written into one field's description.

The target schema is in `02-target-schema.md`; the 8 mock files are in `03-mock-files.md`.
