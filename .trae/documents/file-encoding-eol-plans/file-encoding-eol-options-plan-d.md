# Sub-plan D: `:set fileformat` / `:set fileencoding` 选项单表接线（wave-3）

> 唯一规范来源：../overview.md。依赖 wave-1、wave-2。

## 输入与依赖

- 输入：issue IL678W §二.5、§三 `:set` 验收；总纲 §三.4。
- 依赖：wave-1 的规范编码名（`utf-8` / `utf-8-sig` / `utf-16-le` / `utf-16-be` / `gbk` / `gb18030`）与 `Document.eol_mixed`。
- 架构边界：`config.py` 是 L0 单表属主；`commands.py` / `editor.py` 是 L3 分派与应用层；不修改 `yaterc_options.py`；不新增跨层向上依赖；守卫 `test_option_definitions_have_single_source` 与 `test_set_option_specs_cover_all_dispatched_options` 必须零回归。

## 独占文件清单

- `yate/config.py`
- `yate/commands.py`
- `yate/editor.py`
- `tests/test_option_specs.py`
- `tests/test_set_options.py`
- `tests/test_cmdline_completions.py`
- `tests/test_set_encoding_options.py`（新增）
- `tests/test_architecture.py`（仅回填 `SIZE_EXEMPT_LINE_COUNTS` 中 `editor.py` 与 `commands.py` 的实测行数；两文件净增均 <50 行，不触发 §三.7 拆分评估）

## 具体修改（定位到行号）

### 1. `yate/config.py`

在 `OPTION_SPECS` 末尾（:650-661 `large_file` 之后）追加两条 `OptionSpec`：

- `fileformat`：`aliases=()`, `rc_visible=False`, `settable=True`, `kind="enum"`, `domain=("CRLF", "LF")`,
  `invalid_message_fmt="fileformat must be one of ('CRLF', 'LF'), got {value!r}"`,
  `summary="fileformat=CRLF|LF"`。
- `fileencoding`：`aliases=()`, `rc_visible=False`, `settable=True`, `kind="enum"`,
  `domain=("utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "gbk", "gb18030")`,
  `invalid_message_fmt="fileencoding must be one of "
  "('utf-8', 'utf-8-sig', 'utf-16-le', 'utf-16-be', 'gbk', 'gb18030'), got {value!r}"`,
  `summary="fileencoding=utf-8|utf-8-sig|utf-16-le|utf-16-be|gbk|gb18030"`。

> 注意：`test_option_definitions_have_single_source` 禁止 `invalid_message="` 字面量，须用 `invalid_message_fmt`。`_make_set_completer` 无需改动，`set_option_value_candidates` 从 enum domain 派生候选项。

### 2. `yate/commands.py`

仿 `_apply_filetype`（:59-61）新增两个函数并登记进 `SET_APPLY.update`（:209-228）：

```python
def _apply_fileformat(editor: Editor, value: object) -> None:
    """Apply ``:set fileformat`` to the current document."""
    editor.set_fileformat(cast(str, value))


def _apply_fileencoding(editor: Editor, value: object) -> None:
    """Apply ``:set fileencoding`` to the current document."""
    editor.set_fileencoding(cast(str, value))
```

`SET_APPLY.update` 追加 `fileformat=_apply_fileformat, fileencoding=_apply_fileencoding`。

### 3. `yate/editor.py`

在 `set_filetype`（:809）附近新增两个方法：

- `set_fileformat(self, value: str) -> None`：
  - `doc = self.session.doc`
  - `doc.eol = "\r\n" if value == "CRLF" else "\n"`
  - `doc.eol_mixed = False`
  - `self.message(f"fileformat set to {value}", kind="ok")`
  - `self.refresh_ui()`
- `set_fileencoding(self, value: str) -> None`：
  - `doc = self.session.doc`; `doc.encoding = value`
  - `self.message(f"fileencoding set to {value}", kind="ok")`
  - `self.refresh_ui()`

> 作用域为当前文档级（与 `filetype` 一致），不做新建文件默认；无短别名（见总纲 §三.4）。`refresh_ui()` 经 `editor.py:529/578` 触发 `status_bar.refresh_status()`，状态栏即时联动。

### 4. 测试更新

