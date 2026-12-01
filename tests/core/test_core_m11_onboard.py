# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m11_onboard import OnboardingConfig
from agentic_tabular_data_onboarding_demo.core.m11_onboard import agent_mapping_step
from agentic_tabular_data_onboarding_demo.core.m11_onboard import fixed_plan_step
from agentic_tabular_data_onboarding_demo.core.m11_onboard import onboard

import pytest

import enum
from pathlib import Path

from agentic_tabular_data_onboarding_demo.core import m11_onboard
from agentic_tabular_data_onboarding_demo.core.m02_field_spec import FieldDefEnumError
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingIssue
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingPlan
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import AgentRun
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingOutcome
from agentic_tabular_data_onboarding_demo.core.m07_plan_validation import (
    ValidationConfig,
)
from agentic_tabular_data_onboarding_demo.core.m10_agent import AgentConfig
from agentic_tabular_data_onboarding_demo.tests.fixtures import make_fields
from agentic_tabular_data_onboarding_demo.tests.fixtures import write_file
from agentic_tabular_data_onboarding_demo.tests.fixtures import mapping
from agentic_tabular_data_onboarding_demo.tests.fixtures import plan_of

FIELDS = make_fields()
PLAN = plan_of(order_id="ID", quantity="Qty", note="Memo")


@pytest.fixture
def path(tmp_path) -> Path:
    # Row 2's quantity does not parse: 80% parse, just enough to map the column.
    return write_file(
        tmp_path,
        "ID\tQty\tMemo\nA1\t1\tx\nA2\tbad\ty\nA3\t3\t\nA4\t4\tz\nA5\t5\tw\n",
    )


def test_fixed_plan_step(path):
    calls = []

    def step(session, context):
        # The step sees a live workspace, the schema, and the ranked context.
        calls.append(session.run_sql("SELECT COUNT(*) FROM raw")["rows"][0][0])
        assert session.field_def_enum is FIELDS
        assert context.n_rows == 5
        return fixed_plan_step(PLAN)(session, context)

    result = onboard(FIELDS, path, mapping_step=step)
    assert calls == [5]
    assert result.status == "partial"  # row 2 is set aside
    assert result.source_path == str(path)
    assert result.context.n_rows == 5
    assert result.agent_run is None


def test_config_is_used(path):
    config = OnboardingConfig(validation=ValidationConfig(review_threshold=0.99))
    result = onboard(
        FIELDS,
        path,
        mapping_step=fixed_plan_step(PLAN),
        onboarding_config=config,
        file_format="tsv",
    )
    assert result.status == "needs_review"  # confidence 0.95 < 0.99


def test_model_and_step_are_exclusive(path):
    with pytest.raises(ValueError):
        onboard(FIELDS, path)
    with pytest.raises(ValueError):
        onboard(FIELDS, path, model="m", mapping_step=fixed_plan_step(PLAN))


def test_extra_tools_need_a_model(path):
    with pytest.raises(ValueError):
        onboard(FIELDS, path, mapping_step=fixed_plan_step(PLAN), extra_tools=["t"])


def test_invalid_schema_rejected(path):
    bad = enum.Enum("Bad", {"x": 1})
    with pytest.raises(FieldDefEnumError):
        onboard(bad, path, mapping_step=fixed_plan_step(PLAN))


def test_agent_mapping_step_is_lazy():
    """
    Building the agent step calls no model; it only runs when onboard calls it.
    """
    assert callable(agent_mapping_step("fake-model"))


def test_onboard_uses_agent_step_when_given_a_model(monkeypatch, path):
    seen = {}

    def fake_agent_step(model, agent_config, validation_config, extra_tools):
        seen["model"] = model
        seen["max_turns"] = agent_config.max_turns
        seen["reuse"] = validation_config.allow_column_reuse
        seen["extra_tools"] = extra_tools
        return fixed_plan_step(PLAN)

    monkeypatch.setattr(m11_onboard, "agent_mapping_step", fake_agent_step)
    config = OnboardingConfig(
        agent=AgentConfig(max_turns=7),
        validation=ValidationConfig(allow_column_reuse=True),
    )
    result = onboard(
        FIELDS, path, model="some-model", onboarding_config=config, extra_tools=["t"]
    )
    assert result.status == "partial"
    assert seen == {
        "model": "some-model",
        "max_turns": 7,
        "reuse": True,
        "extra_tools": ["t"],
    }


def test_issues_get_evidence_and_nothing_runs(path):
    plan = MappingPlan(
        mappings=[mapping("order_id", "ID"), mapping("note", "Memo")],
        issues=[
            MappingIssue(field_name="quantity", kind="no_candidate", message="none")
        ],
    )
    run = AgentRun(model_id="m", total_tokens=10)
    step = lambda session, context: MappingOutcome(plan=plan, agent_run=run)  # noqa: E731
    result = onboard(FIELDS, path, mapping_step=step)
    assert result.status == "needs_review"
    assert result.agent_run == run
    assert result.typed_df is None
    assert result.plan.issues[0].evidence is not None


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m11_onboard",
        preview=False,
    )
