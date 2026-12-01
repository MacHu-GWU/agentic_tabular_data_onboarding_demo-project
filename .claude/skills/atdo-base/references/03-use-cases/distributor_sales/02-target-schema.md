# Target Schema and Config

5 fields, covering exactly 5 kinds of parser: str, date, int, float, enum. The code holds the full declaration (`OrderFields` in `use_cases/distributor_sales/schema.py`, `ONBOARDING_CONFIG` in `config.py`); this page only says what each field tests and why it is designed that way. What each attribute means is in `../../02-implementation-design/03-field-spec.md`.

## Fields at a glance

| Field | parser | required | nullable | distinct | identifier | What it tests |
| --- | --- | --- | --- | --- | --- | --- |
| `order_id` | str | yes | no | yes | yes | Primary key, repeats, confusion with customer_id |
| `order_date` | date | yes | no | no | no | Several date formats, confusion with ship_date |
| `quantity` | int | yes | no | no | no | Thousands separators, `12.0`, null spellings |
| `amount` | float | yes | no | no | no | Currency symbols, confusion with unit_price / amount including tax |
| `status` | enum | no | yes | no | no | Normalizing spellings, unknown values, an optional field |

Attributes not mentioned keep their defaults: parse failures and empty non-nullable cells quarantine the row, repeats raise an error, and every threshold uses the global default.

## Design intent

- `order_id` uses a `StrParser` without a regex, because every distributor has its own format. Its value evidence discriminates the least, so it depends on name hints, distinct rate, and the agent's judgment. Its name hints include common spellings such as `order no`, `order #`, `so number`, and the keywords `order` and `invoice`.
- The format order of `order_date` is the ruling on ambiguities like `03/04/2026`: `%m/%d/%Y` is tried first, `%d/%m/%Y` is not supported, and neither are `2026.10.05` and `05.10.2026`. The description only says it is not the ship date; "never later than the ship date" is a fact across fields, kept in the `cross_field_notes` of `ONBOARDING_CONFIG`.
- `quantity` is an integer that accepts thousands separators and rejects `12.0`: better to quarantine than to truncate silently.
- `amount` accepts `$` and `USD` and rejects the European `1.050,00`. It overrides `review_threshold` (0.85) to show per-field thresholds: the rebate is computed from the amount, so its mapping needs more confidence.
- `status` is the only optional field, there to show "no matching column" and the set-null policy: an unrecognized status becomes null and the rebate team checks it by hand. Distributors often write status in natural language, so besides `value_map` (spellings of the whole value, such as `done`, `void`), a `keyword_map` (keywords in phrases, in English and Chinese) recognizes phrases. A phrase that hits two statuses at once is unrecognized; the parser does not guess.
