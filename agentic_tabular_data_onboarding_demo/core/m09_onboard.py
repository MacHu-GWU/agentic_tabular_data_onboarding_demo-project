# -*- coding: utf-8 -*-

"""
The entry point: onboard one file onto one Target Schema, from reading the file
to the final :class:`OnboardingResult`.

The mapping step is injected: either a model, which runs the Mapping Agent, or
any function that returns a Mapping Plan, such as a stub returning a golden
plan in tests.
"""

from __future__ import annotations

import typing as T
import enum
from pathlib import Path

from pydantic import BaseModel
from pydantic import Field

from .m02_field_spec import check_field_def_enum
from .m03_read_table import FileFormat
from .m03_read_table import read_table
from .m04_workspace import Workspace
from .m05_candidates import RankingConfig
from .m05_candidates import MappingContext
from .m05_candidates import build_mapping_context
from .m06_mapping_plan import MappingPlan
from .m06_mapping_plan import MappingOutcome
from .m06_mapping_plan import ValidationConfig
from .m06_mapping_plan import validate_plan
from .m06_mapping_plan import attach_issue_evidence
from .m07_executor import OnboardingResult
from .m07_executor import execute
from .m07_executor import needs_review_result
from .m08_agent import AgentConfig
from .m08_agent import OnboardingSession
from .m08_agent import run_mapping_agent

if T.TYPE_CHECKING:  # pragma: no cover
    from strands.models.model import Model

#: The step that decides the plan: given the session and the context, return a
#: plan, or a plan with the agent run that made it.
MappingStep = T.Callable[
    [OnboardingSession, MappingContext], MappingPlan | MappingOutcome
]


class OnboardingConfig(BaseModel):
    """
    All settings of one onboarding run.
    """

    # fmt: off
    ranking: RankingConfig = Field(default_factory=RankingConfig)  #: Candidate ranking settings.
    validation: ValidationConfig = Field(default_factory=ValidationConfig)  #: Plan validation settings.
    agent: AgentConfig = Field(default_factory=AgentConfig)  #: Mapping Agent settings and prompt templates.
    # fmt: on


def agent_mapping_step(
    field_def_enum: type[enum.Enum],
    model: Model | str,
    agent_config: AgentConfig | None = None,
    validation_config: ValidationConfig | None = None,
    extra_tools: list[T.Any] | None = None,
) -> MappingStep:
    """
    A mapping step that asks the Mapping Agent, using the given model.
    Parameters as in :func:`build_agent`.
    """

    def step(
        session: OnboardingSession, context: MappingContext
    ) -> MappingOutcome:  # pragma: no cover (calls the model)
        return run_mapping_agent(
            session,
            context,
            field_def_enum,
            model,
            agent_config=agent_config,
            validation_config=validation_config,
            extra_tools=extra_tools,
        )

    return step


def onboard(
    path: str | Path,
    field_def_enum: type[enum.Enum],
    model: Model | str | None = None,
    mapping_step: MappingStep | None = None,
    config: OnboardingConfig | None = None,
    file_format: FileFormat | None = None,
    extra_tools: list[T.Any] | None = None,
) -> OnboardingResult:
    """
    Onboard one file: check the schema, read the file, rank candidates, get a
    plan, validate it, and execute it when it has no issues. When it has
    issues, attach evidence from the data to each one instead.

    Give exactly one of ``model`` and ``mapping_step``.

    :param model: Strands model object or model ID for the Mapping Agent.
    :param mapping_step: a replacement for the agent, returning a plan.
    :param extra_tools: Strands tools added to the agent's tools; needs ``model``.
    :raises ValueError: unless exactly one of model and mapping_step is given,
        or if extra_tools come with a mapping_step.
    :raises FieldDefEnumError: if the Target Schema is invalid.
    """
    if (model is None) == (mapping_step is None):
        raise ValueError("give exactly one of model and mapping_step")
    if extra_tools and mapping_step is not None:
        raise ValueError(
            "extra_tools are for the agent; a mapping_step does not use them"
        )
    if config is None:
        config = OnboardingConfig()
    if mapping_step is None:
        mapping_step = agent_mapping_step(
            field_def_enum,
            model,
            agent_config=config.agent,
            validation_config=config.validation,
            extra_tools=extra_tools,
        )
    check_field_def_enum(field_def_enum)
    raw_table = read_table(path, file_format=file_format)
    context = build_mapping_context(raw_table, field_def_enum, config.ranking)
    with Workspace(raw_table) as workspace:
        session = OnboardingSession(
            raw_table, workspace, field_def_enum, config.ranking
        )
        outcome = mapping_step(session, context)
    if isinstance(outcome, MappingOutcome):
        plan = outcome.plan
        agent_run = outcome.agent_run
    else:
        plan = outcome
        agent_run = None
    plan = validate_plan(
        plan,
        field_def_enum,
        raw_table,
        config.validation,
        context=context,
        ranking_config=config.ranking,
    )
    if plan.is_resolved:
        result = execute(raw_table, plan, field_def_enum)
    else:
        plan = attach_issue_evidence(plan, field_def_enum, raw_table, config.ranking)
        result = needs_review_result(raw_table, plan)
    result.context = context
    result.agent_run = agent_run
    return result
