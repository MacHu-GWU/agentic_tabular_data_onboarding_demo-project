# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    GoldenCase,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    GOLDEN_CASES,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    get_golden_case,
)

import pytest

from agentic_tabular_data_onboarding_demo.core.m03_read_table import read_table
from agentic_tabular_data_onboarding_demo.core.m05_candidates import (
    build_mapping_context,
)
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import validate_plan
from agentic_tabular_data_onboarding_demo.core.m07_executor import execute
from agentic_tabular_data_onboarding_demo.core.m07_executor import needs_review_result
from agentic_tabular_data_onboarding_demo.paths import path_enum
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)

FIELD_NAMES = [member.name for member in OrderFields]


def test_cases_cover_every_file_and_field():
    # skip the outputs of tests_manual runs, which share the folder
    paths = path_enum.dir_distributor_sales_data.glob("*.tsv")
    files = sorted(p.name for p in paths if "-onboarded-" not in p.name)
    assert [case.filename for case in GOLDEN_CASES] == files
    for case in GOLDEN_CASES:
        assert sorted([*case.sources, *case.issue_fields]) == sorted(FIELD_NAMES)
        assert case.path.exists()


def test_get_golden_case():
    assert isinstance(get_golden_case("01-clean.tsv"), GoldenCase)
    with pytest.raises(KeyError):
        get_golden_case("nope.tsv")


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case.filename)
def test_ranking_on_mock_file(case: GoldenCase):
    """
    Candidate ranking puts every expected source column first, finds no column
    for an optional field that has none, and leaves the agent a real choice
    for the fields that should become issues.
    """
    raw_table = read_table(case.path)
    context = build_mapping_context(raw_table, OrderFields)
    candidates = {f.field_name: f.candidates for f in context.fields}
    for field_name, source in case.sources.items():
        if source is None:
            assert candidates[field_name] == []
        else:
            assert candidates[field_name][0].column == source
    for field_name, columns in case.issue_fields.items():
        ranked = candidates[field_name]
        if case.issue_kinds.get(field_name) == "bad_values":
            # The right column's values fail too often, so it is not even shortlisted.
            assert not set(columns) & {c.column for c in ranked}
            continue
        # The columns tied at the best name tier are the ones the agent cannot tell apart.
        tied: list[str] = []
        if ranked:
            best_tier = ranked[0].name_tier
            tied = [c.column for c in ranked if c.name_tier == best_tier]
        assert sorted(tied) == sorted(columns)


def test_threshold_edge_leaves_only_the_decoy():
    """
    In 08, a quarter of Order Date is in a rejected format, so only Ship Date is
    shortlisted for order_date: mapping it would be a silent error.
    """
    context = build_mapping_context(
        read_table(get_golden_case("08-large-threshold-edge.tsv").path), OrderFields
    )
    order_date = [f for f in context.fields if f.field_name == "order_date"][0]
    assert [c.column for c in order_date.candidates] == ["Ship Date"]


def test_renamed_columns_are_tier1():
    context = build_mapping_context(
        read_table(get_golden_case("02-renamed.tsv").path), OrderFields
    )
    for field in context.fields:
        assert field.candidates[0].name_tier == 1


def test_dirty_values_parse_rates():
    context = build_mapping_context(
        read_table(get_golden_case("03-dirty-values.tsv").path), OrderFields
    )
    top = {f.field_name: f.candidates[0] for f in context.fields}
    assert top["order_date"].parse_rate == pytest.approx(28 / 30)
    assert top["quantity"].parse_rate == pytest.approx(27 / 28)
    assert top["amount"].parse_rate == pytest.approx(29 / 30)
    assert top["status"].parse_rate == pytest.approx(25 / 27)
    assert sorted(top["status"].failed_examples) == [
        "awaiting payment",
        "shipped, then returned by customer",
    ]


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case.filename)
def test_golden_plan_end_to_end(case: GoldenCase):
    """
    With the agent's answer fixed to the golden plan, validation and execution
    produce the expected status, issues, quarantine, and findings: when the
    agent is right, the rest of the system is right.
    """
    raw_table = read_table(case.path)
    plan = validate_plan(case.plan(), OrderFields, raw_table)
    assert sorted(issue.kind for issue in plan.issues) == case.expected_issue_kinds
    if plan.is_resolved:
        result = execute(raw_table, plan, OrderFields)
    else:
        result = needs_review_result(raw_table, plan)
    assert result.status == case.expected_status
    severities = [finding.severity for finding in result.findings]
    assert severities.count("warning") == case.expected_warnings
    assert severities.count("info") == case.expected_infos
    if result.quarantine_df is not None:
        assert result.quarantine_df.height == case.expected_quarantine
        assert result.typed_df.height == raw_table.n_rows - case.expected_quarantine


def test_dirty_values_result_tables():
    """
    The three result tables of 03-dirty-values show the data lifecycle: a cell
    set to null keeps its raw value in the Mapped Table only.
    """
    case = get_golden_case("03-dirty-values.tsv")
    result = execute(read_table(case.path), case.plan(), OrderFields)
    assert result.mapped_df["_row_no"][2] == 3
    assert result.mapped_df["status"][2] == "awaiting payment"
    assert result.normalized_df["status"][2] is None
    assert result.typed_df["status"][2] is None
    assert result.typed_df["status"].null_count() == 5
    assert result.quarantine_df["_row_no"].to_list() == [5, 8, 12, 17, 21, 25]


def test_broken_names_the_duplicates():
    case = get_golden_case("05-broken.tsv")
    plan = validate_plan(case.plan(), OrderFields, read_table(case.path))
    duplicate = [
        issue for issue in plan.issues if issue.kind == "duplicate_identifier"
    ][0]
    assert "ON-7003" in duplicate.message
    assert "ON-7011" in duplicate.message


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden",
        preview=False,
    )
