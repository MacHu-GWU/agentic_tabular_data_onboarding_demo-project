# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m10_report import DEFAULT_TEMPLATE_PATH
from agentic_tabular_data_onboarding_demo.core.m10_report import TableSample
from agentic_tabular_data_onboarding_demo.core.m10_report import ReportPaths
from agentic_tabular_data_onboarding_demo.core.m10_report import sample_table
from agentic_tabular_data_onboarding_demo.core.m10_report import default_slug
from agentic_tabular_data_onboarding_demo.core.m10_report import make_report_paths
from agentic_tabular_data_onboarding_demo.core.m10_report import markdown_cell
from agentic_tabular_data_onboarding_demo.core.m10_report import markdown_text
from agentic_tabular_data_onboarding_demo.core.m10_report import render_report
from agentic_tabular_data_onboarding_demo.core.m10_report import write_report

import pytest

import datetime
from pathlib import Path

import polars as pl

from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ColumnMapping
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingIssue
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingPlan
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ToolUsage
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import AgentRun
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import MappingOutcome
from agentic_tabular_data_onboarding_demo.core.m07_executor import Finding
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


def mapped_plan(
    case: GoldenCase, **overrides: tuple[str | None, float, str]
) -> MappingPlan:
    mappings = []
    for field_name, source in case.sources.items():
        mappings.append(
            ColumnMapping(
                field_name=field_name,
                source_column=source,
                confidence=0.95,
                rationale="name",
            )
        )
    for field_name, (source, confidence, rationale) in overrides.items():
        mappings.append(
            ColumnMapping(
                field_name=field_name,
                source_column=source,
                confidence=confidence,
                rationale=rationale,
            )
        )
    return MappingPlan(mappings=mappings)


def headings(text: str) -> list[str]:
    return [line for line in lines_of(text) if line.startswith("## ")]


