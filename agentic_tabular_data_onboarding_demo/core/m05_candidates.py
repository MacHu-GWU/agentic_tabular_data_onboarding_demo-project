# -*- coding: utf-8 -*-

"""
Candidate ranking: a fully deterministic step that, for every target field,
finds and ranks the source columns that could hold it, profiles every source
column, and packs both into a :class:`MappingContext` for the agent.
"""

from __future__ import annotations

import enum
import random
import difflib
from collections import Counter

from pydantic import BaseModel
from pydantic import Field

from .m01_parsers import DEFAULT_NULL_TOKENS
from .m02_field_spec import FieldSpec
from .m02_field_spec import tokenize_name
from .m02_field_spec import compact_name
from .m02_field_spec import iter_field_specs
from .m03_read_table import RawTable

#: Number of failed raw values kept as examples in the evidence.
MAX_FAILED_EXAMPLES = 5
#: Number of most frequent values kept in a column profile.
MAX_TOP_VALUES = 5
#: Most null values mixed into a column's samples when it has enough non-null ones.
MAX_NULL_SAMPLES = 2


class RankingConfig(BaseModel):
    """
    Global settings of candidate ranking. ``min_parse_rate`` and
    ``fuzzy_threshold`` are defaults that a :class:`FieldSpec` may override.
    """

    # fmt: off
    min_parse_rate: float = Field(default=0.8, ge=0.0, le=1.0)  #: A column parsing less of its non-null values is not a candidate.
    fuzzy_threshold: float = Field(default=0.75, ge=0.0, le=1.0)  #: Lowest name similarity for tier 3.
    max_candidates: int = Field(default=5, ge=1)  #: Candidates kept per field.
    sample_size: int = Field(default=20, ge=1)  #: Sample values kept per column.
    random_seed: int = Field(default=42)  #: Seed of the sampling, for reproducible samples.
    # fmt: on


class CandidateEvidence(BaseModel):
    """
    Quantified evidence that one source column holds one target field.
    """

    # fmt: off
    column: str = Field()  #: The source column.
    name_tier: int = Field()  #: 1 exact name, 2 keyword, 3 fuzzy name, 4 no name match.
    name_score: float = Field()  #: Score within the tier: 1.0 for tiers 1 and 2, the similarity for tier 3, 0.0 for tier 4.
    parse_rate: float = Field()  #: Share of non-null values the field's parser accepts; 0 when the column is all null.
    null_rate: float = Field()  #: Share of all rows that are null by the field's parser.
    distinct_rate: float | None = Field(default=None)  #: Share of distinct non-null values; only for distinct fields.
    failed_examples: list[str] = Field(default_factory=list)  #: Up to five distinct raw values that failed to parse.
    # fmt: on


class FieldContext(BaseModel):
    """
    One target field and its ranked candidate columns.
    """

    # fmt: off
    field_name: str = Field()  #: The target field.
    spec: str = Field()  #: The field rendered for the agent.
    candidates: list[CandidateEvidence] = Field(default_factory=list)  #: Best first; may be empty.
    # fmt: on


class ColumnProfile(BaseModel):
    """
    Statistics and sample values of one source column, independent of any field.
    """

    # fmt: off
    column: str = Field()  #: The source column.
    null_count: int = Field()  #: Cells that are empty or a default null token.
    distinct_count: int = Field()  #: Distinct non-null values, after stripping.
    top_values: list[tuple[str, int]] = Field(default_factory=list)  #: Most frequent non-null values and their counts.
    samples: list[str | None] = Field(default_factory=list)  #: Raw values of sampled rows, in row order.
    # fmt: on


class MappingContext(BaseModel):
    """
    Everything the agent gets about the source file before it starts exploring.
    """

    # fmt: off
    n_rows: int = Field()  #: Data rows in the source file.
    fields: list[FieldContext] = Field(default_factory=list)  #: In Target Schema order.
    columns: list[ColumnProfile] = Field(default_factory=list)  #: Every source column, not only candidates.
    # fmt: on


def _contains_token_run(tokens: list[str], run: list[str]) -> bool:
    if not run:
        return False
    size = len(run)
    for start in range(len(tokens) - size + 1):
        if tokens[start : start + size] == run:
            return True
    return False


def match_name(
    spec: FieldSpec, column: str, fuzzy_threshold: float
) -> tuple[int, float]:
    """
    The name tier and name score of a source column for a field.
    """
    column_compact = compact_name(column)
    tier1_compacts = [compact_name(name) for name in spec.tier1_names()]
    if column_compact and column_compact in tier1_compacts:
        return 1, 1.0
    column_tokens = tokenize_name(column)
    for keyword in spec.keywords:
        if _contains_token_run(column_tokens, tokenize_name(keyword)):
            return 2, 1.0
    best = 0.0
    for name_compact in tier1_compacts:
        ratio = difflib.SequenceMatcher(None, column_compact, name_compact).ratio()
        best = max(best, ratio)
    if best >= fuzzy_threshold:
        return 3, best
    return 4, 0.0


