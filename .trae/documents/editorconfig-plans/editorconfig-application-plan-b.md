# 子计划 b — Document 保存策略与 Session 打开应用（wave-2）

主计划：[`../editorconfig-plan.md`](../editorconfig-plan.md) · 总纲：[`overview.md`](overview.md) ·
issue：`IL6AT1`。本文件内仓库相对路径以 `.trae/documents/editorconfig-plans/` 为基准。

## 1. 输入

- wave-1 产物：`../../../yate/editorconfig.py` 的 `resolve_editorconfig_values(path) -> EditorConfigValues`
  与 `EditorConfigValues` 纯数据（见主计划 §3.2/§3.3）。
- 既有代码事实：
  - `../../../yate/session.py:360-371`（`make_buffer` / `apply_buffer_options`）、
    `385-433`（`open` / `open_async` 的 `path.exists()` 分支）、`461-467`（`new_buffer`）。
  - `../../../yate/editor_core/document.py:47-106`（`__init__` 字段）、
    `110-169`（`open` / `open_chunked` 探测）、`341-451`（`save` 出口，尤其 394、401-412）。
  - `../../../yate/editor_core/encoding.py:115-123`（`encode_text` BOM）、`126-169`（`analyze_eol` / `line_endings`）。
  - `../../../yate/flows/document_flows.py:501`、`568`（保存唯一调用点）。
- 优先级契约：主计划 §3.4。

## 2. 独占文件清单

| 文件 | 操作 | 备注 |
|---|---|---|
| `../../../yate/editor_core/document.py` | 修改 | 新增 per-file 策略字段 + `save` 出口按顺序处理 |
| `../../../yate/session.py` | 修改 | 新增 `apply_editorconfig` 并在 `open` / `open_async` 调用 |
| `../../../tests/test_editorconfig_application.py` | 新建 | 映射、优先级、保存策略端到端用例 |

其他文件一律只读；特别是 `yate/editorconfig.py`、`yate/config.py`、`yate/editor.py`、
`yate/flows/document_flows.py` 在本波次不得改动。

## 3. 具体修改

### 3.1 `yate/editor_core/document.py`

1. 导入区（`14` 行附近）在 `from yate.editor_core.encoding import ...` 后追加：
   `from yate.editorconfig import EditorConfigValues`（L0→L0 纯数据依赖，无环）。
2. 新增两个纯函数（放在 `_stat_fingerprint` 之后、`class Document` 之前，约 25 行）：
   - `_apply_trailing_whitespace(text: str) -> str`：
     `return "\n".join(line.rstrip(" \t") for line in text.split("\n"))`
     （只去空格/tab；buffer 内部恒为 LF 规范化文本，行内空白与缩进不动）。
   - `_apply_final_newline(text: str, insert: bool) -> str`：
     `insert` 为 `True` → `text.rstrip("\n") + "\n"`（空文本得 `"\n"`）；
     为 `False` → `text.rstrip("\n")`。
3. `Document.__init__`（`47-106`）在 `self.fingerprint` 之后追加字段并写英文注释：
   ```python
   self.trim_trailing_whitespace: bool | None = None
   self.insert_final_newline: bool | None = None
   self.max_line_length: int | None = None
   self.editorconfig_sources: tuple[Path, ...] = ()
   self.editorconfig_values: EditorConfigValues | None = None
   ```
   全部默认值保证未命中 `.editorconfig` 的 `Document` 行为逐字不变。
4. `Document.save`（`341-451`）在 `text = self.buffer.get_text()`（`394`）之后、`original = self._original_eols`（`401`）之前插入：
   ```python
   # EditorConfig save policies apply to written bytes only; the buffer
   # itself and its edit baseline stay untouched.
   if self.trim_trailing_whitespace is True:
       text = _apply_trailing_whitespace(text)
   if self.insert_final_newline is True:
       text = _apply_final_newline(text, True)
   elif self.insert_final_newline is False:
       text = _apply_final_newline(text, False)
   policy_active = (
       self.trim_trailing_whitespace is not None
       or self.insert_final_newline is not None
   )
   ```
   并把 `401-411` 的混合 EOL 条件改为：
   ```python
   if (
       not policy_active
       and original is not None
       and not self.modified
       and len(original) == len(text.split("\n"))
   ):
       text = "".join(
           line + eol for line, eol in zip(text.split("\n"), original)
       )
   elif self.eol != "\n":
       text = text.replace("\n", self.eol)
   ```
   `encode_text(text, self.encoding)`（`412`）及其后原子写盘逻辑一字不动。
   **顺序严格为：去尾随空白 → 处理末尾换行 → 按 eol 转换 → 编码写出。**

