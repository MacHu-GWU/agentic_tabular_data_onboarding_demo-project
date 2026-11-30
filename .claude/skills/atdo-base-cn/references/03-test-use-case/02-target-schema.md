# 测试用例的 Target Schema

5 个字段, 正好覆盖 5 种 parser: str, date, int, float, enum. 字段的取值是代码里要写的数据, 所以用英文. 属性含义见 `../02-implementation-design/03-field-spec.md`.

## 字段总览

| 字段 | parser | required | nullable | distinct | identifier | 测什么 |
| --- | --- | --- | --- | --- | --- | --- |
| `order_id` | str | 是 | 否 | 是 | 是 | 主键, 重复, 与 customer_id 混淆 |
| `order_date` | date | 是 | 否 | 否 | 否 | 多种日期格式, 与 ship_date 混淆 |
| `quantity` | int | 是 | 否 | 否 | 否 | 千分位, `12.0`, 空值写法 |
| `amount` | float | 是 | 否 | 否 | 否 | 货币符号, 与 unit_price / 含税金额混淆 |
| `status` | enum | 否 | 是 | 否 | 否 | 写法归一, 未知值, optional 字段 |

## 完整声明

未写出的属性取默认值: `on_parse_error=DROP_ROW`, `on_null=DROP_ROW`, `on_duplicate=ERROR`, 阈值全部用全局默认.

```python
class OrderFields(enum.Enum):
    order_id = FieldSpec(
        field_name="order_id",
        display_name="Order ID",
        description="The distributor's own sales order number, unique per row. Formats differ by distributor. Not the customer ID, not the SKU.",
        parser=StrParser(),
        required=True, is_nullable=False, is_distinct=True, is_identifier=True,
        candidate_columns=("order no", "order number", "order #", "so number", "sales order"),
        keywords=("order", "invoice"),
    )
    order_date = FieldSpec(
        field_name="order_date",
        display_name="Order Date",
        description="Date the order was placed. Not the ship or delivery date; it is never later than the ship date.",
        parser=DateParser(formats=("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%b-%Y", "%Y%m%d")),
        required=True, is_nullable=False,
        candidate_columns=("date", "order dt", "txn date", "transaction date", "sales date"),
        keywords=("date",),
    )
    quantity = FieldSpec(
        field_name="quantity",
        display_name="Quantity",
        description="Number of cases sold on this order. A whole number.",
        parser=IntParser(allow_thousands_sep=True),
        required=True, is_nullable=False,
        candidate_columns=("qty", "units", "qty sold", "cases"),
        keywords=("qty", "quantity", "units"),
    )
    amount = FieldSpec(
        field_name="amount",
        display_name="Amount",
        description="Order total in USD after discount, excluding tax. Roughly quantity times unit price. Not the unit price, not the tax-inclusive total.",
        parser=FloatParser(allow_thousands_sep=True, currency_symbols=("$", "USD")),
        required=True, is_nullable=False,
        candidate_columns=("total", "net amount", "sales amount", "order total", "line total"),
        keywords=("amount", "total"),
        review_threshold=0.85,   # 返利按金额算, 映射要求更高的置信度
    )
    status = FieldSpec(
        field_name="status",
        display_name="Status",
        description="Order status. Only COMPLETED orders earn rebate.",
        parser=EnumParser(
            values=("COMPLETED", "CANCELLED", "RETURNED"),
            value_map={   # 整个值的写法
                "done": "COMPLETED", "closed": "COMPLETED", "void": "CANCELLED",
            },
            keyword_map={   # 自然语言短语里的关键词
                "shipped": "COMPLETED", "delivered": "COMPLETED", "complete": "COMPLETED", "完成": "COMPLETED",
                "cancelled": "CANCELLED", "canceled": "CANCELLED", "cancel": "CANCELLED", "取消": "CANCELLED",
                "returned": "RETURNED", "return": "RETURNED", "refund": "RETURNED", "refunded": "RETURNED", "退货": "RETURNED",
            },
        ),
        required=False, is_nullable=True,
        candidate_columns=("order status", "state"),
        keywords=("status",),
        on_parse_error=Policy.SET_NULL,   # 无法识别的状态置空, 由返利团队人工核对
    )
```

## 设计意图

- `order_id` 用不带 regex 的 `StrParser`, 因为各家格式不同. 它的值证据区分度最低, 只能靠名字线索, distinct 率和 agent 的判断.
- `order_date` 的格式顺序就是对 `03/04/2026` 这类歧义的裁决: 先试 `%m/%d/%Y`, 不支持 `%d/%m/%Y`.
- `amount` 覆盖了 `review_threshold`, 用来演示逐字段阈值.
- `status` 是唯一的 optional 字段, 用来演示 "无对应列" 和 `SET_NULL`. 经销商常用自然语言写状态, 所以除了 `value_map` 还用 `keyword_map` 识别短语; 一个短语同时命中两种状态时判为无法识别, 不猜.
