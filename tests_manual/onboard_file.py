# -*- coding: utf-8 -*-

"""
Onboard one file onto the distributor sales schema with the real Mapping Agent
on AWS Bedrock, write the report and the Normalized Table next to the file,
and print the report.

Usage, with a path absolute or relative to the git repo root::

    .venv/bin/python tests_manual/onboard_file.py --file agentic_tabular_data_onboarding_demo/use_cases/distributor_sales/data/03-dirty-values.tsv

Options: ``--slug`` (default ``onboarded-<UTC timestamp>``), ``--output_dir``,
``--model_id``, ``--profile``, ``--region`` (model defaults in
``agentic_tabular_data_onboarding_demo.tests.bedrock``).
"""

from pathlib import Path

import fire
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from agentic_tabular_data_onboarding_demo.core.api import onboard
from agentic_tabular_data_onboarding_demo.core.api import make_report_paths
from agentic_tabular_data_onboarding_demo.core.api import write_report
from agentic_tabular_data_onboarding_demo.paths import path_enum
from agentic_tabular_data_onboarding_demo.tests.bedrock import make_bedrock_model
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.api import (
    OrderFields,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.api import (
    ONBOARDING_CONFIG,
)

STATUS_STYLES = {"success": "green", "partial": "yellow"}


def resolve_path(file: str) -> Path:
    """
    An absolute path, or a path relative to the git repo root.
    """
    path = Path(file)
    if not path.is_absolute():
        path = path_enum.dir_project_root / path
    return path.resolve()


def main(
    file: str,
    slug: str | None = None,
    output_dir: str | None = None,
    model_id: str | None = None,
    profile: str | None = None,
    region: str | None = None,
) -> None:
    """
    Onboard one file and write its report.

    :param file: CSV, TSV, or Excel file, absolute or relative to the repo root.
    :param slug: suffix of the output names; default onboarded-<UTC timestamp>.
    :param output_dir: where to write; default the folder of the file.
    """
    console = Console()
    source = resolve_path(file)
    paths = make_report_paths(source, slug=slug, output_dir=output_dir)
    model = make_bedrock_model(profile=profile, region=region, model_id=model_id)
    resolved_model_id = model.config["model_id"]
    with console.status(f"Onboarding {source.name} with {resolved_model_id} ..."):
        result = onboard(
            OrderFields, source, model=model, onboarding_config=ONBOARDING_CONFIG
        )
    written = write_report(result, paths)
    console.print(Markdown(paths.report.read_text(encoding="utf-8")))
    style = STATUS_STYLES.get(result.status, "red")
    console.print(
        Panel(
            "\n".join(str(path) for path in written),
            title=f"status: {result.status}",
            border_style=style,
        )
    )


if __name__ == "__main__":
    fire.Fire(main)
