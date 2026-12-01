# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ColumnMapping
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingIssue
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingPlan
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ValidationConfig
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import validate_plan

from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import IssueEvidence
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ToolUsage
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import AgentRun
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingOutcome
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import (
    attach_issue_evidence,
)

import pytest

import enum

from pydantic import ValidationError

from agentic_tabular_data_onboarding_demo.core.m01_parsers import StrParser
from agentic_tabular_data_onboarding_demo.core.m01_parsers import IntParser
from agentic_tabular_data_onboarding_demo.core.m02_field_spec import Policy
from agentic_tabular_data_onboarding_demo.core.m02_field_spec import FieldSpec
from agentic_tabular_data_onboarding_demo.core.m03_read_table import RawTable
from agentic_tabular_data_onboarding_demo.core.m03_read_table import read_table
from agentic_tabular_data_onboarding_demo.core.m05_candidates import RankingConfig
from agentic_tabular_data_onboarding_demo.core.m05_candidates import (
    build_mapping_context,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    get_golden_case,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)


def make_fields(
    on_duplicate: Policy = Policy.ERROR, qty_review: float | None = None
) -> type[enum.Enum]:
    return enum.Enum(
        "Fields",
        {
            "order_id": FieldSpec(
                field_name="order_id",
                display_name="Order ID",
                description="Order number.",
                parser=StrParser(),
                required=True,
                is_nullable=False,
                is_distinct=True,
                is_identifier=True,
                on_duplicate=on_duplicate,
            ),
            "quantity": FieldSpec(
                field_name="quantity",
                display_name="Quantity",
                description="Cases sold.",
                parser=IntParser(),
                required=True,
                review_threshold=qty_review,
            ),
            "note": FieldSpec(
                field_name="note",
                display_name="Note",
                description="Free text.",
                parser=StrParser(),
                required=False,
            ),
        },
    )


FIELDS = make_fields()


def mapping(
    field_name: str, source: str | None, confidence: float = 0.95
) -> ColumnMapping:
    return ColumnMapping(
        field_name=field_name,
        source_column=source,
        confidence=confidence,
        rationale="test",
    )


@pytest.fixture
def table(tmp_path) -> RawTable:
    path = tmp_path / "a.tsv"
    path.write_text(
        "ID\tQty\tMemo\nA1\t1\tx\nA2\t2\t\nA1\t3\ty\n\t4\tz\n", encoding="utf-8"
    )
    return read_table(path)


@pytest.fixture
def unique_table(tmp_path) -> RawTable:
    path = tmp_path / "b.tsv"
    path.write_text("ID\tQty\tMemo\nA1\t1\tx\nA2\t2\t\n", encoding="utf-8")
    return read_table(path)


def kinds(plan: MappingPlan) -> list[tuple[str | None, str]]:
    return [(issue.field_name, issue.kind) for issue in plan.issues]


class TestModels:
    def test_confidence_bounds(self):
        with pytest.raises(ValidationError):
            mapping("quantity", "Qty", confidence=1.2)

    def test_plan_helpers(self):
        plan = MappingPlan(mappings=[mapping("quantity", "Qty")])
        assert plan.is_resolved is True
        assert plan.get_mapping("quantity").source_column == "Qty"
        assert plan.get_mapping("order_id") is None
        issue = MappingIssue(field_name="order_id", kind="ambiguous", message="?")
        assert MappingPlan(issues=[issue]).is_resolved is False
        assert issue.candidates == []
        assert issue.suggestion == ""


