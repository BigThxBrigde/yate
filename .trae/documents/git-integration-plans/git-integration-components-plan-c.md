# plan-c：L2 组件端点（statusbar / view gutter / explorer / file manager）— wave-2

- 所属波次：**wave-2**（依赖 plan-a 的类型；与 wave 内其他计划无并行项）
- 触发条款：R3（组件只接受具体协作者/回调）、R13（主题自持，L3 不直改样式）、
  R4 反向合法（L2→L0 import 允许，先例 explorer.py:23 import services.workspace）；
  §三.7 体量豁免两处同步（view.py、file_manager/screen.py 两行由本计划回填）。
- 设计要点：本计划只**开注入端点 + 组件内消费**，缺省 `None` 时行为与现状逐字节一致
  （未接线即零影响），接线在 plan-d。

## 一、输入

- plan-a 的 `GitSegment` / `LineMarks` / `GitFileKind`（yate/services/git.py）；
- 调研事实：statusbar.py:88-107（recording_label 注入先例）、:184-205（指纹短路）、
  :210-211（rec chip 渲染位）；view.py:91-128（构造回调）、:640-666（gutter mark 块）、
  :493-495（gutter 宽度，**不改**——git mark 复用既有单格）；explorer.py:218-226（_label）、
  :272-296（_retheme 重贴标签）；model.py:177-218（build_row_text）；
  screen.py:409-431（_rebuild_rows）。

## 二、独占文件清单

| 文件 | 动作 | 行数影响（splitlines 口径） |
|---|---|---|
| yate/editor_components/statusbar.py | 修改 | 275 → ~300（非豁免文件，<800 ✓） |
| yate/editor_components/view.py | 修改 | 891 → 实测 N1（回填两处表） |
| yate/editor_components/explorer.py | 修改 | 479 → ~515（<800 ✓） |
| yate/editor_components/file_manager/model.py | 修改 | 330 → ~355（<800 ✓） |
| yate/editor_components/file_manager/screen.py | 修改 | 1017 → 实测 N2（回填两处表） |
| tests/test_git_statusbar.py / test_git_gutter.py / test_git_explorer.py / test_git_file_manager.py | 新增 | — |
| tests/test_architecture.py | 仅改 `SIZE_EXEMPT_LINE_COUNTS` 两行数值 | — |
| .trae/rules/architecture-boundaries.md | 仅 §三.7 表 view/screen 两行数值 + 各文件 bullet 追加复测注记 | — |

## 三、具体修改

### 3.1 statusbar.py（git 段）

1. 导入：icons 行（:35）追加 `BRANCH`；新增 `from yate.services.git import GitSegment`。
2. `__init__`（:92 后）加参 `git_segment: Callable[[], GitSegment | None] | None = None`，
   属性赋值仿 recording_label（:105-107 注释风格：pull model，None = 无 git 段）。
3. `refresh_status`：
   - rec_text 块（:141-145）之后，同型 try/except 拉取 `git_seg`（异常 → None +
     `log.exception("status git segment provider failed")`，永不 crash bar）；
   - 文本 `git_plain = f"{BRANCH} {git_seg.label}" if git_seg else ""`；
     dirty 点用既有 `DOT`：clean 绿 / dirty 黄；
   - 指纹元组（:184-202）追加 `(git_seg.label, git_seg.dirty) if git_seg else None`；
   - 渲染（rec_text 段 :210-211 之后）：
     `text.append(f" {git_plain}", style=f"bold {t.on_accent} {bar}")`，
     随后 dirty/clean 点 `text.append(f" {DOT}", style=f"bold {t.yellow if dirty else t.green} {bar}")`；
   - 宽度预算：`git_cells = theme.cell_len(git_plain) + 4 if git_seg else 0`，
     计入 name_budget（:215-218 减项）与 used（:233-237 加项），防左半区溢出。

### 3.2 view.py（gutter 单格，诊断优先）

