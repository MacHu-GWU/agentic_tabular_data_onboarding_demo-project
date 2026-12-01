# -*- coding: utf-8 -*-

"""
Mapping Agent: the only step that calls an LLM. It reads the Mapping Context,
explores the source file with read-only tools, and returns a Mapping Plan.

The model is injected by the caller, so this module names no model or cloud
provider. The tools are methods of :class:`OnboardingSession`, which owns the
workspace and the schema; they can be tested without any model.

The system prompt and the user message are Jinja2 templates (Markdown files in
``templates/``). :class:`AgentConfig` holds the variables that change them, and
both templates can be replaced, as can the tool set be extended, through the
factory :func:`build_agent`. This module also holds the small template helpers
the report module reuses.
"""

from __future__ import annotations

import typing as T
import re
import enum
import inspect
from pathlib import Path

import jinja2

from pydantic import BaseModel
from pydantic import Field
from pydantic import field_validator
from strands import Agent
from strands import tool
from strands.types.exceptions import MaxTokensReachedException

from .m02_field_spec import iter_field_specs
from .m03_read_table import ROW_NO_COLUMN
from .m03_read_table import RawTable
from .m04_workspace import TABLE_NAME
from .m04_workspace import DEFAULT_LIMIT
from .m04_workspace import Workspace
from .m05_candidates import RankingConfig
from .m05_candidates import MappingContext
from .m05_candidates import compute_evidence
from .m05_candidates import compare_columns
from .m06_mapping_plan import ColumnMapping
from .m06_mapping_plan import MappingIssue
from .m06_mapping_plan import MappingPlan
from .m06_mapping_plan import ValidationConfig
from .m06_mapping_plan import ToolUsage
from .m06_mapping_plan import AgentRun
from .m06_mapping_plan import MappingOutcome

if T.TYPE_CHECKING:  # pragma: no cover
    from strands.agent.agent_result import AgentResult
    from strands.models.model import Model

#: Most model turns the agent may take before it must answer.
DEFAULT_MAX_TURNS = 30
#: Largest number of values :meth:`OnboardingSession.get_column_values` returns.
MAX_COLUMN_VALUES = 100

#: Folder of the templates shipped with the framework.
TEMPLATES_DIR = Path(__file__).absolute().parent / "templates"
#: Default system prompt template.
DEFAULT_SYSTEM_PROMPT_TEMPLATE = TEMPLATES_DIR / "system_prompt.md.jinja"
#: Default user message template.
DEFAULT_USER_PROMPT_TEMPLATE = TEMPLATES_DIR / "user_prompt.md.jinja"


def tidy_markdown(text: str) -> str:
    """
    Collapse runs of blank lines into one and end with exactly one newline, so
    templates can stay readable without fighting Jinja2 whitespace control.
    """
    return re.sub(r"\n{3,}", "\n\n", text).strip("\n") + "\n"


def render_template(
    template_path: str | Path,
    filters: dict[str, T.Callable[..., T.Any]] | None = None,
    **variables: T.Any,
) -> str:
    """
    Render a Jinja2 Markdown template file, then :func:`tidy_markdown` it.
    Undefined variables raise an error instead of rendering as empty.
    """
    template_path = Path(template_path)
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(template_path.parent)),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=jinja2.StrictUndefined,
        autoescape=False,
    )
    if filters:
        env.filters.update(filters)
    text = env.get_template(template_path.name).render(**variables)
    return tidy_markdown(text)


def docstring_paragraph(obj: T.Any) -> str:
    """
    The docstring of a class or function as one paragraph.
    """
    return " ".join(inspect.cleandoc(obj.__doc__ or "").split())


def _nested_model(annotation: T.Any) -> type[BaseModel] | None:
    """
    The pydantic model inside a field annotation such as ``X``, ``list[X]``,
    ``X | None``, or ``dict[str, list[X]]``, if any.
    """
    if inspect.isclass(annotation) and issubclass(annotation, BaseModel):
        return annotation
    for arg in T.get_args(annotation):
        nested = _nested_model(arg)
        if nested is not None:
            return nested
    return None


