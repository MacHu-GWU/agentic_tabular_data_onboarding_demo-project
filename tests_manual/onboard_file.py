# -*- coding: utf-8 -*-

"""
Onboard one file with the real Mapping Agent on AWS Bedrock, print a report,
and write two files next to the input:

- ``<stem>-<slug>.tsv``: the Normalized Table.
- ``<stem>-<slug>.report.md``: Mapping Context, Mapping Plan, and samples of the
  Mapped and Normalized Tables.

Usage, with a path absolute or relative to the git repo root::

    .venv/bin/python tests_manual/onboard_file.py --file agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/data/03-dirty-values.tsv

Options: ``--slug`` (default ``onboarded-<UTC timestamp>``), ``--model_id``,
``--profile``, ``--region`` (defaults in ``agentic_tabular_data_onboarding_demo.tests.bedrock``).
"""

import datetime
from pathlib import Path

import fire
import polars as pl
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from agentic_tabular_data_onboarding_demo.core.m05_candidates import MappingContext
from agentic_tabular_data_onboarding_demo.core.m07_executor import OnboardingResult
from agentic_tabular_data_onboarding_demo.core.m09_onboard import onboard
from agentic_tabular_data_onboarding_demo.paths import path_enum
from agentic_tabular_data_onboarding_demo.tests.bedrock import make_bedrock_model
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)

#: Rows shown from the start, the middle, and the end of a long table.
SAMPLE_ROWS = 10
#: Raw sample values shown per column profile.
PROFILE_SAMPLES = 5

console = Console()


def resolve_path(file: str) -> Path:
    """
    An absolute path, or a path relative to the git repo root.
    """
    path = Path(file)
    if not path.is_absolute():
        path = path_enum.dir_project_root / path
    return path.resolve()


def cell(value) -> str:
    """
    One Markdown table cell: nulls shown as *null*, pipes and line breaks escaped.
    """
    if value is None:
        return "*null*"
    text = str(value)
    if text == "":
        return "*empty*"
    return text.replace("|", "\\|").replace("\n", " ")


def markdown_table(header: list[str], rows: list[list]) -> str:
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(cell(value) for value in row) + " |")
    return "\n".join(lines)


def sample_table(df: pl.DataFrame) -> str:
    """
    The whole table when it is short; otherwise ten rows each from the start,
    the middle, and the end, separated by a row of dots.
    """
    header = df.columns
    if df.height <= 3 * SAMPLE_ROWS:
        return f"All {df.height} rows.\n\n" + markdown_table(
            header, [list(row) for row in df.iter_rows()]
        )
    middle_start = (df.height - SAMPLE_ROWS) // 2
    parts = [
        df.head(SAMPLE_ROWS),
        df.slice(middle_start, SAMPLE_ROWS),
        df.tail(SAMPLE_ROWS),
    ]
    gap = ["..."] * len(header)
    rows: list[list] = []
    for index, part in enumerate(parts):
        if index:
            rows.append(gap)
        rows.extend(list(row) for row in part.iter_rows())
    intro = f"{3 * SAMPLE_ROWS} of {df.height} rows: start, middle, and end."
    return intro + "\n\n" + markdown_table(header, rows)


