# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m07_executor import REASON_COLUMN
from agentic_tabular_data_onboarding_demo.core.m07_executor import Finding
from agentic_tabular_data_onboarding_demo.core.m07_executor import OnboardingResult
from agentic_tabular_data_onboarding_demo.core.m07_executor import (
    renamed_column_findings,
)
from agentic_tabular_data_onboarding_demo.core.m07_executor import execute
from agentic_tabular_data_onboarding_demo.core.m07_executor import needs_review_result

import pytest

import enum
import datetime
import zoneinfo

import polars as pl

from agentic_tabular_data_onboarding_demo.core.m01_parsers import StrParser
from agentic_tabular_data_onboarding_demo.core.m01_parsers import IntParser
from agentic_tabular_data_onboarding_demo.core.m01_parsers import DatetimeParser
from agentic_tabular_data_onboarding_demo.core.m02_field_spec import Policy
from agentic_tabular_data_onboarding_demo.core.m02_field_spec import FieldSpec
from agentic_tabular_data_onboarding_demo.core.m03_read_table import RawTable
from agentic_tabular_data_onboarding_demo.core.m03_read_table import read_table
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ColumnMapping
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingIssue
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingPlan


def make_fields(**qty_overrides) -> type[enum.Enum]:
    qty = dict(
        field_name="quantity",
        display_name="Quantity",
        description="Cases sold.",
        parser=IntParser(),
        required=True,
        is_nullable=False,
    )
    qty.update(qty_overrides)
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
                on_duplicate=Policy.KEEP_FIRST,
            ),
            "quantity": FieldSpec(**qty),
            "note": FieldSpec(
                field_name="note",
                display_name="Note",
                description="Free text.",
                parser=StrParser(),
                required=False,
            ),
        },
    )


def make_plan(note: str | None = "Memo") -> MappingPlan:
    return MappingPlan(
        mappings=[
            ColumnMapping(
                field_name="order_id",
                source_column="ID",
                confidence=0.95,
                rationale="name",
            ),
            ColumnMapping(
                field_name="quantity",
                source_column="Qty",
                confidence=0.9,
                rationale="name",
            ),
            ColumnMapping(
                field_name="note", source_column=note, confidence=0.8, rationale="name"
            ),
        ]
    )


def make_table(tmp_path, text: str) -> RawTable:
    path = tmp_path / "a.tsv"
    path.write_text(text, encoding="utf-8")
    return read_table(path)


CLEAN = "ID\tQty\tMemo\nA1\t1,200\thi\nA2\t3\t\n"
DIRTY = "ID\tQty\tMemo\nA1\t1\tx\nA2\tbad\ty\nA3\t\tz\nA1\t4\tw\nA4\t5\tv\n"


