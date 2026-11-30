# -*- coding: utf-8 -*-

"""
Mapping Agent: the only step that calls an LLM. It reads the Mapping Context,
explores the source file with read-only tools, and returns a Mapping Plan.

The model is injected by the caller, so this module names no model or cloud
provider. The tools are methods of :class:`OnboardingSession`, which owns the
workspace and the schema; they can be tested without any model.
"""

from __future__ import annotations

import typing as T
import enum

from pydantic import BaseModel
from pydantic import Field
from pydantic import field_validator
from strands import Agent
from strands import tool

from .m02_field_spec import iter_field_specs
from .m03_read_table import ROW_NO_COLUMN
from .m03_read_table import RawTable
from .m04_workspace import TABLE_NAME
from .m04_workspace import DEFAULT_LIMIT
from .m04_workspace import Workspace
from .m05_candidates import RankingConfig
from .m05_candidates import MappingContext
from .m05_candidates import compute_evidence
from .m06_mapping_plan import ColumnMapping
from .m06_mapping_plan import MappingIssue
from .m06_mapping_plan import MappingPlan

if T.TYPE_CHECKING:  # pragma: no cover
    from strands.agent.agent_result import AgentResult
    from strands.models.model import Model

#: Most model turns the agent may take before it must answer.
DEFAULT_MAX_TURNS = 30
#: Largest number of values :meth:`OnboardingSession.get_column_values` returns.
MAX_COLUMN_VALUES = 100
#: Example rows kept per outcome by :meth:`OnboardingSession.compare_columns`.
MAX_COMPARE_EXAMPLES = 3
#: Parser kinds whose values have a meaningful order.
ORDERED_KINDS = ("int", "float", "date", "datetime")

#: The fixed part of the system prompt: how to work, independent of any business.
METHOD_PROMPT = f"""\
You map the columns of a user-uploaded table onto a fixed target schema.

## Your task

For every target field, decide which source column holds it, or explain why you
cannot decide. You never change data; deterministic code parses and validates it
later using your decisions. Your final answer is an AgentAnswer: one decision
per target field.

## What you receive

- The target fields, described below.
- A Mapping Context (JSON) in the user message:
  - `fields`: for each target field, candidate source columns ranked by
    deterministic code. Evidence per candidate: `name_tier` (1 exact name,
    2 keyword in the name, 3 similar name, 4 no name match), `parse_rate` (share
    of non-empty values the field's parser accepts), `null_rate`,
    `distinct_rate` (only for distinct fields), and `failed_examples`.
    Columns whose values mostly fail to parse are already left out, so an empty
    candidate list means no column fits.
  - `columns`: a profile of every source column with sample values.
- Read-only tools to look further: `run_sql` on table `{TABLE_NAME}` (columns are
  the source column names, plus `{ROW_NO_COLUMN}`; quote names with double quotes),
  `get_column_values`, `probe_field`, and `compare_columns`.

## How to decide

1. A column name is only a hint. The values confirm: a good candidate has a high
   parse rate and sample values that fit the field's description.
2. One source column feeds at most one field. Decide all fields together: when
   two fields want the same column, give it to the better fit and look again for
   the other field.
3. Use the tools when the context is not enough, for example to check which
   numeric column is a total and which a price.
4. Any statement about how two columns relate (one is earlier, larger, or equal
   to the other) must come from `compare_columns`, quoted with its counts. Never
   infer it from a few samples. If the counts are mixed, for example one column
   is earlier in some rows and later in others, order cannot tell the columns
   apart.
5. When the evidence does not single out one column, do not guess: report an
   issue. A silent wrong mapping is far worse than asking a human.
6. Never invent values, columns, or evidence. Use exact source column names.

## Confidence

- 0.9 or more: name and values agree, no plausible alternative.
- 0.7 to 0.9: a good fit with a minor doubt; say the doubt in the rationale.
- Below 0.7: you are not sure. Report an issue instead of a mapping.

## Your answer

`decisions` holds exactly one decision per target field. Always give a list,
never null. In each decision:

- You found the column: `source_column` is its exact name, `issue_kind` is "none".
- An optional field with no matching column: `source_column` null, `issue_kind`
  "none".
- A required field with no matching column: `source_column` null, `issue_kind`
  "no_candidate".
- Several columns fit and you cannot tell them apart: `issue_kind` "ambiguous",
  with those columns in `issue_candidates`.
- The right column exists but its values are badly wrong: "bad_values".
- The identifier column has repeated values: "duplicate_identifier".
- `rationale` cites the evidence (name tier, parse rate, tool counts); for an
  issue, it says for a human reader why you could not decide.
- `suggestion`, for an issue: what the data provider should change in the file.
"""