1. 导入：`from yate.services.git import LineMarks`。
2. `__init__`（:102 `wrap_enabled` 参数后）加参
   `git_marks: Callable[[Document], LineMarks | None] | None = None`；
   存 `self._git_marks`，注释说明 None（未接线/非仓库/未跟踪）= 零开销原渲染。
3. gutter 块（:640-666）：在 `else: mark = " "` 分支内、`num_color` 赋值后追加——

```python
        if mark == " " and self._git_marks is not None:
            marks = self._git_marks(self.doc)
            if marks is not None:
                last = buf.line_count - 1
                if logical_y in marks.added:
                    mark, git_color = "\u2503", t.green
                elif logical_y in marks.modified:
                    mark, git_color = "\u2503", t.yellow
                elif any(min(r, last) == logical_y for r in marks.deleted):
                    mark, git_color = "\u2503", t.orange
```

   字形 `┃`（U+2503）与色值进**字符串字面量/代码**，注释保持 ASCII（守卫 #34）；
   `mark_style`（:659-662）的 color 改为 `git_color` 变量参与（诊断分支优先，git 仅填
   空位——天然不叠格，裁决 1/2 落地）。删除行号由服务给原始后继行号，view 侧
   `min(r, last)` 钳位（EOF 删除标末行）。
4. 回填体量：改毕 `splitlines()` 实测 N1，同步
   `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS["editor_components/view.py"]` 与
   `architecture-boundaries.md` §三.7 表 `editor_components/view.py` 行，并在该文件
   豁免 bullet 末尾追加 `2026-11-30 git-integration plan-c re-measure N1 lines` 注记。

### 3.3 explorer.py（树着色）

1. 导入：`from yate.services.git import GitFileKind`；模块级色映射表
   （`_git_name_style(kind, t) -> str | None` 私有函数，返回 rich style 串）：
   ADDED→`t.green`、MODIFIED/RENAMED→`t.yellow`、UNTRACKED→`t.orange`、
   UNMERGED→`f"bold {t.red}"`、DELETED→`f"{t.red} strike"`。
2. `__init__`（:74 `window_prefix` 后）加参
   `status_of: Callable[[Path], GitFileKind | None] | None = None`。
3. `_label`（:218-226）**staticmethod → 实例方法**（四处调用点 :133/:203/:238/:285 均已
   经 `self._label`，零调用方改动）；文件行：`style = self._git_style(path) or t.fg`；
   目录行：聚合色命中时替换 accent，否则保持 accent。`_git_style` 内部走
   `self._status_of(path)`（None 回调 → None）。
4. 新增公共方法 `refresh_git_colors()`：复用 `_retheme` 的 walk 主体
   （逐节点 `node.label = self._label(...)`），不动滚动条/背景/结构——供 GitFlows
   状态变化时轻量重绘（避免 refresh_tree 全量重列目录）。
5. 主题切换：`_retheme`（:272-296）已重贴标签，git 色随 `theme.active()` 自动更新 ✓（R13）。

### 3.4 file_manager/model.py

1. 导入 `GitFileKind`；新增纯函数
   `git_row_style(kind: GitFileKind | None, t: Theme) -> str | None`（映射同 3.1 表，
   与 explorer 一致；两处各自持有，不建共享"类型层"——§三.1 红线）。
2. `build_row_text`（:177-218）加参 `git_style: str | None = None`：
   文件行 name span `style=git_style or 默认`；目录行 name span `style=git_style or accent`。

### 3.5 file_manager/screen.py

1. 导入 `GitFileKind`、`git_row_style`；`__init__` 加参
   `git_kind: Callable[[Path], GitFileKind | None] | None = None`。
2. `_rebuild_rows`（:409-431）：循环内
   `git_style = git_row_style(self._git_kind(entry.path) if self._git_kind else None, theme.active())`，
   传入 `build_row_text(..., git_style=git_style)`；`_theme_repaint`/刷新路径既有
   `_rebuild_rows` 调用即随主题更新（R13）。
