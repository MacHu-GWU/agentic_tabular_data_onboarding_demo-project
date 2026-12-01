# -*- coding: utf-8 -*-

"""
Onboard every mock file of the distributor sales use case with the real Mapping
Agent on AWS Bedrock, score each result against its golden answer, and print
the evaluation metrics. Run by hand:

    .venv/bin/pytest tests_int -s

Skipped when the AWS profile has no credentials. The model and profile come from
``agentic_tabular_data_onboarding_demo.tests.bedrock``.
"""

from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    GOLDEN_CASES,
)

import pytest

from strands.models.bedrock import BedrockModel

from agentic_tabular_data_onboarding_demo.core.api import GoldenCase
from agentic_tabular_data_onboarding_demo.core.api import OnboardingResult
from agentic_tabular_data_onboarding_demo.core.api import CaseScore
from agentic_tabular_data_onboarding_demo.core.api import onboard
from agentic_tabular_data_onboarding_demo.core.api import score_case
from agentic_tabular_data_onboarding_demo.core.api import summarize_scores
from agentic_tabular_data_onboarding_demo.tests.bedrock import BedrockUnavailable
from agentic_tabular_data_onboarding_demo.tests.bedrock import make_bedrock_model
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.config import (
    ONBOARDING_CONFIG,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)

#: Scores of the files run so far, for the summary at the end.
SCORES: list[CaseScore] = []


@pytest.fixture(scope="module")
def model() -> BedrockModel:
    try:
        return make_bedrock_model()
    except BedrockUnavailable as e:
        pytest.skip(str(e))


@pytest.fixture(scope="module", autouse=True)
def print_summary():
    yield
    if SCORES:
        summary = summarize_scores(SCORES)
        print(f"\n== evaluation over {summary.files} files")
        for name, value in summary.model_dump().items():
            print(f"   {name:26} {value:.3f}" if isinstance(value, float) else f"   {name:26} {value}")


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
    No silent error: the agent never resolves a field wrongly without an issue,
    nor resolves a field the golden case leaves to a person. And the final
    status matches the golden answer.
    """
    result = onboard(
        OrderFields, case.path, model=model, onboarding_config=ONBOARDING_CONFIG
    )
    print(summarize(case, result))
    score = score_case(OrderFields, case, result)
    SCORES.append(score)
    assert score.silent_errors == [], f"silent errors on {score.silent_errors}"
    assert score.status_ok


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden",
        preview=False,
    )
