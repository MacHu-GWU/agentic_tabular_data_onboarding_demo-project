# Field Spec and Field Def Enum

Requirements are in `../01-requirements/04-target-schema.md`. The Field Spec is the only place in the whole design that holds business knowledge, and every later stage reads it. This page gives its data model, what each attribute means and who reads it, and the self-check rules.

## Data model

```python
class Policy(str, enum.Enum):
    ERROR = "error"
    DROP_ROW = "drop_row"
    SET_NULL = "set_null"
    KEEP_FIRST = "keep_first"
    WARN = "warn"

class FieldSpec(BaseModel):                     # frozen
    # identity
    field_name: str
    display_name: str
    description: str
    # value rules
    parser: AnyParser
    # presence and uniqueness
    required: bool
    is_nullable: bool = True
    is_distinct: bool = False
    is_identifier: bool = False
    # name hints
    candidate_columns: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    # failure policies
    on_parse_error: Policy = Policy.DROP_ROW
    on_null: Policy = Policy.DROP_ROW
    on_duplicate: Policy = Policy.ERROR
    # threshold overrides; None means the global default (resolved by RankingConfig / ValidationConfig)
    min_parse_rate: float | None = None
    fuzzy_threshold: float | None = None
    review_threshold: float | None = None

    def render_for_agent(self) -> str: ...
```

The five policy values match the five policies in `../01-requirements/04-target-schema.md` one to one: error `ERROR`, drop row `DROP_ROW`, set null `SET_NULL`, keep first `KEEP_FIRST`, warn `WARN`.

## Attributes

The "Read by" column: R = candidate ranking (`05`), A = Mapping Agent (`06`), V = plan validation (`07`), E = Executor (`08`).

| Attribute | Meaning | Read by |
| --- | --- | --- |
| `field_name` | The snake_case standard name: the column name in result tables, and the key that refers to the field in the Plan. Must equal the enum member name. Counts as a tier 1 name automatically | All |
| `display_name` | The name for people, used in reports. Counts as a tier 1 name automatically | R, A, report |
| `description` | Business meaning, rendered for the agent as is. It should say what the field is, which field it is easily confused with, and how to tell them apart. There is no separate playbook attribute | A |
| `parser` | The value parser and its business tolerance settings; it decides the target type. See `02-value-parser.md` | R, A, V, E |
| `required` | True: a matching column must be found in the source table, otherwise needs_review. False: the Plan may declare "no matching column", and the field is entirely null in the result tables | A, V |
| `is_nullable` | Once a column is found, whether its cells may be empty. Independent of `required`. When False, empty cells are handled by `on_null` | A, E |
| `is_distinct` | Non-null values must be unique; nulls never count as repeats. When True, repeated values are handled by `on_duplicate` | R, A, E |
| `is_identifier` | The primary key, exactly one per schema. Requires required, not nullable, and distinct, each written out explicitly rather than implied; the self-check enforces it. Used to locate rows, and its uniqueness is checked once more before execution | A, V, E |
| `candidate_columns` | Names that should equal a source column name exactly after normalization; a hit is tier 1. Only list spellings seen in real files beyond `field_name` and `display_name` | R, A |
| `keywords` | Words whose presence among a source column name's tokens makes it a suspect; a hit is tier 2. Each keyword is itself normalized into a token sequence | R, A |
| `on_parse_error` | What to do when a non-empty cell fails to parse | E |
| `on_null` | What to do when a non-nullable field meets an empty cell. Ignored for nullable fields | E |
| `on_duplicate` | What to do when a distinct field meets a repeated value. Ignored for non-distinct fields | V, E |
| `min_parse_rate` | The minimum share of non-null values that must parse for a source column to be a candidate for this field. Lower it for fields with many dirty values. Plan validation also refuses an agent's choice of a column below it | R, V |
| `fuzzy_threshold` | The minimum similarity for a tier 3 fuzzy match. Raise it for fields with very short names (such as `id`) | R |
| `review_threshold` | When the agent's confidence is below this, the mapping becomes an issue for a person. The more critical the field, the higher it should be | V |

`render_for_agent()` returns several lines with the `field_name`, `display_name`, `description`, `parser.describe()`, the presence and uniqueness constraints, and the name hints. It leaves out failure policies and thresholds: they affect execution, not the question "which column is this field".

## Field Def Enum

In code, a Target Schema is a Field Def Enum: each business defines one `enum.Enum` subclass whose member names equal the field names and whose member values are `FieldSpec`s. The order in which members are declared is the column order of the result tables and the order in which fields are shown to the agent. Every stage takes it as its first argument.

```python
class OrderFields(enum.Enum):
    order_id = FieldSpec(
        field_name="order_id",
        display_name="Order ID",
        description="Unique order number, e.g. ORD-000123.",
        parser=StrParser(regex=r"ORD-\d{6}"),
        required=True,
        is_nullable=False,
        is_distinct=True,
        is_identifier=True,
        candidate_columns=("order id", "order no", "order number"),
        keywords=("order",),
    )
```

## Self-check rules

A Field Def Enum must pass the self-check before use. If any rule fails, it raises and lists every violation at once:

- Every member name equals its `field_name`, and is snake_case.
- Exactly one field has `is_identifier=True`, and it has `required=True`, `is_nullable=False`, `is_distinct=True`.
- `on_null` is not `SET_NULL` or `KEEP_FIRST`.
- `on_parse_error` is not `KEEP_FIRST`. When it is `SET_NULL` or `WARN`, the field must be nullable (both policies put nulls into the Typed Table).
- `on_duplicate` is not `SET_NULL`.
- Each of the three thresholds, when not None, is between 0 and 1. Note that 0 is a valid override ("accept any parse rate"), not the same as "not set".
- No field's tier 1 names (`field_name`, `display_name`, `candidate_columns`), after normalization, may repeat another field's tier 1 names.

## Column name normalization

Name hints and source column names go through the same normalization, which candidate ranking reuses directly:

- Split camelCase, lowercase, and treat every non-alphanumeric character as a separator, giving a token list. Example: `"Order-ID "` -> `["order", "id"]`.
- Join the tokens to get the compact form. Example: `"orderid"`.