def describe_model(model: type[BaseModel], depth: int = 0) -> str:
    """
    A nested Markdown list of a model's fields and their descriptions,
    recursing into nested models. This is how a model an LLM reads explains
    itself in a prompt: the field descriptions are the single source of truth.
    """
    indent = "  " * depth
    lines = []
    for name, info in model.model_fields.items():
        lines.append(f"{indent}- `{name}`: {info.description}")
        nested = _nested_model(info.annotation)
        if nested is not None:
            lines.append(f"{indent}  Each one has:")
            lines.append(describe_model(nested, depth + 1))
    return "\n".join(lines)


class AgentConfig(BaseModel):
    """
    Settings of the Mapping Agent that are not about the data: how long it may
    run, business notes for its prompt, and which prompt templates to use.
    Rules shared with plan validation (review threshold, column reuse) live in
    :class:`ValidationConfig`, so the agent and the validator never disagree.
    """

    # fmt: off
    max_turns: int = Field(default=DEFAULT_MAX_TURNS, ge=1)  #: Most model turns before the agent must answer.
    cross_field_notes: list[str] = Field(default_factory=list)  #: Facts relating fields, such as "order_date is never later than ship_date".
    extra_instructions: list[str] = Field(default_factory=list)  #: Anything else the agent must follow, in plain language.
    system_prompt_template: Path | None = Field(default=None)  #: Replaces the default system prompt template.
    user_prompt_template: Path | None = Field(default=None)  #: Replaces the default user message template.
    # fmt: on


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
    field_name: str = Field(description="The target field.")
    source_column: str | None = Field(default=None, description="Exact source column name, or null.")
    confidence: float = Field(ge=0.0, le=1.0, description="How sure you are, 0 to 1.")
    rationale: str = Field(description="The evidence: name tier, parse rate, tool counts. For an issue, why a human must decide.")
    issue_kind: DecisionIssueKind = Field(default="none", description="none when the field is decided, otherwise the kind of issue.")
    issue_candidates: list[str] = Field(default_factory=list, description="Source columns involved in the issue.")
    suggestion: str = Field(default="", description="For an issue: what the data provider should change in the file.")
    # fmt: on

    _lists = field_validator("issue_candidates", mode="before")(_none_to_list)


class AgentAnswer(BaseModel):
    """
    The agent's structured output: one decision per target field.
    """

    # fmt: off
    decisions: list[FieldDecision] = Field(default_factory=list, description="Exactly one decision per target field. Always a list, never null.")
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


def tool_summary(agent_tool: T.Any) -> dict[str, str]:
    """
    Name and one-paragraph description of a Strands tool, from its docstring.
    """
    description = agent_tool.tool_spec.get("description", "")
    first_paragraph = description.strip().split("\n\n")[0]
    return {
        "name": agent_tool.tool_name,
        "description": " ".join(first_paragraph.split()),
    }


def build_system_prompt(
    field_def_enum: type[enum.Enum],
    tools: list[T.Any],
    agent_config: AgentConfig | None = None,
    validation_config: ValidationConfig | None = None,
    ranking_config: RankingConfig | None = None,
) -> str:
    """
    Render the system prompt: how to work, the tools, the rules set by the
    configs, and every target field.

    :param tools: the Strands tools the agent will have; listed in the prompt.
    """
    if agent_config is None:
        agent_config = AgentConfig()
    if validation_config is None:
        validation_config = ValidationConfig()
    if ranking_config is None:
        ranking_config = RankingConfig()
    template_path = (
        agent_config.system_prompt_template or DEFAULT_SYSTEM_PROMPT_TEMPLATE
    )
    return render_template(
        template_path,
        specs=list(iter_field_specs(field_def_enum)),
        tools=[tool_summary(agent_tool) for agent_tool in tools],
        table_name=TABLE_NAME,
        row_no_column=ROW_NO_COLUMN,
        max_candidates=ranking_config.max_candidates,
        context_doc=docstring_paragraph(MappingContext),
        context_fields=describe_model(MappingContext),
        review_threshold=validation_config.review_threshold,
        allow_column_reuse=validation_config.allow_column_reuse,
        cross_field_notes=agent_config.cross_field_notes,
        extra_instructions=agent_config.extra_instructions,
    )