class TestValidatePlan:
    def test_valid(self, unique_table):
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Qty"),
                mapping("note", None),
            ]
        )
        validated = validate_plan(plan, FIELDS, unique_table)
        assert validated.is_resolved
        assert validated == plan

    def test_structure(self, unique_table):
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Qty"),
                mapping("quantity", "Qty2"),
                mapping("bogus", None),
            ],
            issues=[MappingIssue(field_name="ghost", kind="other", message="?")],
        )
        validated = validate_plan(plan, FIELDS, unique_table)
        assert kinds(validated) == [
            ("ghost", "other"),
            ("quantity", "invalid_plan"),  # Qty2 does not exist
            (None, "invalid_plan"),  # unknown field bogus
            (None, "invalid_plan"),  # issue for unknown field ghost
            ("quantity", "invalid_plan"),  # mapped twice
            ("note", "invalid_plan"),  # neither mapped nor an issue
        ]
        assert validated.mappings == plan.mappings

    def test_field_covered_by_issue(self, unique_table):
        plan = MappingPlan(
            mappings=[mapping("order_id", "ID"), mapping("note", None)],
            issues=[
                MappingIssue(field_name="quantity", kind="no_candidate", message="none")
            ],
        )
        assert kinds(validate_plan(plan, FIELDS, unique_table)) == [
            ("quantity", "no_candidate")
        ]

    def test_reused_column(self, unique_table):
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Qty"),
                mapping("note", "Qty"),
            ]
        )
        validated = validate_plan(plan, FIELDS, unique_table)
        assert kinds(validated) == [(None, "ambiguous")]
        assert validated.issues[0].candidates == ["Qty"]
        assert "quantity, note" in validated.issues[0].message

    def test_reused_column_allowed(self, unique_table):
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Qty"),
                mapping("note", "Qty"),
            ]
        )
        config = ValidationConfig(allow_column_reuse=True)
        assert validate_plan(plan, FIELDS, unique_table, config).is_resolved

    def test_required_without_column(self, unique_table):
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", None),
                mapping("note", None),
            ]
        )
        assert kinds(validate_plan(plan, FIELDS, unique_table)) == [
            ("quantity", "no_candidate")
        ]

    def test_low_confidence(self, unique_table):
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID", 0.6),
                mapping("quantity", "Qty", 0.8),
                mapping("note", None, 0.1),
            ]
        )
        assert kinds(validate_plan(plan, FIELDS, unique_table)) == [
            ("order_id", "ambiguous")
        ]
        strict = validate_plan(
            plan, FIELDS, unique_table, ValidationConfig(review_threshold=0.9)
        )
        assert kinds(strict) == [("order_id", "ambiguous"), ("quantity", "ambiguous")]
        field_override = validate_plan(plan, make_fields(qty_review=0.85), unique_table)
        assert kinds(field_override) == [
            ("order_id", "ambiguous"),
            ("quantity", "ambiguous"),
        ]

    def test_duplicate_identifier(self, table):
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Qty"),
                mapping("note", "Memo"),
            ]
        )
        validated = validate_plan(plan, FIELDS, table)
        assert kinds(validated) == [("order_id", "duplicate_identifier")]
        assert "A1" in validated.issues[0].message

    def test_duplicate_identifier_left_to_executor(self, table):
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Qty"),
                mapping("note", "Memo"),
            ]
        )
        assert validate_plan(
            plan, make_fields(on_duplicate=Policy.KEEP_FIRST), table
        ).is_resolved

    def test_identifier_not_mapped(self, table):
        plan = MappingPlan(
            mappings=[mapping("quantity", "Qty"), mapping("note", "Memo")],
            issues=[MappingIssue(field_name="order_id", kind="ambiguous", message="?")],
        )
        assert kinds(validate_plan(plan, FIELDS, table)) == [("order_id", "ambiguous")]
        missing_column = MappingPlan(
            mappings=[
                mapping("order_id", "Nope"),
                mapping("quantity", "Qty"),
                mapping("note", None),
            ]
        )
        assert kinds(validate_plan(missing_column, FIELDS, table)) == [
            ("order_id", "invalid_plan")
        ]

    def test_agent_issue_not_repeated(self, table):
        agent_issue = MappingIssue(
            field_name="order_id", kind="duplicate_identifier", message="dupes"
        )
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Qty"),
                mapping("note", "Memo"),
            ],
            issues=[agent_issue],
        )
        assert validate_plan(plan, FIELDS, table).issues == [agent_issue]


def golden_validate(
    name: str, plan: MappingPlan, config: ValidationConfig | None = None
) -> MappingPlan:
    case = get_golden_case(name)
    raw_table = read_table(case.path)
    context = build_mapping_context(raw_table, OrderFields)
    return validate_plan(plan, OrderFields, raw_table, config, context=context)


def golden_plan_with(name: str, field_name: str, source: str) -> MappingPlan:
    case = get_golden_case(name)
    mappings = [mapping(f, c) for f, c in case.sources.items() if f != field_name]
    mappings.append(mapping(field_name, source, 0.9))
    return MappingPlan(mappings=mappings)


