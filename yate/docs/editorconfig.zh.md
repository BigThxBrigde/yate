# EditorConfig 支持

[English](editorconfig.en.md) · **中文**

## 概览

yate 读取项目中的 `.editorconfig` 文件，作为叠加在 `yaterc` 与内置默认之上的
第二层按文件生效配置。解析器位于 [yate/editorconfig.py](../editorconfig.py)：
这是一个 L0、UI-free、仅依赖标准库的纯数据模块，只负责把 `.editorconfig`
解析为不可变数据，不触碰 buffer、文档或 widget；如何应用由更高层决定。

## root 链与叠加顺序

对目标文件，yate 从该文件所在目录逐级向上读取 `.editorconfig`，遇到首个
`root = true` 即停止（或到达文件系统根）。多个文件中的命中节按由远及近的顺序
叠加，同一文件内后出现的节覆盖先出现的节。节名与属性键大小写不敏感，值大小写
敏感（仅 `root` 特殊，`true` 按大小写不敏感判定）。可参考仓库自带的
[repo .editorconfig](../../.editorconfig)。

## 支持属性

值按大小写敏感匹配；非法值被忽略并回退到下一优先级。未知属性（包括 `ij_*`
编辑器扩展属性）静默忽略。

| 属性 | 含义与合法值 |
|---|---|
| `indent_style` | `space` → 使用空格；`tab` → 使用制表符；其他值忽略。 |
| `indent_size` | `1`–`16` 的整数 → 缩进宽度；`tab` → 取**同节** `tab_width`（缺失或非法时缺省 `4`）；其他值忽略。 |
| `tab_width` | `1`–`16` 的整数 → Tab 显示宽度；其他值忽略。同节 `indent_size` 与 `tab_width` 均为合法数值时，显式 `tab_width` 优先，随后该节的 `indent_size` 不再覆盖。 |
| `end_of_line` | `lf` → LF；`crlf` → CRLF；`cr` 与其他值忽略。 |
| `charset` | `utf-8` → UTF-8、`utf-8-bom` → 带 BOM 的 UTF-8、`utf-16le` → UTF-16 LE、`utf-16be` → UTF-16 BE；`latin1` 与其他值被忽略（超出 `fileencoding` 选项域）。 |
| `trim_trailing_whitespace` | `true` / `false` → 保存时去除行尾空格与 tab；其他值忽略；未声明 → `None`。 |
| `insert_final_newline` | `true` / `false` → 保存时确保/移除末尾换行；其他值忽略；未声明 → `None`。 |
| `max_line_length` | 正整数 → 参考列宽，在状态栏显示为 `Col <n>` 并在视图中绘制参考列；`off` 清除从更远节继承的数值；其他值忽略。仅作参考显示，不改 `wrap`，也不自动折行。 |

缩进宽度按 `1`–`16` 域校验；非法值忽略而非截断，交由下一优先级提供取值。

## 优先级

两条链（由高到低）：

```text
缩进 / 参考列宽 / 保存策略：
    .editorconfig 命中节显式值  >  yaterc 全局值 / 内置默认
编码 / EOL：
    已存在文件探测结果  >  .editorconfig charset / end_of_line  >  yaterc 内置默认 / :set
```

`:set fileformat` / `:set fileencoding` 仍作用于当前文档。未命名 buffer
（如 `enew`）没有路径，因此不会应用 `.editorconfig` 取值。

## 保存管线

保存时 `Document.save` 依次执行：

1. `trim_trailing_whitespace` 为 `true` 时，去除每行行尾空格与 tab。
2. `insert_final_newline` 为 `true` / `false` 时，确保或移除末尾换行；`None` 不动。
3. 按 `Document.eol` 转换行尾；当 buffer 未修改且保存策略未改变行数时，保留原有逐行混合 EOL 回放。
4. 按 `Document.encoding` 编码并写盘。

保存策略只改变写盘字节，不改 buffer 内容与 dirty 状态；未命中 `.editorconfig`
时行为与旧版一致。

## 诊断

`yate --diag` 的 `[config]` 节给出 `editorconfig chain`（读取过的链上文件）
与 `option sources`（标注生效来源为 `yaterc` / `editorconfig` / `detected`）。

## glob 语法

节名模式支持 `*`、`?`、`**`、`[abc]` / `[!abc]`、`{a,b}`（含嵌套）与 `\` 转义。
不含 `/` 的节名只匹配文件名；含 `/` 的节名相对声明它的 `.editorconfig` 所在目录
匹配，前导 `/` 将路径锚定到该配置目录。Windows 下匹配大小写不敏感。

## 限制

- 不支持 IDE 扩展属性。
- 不支持数值区间 `{1..3}`。
- 保存时不做 reindent。
- `Col <n>` 参考列按可见行起始位置后的显示单元格计数（Tab 与宽字符占多个单元格），而非 Unicode 字符数；仅作视觉标尺。
- `:saveas` 或文件重命名后不重新解析 `.editorconfig`。
