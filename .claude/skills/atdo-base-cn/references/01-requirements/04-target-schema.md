# Target Schema 必须能表达什么

一个业务的 Target Schema 是一组 Field Spec. 每个 Field Spec 必须能表达下面六类信息.

## 1. 身份

- `field_name`: snake_case 的标准字段名, 也是结果表的列名.
- `display_name`: 给人看的名字.
- `description`: 业务含义, 会渲染给 agent.

## 2. 值规则

- 一个 Value Parser, 类型为字符串, 整数, 浮点, 布尔, 日期, 日期时间, 枚举之一.
- Parser 承载业务上能容忍的脏值规则 (千分位, 货币符号, 多种日期格式, 枚举的各种写法), 每个业务可以不同, 所以必须可配置.
- Parser 是纯函数: 输入原始字符串, 输出解析后的值或失败原因, 不抛异常, 不读全局状态.
- 各种空值写法统一识别为空值. 空值是否合法由下面的存在性规则决定, 不归 parser 管.
- 解析歧义 (如 `03/04/2025`) 由 schema 作者在 parser 配置里决定, 不交给 agent.

## 3. 存在性与唯一性

- `required`: 必须在源表中找到对应列. 找不到则整次处理无法完成.
- `is_nullable`: 找到对应列后, 单元格能否为空. 与 `required` 相互独立, 一个字段可以 required 但 nullable.
- `is_distinct`: 非空值必须唯一.
- `is_identifier`: 主键. 每个 schema 有且只有一个, 它必须同时是 required, 非 nullable, distinct.

## 4. 名字线索

- `candidate_columns`: 归一化 (忽略大小写, 空白, 分隔符) 后应与源列名完全相等的名字.
- `keywords`: 源列名中出现即疑似的词.
- 名字线索只是先验, 不是硬匹配.

## 5. 失败策略

三类失败各自声明策略: 解析失败, 非空字段遇到空值, distinct 字段遇到重复值.

| Policy | 含义 | 限制 |
| --- | --- | --- |
| ERROR | 整次处理失败 | |
| DROP_ROW | 整行移入 quarantine | |
| SET_NULL | 该单元格置空, 行保留 | 只对 nullable 字段合法 |
| KEEP_FIRST | 保留第一次出现的行, 其余进 quarantine | 只用于重复值 |
| WARN | 行保留, 只记 Finding. 解析失败时原值只保留在 Mapped Table 中 | 用于解析失败时只对 nullable 字段合法 |

## 阈值覆盖

判断 "值证据够不够好", "置信度够不够高" 的阈值有全局默认值, 每个字段可以单独覆盖.

Target Schema 在使用前必须通过一致性自检, 违反上述任何约束都直接报错.
