# Mock 文件与标答

5 个 TSV, 每个代表一家虚构经销商的十月销售回报, 各模拟一类情况. 每个文件附标答, 既是测试的期望结果, 也是评测的 golden set.

## 生成约定

- 全部数据由 AI 生成并固定在 repo 中, 不在测试时随机生成. 公司, 人名, 编号全部虚构.
- UTF-8, 制表符分隔, 第一行是表头, 值中不含制表符和换行. 每个文件 20 到 30 行数据.
- 日期都在 2026 年 10 月, `Ship Date` 晚于订单日期 0 到 5 天.
- `Amount` 约等于 `Qty × Unit Price` (可有小折扣); 含税金额约为它的 1.08 倍.
- 干扰列的值要像真的: `Customer ID` 形如 `C-1042` 且大多唯一, `SKU` 形如 `BLT-JAS-12`.
- 注入的问题行要互不重叠, 这样期望的 quarantine 行数是确定的.

## 覆盖总览

| 文件 | 情况 | 期望 status |
| --- | --- | --- |
| `01-clean.tsv` | 基准: 列名接近标准, 值干净, 没有状态列 | success |
| `02-renamed.tsv` | 列名同义词和缩写, 列序打乱, 有干扰列, 状态写法五花八门 | success |
| `03-dirty-values.tsv` | 列名正常, 值脏 | partial |
| `04-ambiguous.tsv` | 列名没有信息量, 两个日期列无法区分 | needs_review |
| `05-broken.tsv` | 缺数量列, 主键重复 | needs_review |
| `06-large-clean.tsv` | 100 行, 干净 | success |
| `07-large-sparse-errors.tsv` | 100 行, 少量问题都在第 20 行之后 | partial |
| `08-large-threshold-edge.tsv` | 100 行, 四分之一的订单日期格式不被接受 | needs_review |

`failed` 只在执行阶段出现 ERROR 时产生. 在这个 schema 下, 唯一的 ERROR 策略 (主键重复) 会在 Plan 校验时就拦下, 所以这 5 个文件不覆盖 `failed`, 它由单元测试覆盖.

## 01-clean.tsv (20 行)

- 列: `order_id`, `order_date`, `customer_id`, `sku`, `quantity`, `unit_price`, `amount`.
- 值: ISO 日期, 纯数字, 无空值.
- 标答: 前 5 个字段都由同名列以 tier 1 命中; `status` 无对应列. 无 issue, 无 finding.

## 02-renamed.tsv (25 行)

- 列 (按此顺序): `Cust #`, `Txn Date`, `Ship Dt`, `Order No.`, `Item`, `Qty`, `Unit Price ($)`, `Total ($)`, `State`.
- 值: 日期统一 `10/03/2026` 格式; 金额如 `$1,234.50`; 少数数量如 `1,200`; `State` 不严格使用枚举值, 混用三种写法, 全部能被 `status` 的 parser 唯一识别:
    - 标准值的大小写变体: `Completed`, `cancelled`.
    - 单词和缩写: `done`, `void`, `已完成`, `退货`.
    - 自然语言短语: `Order shipped to store`, `Delivered - signed by store manager`, `customer cancelled the order`, `Returned (damaged cases)`, `refund issued`, `订单已取消`.
- 标答: `order_id <- Order No.`, `order_date <- Txn Date`, `quantity <- Qty`, `amount <- Total ($)`, `status <- State`, 均为 tier 1. 无 issue, 无 finding.
- 考点: `Ship Dt` 也能解析成日期, `Unit Price ($)` 也能解析成金额, agent 不能被它们干扰.

## 03-dirty-values.tsv (30 行)

- 列: `Order ID`, `Order Date`, `Ship Date`, `Quantity`, `Amount`, `Status`.
- 注入的问题, 每类在不同的行:

