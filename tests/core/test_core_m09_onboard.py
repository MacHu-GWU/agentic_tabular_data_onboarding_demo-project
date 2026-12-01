# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m09_onboard import OnboardingConfig
from agentic_tabular_data_onboarding_demo.core.m09_onboard import agent_mapping_step
from agentic_tabular_data_onboarding_demo.core.m09_onboard import onboard

from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import AgentRun
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingOutcome

import pytest

import enum

from agentic_tabular_data_onboarding_demo.core import m09_onboard
from agentic_tabular_data_onboarding_demo.core.m02_field_spec import FieldDefEnumError
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ColumnMapping
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingPlan
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ValidationConfig
from agentic_tabular_data_onboarding_demo.core.m08_agent import AgentConfig
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    GoldenCase,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    GOLDEN_CASES,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    get_golden_case,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)


def golden_step(case: GoldenCase):
    calls = []

    def step(session, context):
        # The step sees a live workspace and the ranked context.
        calls.append(session.run_sql("SELECT COUNT(*) FROM raw")["rows"][0][0])
        assert context.n_rows == calls[0]
        return case.plan()

    return step, calls


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case.filename)
def test_onboard_with_golden_step(case: GoldenCase):
    step, calls = golden_step(case)
    result = onboard(case.path, OrderFields, mapping_step=step)
    assert result.status == case.expected_status
    assert len(calls) == 1
    assert result.context.n_rows == calls[0]


def test_onboard_config_is_used():
    case = get_golden_case("01-clean.tsv")
    step, _ = golden_step(case)
    config = OnboardingConfig(validation=ValidationConfig(review_threshold=0.99))
    result = onboard(
        case.path, OrderFields, mapping_step=step, config=config, file_format="tsv"
    )
    assert result.status == "needs_review"  # golden confidence 0.95 < 0.99


def test_model_and_step_are_exclusive():
    case = get_golden_case("01-clean.tsv")
    with pytest.raises(ValueError):
        onboard(case.path, OrderFields)
    with pytest.raises(ValueError):
        onboard(
            case.path,
            OrderFields,
            model="m",
            mapping_step=lambda session, context: MappingPlan(),
        )


def test_invalid_schema_rejected():
    bad = enum.Enum("Bad", {"x": 1})
    with pytest.raises(FieldDefEnumError):
        onboard(
            get_golden_case("01-clean.tsv").path,
            bad,
            mapping_step=lambda session, context: MappingPlan(),
        )


def test_agent_mapping_step_is_lazy():
    """
    Building the agent step calls no model; it only runs when onboard calls it.
    """
    step = agent_mapping_step(
        OrderFields, "us.anthropic.claude-haiku-4-5-20251001-v1:0"
    )
    assert callable(step)


def test_onboard_uses_agent_step_when_given_a_model(monkeypatch):
    case = get_golden_case("02-renamed.tsv")
    seen = {}

    def fake_agent_step(
        field_def_enum, model, agent_config, validation_config, extra_tools
    ):
        seen["model"] = model
        seen["max_turns"] = agent_config.max_turns
        seen["reuse"] = validation_config.allow_column_reuse
        seen["extra_tools"] = extra_tools
        return lambda session, context: case.plan()

    monkeypatch.setattr(m09_onboard, "agent_mapping_step", fake_agent_step)
    config = OnboardingConfig(
        agent=AgentConfig(max_turns=7),
        validation=ValidationConfig(allow_column_reuse=True),
    )
    result = onboard(
        case.path, OrderFields, model="some-model", config=config, extra_tools=["t"]
    )
    assert result.status == "success"
    assert seen == {
        "model": "some-model",
        "max_turns": 7,
        "reuse": True,
        "extra_tools": ["t"],
    }


def test_extra_tools_need_a_model():
    case = get_golden_case("01-clean.tsv")
    with pytest.raises(ValueError):
        onboard(
            case.path,
            OrderFields,
            mapping_step=lambda session, context: case.plan(),
            extra_tools=["t"],
        )


def test_low_confidence_from_step_needs_review():
    case = get_golden_case("01-clean.tsv")
    plan = case.plan()
    mappings = []
    for mapping in plan.mappings:
        if mapping.field_name == "amount":
            mapping = mapping.model_copy(update={"confidence": 0.5})
        mappings.append(mapping)

    def step(session, context):
        return MappingPlan(mappings=mappings)

    result = onboard(case.path, OrderFields, mapping_step=step)
    assert result.status == "needs_review"
    assert [i.field_name for i in result.plan.issues] == ["amount"]
    assert isinstance(result.plan.mappings[0], ColumnMapping)


def test_outcome_with_agent_run_and_issue_evidence():
    case = get_golden_case("05-broken.tsv")
    run = AgentRun(model_id="m", total_tokens=10)

    def step(session, context):
        return MappingOutcome(plan=case.plan(), agent_run=run)

    result = onboard(case.path, OrderFields, mapping_step=step)
    assert result.agent_run == run
    assert result.status == "needs_review"
    assert all(issue.evidence is not None for issue in result.plan.issues)


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m09_onboard",
        preview=False,
    )
