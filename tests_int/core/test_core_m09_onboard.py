# -*- coding: utf-8 -*-

"""
Onboard the five mock files with the real Mapping Agent on AWS Bedrock and
compare each result with its golden answer. Run by hand:

    .venv/bin/pytest tests_int -s

Skipped when the AWS profile has no credentials. The model and profile come from
``agentic_tabular_data_onboarding_demo.tests.bedrock``.
"""

from agentic_tabular_data_onboarding_demo.core.m09_onboard import onboard

import pytest

from strands.models.bedrock import BedrockModel

from agentic_tabular_data_onboarding_demo.core.m07_executor import OnboardingResult
from agentic_tabular_data_onboarding_demo.tests.bedrock import BedrockUnavailable
from agentic_tabular_data_onboarding_demo.tests.bedrock import make_bedrock_model
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    GoldenCase,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    GOLDEN_CASES,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)


@pytest.fixture(scope="module")
def model() -> BedrockModel:
    try:
        return make_bedrock_model()
    except BedrockUnavailable as e:
        pytest.skip(str(e))


def summarize(case: GoldenCase, result: OnboardingResult) -> str:
    lines = [f"== {case.filename}: {result.status} (expected {case.expected_status})"]
    run = result.agent_run
    if run is not None:
        lines.append(
            f"   agent: {run.turns} turns, {run.tool_calls} tool calls, "
            f"{run.input_tokens}/{run.output_tokens} tokens in/out, {run.seconds:.1f} s, stop {run.stop_reason}"
        )
    for mapping in result.plan.mappings:
        lines.append(
            f"  {mapping.field_name:11} <- {mapping.source_column!r:20} {mapping.confidence:.2f}  {mapping.rationale}"
        )
    for issue in result.plan.issues:
        lines.append(
            f"  ISSUE {issue.field_name} {issue.kind} {issue.candidates}: {issue.message}"
        )
    return "\n".join(lines)


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case.filename)
def test_onboard_mock_file(model, case: GoldenCase):
    """
    The agent never maps a field to the wrong column without raising an issue
    (silent error), never silently resolves a field that should be an issue,
    and the final status matches the golden answer.
    """
    result = onboard(case.path, OrderFields, model=model)
    print(summarize(case, result))
    issue_fields = {issue.field_name for issue in result.plan.issues}
    for field_name, expected_source in case.sources.items():
        mapping = result.plan.get_mapping(field_name)
        if mapping is None or field_name in issue_fields:
            continue
        assert mapping.source_column == expected_source, f"silent error on {field_name}"
    for field_name in case.issue_fields:
        assert field_name in issue_fields, (
            f"{field_name} was resolved but should be reviewed"
        )
    assert result.status == case.expected_status


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m09_onboard",
        preview=False,
    )
