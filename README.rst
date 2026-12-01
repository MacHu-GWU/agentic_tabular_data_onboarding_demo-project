
.. image:: https://readthedocs.org/projects/agentic-tabular-data-onboarding-demo/badge/?version=latest
    :target: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/
    :alt: Documentation Status

.. image:: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/actions/workflows/main.yml/badge.svg
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/actions?query=workflow:CI

.. image:: https://codecov.io/gh/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/branch/main/graph/badge.svg
    :target: https://codecov.io/gh/MacHu-GWU/agentic_tabular_data_onboarding_demo-project

.. image:: https://img.shields.io/pypi/v/agentic-tabular-data-onboarding-demo.svg
    :target: https://pypi.python.org/pypi/agentic-tabular-data-onboarding-demo

.. image:: https://img.shields.io/pypi/l/agentic-tabular-data-onboarding-demo.svg
    :target: https://pypi.python.org/pypi/agentic-tabular-data-onboarding-demo

.. image:: https://img.shields.io/pypi/pyversions/agentic-tabular-data-onboarding-demo.svg
    :target: https://pypi.python.org/pypi/agentic-tabular-data-onboarding-demo

.. image:: https://img.shields.io/badge/✍️_Release_History!--None.svg?style=social&logo=github
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/release-history.rst

.. image:: https://img.shields.io/badge/⭐_Star_me_on_GitHub!--None.svg?style=social&logo=github
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project

------

.. image:: https://img.shields.io/badge/Link-API-blue.svg
    :target: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/py-modindex.html

.. image:: https://img.shields.io/badge/Link-Install-blue.svg
    :target: `install`_

.. image:: https://img.shields.io/badge/Link-GitHub-blue.svg
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project

.. image:: https://img.shields.io/badge/Link-Submit_Issue-blue.svg
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/issues

.. image:: https://img.shields.io/badge/Link-Request_Feature-blue.svg
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/issues

.. image:: https://img.shields.io/badge/Link-Download-blue.svg
    :target: https://pypi.org/pypi/agentic-tabular-data-onboarding-demo#files


Welcome to ``agentic_tabular_data_onboarding_demo`` Documentation
==============================================================================
.. image:: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/_static/agentic_tabular_data_onboarding_demo-logo.png
    :target: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/

``agentic_tabular_data_onboarding_demo`` (atdo, for Agentic Tabular Data Onboarding) is a reference implementation of one pattern: **an AI agent decides what a messy table means, and deterministic code does everything else.** Give it a strict target schema and a CSV, TSV, or Excel file that a user uploaded. It returns a clean, typed Polars DataFrame that matches the schema exactly, plus a record of where every value came from and what happened to every bad one. When it is not sure, it loads nothing and writes a report that tells a person what to fix.


The problem
------------------------------------------------------------------------------
Many agent apps have a step where a user hands over structured data: a sales report for a rebate, a product catalog for a marketplace, a list of transactions for an analysis. Often the shape of that data is not up for negotiation. Downstream code, a database, or a contract expects exactly these fields, with exactly these types, and nobody may invent a structure of their own.

What users actually upload looks like this:

.. code-block:: text

    Cust #  Txn Date    Ship Dt     Order No.  Item        Qty    Unit Price ($)  Total ($)   State
    C-1188  10/02/2026  10/02/2026  78001      BLT-JAS-12  24     $18.50          $444.00     Completed
    C-1103  10/09/2026  10/13/2026  78002      BLT-OOL-12  39     $24.00          $936.00     cancelled
    C-1213  10/14/2026  10/19/2026  78003      BLT-MAT-06  52     $45.20          $2,232.88   done
    C-1103  10/12/2026  10/15/2026  78005      BLT-EGB-24  1,500  $32.75          $49,125.00  已完成

The data is real and mostly right, but nothing about its form is consistent. Columns are renamed, abbreviated, and shuffled. There are extra columns that look like the right ones: ``Ship Dt`` parses as a date just as well as ``Txn Date``, and ``Unit Price ($)`` parses as money just as well as ``Total ($)``. Values mix date formats, currency symbols, thousands separators, and a dozen spellings of the same status, some of them in another language.

The usual fixes each fail in their own way:

- **Fuzzy-match the column names.** Names alone cannot tell ``Txn Date`` from ``Ship Dt``, or a unit price from an order total. Real decisions need the values and the context of the whole table.
- **Let the LLM rewrite the table.** The output is not reproducible, it gets more expensive with every row, and when it is wrong it is wrong silently: you get a perfectly shaped table with the wrong numbers in it.
- **Write rules for every format.** The rules never end, because every new uploader brings a new way to name and write things.

What makes this hard is not parsing a date. It is deciding which column is which, and knowing when that decision is too uncertain to make alone.


The approach
------------------------------------------------------------------------------
The whole design follows one rule: **the LLM judges, deterministic code executes.** The agent answers exactly one question, "which source column does each target field come from?", and never touches a cell.

