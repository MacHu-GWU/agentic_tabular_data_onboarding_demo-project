# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import IssueEvidence
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingIssue
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingPlan
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ToolUsage
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import AgentRun
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingOutcome

import pytest

from pydantic import ValidationError

from agentic_tabular_data_onboarding_demo.tests.fixtures import mapping


def test_confidence_bounds():
    with pytest.raises(ValidationError):
        mapping("quantity", "Qty", confidence=1.2)


def test_plan_helpers():
    plan = MappingPlan(mappings=[mapping("quantity", "Qty")])
    assert plan.is_resolved is True
    assert plan.get_mapping("quantity").source_column == "Qty"
    assert plan.get_mapping("order_id") is None
    issue = MappingIssue(field_name="order_id", kind="ambiguous", message="?")
    assert MappingPlan(issues=[issue]).is_resolved is False
    assert issue.candidates == []
    assert issue.suggestion == ""
    assert issue.evidence is None


def test_issue_evidence_defaults():
    evidence = IssueEvidence()
    assert evidence.columns == []
    assert evidence.duplicate_values == {}


def test_agent_run_and_outcome():
    run = AgentRun(tools=[ToolUsage(name="a", calls=2), ToolUsage(name="b", calls=3)])
    assert run.tool_calls == 5
    outcome = MappingOutcome(plan=MappingPlan())
    assert outcome.agent_run is None


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m06_mapping_plan",
        preview=False,
    )
