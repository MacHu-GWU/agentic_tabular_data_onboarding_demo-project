# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core.m08_agent import TEMPLATES_DIR
from agentic_tabular_data_onboarding_demo.core.m08_agent import (
    DEFAULT_SYSTEM_PROMPT_TEMPLATE,
)
from agentic_tabular_data_onboarding_demo.core.m08_agent import (
    DEFAULT_USER_PROMPT_TEMPLATE,
)
from agentic_tabular_data_onboarding_demo.core.m08_agent import tidy_markdown
from agentic_tabular_data_onboarding_demo.core.m08_agent import render_template
from agentic_tabular_data_onboarding_demo.core.m08_agent import AgentConfig
from agentic_tabular_data_onboarding_demo.core.m08_agent import tool_summary
from agentic_tabular_data_onboarding_demo.core.m08_agent import build_system_prompt
from agentic_tabular_data_onboarding_demo.core.m08_agent import build_user_prompt
from agentic_tabular_data_onboarding_demo.core.m08_agent import OnboardingSession
from agentic_tabular_data_onboarding_demo.core.m08_agent import no_plan_returned
from agentic_tabular_data_onboarding_demo.core.m08_agent import FieldDecision
from agentic_tabular_data_onboarding_demo.core.m08_agent import AgentAnswer
from agentic_tabular_data_onboarding_demo.core.m08_agent import plan_from_answer
from agentic_tabular_data_onboarding_demo.core.m08_agent import build_agent
from agentic_tabular_data_onboarding_demo.core.m08_agent import plan_from_result

from agentic_tabular_data_onboarding_demo.core.m08_agent import docstring_paragraph
from agentic_tabular_data_onboarding_demo.core.m08_agent import describe_model
from agentic_tabular_data_onboarding_demo.core.m08_agent import agent_run_from_metrics
from agentic_tabular_data_onboarding_demo.core.m08_agent import model_id_of

import pytest

import types

from pydantic import ValidationError
from strands import tool

from agentic_tabular_data_onboarding_demo.core.m03_read_table import read_table
from agentic_tabular_data_onboarding_demo.core.m04_workspace import Workspace
from agentic_tabular_data_onboarding_demo.core.m05_candidates import RankingConfig
from agentic_tabular_data_onboarding_demo.core.m05_candidates import MappingContext
from agentic_tabular_data_onboarding_demo.core.m06_mapping_plan import ValidationConfig
from agentic_tabular_data_onboarding_demo.core.m05_candidates import (
    build_mapping_context,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.golden import (
    get_golden_case,
)
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)

MODEL_ID = "us.anthropic.claude-haiku-4-5-20251001-v1:0"


@pytest.fixture
def session():
    raw_table = read_table(get_golden_case("03-dirty-values.tsv").path)
    with Workspace(raw_table) as workspace:
        yield OnboardingSession(raw_table, workspace, OrderFields)


@tool
def lookup_sku(sku: str) -> str:
    """
    Look up a product by SKU.

    :param sku: the SKU.
    """
    return sku


def test_templates_ship_with_the_framework():
    assert DEFAULT_SYSTEM_PROMPT_TEMPLATE.parent == TEMPLATES_DIR
    assert DEFAULT_SYSTEM_PROMPT_TEMPLATE.exists()
    assert DEFAULT_USER_PROMPT_TEMPLATE.exists()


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


def test_tool_summary(session):
    summary = tool_summary(session.compare_columns)
    assert summary["name"] == "compare_columns"
    assert summary["description"].startswith("Parse two source columns")
    assert "\n" not in summary["description"]
    assert tool_summary(lookup_sku) == {
        "name": "lookup_sku",
        "description": "Look up a product by SKU.",
    }


def test_agent_config_defaults():
    config = AgentConfig()
    assert config.max_turns == 30
    assert config.cross_field_notes == []
    with pytest.raises(ValidationError):
        AgentConfig(max_turns=0)