def build_user_prompt(
    context: MappingContext, agent_config: AgentConfig | None = None
) -> str:
    """
    Render the user message: the Mapping Context as JSON, then the request.
    """
    if agent_config is None:
        agent_config = AgentConfig()
    template_path = agent_config.user_prompt_template or DEFAULT_USER_PROMPT_TEMPLATE
    return render_template(
        template_path, context_json=context.model_dump_json(indent=2)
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
        comparison = compare_columns(
            self.specs[field_name], self.raw_table, column_a, column_b
        )
        return comparison.model_dump()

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
    agent_config: AgentConfig | None = None,
    validation_config: ValidationConfig | None = None,
    extra_tools: list[T.Any] | None = None,
) -> Agent:
    """
    The factory of the Mapping Agent. Building it calls no model.

    :param model: a Strands model object or model ID, chosen by the caller.
    :param agent_config: prompt variables and templates.
    :param validation_config: the rules the plan is validated against; the
        prompt states the same rules.
    :param extra_tools: Strands tools added to the session's tools, for
        example a business-specific check. They appear in the prompt too.
    """
    tools = session.tools() + list(extra_tools or [])
    system_prompt = build_system_prompt(
        field_def_enum,
        tools,
        agent_config=agent_config,
        validation_config=validation_config,
        ranking_config=session.ranking_config,
    )
    return Agent(
        model=model,
        system_prompt=system_prompt,
        tools=tools,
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


def agent_run_from_metrics(
    metrics: T.Any,
    model_id: str | None = None,
    stop_reason: str = "",
    error: str | None = None,
) -> AgentRun:
    """
    Summarize Strands event loop metrics (``AgentResult.metrics`` or
    ``Agent.event_loop_metrics``) as an :class:`AgentRun`.
    """
    usage = metrics.accumulated_usage or {}
    tools = [
        ToolUsage(
            name=name,
            calls=tool_metrics.call_count,
            errors=tool_metrics.error_count,
            seconds=tool_metrics.total_time,
        )
        for name, tool_metrics in metrics.tool_metrics.items()
    ]
    return AgentRun(
        model_id=model_id,
        stop_reason=stop_reason,
        turns=metrics.cycle_count,
        input_tokens=usage.get("inputTokens", 0),
        output_tokens=usage.get("outputTokens", 0),
        total_tokens=usage.get("totalTokens", 0),
        seconds=sum(metrics.cycle_durations),
        tools=tools,
        error=error,
    )


def model_id_of(model: T.Any) -> str | None:
    """
    The model ID of a Strands model object or a model ID string, when known.
    """
    if isinstance(model, str):
        return model
    config = getattr(model, "config", None)
    if isinstance(config, dict):
        return config.get("model_id")
    return None


def run_mapping_agent(
    session: OnboardingSession,
    context: MappingContext,
    field_def_enum: type[enum.Enum],
    model: Model | str,
    agent_config: AgentConfig | None = None,
    validation_config: ValidationConfig | None = None,
    extra_tools: list[T.Any] | None = None,
) -> MappingOutcome:  # pragma: no cover (calls the model; covered by tests_int)
    """
    Ask the agent for a Mapping Plan, and report the run's cost. Parameters as
    in :func:`build_agent`.
    """
    if agent_config is None:
        agent_config = AgentConfig()
    agent = build_agent(
        session, field_def_enum, model, agent_config, validation_config, extra_tools
    )
    model_id = model_id_of(model)
    try:
        result = agent(
            build_user_prompt(context, agent_config),
            structured_output_model=AgentAnswer,
            limits={"turns": agent_config.max_turns},
        )
    except MaxTokensReachedException:
        # The model wrote past its output limit instead of answering; treat it
        # like any run without an answer.
        reason = "the model reached its output token limit"
        run = agent_run_from_metrics(
            agent.event_loop_metrics, model_id, "max_tokens", reason
        )
        return MappingOutcome(plan=no_plan_returned(reason), agent_run=run)
    run = agent_run_from_metrics(result.metrics, model_id, str(result.stop_reason))
    return MappingOutcome(plan=plan_from_result(result, field_def_enum), agent_run=run)
