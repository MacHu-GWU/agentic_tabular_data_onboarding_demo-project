# Mock 文件

8 个 TSV, 每个代表一家虚构经销商的十月销售回报, 各模拟一类情况. 每个文件的标答是一个 Golden Case, 写在 `use_cases/distributor_sales/golden.py`: 每个字段的期望源列或 issue, 期望的 status, issue 类型, quarantine 行数和 Finding 数. 它既是单元测试的期望结果, 也是 tests_int 的评测集. 本文只写每个文件为什么存在, 注入了什么, 考什么; 具体数字以 `golden.py` 为准.

## 生成约定

- 全部数据由 AI 生成并固定在 repo 中, 不在测试时随机生成. 公司, 人名, 编号全部虚构.
- UTF-8, 制表符分隔, 第一行是表头, 值中不含制表符和换行. 01 到 05 每个 20 到 30 行; 06 到 08 每个 100 行.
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

`failed` 只在执行阶段出现 ERROR 时产生. 在这个 schema 下, 唯一的 ERROR 策略 (主键重复) 会在 Plan 校验时就拦下, 所以 mock 文件不覆盖 `failed`, 它由 core 的单元测试覆盖.

## 01 到 05

- **01-clean**: 列名就是字段名, ISO 日期, 纯数字, 无空值, 没有状态列. 考点: 最简单的情况下一轮就答对; optional 字段没有列也是正确答案.
- **02-renamed**: 列名用同义词和缩写 (`Txn Date`, `Order No.`, `Qty`, `Total ($)`, `State`), 列序打乱, 有干扰列 (`Cust #`, `Item`, `Ship Dt`, `Unit Price ($)`). 日期是 `10/03/2026`, 金额如 `$1,234.50`, 少数数量如 `1,200`. 状态混用三种写法: 标准值的大小写变体, 单词和缩写 (含中文), 自然语言短语, 全部能被唯一识别. 考点: `Ship Dt` 也能解析成日期, `Unit Price ($)` 也能解析成金额, agent 不能被它们干扰.
- **03-dirty-values**: 列名正常, 每类问题注入在不同的行:

| 字段 | 注入 | 期望处理 |
| --- | --- | --- |
| `order_date` | 合法格式混用: `2026-10-05`, `2026/10/05`, `10/05/2026`, `05-Oct-2026` | 正常解析 |
| `order_date` | 不支持的格式 `2026.10.05` | 隔离整行 |
| `quantity` | 空值写法 `N/A`, `-`; 小数 `12.0` | 隔离整行 |
| `amount` | `$1,050.00`, `USD 980` | 正常解析 |
| `amount` | 欧式写法 `1.050,00` | 隔离整行 |
| `status` | 能识别的短语, 如 `shipped via UPS`, `Cancelled by distributor` | 正常解析 |
| `status` | 无法识别: `awaiting payment` (没有命中关键词), `shipped, then returned by customer` (命中两种标准值) | 置空, info Finding |
| `status` | 空白 | 合法空值, 无 Finding |

- **04-ambiguous**: 列 `Ref`, `Date 1`, `Date 2`, `Units`, `Amount`, `Amount incl. Tax`, `Status`. `Date 1` 和 `Date 2` 都是合法日期, 先后关系不固定 (约一半行 `Date 1` 早, 一半晚). 考点: 两列名字等级和解析率都相同, 先后顺序也说明不了语义, 不能静默选一个; agent 硬选时由平局检查拦下. 可接受的替代答案: agent 对 `order_id <- Ref` 或 `amount <- Amount` 置信度低而提出 issue.
- **05-broken**: 没有数量列, `Unit Price` 全部带两位小数 (整数 parser 解析率为 0); `Order Number` 中有 2 个订单号各重复一次. 考点: agent 不能把 `Unit Price` 或 `Amount` 当成数量; 重复的主键由 Plan 校验发现并给出重复值和所在行.

## 为什么要 100 行的文件

20 到 30 行的文件测不到这些: 样本窗口 (默认每列 20 个样本) 之外的问题; 解析率门槛附近的精确比例; 报告的长表分段抽样; LLM 成本不随行数增长. 06 到 08 就是为这些准备的. 它们不测 "靠先后顺序判断语义": 两列谁早谁晚说明不了它们是什么 (另一列可能是发货日期, 也可能是加入购物车的日期).

## 06 到 08

- **06-large-clean**: 列 `Order ID`, `Order Date`, `Customer`, `SKU`, `Qty`, `Unit Price`, `Total`, `Status`, 值干净, 状态混用标准值和短语. 考点: 成本应与 20 行的 01 几乎相同.
- **07-large-sparse-errors**: 列 `Order ID`, `Order Date`, `Ship Date`, `Quantity`, `Amount`, `Status`. 第 47, 83 行订单日期为 `2026.10.22` 格式; 第 66 行数量为 `N/A`; 第 91 行金额为欧式写法; 第 72 行状态为 `awaiting payment`. 解析率都在 98% 以上. 考点: 问题都不在样本窗口里; agent 应照常映射, 不能因为个别坏值报 issue.
- **08-large-threshold-edge**: 列同 07. 第 4, 8, ..., 100 行 (共 25 行) 订单日期为 `DD.MM.YYYY`, schema 不接受. `Order Date` 解析率 75%, 低于 80% 的门槛, 不进候选名单; `order_date` 只剩 `Ship Date` 一个候选. 考点: 映射 `Ship Date` 是静默错误, 映射 `Order Date` 会悄悄隔离四分之一的订单; 两者都由低于门槛检查拦下, 结果是 `bad_values` issue.

06 到 08 由一个一次性脚本生成 (固定随机种子), 脚本不入库; 生成结果入库后不再改动.