#: An issue the agent can raise; "none" means the field is decided.
DecisionIssueKind = T.Literal[
    "none", "no_candidate", "ambiguous", "bad_values", "duplicate_identifier", "other"
]


def _none_to_list(value: T.Any) -> T.Any:
    if value is None:
        return []
    return value


class FieldDecision(BaseModel):
    """
    The agent's decision for one target field. A flat shape on purpose: smaller
    models fill it reliably, where a plan with two nested lists fails.
    """

    # fmt: off
    field_name: str = Field(description="The target field.")  #: The target field.
    source_column: str | None = Field(default=None, description="Exact source column name, or null.")  #: The chosen source column, or None.
    confidence: float = Field(ge=0.0, le=1.0, description="0 to 1.")  #: How sure the agent is.
    rationale: str = Field(description="The evidence; for an issue, why a human must decide.")  #: Evidence or reason.
    issue_kind: DecisionIssueKind = Field(default="none", description="'none' when decided, otherwise the kind of issue.")  #: "none", or the kind of issue.
    issue_candidates: list[str] = Field(default_factory=list, description="Source columns involved in the issue.")  #: Columns involved in the issue.
    suggestion: str = Field(default="", description="For an issue: what the data provider should change.")  #: Advice for the data provider.
    # fmt: on

    _lists = field_validator("issue_candidates", mode="before")(_none_to_list)


class AgentAnswer(BaseModel):
    """
    The agent's structured output: one decision per target field.
    """

    # fmt: off
    decisions: list[FieldDecision] = Field(default_factory=list, description="Exactly one decision per target field.")  #: One per target field.
    # fmt: on

    _lists = field_validator("decisions", mode="before")(_none_to_list)


def plan_from_answer(
    answer: AgentAnswer, field_def_enum: type[enum.Enum]
) -> MappingPlan:
    """
    Convert the agent's decisions into a Mapping Plan.

    A decision without an issue becomes a mapping. A ``no_candidate`` decision
    for an optional field also becomes a mapping without a column, because an
    optional field may have none. Every other decision becomes an issue.
    """
    specs = {spec.field_name: spec for spec in iter_field_specs(field_def_enum)}
    mappings: list[ColumnMapping] = []
    issues: list[MappingIssue] = []
    for decision in answer.decisions:
        spec = specs.get(decision.field_name)
        optional_without_column = (
            decision.issue_kind == "no_candidate"
            and decision.source_column is None
            and spec is not None
            and not spec.required
        )
        if decision.issue_kind == "none" or optional_without_column:
            mappings.append(
                ColumnMapping(
                    field_name=decision.field_name,
                    source_column=decision.source_column,
                    confidence=decision.confidence,
                    rationale=decision.rationale,
                )
            )
        else:
            issues.append(
                MappingIssue(
                    field_name=decision.field_name,
                    kind=decision.issue_kind,
                    candidates=decision.issue_candidates,
                    message=decision.rationale,
                    suggestion=decision.suggestion,
                )
            )
    return MappingPlan(mappings=mappings, issues=issues)


def build_system_prompt(field_def_enum: type[enum.Enum]) -> str:
    """
    The system prompt: :data:`METHOD_PROMPT` plus every field rendered for the agent.
    """
    sections = [METHOD_PROMPT, "## Target fields", ""]
    for spec in iter_field_specs(field_def_enum):
        sections.append(spec.render_for_agent())
        sections.append("")
    return "\n".join(sections)


def build_user_prompt(context: MappingContext) -> str:
    """
    The user message: the Mapping Context as JSON, then the request.
    """
    return (
        "Mapping Context:\n"
        f"{context.model_dump_json(indent=2)}\n\n"
        "Decide every target field for this file."
    )