class TestBuildSystemPrompt:
    def test_default(self, session):
        prompt = build_system_prompt(OrderFields, session.tools())
        assert prompt.startswith("You map the columns of a user-uploaded table")
        for heading in [
            "## What you receive",
            "## Tools",
            "## How to decide",
            "## Confidence",
            "## Your answer",
            "## Target fields",
        ]:
            assert heading in prompt
        assert "- `compare_columns`: Parse two source columns" in prompt
        assert "Shortlists hold at most 5 candidates." in prompt
        assert "2. One source column feeds at most one field." in prompt
        assert "- 0.7 to 0.9: a good fit" in prompt
        assert "- Below 0.7: you are not sure." in prompt
        assert "field_name: order_id" in prompt
        assert "review threshold: 0.85" in prompt  # amount overrides it
        assert "## Facts about how fields relate" not in prompt
        assert "## Additional instructions" not in prompt
        assert (
            "spec"
            not in build_mapping_context(session.raw_table, OrderFields).model_dump()[
                "fields"
            ][0]
        )

    def test_rules_and_notes(self, session):
        prompt = build_system_prompt(
            OrderFields,
            session.tools() + [lookup_sku],
            agent_config=AgentConfig(
                cross_field_notes=["order_date is never later than the ship date."],
                extra_instructions=["Prefer columns whose names are in English."],
            ),
            validation_config=ValidationConfig(
                review_threshold=0.95, allow_column_reuse=True
            ),
            ranking_config=RankingConfig(max_candidates=3),
        )
        assert "- `lookup_sku`: Look up a product by SKU." in prompt
        assert "Shortlists hold at most 3 candidates." in prompt
        assert "2. One source column may feed more than one field" in prompt
        assert "to 0.9: a good fit" not in prompt  # threshold above 0.9
        assert "- Below 0.95: you are not sure." in prompt
        assert "## Facts about how fields relate" in prompt
        assert "- order_date is never later than the ship date." in prompt
        assert (
            "## Additional instructions\n\n- Prefer columns whose names are in English."
            in prompt
        )

    def test_custom_template(self, session, tmp_path):
        template = tmp_path / "prompt.md.jinja"
        template.write_text(
            "{{ specs | length }} fields, {{ tools | length }} tools", encoding="utf-8"
        )
        config = AgentConfig(system_prompt_template=template)
        assert (
            build_system_prompt(OrderFields, session.tools(), agent_config=config)
            == "5 fields, 4 tools\n"
        )


class TestBuildUserPrompt:
    def test_default(self):
        raw_table = read_table(get_golden_case("01-clean.tsv").path)
        context = build_mapping_context(raw_table, OrderFields)
        prompt = build_user_prompt(context)
        assert prompt.startswith(
            "Here is the Mapping Context of the uploaded file.\n\n```json\n{"
        )
        assert prompt.endswith("Decide every target field for this file.\n")
        assert '"field_name": "order_id"' in prompt

    def test_custom_template(self, tmp_path):
        raw_table = read_table(get_golden_case("01-clean.tsv").path)
        context = build_mapping_context(raw_table, OrderFields)
        template = tmp_path / "user.md.jinja"
        template.write_text("{{ context_json | length > 100 }}", encoding="utf-8")
        assert (
            build_user_prompt(context, AgentConfig(user_prompt_template=template))
            == "True\n"
        )


class TestTools:
    def test_run_sql(self, session):
        result = session.run_sql("SELECT COUNT(*) AS n FROM raw WHERE \"Status\" = ''")
        assert result["rows"] == [[3]]
        assert result["error"] is None
        assert session.run_sql("DELETE FROM raw")["error"]

    def test_get_column_values(self, session):
        result = session.get_column_values("Quantity", limit=2)
        assert result["total"] == 30
        assert result["values"] == [
            {"row_no": 1, "value": "9"},
            {"row_no": 2, "value": "39"},
        ]
        assert result["truncated"] is True

    def test_get_column_values_only_failed(self, session):
        result = session.get_column_values(
            "Status", field_name="status", only_failed=True
        )
        assert result["total"] == 2
        assert [v["row_no"] for v in result["values"]] == [3, 14]
        assert result["values"][0]["error"]
        assert result["truncated"] is False

    def test_get_column_values_limit_clamped(self, session):
        assert len(session.get_column_values("Quantity", limit=0)["values"]) == 1
        assert len(session.get_column_values("Quantity", limit=1000)["values"]) == 30

    @pytest.mark.parametrize(
        "kwargs, text",
        [
            ({"column": "Nope"}, "unknown column"),
            ({"column": "Status", "field_name": "nope"}, "unknown field"),
            ({"column": "Status", "only_failed": True}, "needs a field_name"),
        ],
    )
    def test_get_column_values_errors(self, session, kwargs, text):
        assert text in session.get_column_values(**kwargs)["error"]

    def test_probe_field(self, session):
        evidence = session.probe_field("Ship Date", "order_date")
        assert evidence["column"] == "Ship Date"
        assert evidence["name_tier"] == 2
        assert evidence["parse_rate"] == 1.0
        assert "unknown column" in session.probe_field("Nope", "order_date")["error"]

    def test_probe_field_threshold_override(self, session):
        spec = session.specs["order_date"].model_copy(update={"fuzzy_threshold": 0.1})
        session.specs["order_date"] = spec
        assert session.probe_field("Quantity", "order_date")["name_tier"] == 3

    def test_tools_list(self, session):
        names = [t.tool_name for t in session.tools()]
        assert names == [
            "run_sql",
            "get_column_values",
            "probe_field",
            "compare_columns",
        ]


