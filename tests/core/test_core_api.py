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
    _ = api.tokenize_name
    _ = api.compact_name
    _ = api.Policy
    _ = api.FieldSpec
    _ = api.FieldDefEnumError
    _ = api.check_field_def_enum
    _ = api.iter_field_specs
    _ = api.ROW_NO_COLUMN
    _ = api.FileFormat
    _ = api.RawTable
    _ = api.detect_file_format
    _ = api.read_table
    _ = api.TABLE_NAME
    _ = api.SqlResult
    _ = api.Workspace
    _ = api.RankingConfig
    _ = api.CandidateEvidence
    _ = api.FieldContext
    _ = api.ColumnProfile
    _ = api.MappingContext
    _ = api.match_name
    _ = api.compute_evidence
    _ = api.rank_candidates
    _ = api.profile_column
    _ = api.build_mapping_context
    _ = api.IssueKind
    _ = api.ColumnMapping
    _ = api.MappingIssue
    _ = api.MappingPlan
    _ = api.ValidationConfig
    _ = api.validate_plan
    _ = api.Severity
    _ = api.FindingKind
    _ = api.Status
    _ = api.Finding
    _ = api.OnboardingResult
    _ = api.renamed_column_findings
    _ = api.execute
    _ = api.needs_review_result
    _ = api.DEFAULT_MAX_TURNS
    _ = api.METHOD_PROMPT
    _ = api.build_system_prompt
    _ = api.build_user_prompt
    _ = api.OnboardingSession
    _ = api.no_plan_returned
    _ = api.FieldDecision
    _ = api.AgentAnswer
    _ = api.plan_from_answer
    _ = api.build_agent
    _ = api.plan_from_result
    _ = api.run_mapping_agent
    _ = api.MappingStep
    _ = api.OnboardingConfig
    _ = api.agent_mapping_step
    _ = api.onboard
    _ = api.DEFAULT_TEMPLATE_PATH
    _ = api.TableSample
    _ = api.ReportPaths
    _ = api.sample_table
    _ = api.default_slug
    _ = api.make_report_paths
    _ = api.markdown_cell
    _ = api.markdown_text
    _ = api.tidy_markdown
    _ = api.render_report
    _ = api.write_report


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.core.api",
        preview=False,
    )