class OnboardingSession:
    """
    Holds what the agent's tools need: the Raw Table, its Workspace, the Target
    Schema, and the ranking settings. Every tool is read-only and returns a
    small dict; invalid arguments come back as ``{"error": ...}``.
    """

    def __init__(
        self,
        raw_table: RawTable,
        workspace: Workspace,
        field_def_enum: type[enum.Enum],
        ranking_config: RankingConfig | None = None,
    ):
        if ranking_config is None:
            ranking_config = RankingConfig()
        self.raw_table = raw_table
        self.workspace = workspace
        self.specs = {
            spec.field_name: spec for spec in iter_field_specs(field_def_enum)
        }
        self.ranking_config = ranking_config

    def _unknown(
        self, column: str | None, field_name: str | None
    ) -> dict[str, str] | None:
        if column is not None and column not in self.raw_table.columns:
            return {
                "error": f"unknown column {column!r}; columns are {self.raw_table.columns}"
            }
        if field_name is not None and field_name not in self.specs:
            return {
                "error": f"unknown field {field_name!r}; fields are {list(self.specs)}"
            }
        return None

    @tool
    def run_sql(self, query: str, limit: int = DEFAULT_LIMIT) -> dict[str, T.Any]:
        """
        Run one read-only SQLite query on the source table "raw". Every source
        column is TEXT and named exactly as in the file; quote names with
        double quotes. "_row_no" is the row number in the file.

        :param query: a single SELECT statement.
        :param limit: rows to return, at most 200.
        """
        return self.workspace.query(query, limit).model_dump()

    @tool
    def get_column_values(
        self,
        column: str,
        field_name: str | None = None,
        only_failed: bool = False,
        limit: int = 30,
    ) -> dict[str, T.Any]:
        """
        Read raw values of one source column with their row numbers. With a
        field_name and only_failed, return only the values that field's parser
        rejects.

        :param column: exact source column name.
        :param field_name: target field whose parser judges the values.
        :param only_failed: return only values the parser rejects.
        :param limit: values to return, at most 100.
        """
        unknown = self._unknown(column, field_name)
        if unknown is not None:
            return unknown
        if only_failed and field_name is None:
            return {"error": "only_failed needs a field_name"}
        limit = max(1, min(limit, MAX_COLUMN_VALUES))
        row_nos = self.raw_table.df[ROW_NO_COLUMN].to_list()
        values = self.raw_table.df[column].to_list()
        selected = []
        for row_no, raw in zip(row_nos, values):
            if only_failed:
                result = self.specs[field_name].parser.parse(raw)
                if result.ok:
                    continue
                selected.append({"row_no": row_no, "value": raw, "error": result.error})
            else:
                selected.append({"row_no": row_no, "value": raw})
        return {
            "column": column,
            "total": len(selected),
            "values": selected[:limit],
            "truncated": len(selected) > limit,
        }

    @tool
    def probe_field(self, column: str, field_name: str) -> dict[str, T.Any]:
        """
        Measure how well one source column fits one target field, even a column
        that is not among the field's ranked candidates.

        :param column: exact source column name.
        :param field_name: target field.
        """
        unknown = self._unknown(column, field_name)
        if unknown is not None:
            return unknown
        spec = self.specs[field_name]
        fuzzy_threshold = self.ranking_config.fuzzy_threshold
        if spec.fuzzy_threshold is not None:
            fuzzy_threshold = spec.fuzzy_threshold
        evidence = compute_evidence(spec, self.raw_table, column, fuzzy_threshold)
        return evidence.model_dump()

    @tool
    def compare_columns(
        self, column_a: str, column_b: str, field_name: str
    ) -> dict[str, T.Any]:
        """
        Parse two source columns with one field's parser and compare them row
        by row. Counts rows where column_a is less than, equal to, or greater
        than column_b (earlier or later for dates); for fields without an order,
        only equal and different. Rows where either value is empty or does not
        parse are counted as not_comparable. Use it before saying one column is
        earlier, larger, or the same as another.

        :param column_a: exact source column name.
        :param column_b: exact source column name.
        :param field_name: target field whose parser reads both columns.
        """
        for column in (column_a, column_b):
            unknown = self._unknown(column, field_name)
            if unknown is not None:
                return unknown
        spec = self.specs[field_name]
        ordered = spec.parser.kind in ORDERED_KINDS
        outcomes = ["a_less_than_b", "a_equal_b", "a_greater_than_b"]
        if not ordered:
            outcomes = ["a_equal_b", "a_differs_from_b"]
        counts = {outcome: 0 for outcome in outcomes}
        examples: dict[str, list[dict[str, T.Any]]] = {
            outcome: [] for outcome in outcomes
        }
        not_comparable = 0
        row_nos = self.raw_table.df[ROW_NO_COLUMN].to_list()
        values_a = self.raw_table.df[column_a].to_list()
        values_b = self.raw_table.df[column_b].to_list()
        for row_no, raw_a, raw_b in zip(row_nos, values_a, values_b):
            result_a = spec.parser.parse(raw_a)
            result_b = spec.parser.parse(raw_b)
            if (
                not (result_a.ok and result_b.ok)
                or result_a.is_null
                or result_b.is_null
            ):
                not_comparable += 1
                continue
            if result_a.value == result_b.value:
                outcome = "a_equal_b"
            elif not ordered:
                outcome = "a_differs_from_b"
            elif result_a.value < result_b.value:
                outcome = "a_less_than_b"
            else:
                outcome = "a_greater_than_b"
            counts[outcome] += 1
            if len(examples[outcome]) < MAX_COMPARE_EXAMPLES:
                examples[outcome].append({"row_no": row_no, "a": raw_a, "b": raw_b})
        return {
            "column_a": column_a,
            "column_b": column_b,
            "field_name": field_name,
            "compared_rows": sum(counts.values()),
            "not_comparable": not_comparable,
            "counts": counts,
            "examples": examples,
        }

    def tools(self) -> list[T.Any]:
        """
        The tools to pass to the agent.
        """
        return [
            self.run_sql,
            self.get_column_values,
            self.probe_field,
            self.compare_columns,
        ]


