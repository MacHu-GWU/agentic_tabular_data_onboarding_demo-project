# -*- coding: utf-8 -*-

"""
Mapping Plan: the only thing the agent produces. It records which source column
each target field comes from, plus what the agent could not decide.

:func:`validate_plan` checks a plan deterministically and adds issues for every
problem it finds, because the agent's output is never trusted as is.
"""

from __future__ import annotations

import typing as T
import enum
from collections import Counter

from pydantic import BaseModel
from pydantic import Field

from .m02_field_spec import Policy
from .m02_field_spec import iter_field_specs
from .m03_read_table import RawTable

#: Why a field could not be resolved.
IssueKind = T.Literal[
    "no_candidate",
    "ambiguous",
    "bad_values",
    "duplicate_identifier",
    "invalid_plan",
    "other",
]

#: Duplicate identifier values listed in an issue.
MAX_DUPLICATE_EXAMPLES = 5


class ColumnMapping(BaseModel):
    """
    One target field and the source column it comes from.
    """

    # fmt: off
    field_name: str = Field()  #: The target field.
    source_column: str | None = Field()  #: The source column; None means an optional field has no column.
    confidence: float = Field(ge=0.0, le=1.0)  #: 0.9 or more: the evidence agrees; below the review threshold: needs a human.
    rationale: str = Field()  #: The evidence behind the choice: name tier, parse rate, sample values.
    # fmt: on


class MappingIssue(BaseModel):
    """
    One point the agent, or plan validation, could not settle.
    """

    # fmt: off
    field_name: str | None = Field()  #: The field concerned, or None when the issue spans fields.
    kind: IssueKind = Field()  #: Category of the problem.
    candidates: list[str] = Field(default_factory=list)  #: Source columns involved.
    message: str = Field()  #: Why it could not be decided.
    suggestion: str = Field(default="")  #: What the data provider should change.
    # fmt: on


class MappingPlan(BaseModel):
    """
    Decided mappings plus open issues. Only a plan without issues is executed.
    """

    # fmt: off
    mappings: list[ColumnMapping] = Field(default_factory=list)  #: Decided mappings, kept even when there are issues.
    issues: list[MappingIssue] = Field(default_factory=list)  #: Open issues; empty means the plan can be executed.
    # fmt: on

    @property
    def is_resolved(self) -> bool:
        """
        True when there are no issues.
        """
        return not self.issues

    def get_mapping(self, field_name: str) -> ColumnMapping | None:
        """
        The mapping of one field, or None.
        """
        for mapping in self.mappings:
            if mapping.field_name == field_name:
                return mapping
        return None


class ValidationConfig(BaseModel):
    """
    Global settings of plan validation.
    """

    # fmt: off
    review_threshold: float = Field(default=0.7, ge=0.0, le=1.0)  #: A mapping below this confidence needs review; FieldSpec.review_threshold overrides it.
    # fmt: on


def _check_structure(
    plan: MappingPlan,
    field_names: list[str],
    columns: list[str],
) -> list[MappingIssue]:
    issues: list[MappingIssue] = []
    known = set(field_names)
    for mapping in plan.mappings:
        if mapping.field_name not in known:
            issues.append(
                MappingIssue(
                    field_name=None,
                    kind="invalid_plan",
                    message=f"mapping for unknown field {mapping.field_name!r}",
                )
            )
        if mapping.source_column is not None and mapping.source_column not in columns:
            issues.append(
                MappingIssue(
                    field_name=mapping.field_name,
                    kind="invalid_plan",
                    candidates=[mapping.source_column],
                    message=f"source column {mapping.source_column!r} does not exist",
                )
            )
    for issue in plan.issues:
        if issue.field_name is not None and issue.field_name not in known:
            issues.append(
                MappingIssue(
                    field_name=None,
                    kind="invalid_plan",
                    message=f"issue for unknown field {issue.field_name!r}",
                )
            )
    mapping_counts = Counter(mapping.field_name for mapping in plan.mappings)
    issue_fields = {issue.field_name for issue in plan.issues}
    for field_name in field_names:
        if mapping_counts[field_name] > 1:
            issues.append(
                MappingIssue(
                    field_name=field_name,
                    kind="invalid_plan",
                    message=f"{field_name} is mapped {mapping_counts[field_name]} times",
                )
            )
        if mapping_counts[field_name] == 0 and field_name not in issue_fields:
            issues.append(
                MappingIssue(
                    field_name=field_name,
                    kind="invalid_plan",
                    message=f"{field_name} is neither mapped nor reported as an issue",
                )
            )
    return issues


