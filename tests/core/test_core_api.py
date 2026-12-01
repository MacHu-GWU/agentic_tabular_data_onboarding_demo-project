# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.core import api


def test():
    _ = api
    _ = api.DEFAULT_NULL_TOKENS
    _ = api.ParseResult
    _ = api.BaseParser
    _ = api.StrParser
    _ = api.IntParser
    _ = api.FloatParser
    _ = api.BoolParser
    _ = api.DateParser
    _ = api.DatetimeParser
    _ = api.EnumParser
    _ = api.AnyParser
    _ = api.Policy
    _ = api.FieldSpec
    _ = api.FieldDefEnumError
    _ = api.check_field_def_enum
    _ = api.iter_field_specs
    _ = api.ROW_NO_COLUMN
    _ = api.FileFormat
    _ = api.RawTable
    _ = api.read_table
    _ = api.TABLE_NAME
    _ = api.SqlResult
    _ = api.Workspace
    _ = api.RankingConfig
    _ = api.CandidateEvidence
    _ = api.FieldContext
    _ = api.ColumnProfile
    _ = api.MappingContext
    _ = api.ComparisonExample
    _ = api.ColumnComparison
    _ = api.compare_columns
    _ = api.compute_evidence
    _ = api.build_mapping_context
    _ = api.IssueKind
    _ = api.IssueEvidence
    _ = api.ColumnMapping
    _ = api.MappingIssue
    _ = api.MappingPlan
    _ = api.ToolUsage
    _ = api.AgentRun
    _ = api.MappingOutcome
    _ = api.ValidationConfig
    _ = api.validate_plan
    _ = api.attach_issue_evidence
    _ = api.REASON_COLUMN
    _ = api.Severity
    _ = api.FindingKind
    _ = api.Status
    _ = api.Finding
    _ = api.OnboardingResult
    _ = api.execute
    _ = api.TEMPLATES_DIR
    _ = api.render_template
    _ = api.DEFAULT_SYSTEM_PROMPT_TEMPLATE
    _ = api.DEFAULT_USER_PROMPT_TEMPLATE
    _ = api.AgentConfig
    _ = api.DecisionIssueKind
    _ = api.FieldDecision
    _ = api.AgentAnswer
    _ = api.OnboardingSession
    _ = api.build_system_prompt
    _ = api.build_user_prompt
    _ = api.build_agent
    _ = api.run_mapping_agent
    _ = api.MappingStep
    _ = api.OnboardingConfig
    _ = api.agent_mapping_step
    _ = api.fixed_plan_step
    _ = api.onboard
    _ = api.DEFAULT_TEMPLATE_PATH
    _ = api.ReportPaths
    _ = api.make_report_paths
    _ = api.render_report
    _ = api.write_report
    _ = api.GoldenCase
    _ = api.get_golden_case
    _ = api.CaseScore
    _ = api.score_case
    _ = api.EvaluationSummary
    _ = api.summarize_scores


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.api",
        preview=False,
    )
