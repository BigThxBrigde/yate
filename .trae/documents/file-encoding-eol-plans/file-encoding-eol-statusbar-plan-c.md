# Sub-plan C: 状态栏编码与换行形态指示（wave-2 ∥ plan-b）

> 唯一规范来源：../overview.md。依赖 wave-1 的 `Document.eol_mixed`。

## 输入与依赖

- 输入：issue IL678W §二.4、§三状态栏验收；总纲 §三.3。
- 依赖：wave-1 的 `Document.eol_mixed` 与 `Document.encoding`。
- 架构边界：L2 组件自持（R13）；不 import L3/L4，不新增 `Protocol` / `TYPE_CHECKING`；只改 `statusbar.py` 从 `session.doc` 读取已有纯数据。

## 独占文件清单

- `yate/editor_components/statusbar.py`
- `tests/test_statusbar_encoding.py`（新增）
- `tests/test_git_statusbar.py`（仅在需要时追加，不改既有断言）
- `tests/test_macro_statusbar.py`（仅在需要时追加，不改既有断言）

## 具体修改（定位到行号）

1. 新增模块级纯函数 `eol_indicator(doc: Document) -> str`（放在 `mode_chip` 之后，带英文 docstring）：
   - `if doc.eol_mixed: return "MIXED"`
   - `{"\r\n": "CRLF", "\n": "LF", "\r": "CR"}.get(doc.eol, "LF")`
2. `refresh_status`（:176）：`meta_plain = f"{buf.line_count} lines · {doc.filetype} · {doc.encoding} · {eol_indicator(doc)}"`。
3. `refresh_status` 指纹元组（:202-221）：在 `doc.encoding` 后追加 `doc.eol, doc.eol_mixed`，保证 `:set fileformat` 切换后即使行数和编码不变也会重建文本。

> 注：`right_len` 已在 :186 由 `right_plain` 计算，宽度预算自动包含新指标；无需改动宽度逻辑。

## 详细测试用例（新建 `tests/test_statusbar_encoding.py`）

复用 `tests/test_git_statusbar.py` 的 `StatusBar` 构造方式（一个 headless `EditorSession` + 最小 LspManager/KeymapSet/PromptBar 或按其 fixture 形态构造），断言 `bar.render()` 文本：

1. `test_statusbar_shows_crlf_for_pure_crlf_document`：arrange `Document.open` 纯 CRLF 文件；act `bar.refresh_status()`；assert `"CRLF"` 与 `doc.encoding` 出现在渲染文本中。
2. `test_statusbar_shows_lf_for_pure_lf_document`：arrange 纯 LF；assert `"LF"` 出现、`"MIXED"` 不出现。
3. `test_statusbar_shows_mixed_for_mixed_eol_document`：arrange 同时含 CRLF 与 LF；assert `"MIXED"` 出现。
4. `test_statusbar_shows_decoded_encoding_name`：参数化 `("utf-8-sig", "utf-16-le", "gbk")` 样本；assert 渲染文本包含对应编码名。
5. `test_statusbar_refreshes_when_eol_or_encoding_changes`：同一 doc 先 `doc.eol = "\r\n"; doc.eol_mixed = False` → `refresh_status()` → 断言 `"CRLF"`；再 `doc.eol = "\n"` → `refresh_status()` → 断言 `"LF"` 且不残留 `"CRLF"`（钉住指纹元组更新）。

## 验收命令

```powershell
.venv\Scripts\python.exe -m pyright yate/editor_components/statusbar.py tests/test_statusbar_encoding.py
.venv\Scripts\python.exe -m pytest tests/test_statusbar_encoding.py tests/test_git_statusbar.py tests/test_macro_statusbar.py -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
```

## 风险与回滚

- 风险：新指标增加 5–8 显示单元格，窄视口下右侧段被隐藏；这属于既有 `include_right` 预算机制的自然行为，不破坏布局。
- 回滚：`git checkout -- yate/editor_components/statusbar.py` 并删除 `tests/test_statusbar_encoding.py`。