class TestCompareColumns:
    def test_mixed_order_in_ambiguous_file(self):
        """
        In 04-ambiguous, Date 1 is earlier in 13 rows and later in 12: order
        cannot tell the two date columns apart.
        """
        raw_table = read_table(get_golden_case("04-ambiguous.tsv").path)
        with Workspace(raw_table) as workspace:
            session = OnboardingSession(raw_table, workspace, OrderFields)
            result = session.compare_columns("Date 1", "Date 2", "order_date")
        assert result["compared_rows"] == 25
        assert result["counts"] == {
            "a_less_than_b": 13,
            "a_equal_b": 0,
            "a_greater_than_b": 12,
        }
        assert len(result["examples"]["a_less_than_b"]) == 3

    def test_consistent_order(self, session):
        result = session.compare_columns("Order Date", "Ship Date", "order_date")
        assert result["not_comparable"] == 2  # the two unparseable order dates
        assert result["counts"]["a_greater_than_b"] == 0
        assert result["compared_rows"] == 28

    def test_unordered_field(self, session):
        result = session.compare_columns("Order ID", "Status", "status")
        assert set(result["counts"]) == {"a_equal_b", "a_differs_from_b"}
        assert result["compared_rows"] == 0  # Order ID never parses as a status
        result = session.compare_columns("Status", "Status", "status")
        assert result["counts"]["a_equal_b"] == 25
        result = session.compare_columns("Order ID", "Ship Date", "order_id")
        assert result["counts"]["a_differs_from_b"] == 30

    def test_errors(self, session):
        assert (
            "unknown column"
            in session.compare_columns("Nope", "Status", "status")["error"]
        )
        assert (
            "unknown column"
            in session.compare_columns("Status", "Nope", "status")["error"]
        )
        assert (
            "unknown field"
            in session.compare_columns("Status", "Status", "nope")["error"]
        )


def test_session_default_config(session):
    assert session.ranking_config == RankingConfig()


def test_build_agent(session):
    agent = build_agent(session, OrderFields, MODEL_ID)
    assert sorted(agent.tool_names) == [
        "compare_columns",
        "get_column_values",
        "probe_field",
        "run_sql",
    ]
    assert agent.system_prompt == build_system_prompt(OrderFields, session.tools())


def test_build_agent_with_extra_tools_and_rules(session):
    validation = ValidationConfig(allow_column_reuse=True)
    agent = build_agent(
        session,
        OrderFields,
        MODEL_ID,
        validation_config=validation,
        extra_tools=[lookup_sku],
    )
    assert "lookup_sku" in agent.tool_names
    assert "- `lookup_sku`: Look up a product by SKU." in agent.system_prompt
    assert "may feed more than one field" in agent.system_prompt


def decision(
    field_name: str, source: str | None, kind: str = "none", **kwargs
) -> FieldDecision:
    return FieldDecision(
        field_name=field_name,
        source_column=source,
        confidence=0.9,
        rationale="why",
        issue_kind=kind,
        **kwargs,
    )


