# 子计划 c — 状态栏与参考列显示 `max_line_length`（wave-3 ∥）

主计划：[`../editorconfig-plan.md`](../editorconfig-plan.md) · 总纲：[`overview.md`](overview.md) ·
issue：`IL6AT1`。本文件内仓库相对路径以 `.trae/documents/editorconfig-plans/` 为基准。

## 1. 输入

- wave-2 产物：`../../../yate/editor_core/document.py` 的 `Document.max_line_length: int | None`
  （由 `EditorSession.apply_editorconfig` 从 `.editorconfig` 的 `max_line_length` 填入；`off` 或非法值 → `None`）。
- 既有代码事实：
  - `../../../yate/editor_components/statusbar.py:188-191`（`meta_plain`）、`217-241`（指纹缓存与短路由）。
  - `../../../yate/editor_components/view.py:576-590`（`render_line` 入口、`view_w` / `gutter_w` / `text_w`）、
    `733-787`（单元格窗口循环与 pad 段）、`311`（`_sync_wrap`）、`../../../yate/editor_components/wrap_layout.py:19`、`91`。
  - `../../../yate/editor_components/theme/themes.py:89`（`fg_dim` 主题色）。
  - `../../../yate/config.py:177-182`（`wrap` 语义，严禁改动）。
- 既有测试样式：`../../../tests/test_statusbar_encoding.py:28-41`（`YateApp.run_test` + 独立 `StatusBar` 渲染）。

## 2. 独占文件清单

| 文件 | 操作 | 备注 |
|---|---|---|
| `../../../yate/editor_components/statusbar.py` | 修改 | `meta_plain` 追加 `Col <n>`，指纹补 `doc.max_line_length` |
| `../../../yate/editor_components/view.py` | 修改 | `render_line` 绘制参考列竖线（仅视觉，不改 wrap） |
| `../../../tests/test_editorconfig_display.py` | 新建 | 状态栏 / 参考列 / `off` / `wrap` 不受影响用例 |

其他文件一律只读；特别是 `yate/editor_components/wrap_layout.py`、`yate/config.py`、
`yate/editor_core/document.py`、`yate/session.py` 在本波次不得改动。

## 3. 具体修改

### 3.1 `yate/editor_components/statusbar.py`

1. 在 `188-191` 的 `meta_plain` 构造中追加参考列片段（仅当 `doc.max_line_length is not None`）：
   ```python
   meta_plain = (
       f"{buf.line_count} lines · {doc.filetype} · {doc.encoding}"
       f" · {eol_indicator(doc)}"
   )
   if doc.max_line_length is not None:
       meta_plain += f" · Col {doc.max_line_length}"
   ```
   未命中/命中 `off` 时 `doc.max_line_length is None`，状态栏文本与改动前**逐字一致**。
2. 在 `217-238` 的 `fingerprint` 元组中，于 `doc.eol_mixed,` 之后插入 `doc.max_line_length,`
   （否则同一版本中切换 `max_line_length` 会命中短路由导致状态栏不刷新）。
3. 调整 `203-210` 的 `include_right` 预算计算：无需改公式，因为 `right_len` 已包含 `meta_plain`；
   窄终端下右侧整块按既有策略隐藏，不新增换行。

### 3.2 `yate/editor_components/view.py`

仅修改 `render_line`（`576-787`），不触碰 `_sync_wrap`、`_wrap`、`wrap_layout.py`：

1. 在 `589-590` 求得 `text_w` 之后计算参考列：
   ```python
   guide_col = doc.max_line_length
   guide_screen = gutter_w + guide_col if guide_col is not None and guide_col >= 0 else -1
   ```
2. 在 `751` 的 `for cell_idx in range(start, end):` 之前求 `guide_idx = start + guide_col`
   （仅当 `guide_col is not None and 0 <= guide_col < text_w` 时有效，否则 `None`）。
3. 在单元格循环内 `ch = cells[cell_idx] if cell_idx < n_cells else " "`（`755`）之后：
   若 `guide_idx is not None and cell_idx == guide_idx and (not ch or ch == " ")`，
   将 `ch = "│"` 且 `style = Style(color=t.fg_dim, bgcolor=line_bg or t.bg)`。
   内容非空时保持原字符与原样式（绝不覆盖代码内容）。
4. 在 `783-786` 的 pad 段，若 `guide_col is not None and 0 <= guide_col < text_w`
   且 `guide_idx is None or guide_idx >= end`（即参考列落在空白 padding 区），
   计算 `guide_offset = guide_col - used`（`used = end - start`）：
   当 `0 <= guide_offset < pad` 时，把原单段 `" " * pad` 替换为三段：
   - `" " * guide_offset`（原 pad 背景）
   - `"│"`（`Style(color=t.fg_dim, bgcolor=line_bg or t.bg)`）
   - `" " * (pad - guide_offset - 1)`（原 pad 背景）。
   竖线屏幕列恰为 `gutter_w + guide_col`，与内容区/软换行窗口的竖线在同一逻辑列上对齐。
5. R13 合规：颜色来自 `theme.active().fg_dim`，组件自持上色，L3 不直改 widget 样式；
   R15 合规：未新增可滚动组件，滚动条调用不变。

### 3.3 不改动的语义

- `config.wrap` 与 `WrapLayout` 的行宽折行完全不变；`max_line_length` 只画 1 列视觉参考线。
- `max_line_length = off` / 非法值 → `doc.max_line_length is None` → 无竖线、无状态栏 `Col` 片段。

## 4. 详细测试用例（`tests/test_editorconfig_display.py`）

沿用 `../../../tests/test_statusbar_encoding.py:28-41` 的 `YateApp.run_test` 模式与
`EditorView.render_line` 单独渲染断言；全部使用 `tmp_path`。

