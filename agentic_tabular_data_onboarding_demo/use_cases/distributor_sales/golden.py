# -*- coding: utf-8 -*-

"""
Golden answers of the mock files: what a correct onboarding of each file looks
like. Used as test expectations and as the evaluation set.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel
from pydantic import Field

from ...core.m06_mapping_plan import IssueKind
from ...core.m06_mapping_plan import ColumnMapping
from ...core.m06_mapping_plan import MappingIssue
from ...core.m06_mapping_plan import MappingPlan
from ...core.m07_executor import Status
from ...paths import path_enum

#: Confidence given to every mapping of a golden plan.
GOLDEN_CONFIDENCE = 0.95


class GoldenCase(BaseModel):
    """
    The expected outcome of onboarding one mock file.
    """

    # fmt: off
    filename: str = Field()  #: File name under the use case data folder.
    sources: dict[str, str | None] = Field()  #: Field to expected source column, for every field the agent should resolve; None means an optional field with no column.
    issue_fields: dict[str, list[str]] = Field(default_factory=dict)  #: Field the agent should not resolve, to the candidate columns it should name.
    issue_kinds: dict[str, IssueKind] = Field(default_factory=dict)  #: Issue kind per issue field; default ambiguous when columns are named, else no_candidate.
    expected_status: Status = Field()  #: Final status of a correct run.
    expected_issue_kinds: list[str] = Field(default_factory=list)  #: Sorted issue kinds after plan validation.
    expected_quarantine: int = Field(default=0)  #: Quarantined rows after execution.
    expected_warnings: int = Field(default=0)  #: Warning findings after execution.
    expected_infos: int = Field(default=0)  #: Info findings after execution.
    # fmt: on

    @property
    def path(self) -> Path:
        """
        Absolute path of the mock file.
        """
        return path_enum.dir_distributor_sales_data / self.filename

    def plan(self) -> MappingPlan:
        """
        The plan a correct agent returns: every field in :attr:`sources` mapped,
        every field in :attr:`issue_fields` reported as ambiguous, or as having
        no candidate when no column is named.
        """
        mappings = [
            ColumnMapping(
                field_name=field_name,
                source_column=source,
                confidence=GOLDEN_CONFIDENCE,
                rationale="golden answer",
            )
            for field_name, source in self.sources.items()
        ]
        issues = []
        for field_name, columns in self.issue_fields.items():
            kind = "ambiguous"
            if not columns:
                kind = "no_candidate"
            kind = self.issue_kinds.get(field_name, kind)
            issues.append(
                MappingIssue(
                    field_name=field_name,
                    kind=kind,
                    candidates=columns,
                    message="golden answer",
                )
            )
        return MappingPlan(mappings=mappings, issues=issues)


#: Golden answers of the mock files, in file order.
GOLDEN_CASES: list[GoldenCase] = [
    GoldenCase(
        filename="01-clean.tsv",
        sources={
            "order_id": "order_id",
            "order_date": "order_date",
            "quantity": "quantity",
            "amount": "amount",
            "status": None,
        },
        expected_status="success",
    ),
    GoldenCase(
        filename="02-renamed.tsv",
        sources={
            "order_id": "Order No.",
            "order_date": "Txn Date",
            "quantity": "Qty",
            "amount": "Total ($)",
            "status": "State",
        },
        expected_status="success",
    ),
    GoldenCase(
        filename="03-dirty-values.tsv",
        sources={
            "order_id": "Order ID",
            "order_date": "Order Date",
            "quantity": "Quantity",
            "amount": "Amount",
            "status": "Status",
        },
        expected_status="partial",
        expected_quarantine=6,
        expected_warnings=4,
        expected_infos=1,
    ),
    GoldenCase(
        filename="04-ambiguous.tsv",
        sources={
            "order_id": "Ref",
            "quantity": "Units",
            "amount": "Amount",
            "status": "Status",
        },
        issue_fields={"order_date": ["Date 1", "Date 2"]},
        expected_status="needs_review",
        expected_issue_kinds=["ambiguous"],
    ),
    GoldenCase(
        filename="05-broken.tsv",
        sources={
            "order_id": "Order Number",
            "order_date": "Order Date",
            "amount": "Amount",
            "status": "Status",
        },
        issue_fields={"quantity": []},
        expected_status="needs_review",
        expected_issue_kinds=["duplicate_identifier", "no_candidate"],
    ),
    GoldenCase(
        filename="06-large-clean.tsv",
        sources={
            "order_id": "Order ID",
            "order_date": "Order Date",
            "quantity": "Qty",
            "amount": "Total",
            "status": "Status",
        },
        expected_status="success",
    ),
    GoldenCase(
        filename="07-large-sparse-errors.tsv",
        sources={
            "order_id": "Order ID",
            "order_date": "Order Date",
            "quantity": "Quantity",
            "amount": "Amount",
            "status": "Status",
        },
        expected_status="partial",
        expected_quarantine=4,
        expected_warnings=3,
        expected_infos=1,
    ),
    GoldenCase(
        filename="08-large-threshold-edge.tsv",
        sources={
            "order_id": "Order ID",
            "quantity": "Quantity",
            "amount": "Amount",
            "status": "Status",
        },
        issue_fields={"order_date": ["Order Date"]},
        issue_kinds={"order_date": "bad_values"},
        expected_status="needs_review",
        expected_issue_kinds=["bad_values"],
    ),
]


def get_golden_case(filename: str) -> GoldenCase:
    """
    The golden case of one mock file.

    :raises KeyError: if there is no such mock file.
    """
    for case in GOLDEN_CASES:
        if case.filename == filename:
            return case
    raise KeyError(filename)