class TestExecute:
    def test_success_and_three_tables(self, tmp_path):
        result = execute(make_table(tmp_path, CLEAN), make_plan(), make_fields())
        assert isinstance(result, OnboardingResult)
        assert result.status == "success"
        assert result.findings == []
        assert result.quarantine_df.height == 0
        assert result.mapped_df.to_dicts() == [
            {"_row_no": 1, "order_id": "A1", "quantity": "1,200", "note": "hi"},
            {"_row_no": 2, "order_id": "A2", "quantity": "3", "note": ""},
        ]
        assert result.normalized_df["quantity"].to_list() == ["1200", "3"]
        assert result.normalized_df["note"].to_list() == ["hi", None]
        assert result.typed_df["quantity"].to_list() == [1200, 3]
        assert result.typed_df.schema["quantity"] == pl.Int64

    def test_unmapped_optional_field(self, tmp_path):
        result = execute(
            make_table(tmp_path, CLEAN), make_plan(note=None), make_fields()
        )
        assert result.status == "success"
        for df in (result.mapped_df, result.normalized_df, result.typed_df):
            assert df["note"].to_list() == [None, None]

    def test_default_policies(self, tmp_path):
        result = execute(make_table(tmp_path, DIRTY), make_plan(), make_fields())
        assert result.status == "partial"
        assert result.typed_df["_row_no"].to_list() == [1, 5]
        assert result.quarantine_df[REASON_COLUMN].to_list() == [
            "quantity: parse_failure",
            "quantity: null_value",
            "order_id: duplicate_value",
        ]
        assert result.quarantine_df["ID"].to_list() == ["A2", "A3", "A1"]
        kinds = [(f.severity, f.kind, f.field_name, f.row_nos) for f in result.findings]
        assert kinds == [
            ("warning", "parse_failure", "quantity", [2]),
            ("warning", "null_value", "quantity", [3]),
            ("warning", "duplicate_value", "order_id", [4]),
        ]
        assert result.findings[0].examples == ["bad"]
        assert result.findings[0].source_column == "Qty"
        assert result.findings[2].action_taken == "rows quarantined"

    def test_error_fails_the_run(self, tmp_path):
        result = execute(
            make_table(tmp_path, DIRTY), make_plan(), make_fields(on_null=Policy.ERROR)
        )
        assert result.status == "failed"
        assert result.typed_df is None
        assert result.quarantine_df is None
        assert [f.severity for f in result.findings].count("error") == 1

    def test_set_null_and_warn(self, tmp_path):
        fields = make_fields(is_nullable=True, on_parse_error=Policy.SET_NULL)
        result = execute(
            make_table(tmp_path, "ID\tQty\nA1\tbad\nA2\t2\n"),
            make_plan(note=None),
            fields,
        )
        assert result.status == "success"  # set_null findings are info
        assert result.mapped_df["quantity"].to_list() == ["bad", "2"]
        assert result.typed_df["quantity"].to_list() == [None, 2]
        assert result.findings[0].severity == "info"
        fields = make_fields(is_nullable=True, on_parse_error=Policy.WARN)
        result = execute(
            make_table(tmp_path, "ID\tQty\nA1\tbad\nA2\t2\n"),
            make_plan(note=None),
            fields,
        )
        assert result.status == "partial"
        assert result.typed_df["quantity"].to_list() == [None, 2]
        assert result.findings[0].action_taken.startswith("kept")

    def test_warn_on_null(self, tmp_path):
        result = execute(
            make_table(tmp_path, "ID\tQty\nA1\t\n"),
            make_plan(note=None),
            make_fields(on_null=Policy.WARN),
        )
        assert result.status == "partial"
        assert result.typed_df["quantity"].to_list() == [None]
        assert result.findings[0].action_taken == "kept"

    def test_duplicate_policies(self, tmp_path):
        text = "ID\tQty\nA1\t1\nA1\t2\nA1\t3\nB\t4\n"
        result = execute(
            make_table(tmp_path, text), make_plan(note=None), make_fields()
        )
        assert result.typed_df["_row_no"].to_list() == [1, 4]  # keep_first on order_id
        assert result.findings[0].row_nos == [2, 3]
        result = execute(
            make_table(tmp_path, "ID\tQty\nA1\t1\nA2\t1\nA3\t2\n"),
            make_plan(note=None),
            make_fields(is_distinct=True, on_duplicate=Policy.DROP_ROW),
        )
        assert result.typed_df["_row_no"].to_list() == [3]
        result = execute(
            make_table(tmp_path, "ID\tQty\nA1\t1\nA2\t1\n"),
            make_plan(note=None),
            make_fields(is_distinct=True, on_duplicate=Policy.WARN),
        )
        assert result.typed_df["_row_no"].to_list() == [1, 2]
        assert result.findings[0].kind == "duplicate_value"

    def test_examples_capped_and_distinct(self, tmp_path):
        rows = "".join(f"A{i}\tx{i % 7}\n" for i in range(20))
        result = execute(
            make_table(tmp_path, "ID\tQty\n" + rows),
            make_plan(note=None),
            make_fields(),
        )
        finding = result.findings[0]
        assert finding.affected_count == 20
        assert len(finding.row_nos) == 20
        assert finding.examples == ["x0", "x1", "x2", "x3", "x4"]

    def test_none_cells_from_excel(self):
        df = pl.DataFrame({"_row_no": [1, 2], "ID": ["A1", "A2"], "Qty": [None, "2"]})
        table = RawTable(source_path="a.xlsx", df=df, columns=["ID", "Qty"])
        result = execute(table, make_plan(note=None), make_fields())
        assert result.findings[0].kind == "null_value"
        assert result.findings[0].examples == []

    def test_datetime_with_timezone(self, tmp_path):
        fields = make_fields(
            parser=DatetimeParser(formats=("%Y-%m-%d %H:%M",), timezone="Asia/Tokyo")
        )
        result = execute(
            make_table(tmp_path, "ID\tQty\nA1\t2026-10-05 09:30\n"),
            make_plan(note=None),
            fields,
        )
        zone = zoneinfo.ZoneInfo("Asia/Tokyo")
        assert result.typed_df["quantity"].to_list() == [
            datetime.datetime(2026, 10, 5, 9, 30, tzinfo=zone)
        ]
        assert result.normalized_df["quantity"].to_list() == [
            "2026-10-05T09:30:00+09:00"
        ]

    def test_unresolved_plan_rejected(self, tmp_path):
        plan = MappingPlan(
            issues=[
                MappingIssue(field_name="quantity", kind="no_candidate", message="none")
            ]
        )
        with pytest.raises(ValueError):
            execute(make_table(tmp_path, CLEAN), plan, make_fields())


def test_renamed_column_findings(tmp_path):
    table = make_table(tmp_path, "ID\tQty\tQty\nA1\t1\t2\n")
    findings = renamed_column_findings(table)
    assert [(f.severity, f.kind, f.source_column) for f in findings] == [
        ("info", "duplicate_column_name", "Qty__2")
    ]
    result = execute(table, make_plan(note=None), make_fields())
    assert result.status == "success"
    assert result.findings == findings


def test_needs_review_result(tmp_path):
    table = make_table(tmp_path, "ID\tID\n1\t2\n")
    plan = MappingPlan(
        issues=[
            MappingIssue(field_name="quantity", kind="no_candidate", message="none")
        ]
    )
    result = needs_review_result(table, plan)
    assert result.status == "needs_review"
    assert result.typed_df is None
    assert len(result.findings) == 1


def test_render_report(tmp_path):
    result = execute(make_table(tmp_path, DIRTY), make_plan(note=None), make_fields())
    report = result.render_report()
    assert report.startswith("# Onboarding report: partial")
    assert "| note | (none) | 0.80 | name |" in report
    assert "## Findings" in report
    assert "Quarantined rows: 3" in report
    assert "## Issues" not in report
    plan = MappingPlan(
        mappings=make_plan().mappings[:1],
        issues=[
            MappingIssue(
                field_name=None,
                kind="ambiguous",
                candidates=["Qty"],
                message="reused",
                suggestion="fix it",
            ),
            MappingIssue(field_name="note", kind="other", message="hmm"),
        ],
    )
    report = OnboardingResult(
        status="needs_review",
        plan=plan,
        findings=[Finding(severity="info", kind="other")],
    ).render_report()
    assert "- **(plan)** (ambiguous): reused" in report
    assert "  - columns: Qty" in report
    assert "  - suggestion: fix it" in report
    assert "- **note** (other): hmm" in report
    assert "Quarantined rows" not in report


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m07_executor",
        preview=False,
    )