### 3.2 `yate/session.py`

1. 导入区（`32-37`）在 `from yate.config import YateConfig` 后追加：
   `from yate.editorconfig import resolve_editorconfig_values`。
2. 在 `apply_buffer_options`（`368-371`）之后新增方法：
   ```python
   def apply_editorconfig(self, doc: Document, *, detected: bool) -> None:
       """Apply .editorconfig overrides to *doc* opened at a real path.

       *detected* marks documents loaded from disk, whose probed encoding
       and EOL outrank .editorconfig charset / end_of_line.  Unnamed buffers
       never reach this method.
       """
       path = doc.path
       if path is None:
           return
       values = resolve_editorconfig_values(path)
       doc.editorconfig_sources = values.sources
       doc.editorconfig_values = values
       if values.use_spaces is not None:
           doc.buffer.use_spaces = values.use_spaces
       if values.tab_width is not None:
           doc.buffer.tab_width = values.tab_width
       doc.trim_trailing_whitespace = values.trim_trailing_whitespace
       doc.insert_final_newline = values.insert_final_newline
       doc.max_line_length = values.max_line_length
       if not detected:
           if values.encoding is not None:
               doc.encoding = values.encoding
           if values.eol is not None:
               doc.eol = values.eol
   ```
   注意：无命中时 `values` 各字段为 `None`，上述分支全部不执行；`doc.editorconfig_sources` 为 `()`，
   与改动前状态语义等价。
3. 在 `open`（`402` `self.apply_buffer_options(doc.buffer)` 之后）插入：
   `self.apply_editorconfig(doc, detected=path.exists())`。
4. 在 `open_async`（`428` `self.apply_buffer_options(doc.buffer)` 之后）插入：
   `self.apply_editorconfig(doc, detected=exists)`（`exists` 来自 `421` 的 `_inspect()`，避免重复 stat）。
5. `new_buffer`（`461-467`）、`close_active`（`539`）、`close_under`（`558`）创建的 `Document(None, ...)`
   不调用 `apply_editorconfig`，满足「不为无路径 buffer 应用」。

### 3.3 未在本次修改的文件（明确边界）

- `yate/config.py`、`yate/editor.py`、`yate/commands.py`：`:set` 语义与 `OPTION_SPECS` 完全不变。
- `yate/flows/document_flows.py:501`/`568`：统一走 `Document.save`，无需改动。
- `yate/session.py:575-585` `retarget`：不重新应用 `.editorconfig`（非目标，记入主计划 §2）。

## 4. 详细测试用例（`tests/test_editorconfig_application.py`）

使用真实 `tmp_path` 文件系统；`YateConfig()` 默认 `tab_width=4`、`use_spaces=True`。
每条用例三要素齐备。

### 4.1 打开应用与优先级契约

1. `test_open_applies_editorconfig_indent_over_yaterc`
   - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*.py]\nindent_style = tab\nindent_size = 2\n`；
     `config = YateConfig()`（`tab_width=4`、`use_spaces=True`）；`session = EditorSession(config)`；
     目标 `tmp_path / "a.py"` 写 `"x = 1\n"`。
   - 操作：`doc = session.open(path)`。
   - 断言：`doc.buffer.use_spaces is False`、`doc.buffer.tab_width == 2`；`indent_unit(2, False) == "\t"`（缩进单元已生效）。
2. `test_open_async_applies_same_editorconfig_overrides`
   - 前置/fixture：同上配置与目标文件。
   - 操作：`asyncio.run(session.open_async(path))`。
   - 断言：`doc.buffer.use_spaces is False`、`doc.buffer.tab_width == 2`、`doc.editorconfig_sources == (tmp_path / ".editorconfig",)`。
3. `test_open_without_editorconfig_matches_legacy_buffer_options`
   - 前置/fixture：空 `tmp_path`（无 `.editorconfig` 且无上层配置污染——用 `tmp_path` 隔离，断言 `values.sources == ()`）；
     `config.tab_width = 3`、`config.use_spaces = False`。
   - 操作：`doc = session.open(tmp_path / "a.py")`（新建文件）。
   - 断言：`doc.buffer.tab_width == 3`、`doc.buffer.use_spaces is False`、
     `doc.trim_trailing_whitespace is None`、`doc.insert_final_newline is None`、
     `doc.max_line_length is None`、`doc.encoding == "utf-8"`、`doc.eol == "\n"`。
4. `test_new_buffer_never_applies_editorconfig`
   - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\nindent_size = 2\nmax_line_length = 80\n`；
     `session = EditorSession(YateConfig())`。
   - 操作：`doc = session.new_buffer()`。
   - 断言：`doc.path is None`、`doc.buffer.tab_width == 4`、`doc.max_line_length is None`、
     `doc.editorconfig_sources == ()`。
