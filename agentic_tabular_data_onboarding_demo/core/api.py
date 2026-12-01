# -*- coding: utf-8 -*-

"""
Public API of the core onboarding framework: what a use case needs to declare
a Target Schema, onboard files, report on them, and evaluate the results.
Helpers that only the framework itself uses stay in their modules.

Start with :func:`~.m11_onboard.onboard`, :class:`~.m02_field_spec.FieldSpec`,
and :class:`~.m11_onboard.OnboardingConfig`.
"""

from .m01_parsers import DEFAULT_NULL_TOKENS
from .m01_parsers import ParseResult
from .m01_parsers import BaseParser
from .m01_parsers import StrParser
from .m01_parsers import IntParser
from .m01_parsers import FloatParser
from .m01_parsers import BoolParser
from .m01_parsers import DateParser
from .m01_parsers import DatetimeParser
from .m01_parsers import EnumParser
from .m01_parsers import AnyParser
from .m02_field_spec import Policy
from .m02_field_spec import FieldSpec
from .m02_field_spec import FieldDefEnumError
from .m02_field_spec import check_field_def_enum
from .m02_field_spec import iter_field_specs
from .m03_read_table import ROW_NO_COLUMN
from .m03_read_table import FileFormat
from .m03_read_table import RawTable
from .m03_read_table import read_table
from .m04_workspace import TABLE_NAME
from .m04_workspace import SqlResult
from .m04_workspace import Workspace
from .m05_candidates import RankingConfig
from .m05_candidates import CandidateEvidence
from .m05_candidates import FieldContext
from .m05_candidates import ColumnProfile
from .m05_candidates import MappingContext
from .m05_candidates import ComparisonExample
from .m05_candidates import ColumnComparison
from .m05_candidates import compare_columns
from .m05_candidates import compute_evidence
from .m05_candidates import build_mapping_context
from .m06_mapping_plan import IssueKind
from .m06_mapping_plan import IssueEvidence
from .m06_mapping_plan import ColumnMapping
from .m06_mapping_plan import MappingIssue
from .m06_mapping_plan import MappingPlan
from .m06_mapping_plan import ToolUsage
from .m06_mapping_plan import AgentRun
from .m06_mapping_plan import MappingOutcome
from .m07_plan_validation import ValidationConfig
from .m07_plan_validation import validate_plan
from .m07_plan_validation import attach_issue_evidence
from .m08_executor import REASON_COLUMN
from .m08_executor import Severity
from .m08_executor import FindingKind
from .m08_executor import Status
from .m08_executor import Finding
from .m08_executor import OnboardingResult
from .m08_executor import execute
from .m09_templating import TEMPLATES_DIR
from .m09_templating import render_template
from .m10_agent import DEFAULT_SYSTEM_PROMPT_TEMPLATE
from .m10_agent import DEFAULT_USER_PROMPT_TEMPLATE
from .m10_agent import AgentConfig
from .m10_agent import DecisionIssueKind
from .m10_agent import FieldDecision
from .m10_agent import AgentAnswer
from .m10_agent import OnboardingSession
from .m10_agent import build_system_prompt
from .m10_agent import build_user_prompt
from .m10_agent import build_agent
from .m10_agent import run_mapping_agent
from .m11_onboard import MappingStep
from .m11_onboard import OnboardingConfig
from .m11_onboard import agent_mapping_step
from .m11_onboard import fixed_plan_step
from .m11_onboard import onboard
from .m12_report import DEFAULT_TEMPLATE_PATH
from .m12_report import ReportPaths
from .m12_report import make_report_paths
from .m12_report import render_report
from .m12_report import write_report
from .m13_evaluation import GoldenCase
from .m13_evaluation import get_golden_case
from .m13_evaluation import CaseScore
from .m13_evaluation import score_case
from .m13_evaluation import EvaluationSummary
from .m13_evaluation import summarize_scores