It starts with a schema you declare once. Each target field is a ``FieldSpec``: its type and a parser that holds exactly the dirty values the business tolerates (thousands separators, currency symbols, an ordered list of date formats, enum spellings), whether it is required, nullable, unique, or the primary key, hints about its name, and what to do when a value fails (quarantine the row, set the cell to null, keep the first duplicate, warn, or stop). This is the only place business knowledge lives: a new kind of data needs a new schema, not new code or a new prompt.

.. image:: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/_static/atdo-flow.svg
    :alt: Schema and file go to candidate ranking (code), then the agent (LLM) returns a plan, which validation (code) checks; a plan with no issues is executed into a clean table, a plan with issues stops for review with a report.

Then every upload goes through four stages:

1. **Rank candidates (code).** Before any LLM call, code reads the file with every cell as a string, then measures every (field, column) pair: how well the name matches, what share of the values the field's parser accepts, how many are empty or unique. It ranks a shortlist of candidate columns for every field and profiles every column.
2. **Agent maps fields (LLM).** A `Strands Agents <https://strandsagents.com/>`_ agent reads that context, explores the file with read-only tools (SQL on an in-memory SQLite copy, column values, a row-by-row comparison of two columns), and answers with one decision per field: a column with a confidence and a rationale, or an issue for a person. It has no tool that can change data or run the load.
3. **Validate the plan (code).** The answer is never trusted as is. Validation turns a low-confidence mapping, a column used twice, a tie that neither names nor values can break, a column whose values mostly fail to parse, or a repeated primary key into an issue. These checks exist because real models made exactly these mistakes with full confidence.
4. **Execute (code), or stop for review.** A plan with no issues is executed without an LLM: parse every cell, apply each field's failure policies, and build the result. A plan with issues is not executed at all; instead, code attaches evidence from the data to each issue and the run ends as ``needs_review``.

The agent's only product is a small, declarative Mapping Plan. It can be read, audited, and replayed, and LLM cost does not grow with the number of rows: a 100-row file costs about the same as a 20-row one.


What you get back
------------------------------------------------------------------------------
Every run returns an ``OnboardingResult`` with one of four statuses:

.. list-table::
    :header-rows: 1

    * - status
      - meaning
      - clean table
    * - ``success``
      - Every field mapped, every row loaded, nothing to report
      - yes
    * - ``partial``
      - Every field mapped, but some rows were set aside or some values only produced warnings
      - yes
    * - ``needs_review``
      - At least one field needs a person to decide; nothing was loaded
      - no
    * - ``failed``
      - Execution hit a failure the schema declared fatal
      - no

Alongside the status:

- **Three views of the same accepted rows**: the raw strings as written in the file, the canonical strings after parsing (such as ``2026-10-05``), and the typed values for downstream code. Every row keeps its row number in the source file.
- **The Mapping Plan**: each field's source column, with the agent's confidence and rationale.
- **Quarantine and findings**: every row set aside with its raw values and reason, and every change to the data, including cells set to null. Nothing is changed silently.
- **The agent run**: turns, tokens, time, and tool calls.
- **A Markdown report** for people. Under ``needs_review`` it leads with the questions, each backed by evidence that code computed from the data, so the uploader knows what to fix without anyone opening the file:

.. code-block:: text

    # `08-large-threshold-edge.tsv`: needs review

    1 question needs your decision before this file can be loaded. Nothing was loaded yet.

    ### 1. `order_date`: the values do not fit

    | column       | name tier | parses | values that failed                         |
    | ------------ | --------- | ------ | ------------------------------------------ |
    | `Order Date` | 1         | 75%    | 03.10.2026, 19.10.2026, 21.10.2026, ...    |
    | `Ship Date`  | 2         | 100%   |                                            |

Here the right column has a quarter of its dates in an unsupported format, and a different date column parses perfectly. Mapping either one would be a silent error, so the run stops and asks.


A quick look
------------------------------------------------------------------------------
Declare a field (the full five-field schema is in `schema.py <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/schema.py>`__):

.. code-block:: python

    import enum
    import agentic_tabular_data_onboarding_demo.api as atdo

    class OrderFields(enum.Enum):
        amount = atdo.core.FieldSpec(
            field_name="amount",
            display_name="Amount",
            description=(
                "Order total in USD after discount, excluding tax. "
                "Not the unit price, not the tax-inclusive total."
            ),
            parser=atdo.core.FloatParser(currency_symbols=("$", "USD")),
            required=True,
            is_nullable=False,
            candidate_columns=("total", "net amount", "order total"),
            keywords=("amount", "total"),
            review_threshold=0.85,  # a wrong mapping here costs money
        )
        # ... order_id (the primary key), order_date, quantity, status

Onboard a file and write the report:

.. code-block:: python

    result = atdo.core.onboard(
        OrderFields,
        "sales-2026-10.tsv",
        model=model,  # any Strands model object, or a model ID
    )
    result.status        # "success" | "partial" | "needs_review" | "failed"
    result.typed_df      # the clean Polars DataFrame
    result.plan          # which column each field came from, and open issues
    result.findings      # everything that was set aside or changed

    paths = atdo.core.make_report_paths("sales-2026-10.tsv")
    atdo.core.write_report(result, paths)

