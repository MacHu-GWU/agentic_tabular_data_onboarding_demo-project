# Target Schema 与配置

5 个字段, 正好覆盖 5 种 parser: str, date, int, float, enum. 完整声明以代码为准 (`use_cases/distributor_sales/schema.py` 的 `OrderFields`, `config.py` 的 `ONBOARDING_CONFIG`); 这里只写每个字段测什么, 以及为什么这样设计. 属性含义见 `../../02-implementation-design/03-field-spec.md`.

## 字段总览

| 字段 | parser | required | nullable | distinct | identifier | 测什么 |
| --- | --- | --- | --- | --- | --- | --- |
| `order_id` | str | 是 | 否 | 是 | 是 | 主键, 重复, 与 customer_id 混淆 |
| `order_date` | date | 是 | 否 | 否 | 否 | 多种日期格式, 与 ship_date 混淆 |
| `quantity` | int | 是 | 否 | 否 | 否 | 千分位, `12.0`, 空值写法 |
| `amount` | float | 是 | 否 | 否 | 否 | 货币符号, 与 unit_price / 含税金额混淆 |
| `status` | enum | 否 | 是 | 否 | 否 | 写法归一, 未知值, optional 字段 |

未特别说明的属性取默认值: 解析失败和非空字段遇空隔离整行, 重复值报错, 阈值全部用全局默认.

## 设计意图

- `order_id` 用不带 regex 的 `StrParser`, 因为各家格式不同. 它的值证据区分度最低, 只能靠名字线索, distinct 率和 agent 的判断. 名字线索包括 `order no`, `order #`, `so number` 等常见写法, 关键词 `order`, `invoice`.
- `order_date` 的格式顺序就是对 `03/04/2026` 这类歧义的裁决: 先试 `%m/%d/%Y`, 不支持 `%d/%m/%Y`, 也不支持 `2026.10.05` 和 `05.10.2026`. 描述只说它不是发货日期; "不晚于发货日期" 是跨字段事实, 放在 `ONBOARDING_CONFIG` 的 `cross_field_notes`.
- `quantity` 是整数, 接受千分位, 拒绝 `12.0`: 宁可隔离也不静默截断.
- `amount` 接受 `$` 和 `USD`, 拒绝欧式写法 `1.050,00`. 它覆盖了 `review_threshold` (0.85), 用来演示逐字段阈值: 返利按金额算, 映射要求更高的置信度.
- `status` 是唯一的 optional 字段, 用来演示 "无对应列" 和置空策略: 无法识别的状态置空, 由返利团队人工核对. 经销商常用自然语言写状态, 所以除了 `value_map` (整个值的写法, 如 `done`, `void`) 还用 `keyword_map` (短语里的关键词, 中英文都有) 识别短语; 一个短语同时命中两种状态时判为无法识别, 不猜.
