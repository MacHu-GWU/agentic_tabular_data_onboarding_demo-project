# Value Parser

A value parser turns one raw string into a value of the target type, or says why it cannot. Unlike an ordinary type cast, it carries the dirty values the business is willing to tolerate. That is why every parser is a configurable Pydantic model whose configuration is itself data: it can be serialized, and it can be rendered into one sentence for the agent.

## Data model

```python
class ParseResult(BaseModel):
    ok: bool
    value: T.Any = None          # the parsed value; its type depends on the parser
    is_null: bool = False        # the raw cell was recognized as null
    error: str | None = None     # why parsing failed, for the agent and for people

class BaseParser(BaseModel):     # frozen
    kind: str                    # discriminator: "str" | "int" | "float" | "bool" | "date" | "datetime" | "enum"
    null_tokens: tuple[str, ...] = ("", "n/a", "na", "null", "none", "-")

    def parse(self, raw: str | None) -> ParseResult: ...
    def describe(self) -> str: ...
    def dtype(self) -> pl.DataType: ...                    # column type in the Typed Table
    def to_canonical(self, value: T.Any) -> str | None: ...    # Typed -> Normalized
    def from_canonical(self, text: str | None) -> T.Any: ...   # Normalized -> Typed

class StrParser(BaseParser):
    regex: str | None = None                 # optional format constraint, must match the whole value

class IntParser(BaseParser):
    allow_thousands_sep: bool = True

class FloatParser(BaseParser):
    allow_thousands_sep: bool = True
    currency_symbols: tuple[str, ...] = ("$",)
    allow_percent: bool = False

class BoolParser(BaseParser):
    true_tokens: tuple[str, ...] = ("true", "yes", "y", "1")
    false_tokens: tuple[str, ...] = ("false", "no", "n", "0")   # must not overlap true_tokens

class DateParser(BaseParser):
    formats: tuple[str, ...]                 # strptime formats, tried in order

class DatetimeParser(BaseParser):
    formats: tuple[str, ...]
    timezone: str | None = None              # values without a timezone are read in this one

class EnumParser(BaseParser):
    values: tuple[str, ...]                  # the standard values
    value_map: dict[str, str] = {}           # whole normalized raw value -> standard value
    keyword_map: dict[str, str] = {}         # keyword found in the raw value -> standard value, for natural-language spellings

AnyParser = StrParser | IntParser | ... | EnumParser   # union discriminated by kind
```

## Behavior

- **Never raises.** Any input returns a `ParseResult`.
- **Null first.** Strip surrounding whitespace first. If the result is empty, or matches one of `null_tokens` ignoring case, return `ok=True, is_null=True, value=None`. Whether null is allowed is for the Field Spec to decide.
- **Tolerate only what the configuration allows.** For example, `IntParser` accepts `1,234` only when `allow_thousands_sep` is set; `FloatParser` strips only the configured currency symbols; `IntParser` treats `12.0` as a failure rather than truncating it silently.
- **Booleans and enums ignore case and surrounding whitespace.** `EnumParser` tries these in order and stops at the first hit:
    1. The whole raw value is in `value_map`.
    2. The whole raw value is a standard value.
    3. Keyword match: collect every `keyword_map` keyword found in the raw value. If they all point to exactly one standard value, it succeeds. If none is found, or they point to two or more standard values (such as "shipped, then returned"), it fails, and the error says why and lists the accepted values. An ASCII keyword matches as a contiguous run of tokens; a keyword with non-ASCII characters (such as Chinese) matches as a substring.
    - Known limit: keyword matching does not understand negation, so "not shipped yet" hits shipped. If such spellings really occur, the schema author overrides them in `value_map`.
- **Date formats are tried in order**, and the first that succeeds wins. The order is the schema author's ruling on ambiguity.
- **Pure.** Reads no global state and does not depend on the current time.
- **Canonical strings.** These make up the Normalized Table (`../01-requirements/05-data-lifecycle.md`). Each kind has exactly one canonical format, independent of the parser's tolerance settings, and `from_canonical(to_canonical(v)) == v` holds for every valid value. None maps to None both ways.

| kind | Typed Table column type | Canonical string |
| --- | --- | --- |
| str | `pl.String` | The raw value with surrounding whitespace stripped |
| int | `pl.Int64` | Decimal, no thousands separator, such as `1200` |
| float | `pl.Float64` | Python `repr(float)`, such as `1234.5` |
| bool | `pl.Boolean` | `true` / `false` |
| date | `pl.Date` | `YYYY-MM-DD` |
| datetime | `pl.Datetime` | ISO 8601, such as `2026-10-05T14:30:00`, with an offset when there is a timezone |
| enum | `pl.Enum(values)` | The standard value |

- `describe()` returns one sentence, such as "date, formats tried in order: %Y-%m-%d, %m/%d/%Y".
