# Raw Table 与 Workspace

## Raw Table

把源文件原样读成全字符串的 Polars DataFrame, 不做任何类型推断.

- 支持 CSV, TSV, Excel (第一个 sheet). 按文件扩展名区分 (`.csv`; `.tsv`, `.tab`; `.xlsx`, `.xlsm`, `.xls`), 也可显式指定.
- 所有列类型都是字符串. Excel 中本身带类型的单元格转成字符串.
- 约定第一行是表头.
- 只做三件无损的事: 列名去首尾空白; 空列名按位置命名为 `column_<序号>`; 列名重复时加 `__2`, `__3` 后缀, 并记录在 `renamed_columns` 中 (执行阶段会把它转成 info 级 Finding).
- 在最前面加一列 `_row_no`: 源文件中的数据行号, 表头下一行为 1. 它只用于溯源, 不参与映射, 不进 Workspace 的列清单.

```python
class RawTable(BaseModel):
    source_path: str
    df: pl.DataFrame            # _row_no + 全字符串列
    columns: list[str]          # 源列名, 不含 _row_no
    renamed_columns: dict[str, str]  # 新列名 -> 原列名, 仅重复列名被改过的
```

## Workspace

把 Raw Table 装进一个内存 SQLite 库, 供 agent 用 SQL 探索.

- 表名固定为 `raw`, 列名与源列名相同, 全部 TEXT, 加 `_row_no` INTEGER.
- 装载后开启 `PRAGMA query_only = ON`, 并装一个只允许读的 authorizer (只放行 SELECT, 读列, 调函数, 递归 CTE), 所以连关掉 query_only 的 PRAGMA 也会失败.
- 查询结果自动截断到 `limit` 行 (默认 50, 上限 200), 并告知是否截断.
- 查询出错时返回错误信息, 不抛异常, 让 agent 自己修正 SQL.

```python
class SqlResult(BaseModel):    # agent 会读到它, 字段用 Field(description=...)
    columns: list[str]
    rows: list[list[str | int | float | None]]
    truncated: bool
    error: str | None = None
```

用 SQLite 而不是直接把 DataFrame 交给 agent: SQL 是 LLM 最熟练的数据探索语言, 一个只读 SQL 工具就能覆盖大量临时探索需求; SQLite 在标准库里, 零依赖.