def _check_reused_columns(plan: MappingPlan) -> list[MappingIssue]:
    issues: list[MappingIssue] = []
    users: dict[str, list[str]] = {}
    for mapping in plan.mappings:
        if mapping.source_column is not None:
            users.setdefault(mapping.source_column, []).append(mapping.field_name)
    for column, field_names in users.items():
        if len(field_names) > 1:
            issues.append(
                MappingIssue(
                    field_name=None,
                    kind="ambiguous",
                    candidates=[column],
                    message=f"source column {column!r} is used by {', '.join(field_names)}; a column can feed only one field",
                )
            )
    return issues


def _check_identifier(
    plan: MappingPlan,
    field_def_enum: type[enum.Enum],
    raw_table: RawTable,
) -> list[MappingIssue]:
    for spec in iter_field_specs(field_def_enum):
        if not spec.is_identifier or spec.on_duplicate != Policy.ERROR:
            continue
        mapping = plan.get_mapping(spec.field_name)
        if mapping is None or mapping.source_column not in raw_table.columns:
            return []
        values = []
        for raw in raw_table.df[mapping.source_column].to_list():
            if not spec.parser.parse(raw).is_null:
                values.append(raw.strip())
        duplicates = [value for value, count in Counter(values).items() if count > 1]
        if not duplicates:
            return []
        examples = ", ".join(duplicates[:MAX_DUPLICATE_EXAMPLES])
        return [
            MappingIssue(
                field_name=spec.field_name,
                kind="duplicate_identifier",
                candidates=[mapping.source_column],
                message=f"{len(duplicates)} {spec.field_name} values appear more than once: {examples}",
                suggestion=f"make every {mapping.source_column!r} value unique, or remove duplicate rows",
            )
        ]
    return []


def validate_plan(
    plan: MappingPlan,
    field_def_enum: type[enum.Enum],
    raw_table: RawTable,
    config: ValidationConfig | None = None,
) -> MappingPlan:
    """
    Check a plan and return a copy with an issue added for every problem.
    Mappings are never changed. A problem the agent already reported, with the
    same field and kind, is not reported again.
    """
    if config is None:
        config = ValidationConfig()
    specs = {spec.field_name: spec for spec in iter_field_specs(field_def_enum)}
    new_issues = _check_structure(plan, list(specs), raw_table.columns)
    new_issues.extend(_check_reused_columns(plan))
    for mapping in plan.mappings:
        spec = specs.get(mapping.field_name)
        if spec is None:
            continue
        if spec.required and mapping.source_column is None:
            new_issues.append(
                MappingIssue(
                    field_name=spec.field_name,
                    kind="no_candidate",
                    message=f"required field {spec.field_name} has no source column",
                    suggestion=f"add a column for {spec.display_name}",
                )
            )
        threshold = config.review_threshold
        if spec.review_threshold is not None:
            threshold = spec.review_threshold
        if mapping.source_column is not None and mapping.confidence < threshold:
            new_issues.append(
                MappingIssue(
                    field_name=spec.field_name,
                    kind="ambiguous",
                    candidates=[mapping.source_column],
                    message=(
                        f"confidence {mapping.confidence:.2f} of {spec.field_name} <- {mapping.source_column!r} "
                        f"is below the review threshold {threshold:.2f}: {mapping.rationale}"
                    ),
                    suggestion=f"confirm which column holds {spec.display_name}, or rename it to {spec.display_name!r}",
                )
            )
    new_issues.extend(_check_identifier(plan, field_def_enum, raw_table))
    issues = list(plan.issues)
    reported = {(issue.field_name, issue.kind) for issue in plan.issues}
    for issue in new_issues:
        if issue.field_name is not None and (issue.field_name, issue.kind) in reported:
            continue
        issues.append(issue)
    return MappingPlan(mappings=list(plan.mappings), issues=issues)
