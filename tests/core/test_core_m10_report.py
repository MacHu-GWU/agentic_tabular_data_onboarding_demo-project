# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m10_report import DEFAULT_TEMPLATE_PATH
from agentic_tabular_data_onboarding_demo.core.m10_report import TableSample
from agentic_tabular_data_onboarding_demo.core.m10_report import ReportPaths
from agentic_tabular_data_onboarding_demo.core.m10_report import sample_table
from agentic_tabular_data_onboarding_demo.core.m10_report import default_slug
from agentic_tabular_data_onboarding_demo.core.m10_report import make_report_paths
from agentic_tabular_data_onboarding_demo.core.m10_report import markdown_cell
from agentic_tabular_data_onboarding_demo.core.m10_report import markdown_text
from agentic_tabular_data_onboarding_demo.core.m10_report import tidy_markdown
from agentic_tabular_data_onboarding_demo.core.m10_report import render_report
from agentic_tabular_data_onboarding_demo.core.m10_report import write_report

import pytest

import sys
import datetime
from pathlib import Path

import polars as pl

from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingPlan
from agentic_tabular_data_onboarding_demo.core.m07_executor import OnboardingResult
from agentic_tabular_data_onboarding_demo.core.m09_onboard import onboard
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    GoldenCase,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    get_golden_case,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)


def run_golden(case: GoldenCase, path: Path | None = None) -> OnboardingResult:
    return onboard(
        path or case.path,
        OrderFields,
        mapping_step=lambda session, context: case.plan(),
    )


def lines_of(text: str) -> list[str]:
    return text.splitlines()


class TestSampleTable:
    def test_short_table_is_whole(self):
        df = pl.DataFrame({"a": list(range(30))})
        sample = sample_table(df)
        assert isinstance(sample, TableSample)
        assert len(sample.segments) == 1
        assert sample.shown_rows == 30
        assert sample.total_rows == 30
        assert sample.header == ["a"]

    def test_long_table_has_three_segments(self):
        df = pl.DataFrame({"a": list(range(45))})
        sample = sample_table(df, rows_per_segment=10)
        assert [segment[0][0] for segment in sample.segments] == [0, 17, 35]
        assert [len(segment) for segment in sample.segments] == [10, 10, 10]
        assert sample.shown_rows == 30


def test_default_slug():
    now = datetime.datetime(2026, 11, 30, 8, 5, 9, tzinfo=datetime.timezone.utc)
    assert default_slug(now) == "onboarded-20261130-080509"
    assert default_slug().startswith("onboarded-20")


class TestMakeReportPaths:
    def test_defaults(self, tmp_path):
        paths = make_report_paths(tmp_path / "data" / "01-a.tsv", slug="run1")
        assert isinstance(paths, ReportPaths)
        assert paths.report == tmp_path / "data" / "01-a-run1.report.md"
        assert paths.normalized == tmp_path / "data" / "01-a-run1.tsv"
        assert "-onboarded-" in make_report_paths("x/01-a.tsv").report.name

    def test_custom(self, tmp_path):
        paths = make_report_paths(
            "x/sales.csv",
            slug="s",
            output_dir=tmp_path,
            report_name="{slug}/{stem}.md",
            normalized_name="{stem}.clean.tsv",
        )
        assert paths.report == tmp_path / "s" / "sales.md"
        assert paths.normalized == tmp_path / "sales.clean.tsv"


@pytest.mark.parametrize(
    "value, cell, text",
    [
        (None, "*null*", ""),
        ("", "*empty*", ""),
        ("a|b", "a\\|b", "a\\|b"),
        ("a\r\nb", "a  b", "a  b"),
        (1.5, "1.5", "1.5"),
    ],
)
def test_markdown_cells(value, cell, text):
    assert markdown_cell(value) == cell
    assert markdown_text(value) == text


def test_tidy_markdown():
    assert tidy_markdown("\n\n# a\n\n\n\nb\n\n\n") == "# a\n\nb\n"