class TestRenderReport:
    def test_success(self):
        case = get_golden_case("02-renamed.tsv")
        text = render_report(run_golden(case), case.path, model_id="model-x")
        lines = lines_of(text)
        assert lines[0] == "# `02-renamed.tsv`: success"
        assert "All 25 rows were loaded. 5 of 5 fields have a column." in lines
        assert "| model | `model-x` |" in lines
        assert headings(text) == [
            "## How the columns were mapped",
            "## What code saw before the agent ran",
            "## Result tables",
            "## Appendix: Mapping Context JSON",
        ]
        assert (
            "| quantity | — | — | — | t4 · 1.00 | — | **t1 · 1.00** | — | — | — |"
            in lines
        )
        assert lines[-1] == "</details>"
        assert "\n\n\n" not in text

    def test_partial_opens_with_what_was_set_aside(self):
        case = get_golden_case("03-dirty-values.tsv")
        text = render_report(run_golden(case), case.path)
        lines = lines_of(text)
        assert lines[0] == "# `03-dirty-values.tsv`: partial"
        assert (
            "24 of 30 rows were loaded; 6 were set aside. 5 of 5 fields have a column."
            in lines
        )
        assert headings(text)[0] == "## What was set aside"
        assert (
            "| quantity | null value | 2 | 8, 21 | N/A, - | rows quarantined |" in lines
        )
        assert "Also noted, without setting rows aside:" in lines
        assert (
            "| status | parse failure | 2 | 3, 14 | awaiting payment, shipped, then returned by customer | cells set to null |"
            in lines
        )
        assert (
            "| 25 | BL-30025 | 2026-10-14 | 2026-10-19 | 60 | 1.440,00 | Returned (damaged cases) | amount: parse_failure |"
            in lines
        )
        assert "| 3 | BL-30003 | 2026-10-09 | 13 | 296.4 | *null* |" in lines

    def test_needs_review_tie(self):
        case = get_golden_case("04-ambiguous.tsv")
        plan = mapped_plan(case, order_date=("Date 1", 0.9, "the only one left"))
        result = onboard(
            case.path, OrderFields, mapping_step=lambda session, context: plan
        )
        text = render_report(result, case.path)
        lines = lines_of(text)
        assert lines[0] == "# `04-ambiguous.tsv`: needs review"
        assert (
            "1 question needs your decision before this file can be loaded. Nothing was loaded yet."
            in lines
        )
        assert headings(text)[0] == "## What needs your decision"
        assert "### 1. `order_date`: which column holds it?" in lines
        assert "**The columns in question**" in lines
        assert "| `Date 1` | 2 | 100% | 0% |  |  |" in lines
        assert (
            "- `Date 1` is earlier than `Date 2` in 13 rows, the same in 0, and later in 12."
            in lines
        )
        assert "| 2 | 10/07/2026 | 10/05/2026 |" in lines
        assert any(line.startswith("**What to change in the file:**") for line in lines)
        assert "## Result tables" not in text

    def test_needs_review_missing_and_duplicates(self):
        case = get_golden_case("05-broken.tsv")
        text = render_report(run_golden(case), case.path)
        lines = lines_of(text)
        assert (
            "2 questions need your decision before this file can be loaded. Nothing was loaded yet."
            in lines
        )
        assert "### 1. `quantity`: no column holds it" in lines
        assert "**How every column fares for this field**" in lines
        assert "### 2. `order_id`: values repeat" in lines
        assert "| `ON-7003` | 3, 7 |" in lines
        assert any(line.startswith("| 3 | ON-7003 |") for line in lines)

    def test_failed(self):
        finding = Finding(
            severity="error",
            kind="duplicate_value",
            field_name="order_id",
            affected_count=2,
            message="dupes",
        )
        result = OnboardingResult(
            status="failed", plan=MappingPlan(), findings=[finding]
        )
        text = render_report(result, "a.tsv")
        assert "The run failed; nothing was loaded." in text
        assert "| order_id | duplicate value | 2 |  |  | dupes |" in text
        assert "## What code saw before the agent ran\n\nNot available." in text
        assert "No field was mapped." in text
        assert "## Appendix" not in text

    def test_issue_without_evidence(self):
        issue = MappingIssue(
            field_name=None, kind="other", message="the agent returned no plan"
        )
        result = OnboardingResult(
            status="needs_review", plan=MappingPlan(issues=[issue])
        )
        text = render_report(result, "a.tsv")
        assert "### 1. The plan: the agent could not finish" in text
        assert "**What to change" not in text

    def test_agent_run(self):
        case = get_golden_case("01-clean.tsv")
        run = AgentRun(
            model_id="m",
            stop_reason="end_turn",
            turns=3,
            input_tokens=900,
            output_tokens=100,
            total_tokens=1000,
            seconds=2.5,
            tools=[ToolUsage(name="probe_field", calls=2, errors=1, seconds=0.01)],
        )

        def step(session, context):
            return MappingOutcome(plan=case.plan(), agent_run=run)

        text = render_report(
            onboard(case.path, OrderFields, mapping_step=step), case.path
        )
        lines = lines_of(text)
        assert "| agent run | 3 turns, 2 tool calls, 1000 tokens, 2.50 s |" in lines
        assert "## Agent run" in lines
        assert "| tokens in / out / total | 900 / 100 / 1000 |" in lines
        assert "| `probe_field` | 2 | 1 | 0.01 |" in lines

    def test_tables_are_separated_by_blank_lines(self):
        case = get_golden_case("03-dirty-values.tsv")
        lines = lines_of(render_report(run_golden(case), case.path))
        for index, line in enumerate(lines):
            if line.startswith("|") and not lines[index - 1].startswith("|"):
                assert lines[index - 1] == ""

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
            "{{ source_name }} {{ result.status }} {{ 0.5 | num }} {{ 0.5 | pct }} {{ None | cell }}\n",
            encoding="utf-8",
        )
        result = OnboardingResult(status="failed", plan=MappingPlan())
        assert (
            render_report(result, "dir/a.tsv", template_path=template)
            == "a.tsv failed 0.50 50% *null*\n"
        )


class TestWriteReport:
    def test_writes_report_and_normalized_table(self, tmp_path):
        case = get_golden_case("03-dirty-values.tsv")
        paths = make_report_paths(case.path, slug="t", output_dir=tmp_path / "out")
        written = write_report(run_golden(case), case.path, paths, model_id="m")
        assert written == [paths.report, paths.normalized]
        assert paths.report.read_text(encoding="utf-8").startswith(
            "# `03-dirty-values.tsv`: partial"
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