5. `test_existing_file_detected_encoding_and_eol_outrank_editorconfig`
   - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\ncharset = utf-16le\nend_of_line = crlf\nindent_size = 2\n`；
     目标 `tmp_path / "a.txt"` 写 `encode_text("hello\r\n", "utf-8-sig")`（BOM + CRLF 的真实探测结果）。
   - 操作：`doc = session.open(path)`。
   - 断言：`doc.encoding == "utf-8-sig"`、`doc.eol == "\r\n"`（探测胜出，未被 charset/end_of_line 覆盖），
     同时 `doc.buffer.tab_width == 2`（缩进仍被覆盖）。
6. `test_new_file_uses_editorconfig_charset_and_end_of_line_then_saves`
   - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\ncharset = utf-8-bom\nend_of_line = crlf\n`；
     目标 `tmp_path / "new.txt"` **不存在**。
   - 操作：`doc = session.open(path)`；`doc.buffer.insert_text("alpha\n")`；`doc.save()`。
   - 断言：`doc.encoding == "utf-8-sig"`、`doc.eol == "\r\n"`；
     `path.read_bytes() == b"\xef\xbb\xbfalpha\r\n"`。
7. `test_invalid_indent_value_falls_back_to_yaterc`
   - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\nindent_size = 32\nindent_style = weird\n`；
     `config.tab_width = 6`、`config.use_spaces = False`。
   - 操作：`doc = session.open(tmp_path / "a.txt")`。
   - 断言：`doc.buffer.tab_width == 6`、`doc.buffer.use_spaces is False`（非法项忽略并回退 yaterc）。
8. `test_open_async_existing_file_keeps_detected_encoding`
   - 前置/fixture：同用例 5 的文件与 `.editorconfig`。
   - 操作：`asyncio.run(session.open_async(path))`。
   - 断言：`doc.encoding == "utf-8-sig"`、`doc.eol == "\r\n"`、`doc.buffer.tab_width == 2`。

### 4.2 保存策略端到端

9. `test_save_trims_trailing_spaces_and_tabs_only`
   - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\ntrim_trailing_whitespace = true\n`；
     目标 `tmp_path / "a.txt"` 写 `"  keep  \t\n\ttab end \nline\n"`。
   - 操作：`doc = session.open(path)`；`doc.save()`。
   - 断言：`path.read_bytes() == b"  keep\n\ttab end\nline\n"`（行首缩进与行内空白保留，仅行尾空格/tab 去除）；
     `doc.buffer.get_text()` 仍为原始文本（buffer 未被保存策略改写）。
10. `test_save_insert_final_newline_true_and_false_combinations`
    - 前置/fixture：配置 `[*] trim_trailing_whitespace = true\ninsert_final_newline = true\n` 与
      独立目录 `[*] trim_trailing_whitespace = true\ninsert_final_newline = false\n`；
      目标内容 `"a  \n\n"`（末尾多个换行）。
    - 操作：分别 `session.open` 后 `doc.save()`。
    - 断言：`true` 分支 `path.read_bytes() == b"a\n"`（恰好一个末尾换行）；
      `false` 分支 `path.read_bytes() == b"a"`（无末尾换行）；两分支都去除了行尾空白。
