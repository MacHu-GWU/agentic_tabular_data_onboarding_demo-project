# Value Parser

把一个原始字符串变成目标类型的值, 或说明为什么不行. 和普通的 type cast 不同, 它承载业务上能容忍的脏值规则, 所以每种 parser 都是一个可配置的 Pydantic model, 配置本身是数据: 可以序列化, 可以渲染成一句话给 agent 看.

## 数据模型

```python
class ParseResult(BaseModel):
    ok: bool
    value: T.Any = None          # 解析后的值, 类型由 parser 决定
    is_null: bool = False        # 原值被识别为空值
    error: str | None = None     # 失败原因, 给 agent 和人看

class BaseParser(BaseModel):     # frozen
    kind: str                    # 判别字段: "str" | "int" | "float" | "bool" | "date" | "datetime" | "enum"
    null_tokens: tuple[str, ...] = ("", "n/a", "na", "null", "none", "-")

    def parse(self, raw: str | None) -> ParseResult: ...
    def describe(self) -> str: ...
    def dtype(self) -> pl.DataType: ...                    # Typed Table 中的列类型
    def to_canonical(self, value: T.Any) -> str | None: ...    # Typed -> Normalized
    def from_canonical(self, text: str | None) -> T.Any: ...   # Normalized -> Typed

class StrParser(BaseParser):
    regex: str | None = None                 # 可选的格式约束, 整串匹配

class IntParser(BaseParser):
    allow_thousands_sep: bool = True

class FloatParser(BaseParser):
    allow_thousands_sep: bool = True
    currency_symbols: tuple[str, ...] = ("$",)
    allow_percent: bool = False

class BoolParser(BaseParser):
    true_tokens: tuple[str, ...] = ("true", "yes", "y", "1")
    false_tokens: tuple[str, ...] = ("false", "no", "n", "0")   # 与 true_tokens 不能重叠

class DateParser(BaseParser):
    formats: tuple[str, ...]                 # strptime 格式, 按顺序尝试

class DatetimeParser(BaseParser):
    formats: tuple[str, ...]
    timezone: str | None = None              # 无时区的值按此时区解释

class EnumParser(BaseParser):
    values: tuple[str, ...]                  # 标准枚举值
    value_map: dict[str, str] = {}           # 归一化后的整个原值 -> 标准值
    keyword_map: dict[str, str] = {}         # 原值中出现的关键词 -> 标准值, 用于自然语言写法

AnyParser = StrParser | IntParser | ... | EnumParser   # 以 kind 为判别字段的联合
```

## 行为

- **永不抛异常.** 任何输入都返回 `ParseResult`.
- **空值优先.** 先去掉首尾空白; 结果为空串, 或忽略大小写后属于 `null_tokens`, 返回 `ok=True, is_null=True, value=None`. 空值是否合法由 Field Spec 决定.
- **只做配置允许的容忍.** 例如 `IntParser` 只在 `allow_thousands_sep` 时接受 `1,234`; `FloatParser` 只剥离配置里的货币符号; `IntParser` 遇到 `12.0` 视为失败, 不静默截断.
- **布尔和枚举忽略大小写和首尾空白.** `EnumParser` 依次尝试, 命中即停:
    1. 整个原值在 `value_map` 中.
    2. 整个原值就是某个标准值.
    3. 关键词匹配: 找出 `keyword_map` 中所有在原值里出现的关键词, 对应的标准值恰好只有一种时成功; 没有命中, 或命中了两种以上的标准值 (如 "shipped, then returned"), 都算失败, 错误信息说明原因并列出可接受的值. ASCII 关键词按 token 连续子序列匹配, 含非 ASCII 字符的关键词 (如中文) 按子串匹配.
    - 已知限制: 关键词匹配不理解否定, "not shipped yet" 会命中 shipped. 这类写法若真实出现, 由 schema 作者写进 `value_map` 覆盖.
- **日期按格式顺序尝试**, 第一个成功的为准. 格式顺序就是 schema 作者对歧义的裁决.
- **纯函数.** 不读全局状态, 不依赖当前时间.
- **规范字符串.** 对应 Normalized Table (`../01-requirements/05-data-lifecycle.md`). 每种 kind 只有一种规范格式, 与 parser 的容忍配置无关; `from_canonical(to_canonical(v)) == v` 对所有合法值成立. None 两个方向都映射为 None.

| kind | Typed Table 列类型 | 规范字符串 |
| --- | --- | --- |
| str | `pl.String` | 去首尾空白后的原值 |
| int | `pl.Int64` | 十进制, 无千分位, 如 `1200` |
| float | `pl.Float64` | Python `repr(float)`, 如 `1234.5` |
| bool | `pl.Boolean` | `true` / `false` |
| date | `pl.Date` | `YYYY-MM-DD` |
| datetime | `pl.Datetime` | ISO 8601, 如 `2026-10-05T14:30:00`, 有时区时带偏移 |
| enum | `pl.Enum(values)` | 标准枚举值 |

- `describe()` 返回一句话, 例如 "date, formats tried in order: %Y-%m-%d, %m/%d/%Y".