def render_context(context: MappingContext) -> str:
    lines = ["## 1. Mapping Context", "", f"Source rows: {context.n_rows}", ""]
    for field in context.fields:
        lines.append(f"### Field `{field.field_name}`")
        lines.append("")
        if not field.candidates:
            lines.extend(["No candidate column.", ""])
            continue
        rows = []
        for rank, c in enumerate(field.candidates, start=1):
            distinct = "" if c.distinct_rate is None else f"{c.distinct_rate:.2f}"
            rows.append(
                [
                    rank,
                    f"`{c.column}`",
                    c.name_tier,
                    f"{c.name_score:.2f}",
                    f"{c.parse_rate:.2f}",
                    f"{c.null_rate:.2f}",
                    distinct,
                    ", ".join(c.failed_examples),
                ]
            )
        header = [
            "rank",
            "column",
            "tier",
            "name score",
            "parse rate",
            "null rate",
            "distinct",
            "failed examples",
        ]
        lines.extend([markdown_table(header, rows), ""])
    lines.extend(["### Column profiles", ""])
    rows = []
    for profile in context.columns:
        top = ", ".join(f"{value} ({count})" for value, count in profile.top_values)
        samples = ", ".join(cell(value) for value in profile.samples[:PROFILE_SAMPLES])
        rows.append(
            [
                f"`{profile.column}`",
                profile.null_count,
                profile.distinct_count,
                top,
                samples,
            ]
        )
    lines.extend(
        [
            markdown_table(
                ["column", "nulls", "distinct", "top values", "first samples"], rows
            ),
            "",
        ]
    )
    lines.extend(
        [
            "### Full JSON sent to the agent",
            "",
            "```json",
            context.model_dump_json(indent=2),
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def render_plan(result: OnboardingResult) -> str:
    plan = result.plan
    lines = [
        "## 2. Mapping Plan",
        "",
        f"Status: **{result.status}**",
        "",
        "### Mappings",
        "",
    ]
    rows = []
    for m in plan.mappings:
        source = "(none)" if m.source_column is None else f"`{m.source_column}`"
        rows.append([m.field_name, source, f"{m.confidence:.2f}", m.rationale])
    lines.extend(
        [
            markdown_table(["field", "source column", "confidence", "rationale"], rows),
            "",
        ]
    )
    lines.extend(["### Issues", ""])
    if plan.issues:
        rows = [
            [
                i.field_name or "(plan)",
                i.kind,
                ", ".join(i.candidates),
                i.message,
                i.suggestion,
            ]
            for i in plan.issues
        ]
        lines.append(
            markdown_table(["field", "kind", "columns", "message", "suggestion"], rows)
        )
    else:
        lines.append("None.")
    lines.extend(["", "### Findings", ""])
    if result.findings:
        rows = [
            [
                f.severity,
                f.kind,
                f.field_name or "",
                f.affected_count,
                ", ".join(map(str, f.row_nos)),
                ", ".join(f.examples),
                f.action_taken,
            ]
            for f in result.findings
        ]
        lines.append(
            markdown_table(
                ["severity", "kind", "field", "count", "rows", "examples", "action"],
                rows,
            )
        )
    else:
        lines.append("None.")
    if result.quarantine_df is not None:
        lines.extend(["", f"Quarantined rows: {result.quarantine_df.height}"])
    lines.append("")
    return "\n".join(lines)


def render_table_section(title: str, df: pl.DataFrame | None, status: str) -> str:
    if df is None:
        return f"## {title}\n\nNot produced: status is {status}.\n"
    return f"## {title}\n\n{sample_table(df)}\n"


def render_report(source: Path, model_id: str, result: OnboardingResult) -> str:
    sections = [
        f"# Onboarding report: `{source.name}`",
        "",
        f"- Source: `{source}`",
        f"- Model: `{model_id}`",
        f"- Status: **{result.status}**",
        "",
        render_context(result.context),
        render_plan(result),
        render_table_section("3. Mapped Table", result.mapped_df, result.status),
        render_table_section(
            "4. Normalized Table", result.normalized_df, result.status
        ),
    ]
    return "\n".join(sections)


def main(
    file: str,
    slug: str | None = None,
    model_id: str | None = None,
    profile: str | None = None,
    region: str | None = None,
) -> None:
    """
    Onboard one file onto the distributor sales schema and write its report.

    :param file: path to a CSV, TSV, or Excel file, absolute or relative to the repo root.
    :param slug: suffix of the output file names; default onboarded-<UTC timestamp>.
    """
    source = resolve_path(file)
    if slug is None:
        slug = "onboarded-" + datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y%m%d-%H%M%S"
        )
    model = make_bedrock_model(profile=profile, region=region, model_id=model_id)
    resolved_model_id = model.config["model_id"]
    with console.status(f"Onboarding {source.name} with {resolved_model_id} ..."):
        result = onboard(source, OrderFields, model=model)
    report = render_report(source, resolved_model_id, result)
    report_path = source.with_name(f"{source.stem}-{slug}.report.md")
    report_path.write_text(report, encoding="utf-8")
    outputs = [f"report: {report_path}"]
    if result.normalized_df is not None:
        tsv_path = source.with_name(f"{source.stem}-{slug}.tsv")
        result.normalized_df.write_csv(tsv_path, separator="\t", null_value="")
        outputs.append(f"normalized table: {tsv_path}")
    console.print(Markdown(report))
    style = {"success": "green", "partial": "yellow"}.get(result.status, "red")
    console.print(
        Panel("\n".join(outputs), title=f"status: {result.status}", border_style=style)
    )


if __name__ == "__main__":
    fire.Fire(main)