class TestAgentAnswer:
    def test_null_lists_become_empty(self):
        """
        Some models send null for a list; it is read as an empty list.
        """
        assert AgentAnswer.model_validate({"decisions": None}).decisions == []
        item = FieldDecision.model_validate(
            {
                "field_name": "x",
                "confidence": 1,
                "rationale": "r",
                "issue_candidates": None,
            }
        )
        assert item.issue_candidates == []
        assert item.source_column is None
        assert item.issue_kind == "none"

    def test_plan_from_answer(self):
        answer = AgentAnswer(
            decisions=[
                decision("order_id", "Ref"),
                decision(
                    "order_date",
                    None,
                    "ambiguous",
                    issue_candidates=["Date 1", "Date 2"],
                    suggestion="rename",
                ),
                decision("quantity", None, "no_candidate"),  # required: stays an issue
                decision("amount", "Amount"),
                decision("status", None, "no_candidate"),  # optional: no column is fine
            ]
        )
        plan = plan_from_answer(answer, OrderFields)
        assert [(m.field_name, m.source_column) for m in plan.mappings] == [
            ("order_id", "Ref"),
            ("amount", "Amount"),
            ("status", None),
        ]
        assert [(i.field_name, i.kind) for i in plan.issues] == [
            ("order_date", "ambiguous"),
            ("quantity", "no_candidate"),
        ]
        assert plan.issues[0].candidates == ["Date 1", "Date 2"]
        assert plan.issues[0].message == "why"
        assert plan.issues[0].suggestion == "rename"

    def test_unknown_field_kept_for_validation(self):
        plan = plan_from_answer(
            AgentAnswer(decisions=[decision("ghost", None, "no_candidate")]),
            OrderFields,
        )
        assert [(i.field_name, i.kind) for i in plan.issues] == [
            ("ghost", "no_candidate")
        ]


def test_plan_from_result():
    answer = AgentAnswer(decisions=[decision("order_id", "Ref")])
    result = types.SimpleNamespace(structured_output=answer, stop_reason="end_turn")
    assert (
        plan_from_result(result, OrderFields).get_mapping("order_id").source_column
        == "Ref"
    )
    result = types.SimpleNamespace(structured_output=None, stop_reason="limit_turns")
    fallback = plan_from_result(result, OrderFields)
    assert fallback == no_plan_returned("stop reason limit_turns")
    assert fallback.is_resolved is False
    assert fallback.issues[0].kind == "other"


class TestModelDocs:
    def test_docstring_paragraph(self):
        text = docstring_paragraph(MappingContext)
        assert text.startswith("What deterministic code worked out")
        assert "\n" not in text
        assert docstring_paragraph(lambda: None) == ""

    def test_describe_model(self):
        text = describe_model(MappingContext)
        assert text.startswith("- `n_rows`: Number of data rows")
        assert "  Each one has:\n  - `field_name`:" in text
        assert "    - `parse_rate`: Share of the column's non-empty values" in text
        assert "  - `samples`: Up to twenty raw values" in text

    def test_prompt_uses_model_descriptions(self, session):
        prompt = build_system_prompt(OrderFields, session.tools())
        assert describe_model(MappingContext) in prompt
        assert docstring_paragraph(MappingContext) in prompt


def fake_metrics(tool_names=("probe_field",)):
    tool_metrics = {
        name: types.SimpleNamespace(call_count=2, error_count=1, total_time=0.5)
        for name in tool_names
    }
    return types.SimpleNamespace(
        accumulated_usage={
            "inputTokens": 900,
            "outputTokens": 100,
            "totalTokens": 1000,
        },
        tool_metrics=tool_metrics,
        cycle_count=4,
        cycle_durations=[1.0, 2.5],
    )


def test_agent_run_from_metrics():
    run = agent_run_from_metrics(fake_metrics(), model_id="m", stop_reason="end_turn")
    assert run.model_id == "m"
    assert run.turns == 4
    assert (run.input_tokens, run.output_tokens, run.total_tokens) == (900, 100, 1000)
    assert run.seconds == 3.5
    assert run.tools[0].name == "probe_field"
    assert run.tool_calls == 2
    assert run.error is None
    empty = types.SimpleNamespace(
        accumulated_usage=None, tool_metrics={}, cycle_count=0, cycle_durations=[]
    )
    assert agent_run_from_metrics(empty, error="boom").total_tokens == 0


def test_model_id_of():
    assert model_id_of("us.amazon.nova-2-lite-v1:0") == "us.amazon.nova-2-lite-v1:0"
    assert model_id_of(types.SimpleNamespace(config={"model_id": "x"})) == "x"
    assert model_id_of(object()) is None


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.m08_agent",
        preview=False,
    )