class TestTieCheck:
    def test_tie_becomes_an_issue(self):
        plan = golden_plan_with("04-ambiguous.tsv", "order_date", "Date 1")
        validated = golden_validate("04-ambiguous.tsv", plan)
        assert kinds(validated) == [("order_date", "ambiguous")]
        issue = validated.issues[0]
        assert issue.candidates == ["Date 1", "Date 2"]
        assert "same name tier (2) and parse rate (1.00)" in issue.message
        assert (
            validated.get_mapping("order_date").source_column == "Date 1"
        )  # kept for reference

    def test_tie_check_can_be_turned_off(self):
        plan = golden_plan_with("04-ambiguous.tsv", "order_date", "Date 1")
        assert golden_validate(
            "04-ambiguous.tsv", plan, ValidationConfig(review_ties=False)
        ).is_resolved

    def test_no_tie_without_context_or_with_distinct_evidence(self):
        case = get_golden_case("03-dirty-values.tsv")
        assert golden_validate("03-dirty-values.tsv", case.plan()).is_resolved
        plan = golden_plan_with("04-ambiguous.tsv", "order_date", "Date 1")
        raw_table = read_table(get_golden_case("04-ambiguous.tsv").path)
        assert validate_plan(plan, OrderFields, raw_table).is_resolved

    def test_used_and_weak_columns_do_not_tie(self):
        # Date 2 feeds another field (a hypothetical reuse), so it is not a rival.
        plan = golden_plan_with("04-ambiguous.tsv", "order_date", "Date 1")
        plan.mappings.append(mapping("ghost", "Date 2"))
        validated = golden_validate(
            "04-ambiguous.tsv", plan, ValidationConfig(allow_column_reuse=True)
        )
        assert ("order_date", "ambiguous") not in kinds(validated)
        # Tier 4 choices carry no name evidence, so ties there are not checked.
        assert (
            golden_validate(
                "04-ambiguous.tsv", get_golden_case("04-ambiguous.tsv").plan()
            )
            .issues[0]
            .kind
            == "ambiguous"
        )
        plan = golden_plan_with(
            "04-ambiguous.tsv", "order_date", "Units"
        )  # not on the shortlist
        assert ("order_date", "ambiguous") not in kinds(
            golden_validate("04-ambiguous.tsv", plan)
        )

    def test_field_missing_from_context(self):
        case = get_golden_case("01-clean.tsv")
        raw_table = read_table(case.path)
        context = build_mapping_context(raw_table, OrderFields)
        context.fields = []
        assert validate_plan(
            case.plan(), OrderFields, raw_table, context=context
        ).is_resolved


class TestRejectedColumnCheck:
    def test_mapping_below_min_parse_rate(self):
        plan = golden_plan_with(
            "08-large-threshold-edge.tsv", "order_date", "Order Date"
        )
        validated = golden_validate("08-large-threshold-edge.tsv", plan)
        assert kinds(validated) == [("order_date", "bad_values")]
        assert (
            "only 75% of its values parse, below the 80%" in validated.issues[0].message
        )
        assert validated.issues[0].candidates == ["Order Date"]

    def test_ignored_exact_name(self):
        plan = golden_plan_with(
            "08-large-threshold-edge.tsv", "order_date", "Ship Date"
        )
        validated = golden_validate("08-large-threshold-edge.tsv", plan)
        assert kinds(validated) == [("order_date", "bad_values")]
        assert validated.issues[0].candidates == ["Order Date", "Ship Date"]
        assert "The agent used `Ship Date` instead" in validated.issues[0].message

    def test_thresholds_and_switch(self):
        plan = golden_plan_with(
            "08-large-threshold-edge.tsv", "order_date", "Order Date"
        )
        assert golden_validate(
            "08-large-threshold-edge.tsv",
            plan,
            ValidationConfig(review_rejected_columns=False),
        ).is_resolved
        case = get_golden_case("08-large-threshold-edge.tsv")
        raw_table = read_table(case.path)
        lenient = RankingConfig(min_parse_rate=0.7)
        assert validate_plan(
            plan, OrderFields, raw_table, ranking_config=lenient
        ).is_resolved

    def test_field_override_and_empty_columns(self, tmp_path):
        path = tmp_path / "a.tsv"
        path.write_text("ID\tQty\tQuantity\nA1\t1\t\nA2\tx\t\n", encoding="utf-8")
        raw_table = read_table(path)
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Qty"),
                mapping("note", None),
            ]
        )
        # Qty parses 50%: below the default 80%, above a field override of 40%.
        assert kinds(validate_plan(plan, FIELDS, raw_table)) == [
            ("quantity", "bad_values")
        ]
        lenient_fields = enum.Enum(
            "Lenient",
            {
                "order_id": FIELDS.order_id.value,
                "quantity": FIELDS.quantity.value.model_copy(
                    update={"min_parse_rate": 0.4, "fuzzy_threshold": 0.9}
                ),
                "note": FIELDS.note.value,
            },
        )
        assert validate_plan(plan, lenient_fields, raw_table).is_resolved
        # An all-empty column, even with the exact name, is not "rejected for bad values".
        plan = MappingPlan(
            mappings=[
                mapping("order_id", "ID"),
                mapping("quantity", "Quantity"),
                mapping("note", None),
            ]
        )
        assert validate_plan(plan, FIELDS, raw_table).is_resolved