3. 盘符行/工作区外：`git_kind` 对 repo 外路径返回 None → 不着色（裁决 4）。
4. 回填体量：同 3.2 方式更新两处表 screen.py 行（1017→实测 N2）+ 注记。

## 四、测试用例

### tests/test_git_statusbar.py（fixture 仿 tests/test_macro_statusbar.py 的 StatusBar 构造）

| 用例名 | 三要素 |
|---|---|
| `test_statusbar_git_segment_renders_branch_and_dirty` | 注入 `lambda: GitSegment("main", True)`；挂载后取 `status_bar._Static` 渲染 Text；断言 plain 含 "main" 与 DOT、dirty 点 style 含 t.yellow |
| `test_statusbar_git_segment_clean_uses_green` | `GitSegment("dev", False)`；断言点 style 含 t.green |
| `test_statusbar_no_git_segment_renders_unchanged` | 回调 None；断言渲染文本与不传参构造逐字符相等 |
| `test_statusbar_git_provider_raises_degrades_silently` | 回调 raise RuntimeError；断言 refresh_status 不抛、无 git 段、caplog 含 "git segment provider failed" |
| `test_statusbar_git_fingerprint_skips_rebuild` | 同值两次 refresh_status；断言第二次后 `self._last_fingerprint` 相同且 update 调用计数不增（monkeypatch `update` 计数） |
| `test_statusbar_git_colors_follow_theme_switch` | 渲染后 `theme.set_theme("latte")`；断言重绘且色取新主题 green/yellow 值 |

### tests/test_git_gutter.py（fixture 仿 tests/test_app_render.py 无头 EditorView 构造 + 假 Document）

| 用例名 | 三要素 |
|---|---|
| `test_gutter_git_mark_renders_when_no_diagnostic` | LineMarks(modified={0})，lsp 无诊断；render_line(0) 的 Strip 第 4 段 mark == "┃" 且 style.color == t.yellow |
| `test_gutter_diagnostic_wins_over_git_mark` | 行有 error 诊断 + LineMarks(added={0})；断言 mark == "✖"（git 不覆盖）、无叠格（mark 段仅 1 字符） |
| `test_gutter_no_double_mark` | 任意组合下断言 gutter mark 单元格 Segment 文本长度恒为 1 |
| `test_gutter_deleted_mark_clamps_to_last_row` | LineMarks(deleted={999})，buffer 3 行；断言第 2 行（0-based）出现 orange "┃" |
| `test_gutter_git_marks_none_keeps_blank_mark` | 回调 None；断言 mark == " "（现状行为不变） |
| `test_gutter_added_mark_green` | LineMarks(added={1})；断言行 1 mark "┃" 色 t.green |

### tests/test_git_explorer.py（fixture 仿 tests/test_explorer.py：tmp 目录树 + Workspace）

| 用例名 | 三要素 |
|---|---|
| `test_explorer_file_row_colored_by_kind` | status_of 固定返回 MODIFIED；refresh_tree 后子节点 label Text 的 name span style == t.yellow |
| `test_explorer_untracked_orange_unmerged_bold_red` | 分别注入 UNTRACKED/UNMERGED；断言 span style 为 t.orange / 含 bold+red |
| `test_explorer_dir_row_aggregates_child_status` | status_of 对目录返回 DELETED（聚合由服务侧）；断言目录行 style 含 strike |
| `test_explorer_status_of_none_keeps_original_styles` | 回调 None；断言 label 与旧构造逐 span 相等 |
| `test_explorer_refresh_git_colors_relabels_in_place` | 记录 `self.root.children` 对象 id；调 refresh_git_colors 后 id 不变、label 色更新 |
| `test_explorer_theme_switch_updates_git_colors` | 注入 MODIFIED，set_theme 切换；断言 name span 色为新主题 yellow |

### tests/test_git_file_manager.py（model 纯函数 + screen 仿 tests/test_file_manager.py 构造）

