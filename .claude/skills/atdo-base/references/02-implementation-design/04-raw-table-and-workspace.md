# Raw Table and Workspace

## Raw Table

Read the source file as is into a Polars DataFrame of strings, with no type inference.

- Supports CSV, TSV, and Excel (the first sheet). The format comes from the file extension (`.csv`; `.tsv`, `.tab`; `.xlsx`, `.xlsm`, `.xls`) or can be given explicitly.
- Every column is a string column. Excel cells that carry their own type are turned into strings.
- The first row is the header, by convention.
- Only three lossless changes are made: column names are stripped of surrounding whitespace; a blank column name is named by position, `column_<position>`; a repeated column name gets a `__2`, `__3` suffix and is recorded in `renamed_columns` (execution turns each into an info-level Finding).
- A `_row_no` column is added at the front: the data row number in the source file, where the row right after the header is 1. It exists only for traceability: it is not mapped and is not in the Workspace's column list.

```python
class RawTable(BaseModel):
    source_path: str
    df: pl.DataFrame            # _row_no + all-string columns
    columns: list[str]          # source column names, without _row_no
    renamed_columns: dict[str, str]  # new name -> original name, only for renamed duplicates
```

## Workspace

Load the Raw Table into an in-memory SQLite database so the agent can explore it with SQL.

- The table is always named `raw`. Its columns have the source column names, all TEXT, plus `_row_no` INTEGER.
- After loading, `PRAGMA query_only = ON` is set and a read-only authorizer is installed (it allows only SELECT, reading columns, calling functions, and recursive CTEs), so even a PRAGMA that tries to turn query_only off fails.
- Results are truncated to `limit` rows (default 50, at most 200), and say whether they were truncated.
- A failing query returns the error message instead of raising, so the agent can fix its SQL.

```python
class SqlResult(BaseModel):    # the agent reads it, so its fields use Field(description=...)
    columns: list[str]
    rows: list[list[str | int | float | None]]
    truncated: bool
    error: str | None = None
```

Why SQLite rather than handing the DataFrame to the agent: SQL is the data exploration language LLMs know best, so one read-only SQL tool covers a great many ad-hoc questions; and SQLite is in the standard library, with no extra dependency.