def compute_evidence(
    spec: FieldSpec,
    raw_table: RawTable,
    column: str,
    fuzzy_threshold: float,
) -> CandidateEvidence:
    """
    Parse every value of a source column with the field's parser and measure the result.
    """
    values = raw_table.df[column].to_list()
    non_null_count = 0
    ok_count = 0
    null_count = 0
    failed: list[str] = []
    distinct_values: set[str] = set()
    for raw in values:
        result = spec.parser.parse(raw)
        if result.is_null:
            null_count += 1
            continue
        non_null_count += 1
        distinct_values.add(raw.strip())
        if result.ok:
            ok_count += 1
        elif len(failed) < MAX_FAILED_EXAMPLES and raw not in failed:
            failed.append(raw)
    parse_rate = 0.0
    if non_null_count:
        parse_rate = ok_count / non_null_count
    null_rate = 0.0
    if values:
        null_rate = null_count / len(values)
    distinct_rate = None
    if spec.is_distinct and non_null_count:
        distinct_rate = len(distinct_values) / non_null_count
    name_tier, name_score = match_name(spec, column, fuzzy_threshold)
    return CandidateEvidence(
        column=column,
        name_tier=name_tier,
        name_score=name_score,
        parse_rate=parse_rate,
        null_rate=null_rate,
        distinct_rate=distinct_rate,
        failed_examples=failed,
    )


def _sort_key(evidence: CandidateEvidence) -> tuple[int, float, float, float]:
    distinct_rate = evidence.distinct_rate or 0.0
    return (
        evidence.name_tier,
        -evidence.name_score,
        -evidence.parse_rate,
        -distinct_rate,
    )


def rank_candidates(
    spec: FieldSpec,
    raw_table: RawTable,
    config: RankingConfig,
) -> list[CandidateEvidence]:
    """
    The candidate columns of one field, best first.

    A column is dropped when it is all null or its parse rate is below the
    field's ``min_parse_rate``. The rest are sorted by name tier, name score,
    parse rate, and, for distinct fields, distinct rate; ties keep source order.
    """
    min_parse_rate = config.min_parse_rate
    if spec.min_parse_rate is not None:
        min_parse_rate = spec.min_parse_rate
    fuzzy_threshold = config.fuzzy_threshold
    if spec.fuzzy_threshold is not None:
        fuzzy_threshold = spec.fuzzy_threshold
    candidates: list[CandidateEvidence] = []
    for column in raw_table.columns:
        evidence = compute_evidence(spec, raw_table, column, fuzzy_threshold)
        if evidence.null_rate == 1.0 or evidence.parse_rate < min_parse_rate:
            continue
        candidates.append(evidence)
    candidates.sort(key=_sort_key)
    return candidates[: config.max_candidates]


def _is_default_null(raw: str | None) -> bool:
    if raw is None:
        return True
    return raw.strip().lower() in DEFAULT_NULL_TOKENS


def profile_column(
    raw_table: RawTable,
    column: str,
    config: RankingConfig,
) -> ColumnProfile:
    """
    Profile one source column with the default null tokens.

    Samples: every row when the table has at most ``sample_size`` rows;
    otherwise mostly non-null rows plus up to two null ones, drawn with a seed
    derived from ``random_seed`` and the column name, returned in row order.
    """
    values = raw_table.df[column].to_list()
    null_indexes = [i for i, raw in enumerate(values) if _is_default_null(raw)]
    non_null_indexes = [i for i, raw in enumerate(values) if not _is_default_null(raw)]
    counter = Counter(values[i].strip() for i in non_null_indexes)
    if len(values) <= config.sample_size:
        chosen = list(range(len(values)))
    else:
        rng = random.Random(f"{config.random_seed}:{column}")
        n_null = min(MAX_NULL_SAMPLES, len(null_indexes))
        n_non_null = min(config.sample_size - n_null, len(non_null_indexes))
        n_null = config.sample_size - n_non_null
        chosen = rng.sample(non_null_indexes, n_non_null) + rng.sample(
            null_indexes, n_null
        )
        chosen.sort()
    return ColumnProfile(
        column=column,
        null_count=len(null_indexes),
        distinct_count=len(counter),
        top_values=counter.most_common(MAX_TOP_VALUES),
        samples=[values[i] for i in chosen],
    )


def build_mapping_context(
    raw_table: RawTable,
    field_def_enum: type[enum.Enum],
    config: RankingConfig | None = None,
) -> MappingContext:
    """
    Rank the candidates of every field and profile every source column.
    """
    if config is None:
        config = RankingConfig()
    fields = [
        FieldContext(
            field_name=spec.field_name,
            spec=spec.render_for_agent(),
            candidates=rank_candidates(spec, raw_table, config),
        )
        for spec in iter_field_specs(field_def_enum)
    ]
    columns = [
        profile_column(raw_table, column, config) for column in raw_table.columns
    ]
    return MappingContext(n_rows=raw_table.n_rows, fields=fields, columns=columns)