class TestAttachIssueEvidence:
    def test_ambiguous(self):
        raw_table = read_table(get_golden_case("04-ambiguous.tsv").path)
        plan = MappingPlan(
            issues=[
                MappingIssue(
                    field_name="order_date",
                    kind="ambiguous",
                    candidates=["Date 1", "Date 2", "Nope"],
                    message="?",
                )
            ]
        )
        evidence = (
            attach_issue_evidence(plan, OrderFields, raw_table).issues[0].evidence
        )
        assert isinstance(evidence, IssueEvidence)
        assert [c.column for c in evidence.columns] == ["Date 1", "Date 2"]
        assert evidence.comparisons[0].counts["a_greater_than_b"] == 12
        assert evidence.sample_columns == ["_row_no", "Date 1", "Date 2"]
        assert len(evidence.sample_rows) == 8
        assert evidence.sample_rows[0][0] == 1

    def test_small_file_shows_every_row(self, tmp_path):
        path = tmp_path / "small.tsv"
        path.write_text(
            "Date 1\tDate 2\n2026-10-01\t2026-10-02\n2026-10-03\t2026-10-03\n",
            encoding="utf-8",
        )
        plan = MappingPlan(
            issues=[
                MappingIssue(
                    field_name="order_date",
                    kind="ambiguous",
                    candidates=["Date 1", "Date 2"],
                    message="?",
                )
            ]
        )
        evidence = (
            attach_issue_evidence(plan, OrderFields, read_table(path))
            .issues[0]
            .evidence
        )
        assert [row[0] for row in evidence.sample_rows] == [1, 2]

    def test_missing_and_bad_values(self):
        raw_table = read_table(get_golden_case("05-broken.tsv").path)
        for kind in ("no_candidate", "bad_values"):
            plan = MappingPlan(
                issues=[MappingIssue(field_name="quantity", kind=kind, message="?")]
            )
            evidence = (
                attach_issue_evidence(plan, OrderFields, raw_table).issues[0].evidence
            )
            assert len(evidence.columns) == len(raw_table.columns)
            assert evidence.sample_rows == []

    def test_duplicates(self):
        raw_table = read_table(get_golden_case("05-broken.tsv").path)
        plan = MappingPlan(
            issues=[
                MappingIssue(
                    field_name="order_id",
                    kind="duplicate_identifier",
                    candidates=["Order Number"],
                    message="?",
                )
            ]
        )
        evidence = (
            attach_issue_evidence(plan, OrderFields, raw_table).issues[0].evidence
        )
        assert evidence.duplicate_values == {"ON-7003": [3, 7], "ON-7011": [11, 15]}
        assert [row[0] for row in evidence.sample_rows] == [3, 7, 11, 15]

    def test_other_issues_left_alone(self):
        raw_table = read_table(get_golden_case("05-broken.tsv").path)
        plan = MappingPlan(
            issues=[
                MappingIssue(field_name=None, kind="other", message="?"),
                MappingIssue(
                    field_name="order_id",
                    kind="ambiguous",
                    candidates=["Nope"],
                    message="?",
                ),
            ]
        )
        assert [
            issue.evidence
            for issue in attach_issue_evidence(plan, OrderFields, raw_table).issues
        ] == [None, None]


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