The model is injected by the caller, so the framework names no model or cloud provider. The tests run it on Amazon Bedrock with Amazon Nova 2 Lite. To run the whole flow without any model, pass ``mapping_step=atdo.core.fixed_plan_step(plan)`` instead of ``model``.


The example use case
------------------------------------------------------------------------------
``use_cases/distributor_sales`` is a complete, fictional business built on the framework: a tea brand collects monthly sales reports from dozens of distributors and pays rebates from them, so a wrong column means paying the wrong amount. It comes with:

- a `Target Schema <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/schema.py>`__ of five fields that covers five parser types, and an `onboarding config <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/config.py>`__;
- `eight mock files <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/tree/main/agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/data>`__, each a different situation: clean, renamed, dirty values, two columns nobody can tell apart, a missing column with repeated keys, and three 100-row files for problems outside the sample window, exact parse-rate thresholds, and cost;
- `golden answers <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/golden.py>`__ for every file, used both by the unit tests (which replay the golden plan through the whole flow) and by the real-model evaluation, which reports mapping accuracy, review rate, status accuracy, cost, and the metric that matters most: the **silent error rate**, the share of fields mapped wrong without anyone being asked.

On all eight files, the evaluation runs with no silent errors and every status right.


How the code is organized
------------------------------------------------------------------------------
``core/`` is the reusable framework, numbered in dependency order: each module only uses the ones before it. Every module's docstring names the class or function to start reading from and the design document it implements.

.. list-table::
    :header-rows: 1

    * - stage
      - source
      - design
    * - Value parsers
      - `m01_parsers <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m01_parsers.py>`__
      - `value parser <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/02-value-parser.md>`__
    * - Field Spec, schema self-check
      - `m02_field_spec <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m02_field_spec.py>`__
      - `field spec <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/03-field-spec.md>`__
    * - Read the file as strings, read-only SQL workspace
      - `m03_read_table <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m03_read_table.py>`__, `m04_workspace <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m04_workspace.py>`__
      - `raw table and workspace <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/04-raw-table-and-workspace.md>`__
    * - Candidate ranking, Mapping Context
      - `m05_candidates <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m05_candidates.py>`__
      - `candidate ranking <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/05-candidate-ranking.md>`__
    * - Mapping Plan
      - `m06_mapping_plan <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m06_mapping_plan.py>`__
      - `mapping agent <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/06-mapping-agent.md>`__
    * - Plan validation, issue evidence
      - `m07_plan_validation <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m07_plan_validation.py>`__
      - `plan validation <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/07-plan-validation.md>`__
    * - Executor, Onboarding Result
      - `m08_executor <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m08_executor.py>`__
      - `executor and result <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/08-executor-and-result.md>`__
    * - Mapping Agent: tools, prompts, structured answer
      - `m09_templating <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m09_templating.py>`__, `m10_agent <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m10_agent.py>`__, `templates <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/tree/main/agentic_tabular_data_onboarding_demo/core/templates>`__
      - `mapping agent <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/06-mapping-agent.md>`__
    * - The entry point, ``onboard``
      - `m11_onboard <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m11_onboard.py>`__
      - `overview <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/01-overview.md>`__
    * - Markdown report
      - `m12_report <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m12_report.py>`__
      - `report <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/10-report.md>`__
    * - Golden Cases and metrics
      - `m13_evaluation <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/m13_evaluation.py>`__
      - `risks and evaluation <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/01-requirements/07-risks-and-evaluation.md>`__

Everything a use case needs is re-exported from `core/api.py <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/agentic_tabular_data_onboarding_demo/core/api.py>`__, documented in the `API reference <https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/py-modindex.html>`__.


Read the design
------------------------------------------------------------------------------
The full design is written as an agent skill, `atdo-base <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/SKILL.md>`__, so coding agents working on this repo read the same documents people do (a Chinese edition is in ``atdo-base-cn``). Good places to start:

- `Problem and scope <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/01-requirements/01-problem-and-scope.md>`__: what is and is not solved.
- `Design principles <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/01-requirements/03-principles.md>`__: the ten rules no change may break.
- `Data lifecycle <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/01-requirements/05-data-lifecycle.md>`__: the four shapes data passes through, from raw strings to typed values.
- `Decisions and experiments <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/02-implementation-design/09-decisions.md>`__: every design choice, what was rejected, and the real-model runs that forced the deterministic checks.
- `New use case runbook <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/03-use-cases/00-new-use-case-runbook.md>`__: how to bring a new kind of data onto the framework and prove it works.
- `Related work <https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/.claude/skills/atdo-base/references/01-requirements/08-related-work.md>`__: schema matching research, data cleaning agents, and onboarding products this design draws on.


.. _install:

Install
------------------------------------------------------------------------------

``agentic_tabular_data_onboarding_demo`` is released on PyPI, so all you need is to:

.. code-block:: console

    $ pip install agentic-tabular-data-onboarding-demo

To upgrade to latest version:

.. code-block:: console

    $ pip install --upgrade agentic-tabular-data-onboarding-demo
