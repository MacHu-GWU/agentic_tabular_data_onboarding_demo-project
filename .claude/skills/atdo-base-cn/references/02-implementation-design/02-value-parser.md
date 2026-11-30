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

class StrParser(BaseParser):
    regex: str | None = None                 # 可选的格式约束, 整串匹配

class IntParser(BaseParser):
    allow_thousands_sep: bool = True

class FloatParser(BaseParser):
    allow_thousands_sep: bool = True
    currency_symbols: tuple[str, ...] = ("$",)
    allow_percent: bool = False

class BoolParser(BaseParser):
    true_tokens: tuple[str, ...]
    false_tokens: tuple[str, ...]

class DateParser(BaseParser):
    formats: tuple[str, ...]                 # strptime 格式, 按顺序尝试

class DatetimeParser(BaseParser):
    formats: tuple[str, ...]
    timezone: str | None = None              # 无时区的值按此时区解释

class EnumParser(BaseParser):
    values: tuple[str, ...]                  # 标准枚举值
    value_map: dict[str, str] = {}           # 归一化后的原值 -> 标准值

AnyParser = StrParser | IntParser | ... | EnumParser   # 以 kind 为判别字段的联合
```

## 行为

- **永不抛异常.** 任何输入都返回 `ParseResult`.
- **空值优先.** 先去掉首尾空白; 结果为空串, 或忽略大小写后属于 `null_tokens`, 返回 `ok=True, is_null=True, value=None`. 空值是否合法由 Field Spec 决定.
- **只做配置允许的容忍.** 例如 `IntParser` 只在 `allow_thousands_sep` 时接受 `1,234`; `FloatParser` 只剥离配置里的货币符号; `IntParser` 遇到 `12.0` 视为失败, 不静默截断.
- **布尔和枚举忽略大小写和首尾空白.** `EnumParser` 依次尝试: 查 `value_map`, 再看是否就是某个标准值. 都不中就失败, 错误信息列出可接受的值.
- **日期按格式顺序尝试**, 第一个成功的为准. 格式顺序就是 schema 作者对歧义的裁决.
- **纯函数.** 不读全局状态, 不依赖当前时间.
- `describe()` 返回一句话, 例如 "date, formats: %Y-%m-%d, %m/%d/%Y".