class TestRenderReport:
    def test_partial_report(self):
        case = get_golden_case("03-dirty-values.tsv")
        text = render_report(run_golden(case), case.path, model_id="model-x")
        lines = lines_of(text)
        assert lines[0] == "# Onboarding report: `03-dirty-values.tsv`"
        assert "- Model: `model-x`" in lines
        assert [line for line in lines if line.startswith("## ")] == [
            "## 1. Mapping Context",
            "## 2. Mapping Plan",
            "## 3. Mapped Table",
            "## 4. Normalized Table",
        ]
        assert (
            "| 1 | `Order Date` | 1 | 1.00 | 0.93 | 0.00 |  | 2026.10.08, 2026.10.10 |"
            in lines
        )
        assert (
            "| info | parse_failure | status | 2 | 3, 14 | awaiting payment, shipped, then returned by customer | cells set to null |"
            in lines
        )
        assert "Quarantined rows: 6" in lines
        assert (
            "| 3 | BL-30003 | 10/09/2026 | 13 | USD 296.40 | awaiting payment |"
            in lines
        )
        assert "| 3 | BL-30003 | 2026-10-09 | 13 | 296.4 | *null* |" in lines
        assert "```json" in lines
        assert "\n\n\n" not in text

    def test_tables_are_separated_by_blank_lines(self):
        case = get_golden_case("02-renamed.tsv")
        lines = lines_of(render_report(run_golden(case), case.path))
        for index, line in enumerate(lines):
            if line.startswith("|") and not lines[index - 1].startswith("|"):
                assert lines[index - 1] == ""

    def test_needs_review_report(self):
        case = get_golden_case("05-broken.tsv")
        text = render_report(run_golden(case), case.path)
        assert "- Model:" not in text
        assert text.count("Not produced: status is needs_review.") == 2
        assert "| quantity | no_candidate |" in text
        assert "| order_id | duplicate_identifier | Order Number |" in text
        assert "### Field `quantity`\n\nNo candidate column." in text
        assert "Quarantined rows" not in text

    def test_without_context_and_mappings(self):
        result = OnboardingResult(status="needs_review", plan=MappingPlan())
        text = render_report(result, "a.tsv")
        assert "## 1. Mapping Context\n\nNot available." in text
        assert "### Mappings\n\nNone." in text
        assert "### Issues\n\nNone." in text
        assert "### Findings\n\nNone." in text

    def test_long_table_is_sampled(self, tmp_path):
        case = get_golden_case("01-clean.tsv")
        lines = case.path.read_text(encoding="utf-8").splitlines()
        header, body = lines[0], lines[1:]
        rows = [header]
        for copy in range(3):
            for row in body:
                rows.append(row.replace("SO-", f"SO-{copy}"))
        path = tmp_path / "long.tsv"
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        text = render_report(run_golden(case, path), path)
        assert "30 of 60 rows: start, middle, and end." in text
        assert "| ... | ... | ... | ... | ... | ... |" in text

    def test_custom_template(self, tmp_path):
        template = tmp_path / "mine.jinja"
        template.write_text(
            "{{ source_name }} {{ result.status }} {{ 0.5 | num }} {{ None | cell }}\n",
            encoding="utf-8",
        )
        result = OnboardingResult(status="failed", plan=MappingPlan())
        assert (
            render_report(result, "dir/a.tsv", template_path=template)
            == "a.tsv failed 0.50 *null*\n"
        )

    def test_missing_jinja2(self, monkeypatch):
        monkeypatch.setitem(sys.modules, "jinja2", None)
        result = OnboardingResult(status="failed", plan=MappingPlan())
        with pytest.raises(ImportError, match="report"):
            render_report(result, "a.tsv")


class TestWriteReport:
    def test_writes_report_and_normalized_table(self, tmp_path):
        case = get_golden_case("03-dirty-values.tsv")
        paths = make_report_paths(case.path, slug="t", output_dir=tmp_path / "out")
        written = write_report(run_golden(case), case.path, paths, model_id="m")
        assert written == [paths.report, paths.normalized]
        assert paths.report.read_text(encoding="utf-8").startswith(
            "# Onboarding report"
        )
        tsv = pl.read_csv(paths.normalized, separator="\t", infer_schema=False)
        assert tsv.height == 24
        assert tsv.columns == [
            "_row_no",
            "order_id",
            "order_date",
            "quantity",
            "amount",
            "status",
        ]

    def test_needs_review_writes_only_report(self, tmp_path):
        case = get_golden_case("04-ambiguous.tsv")
        paths = make_report_paths(case.path, slug="t", output_dir=tmp_path)
        assert write_report(run_golden(case), case.path, paths) == [paths.report]
        assert not paths.normalized.exists()


def test_default_template_exists():
    assert DEFAULT_TEMPLATE_PATH.exists()


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m10_report",
        preview=False,
    )