- `tests/test_option_specs.py:135-151`：在 `SET_OPTION_SPECS` 期望元组末尾追加 `"fileformat", "fileencoding"`；在 `rc_visible` 期望元组**保持不变**（证明 yaterc 报错顺序零变化）；新增断言 `tuple(s.name for s in SET_OPTION_SPECS)[:18] == <原 18 项>` 或显式断言既有相对顺序子序列。这不是放宽既有用例，而是登记新选项并钉住既有顺序不变。
- `tests/test_set_options.py`：追加 `test_new_encoding_specs_have_apply_handlers` 或由既有 `test_set_option_specs_cover_all_dispatched_options` 自动覆盖；追加非法值用例断言 `spec.invalid_message` 文案与 `SET_APPLY` 覆盖。
- `tests/test_cmdline_completions.py`：追加 `test_set_fileformat_values` 与 `test_set_fileencoding_values`，断言补全候选来自单表 domain。
- 新建 `tests/test_set_encoding_options.py`：

## 详细测试用例（新建 `tests/test_set_encoding_options.py`）

1. `test_set_fileformat_switches_eol_and_save_bytes`：参数化 `("CRLF", b"\r\n")` / `("LF", b"\n")`；arrange `Document.open` 一个 LF 文件并装入最小 Editor 驱动（复用 `tests/test_set_options.py::_set_driver` 模式）；act 执行 `:set fileformat=<value>` → `doc.save()`；assert `doc.eol == expected`、`doc.eol_mixed is False`、落盘字节使用新换行符。
2. `test_set_fileencoding_switches_encoding_and_save_bytes`：参数化 `"utf-8"` / `"utf-8-sig"` / `"utf-16-le"` / `"utf-16-be"` / `"gbk"` / `"gb18030"`；arrange 含中文的文档；act `:set fileencoding=<enc>` → `doc.save()`；assert `doc.encoding == enc`、落盘字节以对应编码解码回原文、UTF-16 含期望 BOM、`utf-8-sig` 含 UTF-8 BOM。
3. `test_set_fileencoding_gbk_rejects_emoji_and_keeps_file_untouched`：arrange 含 emoji 的文档且原文件为 GBK；act `:set fileencoding=gbk` → `doc.save()`；assert `pytest.raises(UnicodeEncodeError)`、原文件字节与 `st_mtime_ns` 不变、无 `.yate-tmp-*` 残留。
4. `test_set_invalid_fileformat_reports_error_and_keeps_state`：arrange 已打开 CRLF 文档；act `:set fileformat=CR`；assert 提示含 `fileformat must be one of ('CRLF', 'LF')`、`doc.eol` 仍为 `"\r\n"`。
5. `test_set_invalid_fileencoding_reports_error_and_keeps_state`：act `:set fileencoding=shift_jis`；assert 提示含 `fileencoding must be one of`、`doc.encoding` 不变。
6. `test_set_fileformat_clears_mixed_indicator`：arrange mixed EOL 文档；act `:set fileformat=LF`；assert `doc.eol_mixed is False` 且 `doc.eol == "\n"`。
7. `test_set_fileformat_and_fileencoding_options_come_from_single_spec_table`：assert `set_option_value_candidates("fileformat") == ("CRLF", "LF")`、fileencoding 候选等于其 domain、`SET_OPTION_INDEX` 覆盖两选项、`SET_APPLY` 覆盖两规范名。

## 验收命令

```powershell
.venv\Scripts\python.exe -m pyright yate/config.py yate/commands.py yate/editor.py tests/test_set_encoding_options.py
.venv\Scripts\python.exe -m pytest tests/test_option_specs.py tests/test_set_options.py tests/test_cmdline_completions.py tests/test_set_encoding_options.py tests/test_architecture.py -q -n auto
```

## 风险与回滚

- 风险：`OPTION_SPECS` 行序影响 usage 与 yaterc 报错顺序；末尾追加 + `rc_visible=False` 消除 yaterc 影响，测试显式断言既有 18 项相对顺序不变。
- 风险：`:set fileencoding` 切换后保存失败未提示；沿用 `Document.save()` 既有 `UnicodeEncodeError` 传播与上层保存错误处理（见 `tests/test_app_panes.py:896` 同款契约），不新增异常吞没。
- 回滚：`git checkout -- yate/config.py yate/commands.py yate/editor.py tests/test_option_specs.py` 并删除 `tests/test_set_encoding_options.py`。
