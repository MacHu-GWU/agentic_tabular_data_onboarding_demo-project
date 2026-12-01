# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m09_templating import TEMPLATES_DIR
from agentic_tabular_data_onboarding_demo.core.m09_templating import tidy_markdown
from agentic_tabular_data_onboarding_demo.core.m09_templating import render_template
from agentic_tabular_data_onboarding_demo.core.m09_templating import (
    docstring_paragraph,
)
from agentic_tabular_data_onboarding_demo.core.m09_templating import describe_model

import pytest

from agentic_tabular_data_onboarding_demo.core.m05_candidates import MappingContext


def test_templates_ship_with_the_framework():
    names = sorted(path.name for path in TEMPLATES_DIR.glob("*.jinja"))
    assert names == [
        "onboarding_report.md.jinja",
        "system_prompt.md.jinja",
        "user_prompt.md.jinja",
    ]


def test_tidy_markdown():
    assert tidy_markdown("\n\n# a\n\n\n\nb\n\n\n") == "# a\n\nb\n"


def test_render_template(tmp_path):
    template = tmp_path / "t.jinja"
    template.write_text("{{ name | shout }}\n\n\n\nend", encoding="utf-8")
    assert (
        render_template(template, filters={"shout": str.upper}, name="hi")
        == "HI\n\nend\n"
    )
    with pytest.raises(Exception):
        render_template(template, filters={"shout": str.upper})  # undefined variable


def test_docstring_paragraph():
    text = docstring_paragraph(MappingContext)
    assert text.startswith("What deterministic code worked out")
    assert "\n" not in text
    assert docstring_paragraph(lambda: None) == ""


def test_describe_model():
    text = describe_model(MappingContext)
    assert text.startswith("- `n_rows`: Number of data rows")
    assert "  Each one has:\n  - `field_name`:" in text
    assert "    - `parse_rate`: Share of the column's non-empty values" in text
    assert "  - `samples`: Raw values of sampled rows" in text


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m09_templating",
        preview=False,
    )
