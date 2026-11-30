# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ColumnMapping
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingIssue
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingPlan
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ValidationConfig
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import validate_plan

import pytest

import enum

from pydantic import ValidationError

from agentic_tabular_data_onboarding_demo.core.m01_parsers import StrParser
from agentic_tabular_data_onboarding_demo.core.m01_parsers import IntParser
from agentic_tabular_data_onboarding_demo.core.m02_field_spec import Policy
from agentic_tabular_data_onboarding_demo.core.m02_field_spec import FieldSpec
from agentic_tabular_data_onboarding_demo.core.m03_read_table import RawTable
from agentic_tabular_data_onboarding_demo.core.m03_read_table import read_table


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


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m06_mapping_plan",
        preview=False,
    )