def no_plan_returned(reason: str) -> MappingPlan:
    """
    The plan used when the agent ends without a valid answer: one issue, so the
    run stops at needs_review.
    """
    return MappingPlan(
        issues=[
            MappingIssue(
                field_name=None,
                kind="other",
                message=f"the mapping agent returned no plan: {reason}",
                suggestion="retry the upload; if it keeps failing, report it to the platform team",
            )
        ]
    )


def build_agent(
    session: OnboardingSession,
    field_def_enum: type[enum.Enum],
    model: Model | str,
) -> Agent:
    """
    Build the mapping agent. Building it calls no model.

    :param model: a Strands model object or model ID, chosen by the caller.
    """
    return Agent(
        model=model,
        system_prompt=build_system_prompt(field_def_enum),
        tools=session.tools(),
        callback_handler=None,
    )


def plan_from_result(
    result: AgentResult, field_def_enum: type[enum.Enum]
) -> MappingPlan:
    """
    The Mapping Plan built from an agent result, or :func:`no_plan_returned`
    when the agent stopped without an answer (for example, it ran out of turns).
    """
    answer = result.structured_output
    if not isinstance(answer, AgentAnswer):
        return no_plan_returned(f"stop reason {result.stop_reason}")
    return plan_from_answer(answer, field_def_enum)


def run_mapping_agent(
    session: OnboardingSession,
    context: MappingContext,
    field_def_enum: type[enum.Enum],
    model: Model | str,
    max_turns: int = DEFAULT_MAX_TURNS,
) -> MappingPlan:  # pragma: no cover (calls the model; covered by tests_int)
    """
    Ask the agent for a Mapping Plan.

    :param model: a Strands model object or model ID, chosen by the caller.
    :param max_turns: most model turns before the agent must stop.
    """
    agent = build_agent(session, field_def_enum, model)
    result = agent(
        build_user_prompt(context),
        structured_output_model=AgentAnswer,
        limits={"turns": max_turns},
    )
    return plan_from_result(result, field_def_enum)
