# Field Spec 与 Field Def Enum

需求见 `../01-requirements/04-target-schema.md`. Field Spec 是整个方案里唯一存放业务知识的地方, 下游每个阶段都读它. 这里给出数据模型, 每个属性的含义和使用方, 以及自检规则.

## 数据模型

```python
class Policy(str, enum.Enum):
    ERROR = "error"
    DROP_ROW = "drop_row"
    SET_NULL = "set_null"
    KEEP_FIRST = "keep_first"
    WARN = "warn"

class FieldSpec(BaseModel):                     # frozen
    # 身份
    field_name: str
    display_name: str
    description: str
    # 值规则
    parser: AnyParser
    # 存在性与唯一性
    required: bool
    is_nullable: bool = True
    is_distinct: bool = False
    is_identifier: bool = False
    # 名字线索
    candidate_columns: tuple[str, ...] = ()
    keywords: tuple[str, ...] = ()
    # 失败策略
    on_parse_error: Policy = Policy.DROP_ROW
    on_null: Policy = Policy.DROP_ROW
    on_duplicate: Policy = Policy.ERROR
    # 阈值覆盖, None 表示用全局默认值 (由 RankingConfig / ValidationConfig 解析)
    min_parse_rate: float | None = None
    fuzzy_threshold: float | None = None
    review_threshold: float | None = None

    def render_for_agent(self) -> str: ...
```

失败策略的五个值与 `../01-requirements/04-target-schema.md` 中的五种策略一一对应: 报错 `ERROR`, 隔离整行 `DROP_ROW`, 置空 `SET_NULL`, 保留第一条 `KEEP_FIRST`, 只警告 `WARN`.

## 属性说明

"使用方" 一列: R = 候选列排序 (`05`), A = Mapping Agent (`06`), V = Plan 校验 (`07`), E = Executor (`08`).

| 属性 | 含义 | 使用方 |
| --- | --- | --- |
| `field_name` | snake_case 标准名, 结果表的列名, 也是 Plan 中引用字段的 key. 必须等于 Enum 成员名. 自动算作一个 tier 1 名字 | 全部 |
| `display_name` | 给人看的名字, 用于报告. 自动算作一个 tier 1 名字 | R, A, 报告 |
| `description` | 业务含义, 原样渲染给 agent. 应写清楚这个字段是什么, 容易和哪个字段混淆, 如何区分. 不另设 playbook 属性 | A |
| `parser` | 值解析器及其业务容忍配置, 决定目标类型. 见 `02-value-parser.md` | R, A, V, E |
| `required` | True: 必须在源表中找到对应列, 找不到则 needs_review. False: 允许 Plan 声明 "无对应列", 结果表中整列为 null | A, V |
| `is_nullable` | 找到对应列之后, 单元格能否为空. 与 `required` 独立. False 时空值按 `on_null` 处理 | A, E |
| `is_distinct` | 非空值必须唯一. 空值之间不算重复. True 时重复值按 `on_duplicate` 处理 | R, A, E |
| `is_identifier` | 主键, 每个 schema 恰好一个. 要求 required, 非 nullable, distinct 三者都显式写对, 不自动推出, 由自检保证. 用于定位行, 且执行前额外检查一次唯一性 | A, V, E |
| `candidate_columns` | 归一化后应与源列名完全相等的名字, 命中即 tier 1. 只需列出 `field_name` 和 `display_name` 之外, 真实文件中见过的写法 | R, A |
| `keywords` | 源列名的 token 中出现即疑似, 命中即 tier 2. 每个 keyword 本身也会被归一化成 token 序列 | R, A |
| `on_parse_error` | 单元格非空但解析失败时的处理 | E |
| `on_null` | 非 nullable 字段遇到空值时的处理. nullable 字段忽略此属性 | E |
| `on_duplicate` | distinct 字段遇到重复值时的处理. 非 distinct 字段忽略此属性 | V, E |
| `min_parse_rate` | 一个源列要成为该字段的候选, 非空值的解析成功率至少多少. 脏值多的字段调低. Plan 校验也不允许 agent 用低于它的列 | R, V |
| `fuzzy_threshold` | tier 3 fuzzy 匹配的最低相似度. 名字很短 (如 `id`) 的字段应调高 | R |
| `review_threshold` | agent 给出的置信度低于此值时, 映射转成 issue 交给人. 越关键的字段越应调高 | V |

`render_for_agent()` 输出多行文本, 包含: `field_name`, `display_name`, `description`, `parser.describe()`, 存在性与唯一性约束, 名字线索. 不包含失败策略和阈值: 它们影响执行, 不影响 "哪一列是这个字段" 的判断.

## Field Def Enum

Target Schema 在代码中写成 Field Def Enum: 每个业务定义一个 `enum.Enum` 子类, 成员名等于字段名, 成员值是 `FieldSpec`. 成员声明顺序就是结果表的列顺序, 也是渲染给 agent 的顺序. 所有阶段都以它为第一个参数.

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

## 自检规则

Field Def Enum 在使用前必须通过自检, 任何一条不满足都报错并一次列出全部违规:

- 每个成员名等于其 `field_name`, 且是 snake_case.
- 有且只有一个 `is_identifier=True` 的字段, 它必须 `required=True`, `is_nullable=False`, `is_distinct=True`.
- `on_null` 不能是 `SET_NULL` 或 `KEEP_FIRST`.
- `on_parse_error` 不能是 `KEEP_FIRST`; 为 `SET_NULL` 或 `WARN` 时字段必须 nullable (这两种策略都会让 Typed Table 中出现 null).
- `on_duplicate` 不能是 `SET_NULL`.
- 三个阈值不为 None 时必须在 0 到 1 之间. 注意 0 是一个有效的覆盖值 ("接受任何解析率"), 不等于 "未设置".
- 每个字段的 tier 1 名字 (`field_name`, `display_name`, `candidate_columns`) 归一化后, 不能和另一个字段的 tier 1 名字重复.

## 列名归一化

名字线索和源列名用同一套归一化, 候选列排序直接复用:

- 拆 camelCase, 转小写, 把所有非字母数字字符当作分隔符, 得到 token 列表. 例: `"Order-ID "` -> `["order", "id"]`.
- token 直接拼接得到 compact 形式. 例: `"orderid"`.
