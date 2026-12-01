# 候选列排序与 Mapping Context

完全确定性的一步: 为每个字段 x 从源列 Y 中找出候选列并排序, 为每个源列 y 生成画像和样本, 打包成 `MappingContext` 交给 agent.

```mermaid
flowchart LR
    pairs["每个 (x, y)"] --> ev[计算 Candidate Evidence]
    ev --> filter{"parse_rate 达标<br/>且 y 非全空?"}
    filter -->|否| drop[排除]
    filter -->|是| sort["按 (name_tier, name_score, parse_rate, distinct_rate) 排序"]
    sort --> top[每个 x 保留前 N 个]
    top --> ctx[MappingContext]
    prof[每个 y 的 Column Profile] --> ctx
```

## 证据

对每个 (x, y), 用 x 的 parser 解析 y 的每个值:

- `parse_rate`: 非空值中解析成功的占比. y 全空时为 0.
- `null_rate`: 空值占全部行的比例 (按 x 的 parser 的空值规则).
- `distinct_rate`: 非空值中 distinct 值的占比. 只在 x `is_distinct` 时计算, 否则为 None.
- `failed_examples`: 最多 5 个解析失败的原值, 去重.

## 名字等级

源列名和名字线索都按 `03-field-spec.md` 的规则归一化.

| `name_tier` | 条件 | `name_score` |
| --- | --- | --- |
| 1 | y 的 compact 等于某个 tier 1 名字 (`field_name`, `display_name`, `candidate_columns`) 的 compact | 1.0 |
| 2 | 某个 keyword 的 tokens 是 y 的 tokens 的连续子序列 | 1.0 |
| 3 | y 的 compact 与所有 tier 1 名字的 compact 的最高相似度 >= `fuzzy_threshold` | 该相似度 |
| 4 | 以上都不满足 | 0.0 |

keyword 按 token 匹配而不是子串, 避免 `id` 命中 `paid`. 相似度用标准库 `difflib.SequenceMatcher` 的 ratio.

## 过滤与排序

1. 排除 `parse_rate < min_parse_rate` 的 y, 以及全空的 y. 剩下的是 x 的候选集.
2. 按 `name_tier` 升序, `name_score` 降序, `parse_rate` 降序排序. 对 distinct 字段, 再按 `distinct_rate` 降序作为最后一级, 让唯一的列 (如主键) 在名字都对不上时排在前面. 仍相同时保持源列顺序.
3. 保留前 `max_candidates` 个. 候选集可以为空.

`StrParser` 字段几乎能解析所有列, 值证据区分度很低, 主要靠名字等级和 agent 判断.

## Column Profile

每个 y 只算一次, 与 x 无关 (同一列会出现在多个 x 的候选中, 通过列名引用):

- `null_count`: 按默认空值写法统计. `distinct_count`, `top_values`: 前 5 个非空值及频次.
- `samples`: 行数不超过 `sample_size` 时全取; 否则取 `sample_size` 行, 最多 2 个空值, 其余为非空值, 非空值不够时用空值补足. 随机种子由全局种子和列名决定, 保证可复现, 结果按行号排序.

## 数据模型

`min_parse_rate` 和 `fuzzy_threshold` 是全局默认值, 字段的 FieldSpec 上同名属性不为 None 时以字段的为准. 用到它们的每个地方 (排序, 探索工具, Plan 校验, 问题证据) 都通过 `RankingConfig` 取某个字段的有效值, 不各自判断. 其余参数只有全局值.

```python
class RankingConfig(BaseModel):
    min_parse_rate: float = 0.8            # 可被 FieldSpec 覆盖
    fuzzy_threshold: float = 0.75          # 可被 FieldSpec 覆盖
    max_candidates: int = 5
    sample_size: int = 20
    random_seed: int = 42

    def min_parse_rate_for(self, spec: FieldSpec) -> float: ...   # 字段覆盖值优先
    def fuzzy_threshold_for(self, spec: FieldSpec) -> float: ...

class CandidateEvidence(BaseModel):
    column: str
    name_tier: int
    name_score: float
    parse_rate: float
    null_rate: float
    distinct_rate: float | None
    failed_examples: list[str]

class FieldContext(BaseModel):
    field_name: str
    candidates: list[CandidateEvidence]    # 已排序, 可能为空

class ColumnProfile(BaseModel):
    column: str
    null_count: int
    distinct_count: int
    top_values: list[tuple[str, int]]
    samples: list[str | None]

class MappingContext(BaseModel):
    n_rows: int
    fields: list[FieldContext]             # 顺序同 Field Def Enum
    columns: list[ColumnProfile]           # 全部源列, 不只是候选列
```

## 列比较

把两个源列用同一个字段的 parser 解析后逐行比较. agent 的工具 (`06`) 和问题证据 (`07`) 都用它; 放在这里, 是因为它和 Candidate Evidence 一样是对源列的确定性度量.

```python
class ColumnComparison(BaseModel):
    column_a: str
    column_b: str
    field_name: str
    value_kind: str            # parser 的 kind; int, float, date, datetime 有大小顺序
    compared_rows: int         # 两边都解析成功且非空的行
    not_comparable: int
    counts: dict[str, int]     # 有序: a_less_than_b, a_equal_b, a_greater_than_b; 无序: a_equal_b, a_differs_from_b
    examples: dict[str, list[ComparisonExample]]   # 每种结果最多 3 行 (row_no, a, b)

    def summary(self) -> str: ...  # 给人看的一句话, 日期说 earlier / later, 数字说 smaller / larger
```

## 字段说明的写法

`MappingContext` 这棵 model 树 (以及 `ColumnComparison` 和 `SqlResult`) 会被 agent 读到, 所以每个字段用 `Field(description=...)` 写给 agent 看的说明, class docstring 写整体说明. 系统提示词里 "What you receive" 一节由这些说明自动生成 (`06`), 代码和提示词不会说两套话. 说明里的数量要么来自常量 (如 "up to five" 对应最多 5 个失败样例), 要么不写死 (样本个数由 `sample_size` 决定, 说明里不写具体数字).