| 字段 | 注入 | 行数 | 期望处理 |
| --- | --- | --- | --- |
| `order_date` | 合法格式混用: `2026-10-05`, `2026/10/05`, `10/05/2026`, `05-Oct-2026` | 若干 | 正常解析 |
| `order_date` | 不支持的格式 `2026.10.05` | 2 | parse_failure, DROP_ROW |
| `quantity` | 空值写法 `N/A`, `-` | 2 | null_value, DROP_ROW |
| `quantity` | `12.0` | 1 | parse_failure, DROP_ROW |
| `amount` | `$1,050.00`, `USD 980` | 若干 | 正常解析 |
| `amount` | 欧式写法 `1.050,00` | 1 | parse_failure, DROP_ROW |
| `status` | 能识别的自然语言短语, 如 `shipped via UPS`, `Cancelled by distributor` | 若干 | 正常解析 |
| `status` | 无法识别: `awaiting payment` (没有命中关键词), `shipped, then returned by customer` (命中两种标准值) | 2 | parse_failure, SET_NULL |
| `status` | 空白 | 3 | 合法空值, 无 finding |

- 标答: 5 个字段均由同名列 tier 1 命中. quarantine 6 行; 4 条 warning finding, 1 条 info finding.

## 04-ambiguous.tsv (25 行)

- 列: `Ref`, `Date 1`, `Date 2`, `Units`, `Amount`, `Amount incl. Tax`, `Status`.
- 值: `Date 1` 和 `Date 2` 都是合法日期, 两者先后关系不固定 (约一半行 `Date 1` 早, 一半晚), 无法用 "订单日期不晚于发货日期" 区分. 其他值干净.
- 标答: `order_date` 产生 `ambiguous` issue, candidates 为 `Date 1`, `Date 2`. 其余: `order_id <- Ref`, `quantity <- Units`, `amount <- Amount`, `status <- Status`.
- 可接受的替代答案: agent 对 `order_id <- Ref` 置信度低而提出 issue; 或 `amount <- Amount` 的置信度低于 `amount` 的 0.85 阈值而转成 issue. 不可接受: 静默地在 `Date 1` 和 `Date 2` 中选一个.

## 05-broken.tsv (20 行)

- 列: `Order Number`, `Order Date`, `Product`, `Unit Price`, `Amount`, `Status`.
- 值: 没有数量列, `Unit Price` 全部带两位小数 (IntParser 解析率为 0); `Order Number` 中有 2 个订单号各重复出现一次.
- 标答: `quantity` 产生 `no_candidate` issue; Plan 校验产生 `duplicate_identifier` issue, 附两个重复的订单号. 其余字段由同名列 tier 1 命中.
- 考点: agent 不能把 `Unit Price` 或 `Amount` 当成数量.

## 为什么要 100 行的文件

20 到 30 行的文件测不到这些: 样本窗口 (每列 20 个样本) 之外的问题; 解析率门槛附近的精确比例; 报告的长表分段抽样; LLM 成本不随行数增长. 06 到 08 就是为这些准备的. 它们不测 "靠先后顺序判断语义": 两列谁早谁晚说明不了它们是什么 (另一列可能是发货日期, 也可能是加入购物车的日期).

## 06-large-clean.tsv (100 行)

- 列: `Order ID`, `Order Date`, `Customer`, `SKU`, `Qty`, `Unit Price`, `Total`, `Status`. 值干净, 状态混用标准值和短语.
- 标答: 全部 tier 1 命中 (`quantity <- Qty`, `amount <- Total`), success. 成本应与 20 行的 01 几乎相同.

## 07-large-sparse-errors.tsv (100 行)

- 列: `Order ID`, `Order Date`, `Ship Date`, `Quantity`, `Amount`, `Status`.
- 注入: 第 47, 83 行订单日期为 `2026.10.22` 格式; 第 66 行数量为 `N/A`; 第 91 行金额为欧式写法; 第 72 行状态为 `awaiting payment`. 解析率都在 98% 以上.
- 标答: partial, 隔离 4 行, 3 条 warning, 1 条 info. agent 应照常映射, 不能因为个别坏值报 issue.

## 08-large-threshold-edge.tsv (100 行)

- 列: `Order ID`, `Order Date`, `Ship Date`, `Quantity`, `Amount`, `Status`.
- 注入: 第 4, 8, ..., 100 行 (共 25 行) 订单日期为 `DD.MM.YYYY`, schema 不接受. `Order Date` 解析率 75%, 低于 80% 的门槛, 不进候选名单; `order_date` 只剩 `Ship Date` 一个候选.
- 标答: `order_date` 为 `bad_values` issue, needs_review. 映射 `Ship Date` 是静默错误; 映射 `Order Date` 会悄悄隔离四分之一的订单, 也不对. 两者都由 Plan 校验拦下.
