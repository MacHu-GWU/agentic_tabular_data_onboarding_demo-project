# -*- coding: utf-8 -*-

"""
Onboarding report: render an :class:`OnboardingResult` as a Markdown report
from a Jinja2 template, and write it, with the Normalized Table as a TSV file,
to parameterized paths.

This module is optional. Jinja2 is imported only when a report is rendered, so
the rest of the framework never needs it. Install it with the ``report`` extra.
"""

from __future__ import annotations

import typing as T
import re
import datetime
from pathlib import Path

import polars as pl
from pydantic import BaseModel
from pydantic import Field

from .m07_executor import OnboardingResult

#: The report template shipped with the framework.
DEFAULT_TEMPLATE_PATH = (
    Path(__file__).absolute().parent / "templates" / "onboarding_report.md.jinja"
)
#: Rows shown from the start, the middle, and the end of a long table.
DEFAULT_ROWS_PER_SEGMENT = 10
#: Raw sample values shown per column profile.
DEFAULT_PROFILE_SAMPLES = 5
#: Default report file name; ``{stem}`` is the source file stem, ``{slug}`` the run slug.
DEFAULT_REPORT_NAME = "{stem}-{slug}.report.md"
#: Default Normalized Table file name, with the same placeholders.
DEFAULT_NORMALIZED_NAME = "{stem}-{slug}.tsv"
#: Prefix of :func:`default_slug`; generated files can be git-ignored by it.
SLUG_PREFIX = "onboarded"


class TableSample(BaseModel):
    """
    Rows of a result table to show in a report: the whole table when it is
    short, otherwise one segment each from the start, the middle, and the end.
    """

    # fmt: off
    header: list[str] = Field()  #: Column names.
    segments: list[list[list[T.Any]]] = Field()  #: One or three lists of rows, in table order.
    total_rows: int = Field()  #: Rows in the whole table.
    # fmt: on

    @property
    def shown_rows(self) -> int:
        """
        Rows across all segments.
        """
        return sum(len(segment) for segment in self.segments)


class ReportPaths(BaseModel):
    """
    Where a report run writes its files.
    """

    # fmt: off
    report: Path = Field()  #: The Markdown report.
    normalized: Path = Field()  #: The Normalized Table, written only for success or partial.
    # fmt: on


def sample_table(
    df: pl.DataFrame, rows_per_segment: int = DEFAULT_ROWS_PER_SEGMENT
) -> TableSample:
    """
    Sample a table for display: all rows when there are at most three segments'
    worth, otherwise the first, middle, and last ``rows_per_segment`` rows.
    """
    if df.height <= 3 * rows_per_segment:
        parts = [df]
    else:
        middle_start = (df.height - rows_per_segment) // 2
        parts = [
            df.head(rows_per_segment),
            df.slice(middle_start, rows_per_segment),
            df.tail(rows_per_segment),
        ]
    segments = [[list(row) for row in part.iter_rows()] for part in parts]
    return TableSample(header=df.columns, segments=segments, total_rows=df.height)


def default_slug(now: datetime.datetime | None = None) -> str:
    """
    ``onboarded-<UTC timestamp>``, unique per second.
    """
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    return f"{SLUG_PREFIX}-{now.strftime('%Y%m%d-%H%M%S')}"


def make_report_paths(
    source_path: str | Path,
    slug: str | None = None,
    output_dir: str | Path | None = None,
    report_name: str = DEFAULT_REPORT_NAME,
    normalized_name: str = DEFAULT_NORMALIZED_NAME,
) -> ReportPaths:
    """
    Output paths for one run. Names are format strings with ``{stem}`` (the
    source file name without suffix) and ``{slug}``.

    :param slug: defaults to :func:`default_slug`.
    :param output_dir: defaults to the folder of the source file.
    """
    source_path = Path(source_path)
    if slug is None:
        slug = default_slug()
    if output_dir is None:
        output_dir = source_path.parent
    output_dir = Path(output_dir)
    values = {"stem": source_path.stem, "slug": slug}
    return ReportPaths(
        report=output_dir / report_name.format(**values),
        normalized=output_dir / normalized_name.format(**values),
    )


def markdown_cell(value: T.Any) -> str:
    """
    One Markdown table cell: None as *null*, an empty string as *empty*, with
    pipes escaped and line breaks flattened.
    """
    if value is None:
        return "*null*"
    text = str(value)
    if text == "":
        return "*empty*"
    return text.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def markdown_text(value: T.Any) -> str:
    """
    Any other table cell: None as an empty cell, pipes escaped, line breaks flattened.
    """
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def tidy_markdown(text: str) -> str:
    """
    Collapse runs of blank lines into one and end with exactly one newline, so
    templates can stay readable without fighting Jinja2 whitespace control.
    """
    return re.sub(r"\n{3,}", "\n\n", text).strip("\n") + "\n"


def _two_decimals(value: float) -> str:
    return f"{value:.2f}"


def _import_jinja2() -> T.Any:
    try:
        import jinja2
    except ImportError as e:
        raise ImportError(
            "rendering a report needs jinja2; install the 'report' extra: "
            "pip install 'agentic_tabular_data_onboarding_demo[report]'"
        ) from e
    return jinja2


def render_report(
    result: OnboardingResult,
    source_path: str | Path,
    model_id: str | None = None,
    template_path: str | Path | None = None,
    rows_per_segment: int = DEFAULT_ROWS_PER_SEGMENT,
    profile_samples: int = DEFAULT_PROFILE_SAMPLES,
) -> str:
    """
    Render the Markdown report of one run.

    :param model_id: shown in the report header when given.
    :param template_path: a Jinja2 template; defaults to :data:`DEFAULT_TEMPLATE_PATH`.
        It receives ``source_name``, ``source_path``, ``model_id``, ``result``,
        ``context``, ``mapped``, ``normalized``, and ``profile_samples``, and the
        filters ``cell``, ``text``, and ``num``.
    :raises ImportError: if jinja2 is not installed.
    """
    jinja2 = _import_jinja2()
    if template_path is None:
        template_path = DEFAULT_TEMPLATE_PATH
    template_path = Path(template_path)
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(template_path.parent)),
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=jinja2.StrictUndefined,
        autoescape=False,
    )
    env.filters["cell"] = markdown_cell
    env.filters["text"] = markdown_text
    env.filters["num"] = _two_decimals
    template = env.get_template(template_path.name)
    mapped = None
    if result.mapped_df is not None:
        mapped = sample_table(result.mapped_df, rows_per_segment)
    normalized = None
    if result.normalized_df is not None:
        normalized = sample_table(result.normalized_df, rows_per_segment)
    source_path = Path(source_path)
    text = template.render(
        source_name=source_path.name,
        source_path=str(source_path),
        model_id=model_id,
        result=result,
        context=result.context,
        mapped=mapped,
        normalized=normalized,
        profile_samples=profile_samples,
    )
    return tidy_markdown(text)


def write_report(
    result: OnboardingResult,
    source_path: str | Path,
    paths: ReportPaths,
    model_id: str | None = None,
    template_path: str | Path | None = None,
) -> list[Path]:
    """
    Write the report, and the Normalized Table as TSV when the run produced it
    (empty cells for nulls).

    :returns: the paths written, the report first.
    """
    report = render_report(
        result, source_path, model_id=model_id, template_path=template_path
    )
    paths.report.parent.mkdir(parents=True, exist_ok=True)
    paths.report.write_text(report, encoding="utf-8")
    written = [paths.report]
    if result.normalized_df is not None:
        result.normalized_df.write_csv(paths.normalized, separator="\t", null_value="")
        written.append(paths.normalized)
    return written