| 用例名 | 三要素 |
|---|---|
| `test_build_row_text_git_style_overrides_name` | git_style="green"；断言文件 name span style=="green"，无 git_style 时保持默认 |
| `test_git_row_style_maps_all_kinds` | 六种 GitFileKind + None 逐一断言返回串（含 "strike"/"bold"） |
| `test_screen_rows_colored_via_git_kind_callback` | 注入返回 MODIFIED 的回调；_rebuild_rows 后 `_rows[i]` name span 色 yellow |
| `test_file_manager_drive_rows_never_colored` | git_kind 回调对盘符路径返回 None；断言 drive 行 style 仍 accent |

### 架构守卫回归（非新增用例）

本计划**不新增** test_architecture.py 用例（守卫数保持 49）；仅回填
`SIZE_EXEMPT_LINE_COUNTS` 的 view.py/screen.py 两数值与规则 §三.7 表两行（守卫 #46 的
三方一致要求）。R4/R13/T1/T2 守卫自动覆盖新代码形态（组件 import services 为既有合法边）。

## 五、验收命令

```powershell
.venv\Scripts\python.exe -m pyright yate/editor_components/statusbar.py yate/editor_components/view.py yate/editor_components/explorer.py yate/editor_components/file_manager/model.py yate/editor_components/file_manager/screen.py tests/test_git_statusbar.py tests/test_git_gutter.py tests/test_git_explorer.py tests/test_git_file_manager.py
.venv\Scripts\python.exe -m pytest tests/test_git_statusbar.py tests/test_git_gutter.py tests/test_git_explorer.py tests/test_git_file_manager.py -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/test_explorer.py tests/test_file_manager.py tests/test_file_manager_model.py tests/test_macro_statusbar.py tests/test_mode_chip.py tests/test_app_render.py tests/test_theme_palettes.py -q -n auto
```

通过判定：pyright 零诊断；新用例全绿；架构 49 全绿（含 #46 三方一致——两处表已回填）；
既有回归全绿（未接线组件行为不变的直接证据）。

## 六、风险与回滚

- 风险：view.py 渲染热路径新增回调调用 → 仅 `mark == " "` 且回调非 None 时查表，
  dict/frozenset O(1)；`test_gutter_git_marks_none_keeps_blank_mark` 锁零开销路径。
- 风险：`_label` static→instance 漏改外部调用 → 全仓 grep `_label(` 仅 explorer 内 4 处
  （均 self 调用）；tests/test_explorer.py 若直接 `ExplorerTree._label(...)` 静态调用需同步
  （执行时 grep 确认，测试文件归 plan-c 回归面）。
- 风险：screen.py 超 1017 后逼近更多注记漂移 → 两处表同 commit 回填，#46 兜底。
- 回滚：revert 本提交即恢复四组件原行为（端点缺省 None，无跨计划耦合改动）。

## 七、执行期偏差与主代理裁决（2026-11-30，wave-2）

1. `tests/test_explorer.py::test_file_icons_use_fixed_seti_palette` 存在 4 处
   `ExplorerTree._label(...)` 类级静态调用，`_label` 实例化后 TypeError。主代理裁决：
   最小修复——该用例内构造未注入 `status_of` 的实例后走 `tree._label(...)`，
   断言值不变（未注入树保持旧样式，正是本用例语义）；该文件因此并入 plan-c 提交面。
2. view.py git 块前置 `git_color = num_color` 初始化（pyright strict possibly-unbound），
   守卫条件与优先级语义与计划一致。
3. 测试断言形态按 textual 8.2.8 现实落地（`bar.render()` 返回 Content、hex 比较、
   gutter fixture 经 YateApp 构造）；语义与计划表格一致。
4. explorer/model/statusbar 起点行数与计划登记漂移（542/387/314 vs 479/330/275，
   前序波次所致），终值均 <800 不涉豁免；view.py 891→911、screen.py 1017→1030
   两处表已回填（守卫 #46 绿）。

主代理独立复核：11 个定向测试文件合跑全绿（160 passed）、pyright 零诊断、架构 49 passed。