11. `test_save_policy_preserves_crlf_roundtrip`
    - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\nend_of_line = crlf\ntrim_trailing_whitespace = true\ninsert_final_newline = true\n`；
      已存在 `a.txt` 写 `b"one  \r\ntwo\r\n"`（探测出 CRLF）。
    - 操作：`doc = session.open(path)`；`doc.save()`。
    - 断言：`path.read_bytes() == b"one\r\ntwo\r\n"`（行尾空白去除、CRLF 不破坏、末尾恰好一个 CRLF）。
12. `test_save_policy_handles_mixed_eol_file_without_noop_replay`
    - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\ntrim_trailing_whitespace = true\n`；
      已存在 `mixed.txt` 写 `b"a \r\nb \nc\r\n"`（混合 EOL，探测 CRLF 主导）。
    - 操作：`doc = session.open(path)`；`doc.save()`。
    - 断言：`path.read_bytes() == b"a\r\nb\nc\r\n"`（策略生效时不再走 `_original_eols` 无修改回放；
      行尾空白按主导 EOL 转换去除）。
13. `test_save_policy_preserves_bom_roundtrip`
    - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\ntrim_trailing_whitespace = true\ninsert_final_newline = true\n`；
      已存在 `bom.txt` 写 `encode_text("中文  \n", "utf-8-sig")`。
    - 操作：`doc = session.open(path)`；`doc.save()`。
    - 断言：`path.read_bytes() == encode_text("中文\n", "utf-8-sig")`（BOM 往返，去尾随空白生效）。
14. `test_save_without_editorconfig_keeps_mixed_eol_noop_byte_identical`
    - 前置/fixture：空 `tmp_path`；已存在 `mixed.txt` 写 `b"a\r\nb\nc\r\n"`。
    - 操作：`doc = session.open(path)`；`doc.save()`（未修改 buffer）。
    - 断言：`path.read_bytes() == b"a\r\nb\nc\r\n"`（逐字一致，既有 `_original_eols` 回放不受影响）。
15. `test_save_as_uses_open_doc_policies`
    - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\ninsert_final_newline = true\n`；
      目标 `a.txt` 写 `b"x"`；`session.open(path)`。
    - 操作：`doc.save(tmp_path / "b.txt")`。
    - 断言：`(tmp_path / "b.txt").read_bytes() == b"x\n"`，`doc.path == tmp_path / "b.txt"`。

### 4.3 兼容既有契约

16. `test_set_fileformat_still_overrides_opened_document_eol`
    - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true\n[*]\nend_of_line = crlf\n`；
      新建 `a.txt`（不存在），`doc = session.open(path)` 得 `doc.eol == "\r\n"`。
    - 操作：通过 `Editor.set_fileformat` 等价调用 `doc.set_eol("\n")` 后 `doc.buffer.insert_text("a\n")` 并 `doc.save()`。
    - 断言：`path.read_bytes() == b"a\n"`（`:set` 通道语义不变，仍可覆盖当前文档）。

## 5. 验收命令

```powershell
.venv\Scripts\python.exe -m pytest tests/test_editorconfig_application.py -q
.venv\Scripts\python.exe -m pytest tests/test_session.py tests/test_editor_core.py tests/test_set_encoding_options.py tests/test_document_chunked.py tests/test_document_fingerprint.py -q
.venv\Scripts\python.exe -m pyright yate/editor_core/document.py yate/session.py tests/test_editorconfig_application.py
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

通过判定：全部退出码 0、pyright strict 零诊断、既有保存/编码/会话测试无断言放宽且无回退。

## 6. 风险与回滚路径

| 风险 | 缓解 |
|---|---|
| 仓库自带 `.editorconfig` 使仓库内文件的保存字节变化 | 未声明策略时 `None` 全跳过；wave-2 全量 `pytest` 回归，若某既有测试因打开仓库文件受影响则在该测试内显式关闭策略，不放宽断言 |
| `insert_final_newline=true` 对空文本写入 `"\n"` 引发争议 | §3.1 明确「空文本得 `\n`」，并在用例 10 覆盖非空；如评审裁定空文件保持空，只需改 `_apply_final_newline` 一行并补用例 |
| `Document` 导入 `EditorConfigValues` 引入 L0→L0 边 | `editorconfig.py` 不 import `editor_core`，无环；架构测试 `#33 test_no_unregistered_upward_imports` 判 0 层→0 层合法 |
| BOM / 混合 EOL 往返被破坏 | 策略仅在启用时跳过 `_original_eols` 回放，EOL 转换与 `encode_text` 一字不动；用例 11-14 逐一钉住 |

回滚：`git revert` 本子计划对应提交即可完整恢复 `document.py` 与 `session.py` 的改动。