### 4.1 状态栏

1. `test_statusbar_shows_reference_column_when_set`
   - 前置/fixture：`.editorconfig` 写 `root = true\n[*]\nmax_line_length = 100\n`；
     目标 `tmp_path / "a.py"` 写 `"x = 1\n"`；`app = YateApp(target=path)`，`async with app.run_test(size=(160, 24)) as pilot: await pilot.pause()`；
     用 `app.editor.status_bar` 或按 `test_statusbar_encoding.py` 构造独立 `StatusBar`。
   - 操作：调用 `bar.refresh_status()` 并取 `str(bar.render())`。
   - 断言：`"Col 100" in rendered`；`"LF" in rendered`；`"utf-8" in rendered`。
2. `test_statusbar_hides_reference_column_when_off_or_absent`
   - 前置/fixture：三个独立目标：无 `.editorconfig` 目录、`max_line_length = off` 目录、`max_line_length = 0` 目录。
   - 操作：分别打开并 `bar.refresh_status()` 取 `str(bar.render())`。
   - 断言：三种情况均 `"Col " not in rendered`。
3. `test_statusbar_refresh_invalidates_cache_when_max_line_length_changes`
   - 前置/fixture：打开一个无 `.editorconfig` 的目标并渲染一次；随后手动设置
     `doc.max_line_length = 80`（模拟解析结果变化）。
   - 操作：再次 `bar.refresh_status()` 并取 `str(bar.render())`。
   - 断言：第二次渲染包含 `"Col 80"`（指纹已包含 `max_line_length`，短路由不会漏刷）。

### 4.2 参考列竖线与 wrap 隔离

4. `test_view_renders_reference_guide_at_exact_column`
   - 前置/fixture：`.editorconfig` 写 `root = true\n[*]\nmax_line_length = 10\n`；
     目标写 `"abc\n"`；`app = YateApp(target=path)`，`async with app.run_test(size=(80, 10)) as pilot: await pilot.pause()`；
     取 `view = app.editor.view`，读取 `gutter_w = view.gutter_width()`，`strip = view.render_line(0)`。
   - 操作：把 `strip` 拼接为字符串 `row = "".join(seg.text for seg in strip)`。
   - 断言：`row[gutter_w + 10] == "│"`；`row[:gutter_w + 10]` 不含 `"│"`；`row.count("│") == 1`。
5. `test_view_does_not_overwrite_content_at_guide_column`
   - 前置/fixture：`.editorconfig` 写 `root = true\n[*]\nmax_line_length = 3\n`；
     目标写 `"abcdef\n"`；`view.render_line(0)`。
   - 操作：拼 `row` 并取内容区 `row[gutter_w:gutter_w + 6]`。
   - 断言：内容区仍为 `"abcdef"`（内容字符未被竖线覆盖），且 `row[gutter_w + 3] == "f"`。
6. `test_view_reference_guide_absent_when_off`
   - 前置/fixture：`.editorconfig` 写 `root = true\n[*]\nmax_line_length = off\n`；目标写 `"abc\n"`。
   - 操作：`view.render_line(0)` 拼 `row`。
   - 断言：`"│" not in row`。
7. `test_max_line_length_does_not_change_wrap_layout`
   - 前置/fixture：`.editorconfig` 写 `root = true\n[*]\nmax_line_length = 10\n`；
     目标写一行 60 字符 `"x" * 60 + "\n"`；
     `config = load_config([])`（`wrap=False`），`app = YateApp(target=path, config=config)`。
   - 操作：先断言 `app.editor.config.wrap is False`、视图总显示行数
     `view._wrap.total_display_rows() == 1`（或等价公开布局属性）；
     再调用 `app.editor.set_soft_wrap(True)` 并断言折行行数大于 1；
     然后调用 `app.editor.set_soft_wrap(False)` 与 `bar.refresh_status()`。
   - 断言：`max_line_length` 的存在从未改变 `config.wrap` 的切换结果，状态栏 `Col 10` 仍可见；
     `Toggle soft wrap` 行为与未配置 `max_line_length` 时一致。
   - 实现提示：若 `WrapLayout` 无 `total_display_rows`，改用 `view.render_line(y)` 对 y=0..3 的显示行数与
     `view._wrap.display_to_logical(y)` 非空个数断言（按实际 API 选取，禁止放宽断言）。

## 5. 验收命令

```powershell
.venv\Scripts\python.exe -m pytest tests/test_editorconfig_display.py -q
.venv\Scripts\python.exe -m pytest tests/test_statusbar_encoding.py tests/test_soft_wrap_config.py tests/test_git_statusbar.py tests/test_macro_statusbar.py -q
.venv\Scripts\python.exe -m pyright yate/editor_components/statusbar.py yate/editor_components/view.py tests/test_editorconfig_display.py
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
```

通过判定：全部退出码 0、pyright strict 零诊断、`R13` / `R15` / `#58`（R9 id 同步）守卫全绿、
既有状态栏与软换行测试无回退。

## 6. 风险与回滚路径

| 风险 | 缓解 |
|---|---|
| 竖线覆盖代码字符或改变宽字符对齐 | 仅在单元格为空/空格时替换为 1 个 `"│"`；宽字符首/次半格分支逻辑不动 |
| 状态栏指纹未更新导致短路由漏刷 | 指纹元组必须加入 `doc.max_line_length`；用例 3 钉住 |
| `wrap` 折行被误改 | 只改 `render_line` 的绘制段，不动 `_sync_wrap` / `WrapLayout`；用例 7 钉住 |
| 窄终端下 `Col` 片段挤压既有信息 | 沿用 `include_right` 整体预算策略，不放宽既有测试断言 |

回滚：`git revert` 本子计划对应提交；`statusbar.py` / `view.py` 恢复原状，无数据迁移。
