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
from .m06_mapping_plan import ValidationConfig
from .m06_mapping_plan import validate_plan
from .m07_executor import OnboardingResult
from .m07_executor import execute
from .m07_executor import needs_review_result
from .m08_agent import DEFAULT_MAX_TURNS
from .m08_agent import OnboardingSession
from .m08_agent import run_mapping_agent

if T.TYPE_CHECKING:  # pragma: no cover
    from strands.models.model import Model

#: The step that decides the plan: given the session and the context, return a plan.
MappingStep = T.Callable[[OnboardingSession, MappingContext], MappingPlan]


class OnboardingConfig(BaseModel):
    """
    All settings of one onboarding run.
    """

    # fmt: off
    ranking: RankingConfig = Field(default_factory=RankingConfig)  #: Candidate ranking settings.
    validation: ValidationConfig = Field(default_factory=ValidationConfig)  #: Plan validation settings.
    max_turns: int = Field(default=DEFAULT_MAX_TURNS, ge=1)  #: Most model turns of the Mapping Agent.
    # fmt: on


def agent_mapping_step(
    field_def_enum: type[enum.Enum],
    model: Model | str,
    max_turns: int = DEFAULT_MAX_TURNS,
) -> MappingStep:
    """
    A mapping step that asks the Mapping Agent, using the given model.
    """

    def step(
        session: OnboardingSession, context: MappingContext
    ) -> MappingPlan:  # pragma: no cover (calls the model)
        return run_mapping_agent(session, context, field_def_enum, model, max_turns)

    return step


def onboard(
    path: str | Path,
    field_def_enum: type[enum.Enum],
    model: Model | str | None = None,
    mapping_step: MappingStep | None = None,
    config: OnboardingConfig | None = None,
    file_format: FileFormat | None = None,
) -> OnboardingResult:
    """
    Onboard one file: check the schema, read the file, rank candidates, get a
    plan, validate it, and execute it when it has no issues.

    Give exactly one of ``model`` and ``mapping_step``.

    :param model: Strands model object or model ID for the Mapping Agent.
    :param mapping_step: a replacement for the agent, returning a plan.
    :raises ValueError: unless exactly one of model and mapping_step is given.
    :raises FieldDefEnumError: if the Target Schema is invalid.
    """
    if (model is None) == (mapping_step is None):
        raise ValueError("give exactly one of model and mapping_step")
    if config is None:
        config = OnboardingConfig()
    if mapping_step is None:
        mapping_step = agent_mapping_step(field_def_enum, model, config.max_turns)
    check_field_def_enum(field_def_enum)
    raw_table = read_table(path, file_format=file_format)
    context = build_mapping_context(raw_table, field_def_enum, config.ranking)
    with Workspace(raw_table) as workspace:
        session = OnboardingSession(
            raw_table, workspace, field_def_enum, config.ranking
        )
        plan = mapping_step(session, context)
    plan = validate_plan(plan, field_def_enum, raw_table, config.validation)
    if plan.is_resolved:
        result = execute(raw_table, plan, field_def_enum)
    else:
        result = needs_review_result(raw_table, plan)
    result.context = context
    return result
