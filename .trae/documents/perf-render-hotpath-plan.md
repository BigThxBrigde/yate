# perf-render-hotpath 方案（渲染热路径性能修复）

- 分支：`feature/enh-perf-render-hotpath`（worktree `D:\Programming\yate-perf-render-hotpath`）
- 日期：2026-12-03　状态：已批准（用户指令"无人值守，走闭环流程，执行修复"，即预批执行；2026-12-03）
- 输入：性能专项评审（含自我批判）问题清单 #1–#5（修复）；#6–#7（登记待办，不修）
- 文档形态说明：按用户任务书要求落盘为**单一方案文档**（含波次表），
  不拆 `<task>-plans/` 子文件夹——本任务 5 个修复点彼此独立、单文件可并行，
  波次纪律在本文档 §四 内执行；若执行阶段需要派发并行子代理，
  以本文档 §五 各 plan 为互不重叠的独占文件清单（subagent-workflow 口径）。

---

## 一、目标与非目标

### 目标

1. **#1 [major]** 消除 `view.py:716` 逐 cell 新建 rich Style：`Theme.syntax_style`
   按 `(kind, bgcolor)` memoize，80×40 视口每帧 ≈8.9ms 的 Style 构造降为
   首帧后 O(1) 查表。
2. **#2 [major]** 渲染路径不再同步执行 `git diff` 子进程：`GitService` 提供
   仅读缓存端点，未命中返回 miss 信号并交由 `GitFlows` 异步补热 + 强制重绘；
   失败的 diff 也入缓存，杜绝"每帧 40 次 diff spawn"的最坏形态。
3. **#3 [major]** `terminal.py:396-407` 逐 cell Style 构造改为主视图级 memo
   （主题身份失效），并把 `style != current` 比较改为 memo 下的同一性比较。
4. **#4 [minor]** `manager.py:546` 每击键 O(全文) 行快照比对改为
   `buffer.dirty_range`（peek，不消费）廉价门：pending 区间证明文本已变，
   仅在区间已被渲染消费后才回退精确比对。
5. **#5 [minor]** `view.py:666-668` 每可见行重建 git 删除行 clamp 集合，改为
   按 `LineMarks` 身份 + `line_count` 缓存（`_match_buckets` 先例）。

### 非目标（登记待办，本轮不修）

- **#6 [minor]** `editor_syntax/engine.py:139-143` tree-sitter 路径整文档
  regex 重扫（worker 线程内后台 CPU 成本；动语法引擎回归风险高）。
- **#7 [minor]** `chunked_flows.py:115` 渲染线程同步读 256KB chunk
  （docstring 已声明设计取舍）。
- 不改分层与高亮缓存架构；不新增 Protocol / TYPE_CHECKING / EventBus；
  不改 `LineMarks` 数据形状（frozen dataclass of frozensets，保持不变）。

### 硬约束（验收门槛）

pyright strict 零诊断；`from __future__ import annotations`；`editor_components/*`
不得 import `yate.editor` / `yate.app`（R3）；日志惰性 `%` 占位（R12）；
禁止裸 except；`tests/test_architecture.py` 全绿；分支覆盖率 ≥75%；
新增/修改代码均有对应测试；验收命令一律在 worktree 内以
`.venv\Scripts\python.exe` 执行。

---

## 二、调研事实清单（文件:行号，均已实读取证）

| # | 事实 | 位置 |
|---|---|---|
| F1 | `render_line` 逐 cell 调 `_cell_style` → `t.syntax_style(kind, bgcolor=...)` 每次新建 `Style`；`syntax_style` 无任何缓存 | [view.py:716](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/view.py#L716)、[view.py:915](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/view.py#L915)、[themes.py:129-139](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/theme/themes.py#L129-L139) |
| F2 | `Theme` 是 `@dataclass(frozen=True)`，实例不可变 → 实例级 memo 不可能过期；`extra: dict` 字段已存在（`field(default_factory=...)`），`compare=False` 字段不参与 `__hash__` | [themes.py:66-67](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/theme/themes.py#L66-L67)、[themes.py:121](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/theme/themes.py#L121) |
| F3 | `syntax_style` 另一调用点：`preview.py:164`（bg 默认 None）→ memo 放在 `Theme` 上可同时覆盖两处 | yate/editor_components/preview.py:164 |
| F4 | 渲染路径 `self._git_marks(self.doc)` 每可见行调用 → `GitFlows.line_marks` → `GitService.line_marks` → 缓存未命中同步 `self._runner([*_DIFF_ARGV, rel], state.root)` | [view.py:660-661](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/view.py#L660-L661)、[git_flows.py:171-175](file:///D:/Programming/yate-perf-render-hotpath/yate/flows/git_flows.py#L171-L175)、[git.py:426-434](file:///D:/Programming/yate-perf-render-hotpath/yate/services/git.py#L426-L434) |
| F5 | 预热缺口：worker 只预热 active path（`_refresh_worker` 141-143）；save/activation invalidate（207、214）后到下一次预热之间渲染必现同步 diff；非活动窗格的脏文件永远不被预热 | [git_flows.py:141-143](file:///D:/Programming/yate-perf-render-hotpath/yate/flows/git_flows.py#L141-L143)、[git_flows.py:207-215](file:///D:/Programming/yate-perf-render-hotpath/yate/flows/git_flows.py#L207-L215) |
| F6 | `line_marks` diff 失败（`code != 0`）**不写缓存**直接 `return None` → 每帧每可见行重复 spawn diff（最坏 40 次/帧）；成功才入 `_marks_cache` | [git.py:429-431](file:///D:/Programming/yate-perf-render-hotpath/yate/services/git.py#L429-L431) |
| F7 | `LineMarks` 为 frozen dataclass（`added/modified/deleted: frozenset[int]`），有共享单例 `_EMPTY_MARKS`；clean 文件走 `_EMPTY_MARKS` 短路 | [git.py:103-116](file:///D:/Programming/yate-perf-render-hotpath/yate/services/git.py#L103-L116) |
| F8 | `poll()` 自守卫（`git_enable` / `_in_flight` / `_mounted()` / root 非空），burst 安全；`_force_repaint` 让等值快照也强制重绘且"survives a dropped tick" | [git_flows.py:109-128](file:///D:/Programming/yate-perf-render-hotpath/yate/flows/git_flows.py#L109-L128)、[git_flows.py:152-158](file:///D:/Programming/yate-perf-render-hotpath/yate/flows/git_flows.py#L152-L158) |
| F9 | `git_marks` 注入点唯一：`editor.py:329` `git_marks=self.git_flows.line_marks`；`flows.line_marks` 运行时无其他调用方（测试使用） | [editor.py:329](file:///D:/Programming/yate-perf-render-hotpath/yate/editor.py#L329) |
| F10 | terminal 逐 cell `self._cell_style(cell, t)`（内部两次 `_hex` f-string）在**比较之前**执行；`style != current` 是 rich Style 属性级 eq | [terminal.py:396-407](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/terminal.py#L396-L407)、[terminal.py:429-443](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/terminal.py#L429-L443) |
| F11 | `Cell` 是**可变** dataclass，`fg/bg: tuple[int,int,int] | None`（hashable），SGR 标志全 bool；`_cell_style` 读取的全部输入 = fg/bg/bold/dim/italic/underline/reverse + 主题 | [emulator.py:48-59](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_term/emulator.py#L48-L59) |
| F12 | `TerminalView` 不订阅主题广播（渲染时取 `theme.active()`），`TerminalPanel` 才订阅 → 视图级 Style 缓存必须按**主题对象身份**失效 | [terminal.py:373](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/terminal.py#L373)、[terminal.py:494-516](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_components/terminal.py#L494-L516) |
| F13 | `notify_edit` 已有 O(1) 版本门（544-545），但版本变后仍 O(全文) `tuple(doc.buffer.lines)` 比对（546-549，"double insurance"：版本可因 chunked fill 无行变化地前进） | [manager.py:542-549](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_lsp/manager.py#L542-L549) |
| F14 | `Buffer` 全部 content 变更点（用户编辑 `_commit`、`mark_content_changed`、`fill_lines`、`extend_placeholders`）都经 `_note_dirty` 记录脏区间；`take_dirty_range` 是消费型（highlight diff 专用），`dirty_range` 属性是**非消费 peek** | [buffer.py:377-392](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_core/buffer.py#L377-L392)、[buffer.py:252-270](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_core/buffer.py#L252-L270)、[buffer.py:335-357](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_core/buffer.py#L335-L357) |
| F15 | highlight 消费点唯一：`highlighting.py:285 buf.take_dirty_range()`（渲染时）；manager peek 不与之抢消费 | yate/editor_components/highlighting.py:285 |
| F16 | `_flush_change` 在 debounce 回调内物化快照并重比 `new_lines == list(state.last_synced_lines)`，发送成功才推进 `last_synced_version/lines` → 误布防的 timer 天然安全（不发包） | [manager.py:558-583](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_lsp/manager.py#L558-L583)、[sync.py:111-158](file:///D:/Programming/yate-perf-render-hotpath/yate/editor_lsp/sync.py#L111-L158) |
| F17 | view/manager 为 §三.7 豁免文件：`view.py` 916 行、`manager.py` 1249 行，受 `test_size_exemption_line_counts_match_rule` 双向同步守卫钉死（rule 表 + `SIZE_EXEMPT_LINE_COUNTS` + 实测 `splitlines()` 三处一致）；`git_flows.py` 216 / `git.py` 457 / `terminal.py` 621 / `themes.py` 599 / `editor.py` 935（纯换行不改行数） | [test_architecture.py:404-426](file:///D:/Programming/yate-perf-render-hotpath/tests/test_architecture.py#L404-L426)、[test_architecture.py:1005-1022](file:///D:/Programming/yate-perf-render-hotpath/tests/test_architecture.py#L1005-L1022) |
| F18 | **环境问题（执行前必须修复）**：worktree `.venv` 的 `import yate` 指向主仓 `D:\Programming\yate\yate\__init__.py`，违反 task-orchestration 步骤 1 的沙箱自证要求 → wave-0 重装 | 实测 2026-12-03 |
| F19 | 测试基建现成：`test_git_flows.py::make_flows`（fake runner + `_SpawnLog` + `_Counters`）、`test_git_service.py` fake_runner、`test_git_gutter.py` YateApp+run_test 注入 `view._git_marks`、`test_terminal.py::_snapshot_view` 无头视图、`test_lsp.py` `ManagerSession`、`test_theme_palettes.py::builtin_baseline` | 各测试文件 |
| F20 | `test_lsp.py:2099` P5 回归用例锁死"同版本零物化"；2132-2146 锁死"真实击键不走 get_text"——#4 改动必须保持两者绿 | [test_lsp.py:2099-2148](file:///D:/Programming/yate-perf-render-hotpath/tests/test_lsp.py#L2099-L2148) |

---

## 三、备选方案与否决理由

### #1 syntax_style memoize

- **否决 A：模块级 `lru_cache`，key=(theme.name, kind, bg)**——自定义主题可
  同名重注册（`register_theme` 支持覆盖），name 相同而色板不同 → 返回旧色，
  正确性错误；且跨主题实例共享缓存需要额外失效逻辑。
- **否决 B：在 `view.py::_cell_style` 处缓存**——只覆盖 view 一处调用点，
  `preview.py:164` 同样逐 cell 新建 Style 却得不到收益；key 里塞 `t.name`
  有 A 的同名重注册问题。放在 frozen `Theme` 实例上（方案采纳）：
  实例不可变 ⇒ 永不 stale，两个调用点同时覆盖，`compare=False` 字段不进
  `__hash__`（F2）。
- **否决 C：缓存 `syntax_color`（str）而不是 Style**——Style 构造本身
  （含 `italic=(kind=="comment")`）才是实测 ≈2.77µs 的主体，缓存 str 不消除构造。

### #2 渲染路径去同步 diff

- **否决 A：渲染线程内 `asyncio.to_thread` 直发 diff**——`render_line` 是同步
  函数无法 await 结果；即便不等结果，每可见行各发一个线程 + 子进程，
  无界并发比现状更糟。
- **否决 B：miss 只置标记、等下一个 interval tick 预热**——marks 出现延迟
  最高一个 `git_poll_interval`；采纳方案让 miss 直接驱动 `poll()`
  （自守卫，F8）+ 预热后强制重绘，延迟收敛到"一个 worker 周期"。
- **否决 C：在 `GitService` 里起独立预热线程/worker**——与 poll worker
  的 `refresh()` 并发读写 `_state`/`_marks_cache` 引入新竞态；采纳方案把
  pending 预热并入**既有的单一 git worker**（`group="git"`, exclusive），
  零新增并发通道（符合 architecture-boundaries §四"异步任务走既有机制"）。
- **否决 D：`line_marks_cached` 对 no-state / untracked 也返回 None
  （视为 miss）**——会在无仓库/未跟踪文件上触发每帧 poll 自旋；
  采纳方案：已知恒空情形一律返回共享 `_EMPTY_MARKS`，只有
  "在文件表内且缓存未命中"才返回 None（可预热 miss），配合
  失败 diff 也入缓存（F6 修复），保证补热循环必然收敛。

### #3 terminal Style 缓存

- **否决 A：模块级 `lru_cache` 静态方法**——主题色烘焙进 Style，主题切换后
  返回旧色；lru 无法按主题实例失效（主题随 `theme.active()` 单例切换）。
- **否决 B：逐 cell 比较属性 tuple 代替 Style 比较（不缓存）**——比较省了
  但构造（`_hex` f-string ×2 + Style 新建）仍在热路径；采纳方案：视图级
  dict memo + 主题身份失效（F12），比较改为同一性（memo 保证同 key 同对象）。

### #4 manager 廉价门

- **否决 A：manager 消费 `take_dirty_range()`**——与 highlight diff
  （highlighting.py:285，F15）抢同一个消费型区间，破坏其"per-row diff
  限定被编辑行"契约。
- **否决 B：按 content_version memo 全文 tuple**——击键必推进版本
  （F13），memo 零命中，O(N) 仍在每击键。
- **否决 C：直接信任 `dirty_range is None ⇒ 无变化`**——区间可能已被
  渲染消费（F15），漏报真实变更；采纳方案：pending ⇒ 跳过比对直接布防，
  None ⇒ 回退既有精确比对（误布防由 `_flush_change` 的等值短路兜底，F16）。

### #5 clamp 集合缓存

- **否决：把 clamp 预计算进 `GitService._parse_diff`**——clamp 目标行依赖
  **视图 buffer 的 line_count**（per-document），service 是 per-repo 的
  doc 无关层，塞进去越层；采纳方案：view 实例级，按 marks 身份 + line_count。

---

## 四、执行波次表（task-coordinator 调度唯一依据）

| wave | 计划 | 改动文件（产品） | 改动文件（测试/规则） | 并行性 |
|---|---|---|---|---|
| wave-0 | 环境修复 | 无 | 无 | 串行前置 |
| wave-1 | plan-a ∥ plan-b | themes.py ∥ terminal.py | test_theme_palettes.py ∥ test_terminal.py | 互不重叠，可并行 |
| wave-2 | plan-c ∥ plan-d | git.py + git_flows.py + editor.py ∥ view.py | test_git_service.py + test_git_flows.py ∥ test_git_gutter.py + test_architecture.py + rules/architecture-boundaries.md | 互不重叠，可并行 |
| wave-3 | plan-e | manager.py | test_lsp.py + test_architecture.py + rules/architecture-boundaries.md | 串行（与 plan-d 共享 test_architecture.py / rule 文档） |
| wave-4 | 收尾门禁 | 无 | 本文档回填 | 串行 |

- 波次依赖说明：plan-d 与 plan-e 都要更新豁免行数（test_architecture.py 的
  `SIZE_EXEMPT_LINE_COUNTS` + rule 文档 §三.7 表），故**必须分波**；
  wave-1 两计划不触碰任何豁免文件，无需行数同步。
- 每个计划完成即按 `git-commit-message.md` 单独提交（只提交不推送）。

---

## 五、分步实施计划

### wave-0 环境修复（前置，串行）

- **输入**：F18（worktree venv 指向主仓）。
- **改动文件**：无（仅环境操作）。
- **操作**：
  ```powershell
  Set-Location D:\Programming\yate-perf-render-hotpath
  .venv\Scripts\python.exe -m pip install -e ".[dev]"
  ```
- **输出 / 验收命令**（必须指向 worktree 路径）：
  ```powershell
  .venv\Scripts\python.exe -c "import yate; print(yate.__file__)"
  ```
  通过判定：输出为 `D:\Programming\yate-perf-render-hotpath\yate\__init__.py`。

---

### wave-1 plan-a：Theme.syntax_style 按 (kind, bgcolor) memoize（#1）

- **输入**：F1、F2、F3。
- **改动文件**：
  - `yate/editor_components/theme/themes.py`（非豁免，599 → 约 615 行）
  - `tests/test_theme_palettes.py`

**修改内容**：

1. `themes.py` `Theme`（frozen dataclass，`extra` 字段之后，约 line 121）新增字段：

   ```python
       #: Per-instance memo of :meth:`syntax_style` results.  The dataclass
       #: is frozen, so a (kind, bgcolor) key can never go stale within one
       #: instance; excluded from eq / repr / hash.  The render path asks
       #: for one style per cell per frame (view.py ``_cell_style`` and
       #: preview.py), which used to rebuild a fresh Style ~3200 times per
       #: 80x40 frame.
       _style_cache: dict[tuple[str, str | None], Style] = field(
           init=False, repr=False, compare=False, default_factory=dict
       )
   ```

2. `themes.py:129-139` `syntax_style` 改为查表-未命中构造-回填：

   ```python
       def syntax_style(self, kind: str, bgcolor: str | None = None) -> Style:
           """Rich :class:`~rich.style.Style` for a highlight token kind.

           Results are memoized per ``(kind, bgcolor)`` on this immutable
           instance.  Comments are rendered italic in addition to their dim
           color.
           """
           key = (kind, bgcolor)
           cached = self._style_cache.get(key)
           if cached is not None:
               return cached
           color = self.syntax_color(kind)
           style = Style(
               color=color if color is not None else self.fg,
               bgcolor=bgcolor,
               italic=(kind == "comment"),
           )
           self._style_cache[key] = style
           return style
   ```

   容量论证：key 空间 = SYNTAX_KINDS（约 11）× bg 色值（view 传 `t.bg`/`t.surface`，
   preview 传 None）≤ 33 条/实例，有界。

**新增测试**（`tests/test_theme_palettes.py`，沿用 `builtin_baseline` fixture）：

| 用例 | 前置 / 操作 / 断言 |
|---|---|
| `test_syntax_style_memoizes_same_kind_and_bgcolor` | arrange：`t = THEMES["mocha"]`；act：`s1 = t.syntax_style("comment", t.bg)`、`s2 = t.syntax_style("comment", t.bg)`；assert：`s1 is s2`（同对象，非仅相等） |
| `test_syntax_style_cache_distinguishes_bgcolor` | act：`t.syntax_style("keyword", t.bg)` 与 `t.syntax_style("keyword", t.surface)`；assert：两者 `is not`，且 `.bgcolor` 分别等于 `t.bg` / `t.surface` |
| `test_syntax_style_distinct_kinds_distinct_styles` | act：`t.syntax_style("comment", t.bg)` vs `t.syntax_style("keyword", t.bg)`；assert：`s1 is not s2`、`s1.italic is True`、`s2.italic is False` |

既有 `test_comments_render_italic_in_their_own_color`（test_theme_palettes.py:130）
作为行为回归一并跑绿。

**验收命令**：

```powershell
Set-Location D:\Programming\yate-perf-render-hotpath
.venv\Scripts\python.exe -m pyright yate/editor_components/theme/themes.py tests/test_theme_palettes.py
.venv\Scripts\python.exe -m pytest tests/test_theme_palettes.py -q
.venv\Scripts\python.exe -m pytest tests/test_theme_palettes.py --cov=yate.editor_components.theme.themes --cov-branch --cov-fail-under=0 -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
```

通过判定：退出码全 0；架构守卫全绿（themes.py 非豁免、≤800 行）。

---

### wave-1 plan-b：terminal 渲染 Style memo + 同一性比较（#3）

- **输入**：F10、F11、F12。
- **改动文件**：
  - `yate/editor_components/terminal.py`（非豁免，621 → 约 645 行）
  - `tests/test_terminal.py`

**修改内容**：

1. `terminal.py` 模块级（`_hex` 之后，约 line 85）新增私有类型别名（PEP 695 `type` 语句）：

   ```python
   #: Cache key for ``TerminalView._style_for``: every cell attribute
   #: ``_cell_style`` reads (colors plus SGR flags), in a fixed order.
   type _CellStyleKey = tuple[
       tuple[int, int, int] | None,
       tuple[int, int, int] | None,
       bool,
       bool,
       bool,
       bool,
       bool,
   ]
   ```

2. `TerminalView.__init__`（`_drain_scheduled` 之后，约 line 116）新增：

   ```python
        # Render-path Style memo keyed on every attribute _cell_style
        # reads; invalidated wholesale when the active theme identity
        # changes (theme colors are baked into the cached styles).  Used to
        # build a fresh Style per cell -- with two _hex f-strings inside --
        # before comparing it against the current run.
        self._style_cache: dict[_CellStyleKey, Style] = {}
        self._style_cache_theme: Theme | None = None
   ```

3. 新增方法（`_grid` 附近）：

   ```python
    def _style_for(self, cell: Cell, t: Theme) -> Style:
        """Cached :meth:`_cell_style` for *cell* under theme *t*.

        A cell state seen twice in one theme yields the identical Style
        object, which is what lets the run-compare below be an identity
        check instead of a per-cell attribute equality.
        """
        if self._style_cache_theme is not t:
            self._style_cache.clear()
            self._style_cache_theme = t
        key: _CellStyleKey = (
            cell.fg, cell.bg, cell.bold, cell.dim,
            cell.italic, cell.underline, cell.reverse,
        )
        style = self._style_cache.get(key)
        if style is None:
            style = self._cell_style(cell, t)
            self._style_cache[key] = style
        return style
   ```

4. `render_line`（line 396-407）循环内：
   - `style = self._cell_style(cell, t)` → `style = self._style_for(cell, t)`；
   - `if style != current:` → `if style is not current:`（旁注一行：
     "the memo guarantees equal cell states share one Style object, so
     identity is an exact equality proxy here"）。
   - cursor 分支（`_cursor_style`）保持不缓存（每行至多 1 cell，构造无害）。

**新增测试**（`tests/test_terminal.py`，复用 `_snapshot_view` 无头视图模式）：

| 用例 | 前置 / 操作 / 断言 |
|---|---|
| `test_render_line_style_cache_reuses_one_object_per_cell_state` | arrange：`view.feed(b"\\x1b[31mabc\\x1b[0mabc")`（同 fg 两次出现）；act：两次 `view.render_line(0)`；assert：`len(view._style_cache)` 在第二次渲染后不变（无新增条目），且两次返回 Strip 中前景相同的段共享同一 `Style` 对象（`seg.style is ...`） |
| `test_render_line_style_cache_grows_once_for_uniform_row` | arrange：feed 纯文本一行；act：`view.render_line(0)`；assert：`len(view._style_cache) == 1`（整行所有 cell 命中同一 key） |
| `test_style_cache_invalidates_when_theme_identity_changes` | arrange：feed 文本、渲染一次；act：`monkeypatch.setattr("yate.editor_components.theme.active", lambda: THEMES["latte"])`（或任一非当前主题实例），再渲染一次；assert：`view._style_cache_theme` 为新主题对象，`len(view._style_cache)` 重建后仍非空且不含旧主题残留（清空后重填） |
| `test_render_line_uniform_row_yields_single_text_segment` | arrange：feed 均色一行（宽度小于视口）；act：`view.render_line(0)`；assert：strip 恰为 2 个 segment（1 文本 + 1 补底），证明 `is not current` 未把同色 run 拆碎 |

**验收命令**：

```powershell
Set-Location D:\Programming\yate-perf-render-hotpath
.venv\Scripts\python.exe -m pyright yate/editor_components/terminal.py tests/test_terminal.py
.venv\Scripts\python.exe -m pytest tests/test_terminal.py tests/test_terminal_emulator.py tests/test_app_terminal.py -q
.venv\Scripts\python.exe -m pytest tests/test_terminal.py --cov=yate.editor_components.terminal --cov-branch --cov-fail-under=0 -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
```

通过判定：退出码全 0；R3 守卫（editor_components 不 import editor/app）不受影响。

---

### wave-2 plan-c：git 仅读缓存端点 + 异步补热（#2）

- **输入**：F4、F5、F6、F7、F8、F9、F19。
- **改动文件**：
  - `yate/services/git.py`（457 → 约 490 行，L0）
  - `yate/flows/git_flows.py`（216 → 约 250 行，L3）
  - `yate/editor.py`（**纯单行替换**，935 行不变，豁免行数无需同步）
  - `tests/test_git_service.py`、`tests/test_git_flows.py`

**修改内容**：

1. `services/git.py` `line_marks`（line 429-431）失败分支入缓存：

   ```python
        code, output = self._runner([*_DIFF_ARGV, rel], state.root)
        if code != 0:
            # A failed diff caches the shared empty marks: the render path
            # consults this cache per visible row per frame, so an uncached
            # failure would respawn the subprocess for every row of every
            # frame.  The next invalidate (save / activation / state
            # change) retries.
            marks = _EMPTY_MARKS
        else:
            marks = _parse_diff(output)
        self._marks_cache[rel] = marks
        return marks
   ```

   同步更新 `line_marks` docstring："`None` when there is no state, the path
   lies outside the root or the kind is UNTRACKED; a failed diff run caches
   the shared empty marks instead of returning ``None``"。

2. `services/git.py` 新增仅读端点（`line_marks` 之后）：

   ```python
    def line_marks_cached(self, path: Path) -> LineMarks | None:
        """Render-path cache read for *path*'s row marks -- never a subprocess.

        Returns ``None`` only for a *preheatable miss* (the path is dirty in
        the snapshot and its diff has not been cached yet); every case that
        can never produce marks (no state, outside the root, untracked,
        clean) returns the shared empty marks so a caller cannot loop on
        them.  The async preheat is the caller's job (``GitFlows``).
        """
        state = self._state
        if state is None:
            return _EMPTY_MARKS
        rel = _relative_posix(path, state.root)
        if rel is None:
            return _EMPTY_MARKS
        if state.kind_for(path) is GitFileKind.UNTRACKED:
            return _EMPTY_MARKS
        if rel not in state.files:
            return _EMPTY_MARKS
        return self._marks_cache.get(rel)
   ```

3. `flows/git_flows.py` `__init__`（`_force_repaint` 之后，约 line 90）：

   ```python
        # Paths whose read-only render lookup missed the marks cache; the
        # worker drains them after every refresh so a non-active pane's
        # dirty file gets its diff off the render path too.  Mutated on the
        # UI thread, drained on the worker thread: set ops are GIL-atomic
        # and the drain re-removes exactly the snapshot it processed, so a
        # path re-added mid-drain survives for the next refresh.
        self._preheat_pending: set[Path] = set()
   ```

4. `flows/git_flows.py` `_refresh_worker`（line 130-144）追加 pending 排空：

   ```python
        state = self._git.refresh()
        path = self._active_path()
        if path is not None:
            self._git.line_marks(path)
        pending = sorted(self._preheat_pending)
        for preheat_path in pending:
            self._git.line_marks(preheat_path)
        self._preheat_pending.difference_update(pending)
        return state
   ```

5. `flows/git_flows.py` 新增渲染路径端点（`line_marks` 之后）：

   ```python
    def line_marks_read_only(self, doc: Document) -> LineMarks | None:
        """Gutter marks for *doc*, cache reads only -- never a subprocess.

        The render path calls this per visible row per frame.  A
        preheatable miss queues the path for the next worker refresh, arms
        one forced repaint, and kicks :meth:`poll` (self-guarded, so a
        burst of misses in one frame spawns at most one worker); the gutter
        draws without git marks until the async preheat lands.
        """
        if not self._config.git_enable or doc.path is None:
            return None
        marks = self._git.line_marks_cached(doc.path)
        if marks is None:
            self._preheat_pending.add(doc.path)
            self._force_repaint = True
            self.poll()
        return marks
   ```

6. `editor.py:329` 纯替换（行数不变）：

   ```python
            git_marks=self.git_flows.line_marks_read_only,
   ```

7. `flows/git_flows.py` 模块 docstring 增补一段：渲染路径走
   `line_marks_read_only`（仅缓存读 + 异步补热），`line_marks` 保留为同步
   变体（worker 预热与测试使用）。

**新增测试**：

`tests/test_git_service.py`（fake_runner harness，diff 分支计数）：

| 用例 | 前置 / 操作 / 断言 |
|---|---|
| `test_line_marks_failed_diff_caches_empty_marks` | arrange：fake runner 对 diff 返回 `(1, "")`、status 正常且文件在记录表内；act：`service.line_marks(p)` 两次；assert：两次都返回 `_EMPTY_MARKS` 等值，且 runner 的 diff 调用计数 == 1（第二次走缓存） |
| `test_line_marks_cached_hit_returns_cached_object` | arrange：diff 输出产生 marks；act：`service.line_marks(p)` 预热后 `service.line_marks_cached(p)`；assert：`is` 同一对象，runner diff 计数不变 |
| `test_line_marks_cached_miss_returns_none` | arrange：文件在记录表（dirty）且未预热；act：`service.line_marks_cached(p)`；assert：返回 `None`，且 runner diff 计数 == 0（未 spawn 子进程） |
| `test_line_marks_cached_known_empty_never_misses` | arrange：无状态 / clean 文件 / untracked 三情形；act：`line_marks_cached`；assert：三种情形均返回 `_EMPTY_MARKS`（非 None），diff 计数 == 0 |

`tests/test_git_flows.py`（`make_flows` harness，`diff_output` 注入）：

| 用例 | 前置 / 操作 / 断言 |
|---|---|
| `test_line_marks_read_only_returns_cached_marks` | arrange：`flows.line_marks(doc)`（同步变体）预热；act：`flows.line_marks_read_only(doc)`；assert：返回与预热结果同对象，spawn 日志无新 worker |
| `test_line_marks_read_only_miss_queues_preheat_and_spawns_poll` | arrange：doc.path 为脏文件、未预热；act：`flows.line_marks_read_only(doc)`；assert：返回 `None`、`flows._preheat_pending == {path}`、spawn 日志恰 1 个 worker（同帧重复调用不叠加，in-flight 守卫） |
| `test_refresh_worker_drains_pending_preheat_paths` | arrange：miss 一次（pending 非空）；act：`flows._refresh_worker()`；assert：diff runner 收到该 path 的调用、`_preheat_pending` 清空、随后 `line_marks_read_only(doc)` 命中缓存 |
| `test_read_only_miss_forces_repaint_on_equal_snapshot` | arrange：miss 后跑完 worker 与 apply（既有 harness 的异步执行模式）；assert：等值快照下 `counters.views` 仍 +1（`_force_repaint` 生效） |
| `test_line_marks_read_only_none_for_unnamed_buffer` | act：`flows.line_marks_read_only(Document())`；assert：返回 `None` 且不触碰 git |

**验收命令**：

```powershell
Set-Location D:\Programming\yate-perf-render-hotpath
.venv\Scripts\python.exe -m pyright yate/services/git.py yate/flows/git_flows.py yate/editor.py tests/test_git_service.py tests/test_git_flows.py
.venv\Scripts\python.exe -m pytest tests/test_git_service.py tests/test_git_flows.py tests/test_git_gutter.py tests/test_git_explorer.py tests/test_git_statusbar.py tests/test_git_file_manager.py -q
.venv\Scripts\python.exe -m pytest tests/test_git_service.py tests/test_git_flows.py --cov=yate.services.git --cov=yate.flows.git_flows --cov-branch --cov-fail-under=0 -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
```

通过判定：退出码全 0；`editor.py` 行数仍 935（纯替换）。

---

### wave-2 plan-d：view clamp 集合按 marks 身份缓存（#5）+ view 豁免行数同步

- **输入**：F7、F17、F19；test_git_gutter.py harness。
- **改动文件**：
  - `yate/editor_components/view.py`（豁免，916 → 实测回填）
  - `tests/test_git_gutter.py`
  - `tests/test_architecture.py`（`SIZE_EXEMPT_LINE_COUNTS["editor_components/view.py"]`）
  - `.trae/rules/architecture-boundaries.md`（§三.7 豁免名单行数 + 表行）

**修改内容**：

1. `view.py` `__init__`（`_painted_version` 之后，约 line 161）：

   ```python
        # Git deletion rows clamped to the buffer's last row, cached by
        # (LineMarks identity, line_count): render_line used to rebuild the
        # set comprehension for every visible row of every frame.  LineMarks
        # is a frozen dataclass of frozensets, so identity keying cannot go
        # stale within one refresh generation (the service swaps in a new
        # object whenever the marks change).
        self._git_clamp_cache: tuple[LineMarks, int, frozenset[int]] | None = None
   ```

2. `view.py` 新增方法（`_matches_for_row` 之后，约 line 894）：

   ```python
    def _clamped_deleted(self, marks: LineMarks, line_count: int) -> frozenset[int]:
        """Deletion rows clamped to the buffer's last row, memoized per marks.

        The gutter check is one membership probe per rendered row; the clamp
        (successor-row anchors fold onto the last row, EOF deletions) runs
        once per marks object instead of once per row per frame.
        """
        cached = self._git_clamp_cache
        if cached is not None and cached[0] is marks and cached[1] == line_count:
            return cached[2]
        clamped = frozenset(min(row, line_count - 1) for row in marks.deleted)
        self._git_clamp_cache = (marks, line_count, clamped)
        return clamped
   ```

3. `view.py:663-668` 渲染处替换（保留 EOF clamp 语义注释上移到方法内）：

   ```python
            if marks is not None:
                clamped = self._clamped_deleted(marks, buf.line_count)
                if logical_y in marks.added:
   ```

   （原 663-666 的注释块删除，语义并入 `_clamped_deleted` docstring。）

4. 行数同步（三处一致，F17）：
   - 实测 `len(Path("yate/editor_components/view.py").read_text().splitlines())`；
   - 更新 `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS["editor_components/view.py"]`
     与 394-403 注释块；
   - 更新 `.trae/rules/architecture-boundaries.md` §三.7 view.py 条目行数
     注记与 "Current measured line counts" 表行。

**新增测试**（`tests/test_git_gutter.py`，YateApp + run_test harness）：

| 用例 | 前置 / 操作 / 断言 |
|---|---|
| `test_clamped_deleted_memoizes_per_marks_identity` | arrange：app + view；`m1 = LineMarks(frozenset(), frozenset(), frozenset({999}))`；act：`view._clamped_deleted(m1, 3)` 两次，再换 `m2 = LineMarks(frozenset(), frozenset(), frozenset({999}))`（等值不同对象）；assert：前两次 `is` 同一 frozenset（缓存命中），第三次返回等值但**不同对象**（身份变化触发重算） |
| `test_clamped_deleted_recomputes_when_line_count_changes` | act：同 marks 分别以 `line_count=3` 与 `line_count=10` 调用；assert：两次均含 `min(999, lc-1)`，缓存键随 line_count 变化重算 |
| `test_gutter_deleted_mark_clamps_to_last_row`（既有，test_git_gutter.py:144）| 回归：deleted={999} 渲染末行仍出 mark |

**验收命令**：

```powershell
Set-Location D:\Programming\yate-perf-render-hotpath
.venv\Scripts\python.exe -m pyright yate/editor_components/view.py tests/test_git_gutter.py tests/test_architecture.py
.venv\Scripts\python.exe -m pytest tests/test_git_gutter.py -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -c "from pathlib import Path; print(len(Path('yate/editor_components/view.py').read_text(encoding='utf-8').splitlines()))"
```

通过判定：退出码全 0；`test_size_exemption_line_counts_match_rule` 绿
（rule 表 / SIZE_EXEMPT_LINE_COUNTS / 实测三处一致）。

---

### wave-3 plan-e：LSP didChange 廉价脏门（#4）+ manager 豁免行数同步

- **输入**：F13、F14、F15、F16、F20、F17。
- **改动文件**：
  - `yate/editor_lsp/manager.py`（豁免，1249 → 实测回填）
  - `yate/editor_lsp/sync.py`（OpenDocState docstring 一句增补）
  - `tests/test_lsp.py`
  - `tests/test_architecture.py`（`SIZE_EXEMPT_LINE_COUNTS["editor_lsp/manager.py"]`）
  - `.trae/rules/architecture-boundaries.md`（§三.7 manager 条目 + 表行）

**修改内容**：

1. `manager.py:542-549` 门重构（保持 P5 语义，F20）：

   ```python
        # O(1) gate: an equal content_version proves the lines cannot have
        # changed, so skip the O(document) row snapshot on this keystroke.
        if doc.buffer.content_version == state.last_synced_version:
            return
        # Cheap gate: every content-changing operation (user edits, chunked
        # fills, out-of-band bumps) records an edited-row range via
        # buffer._note_dirty, so a PENDING range proves the text moved
        # since the last highlight consume -- arm the debounce without the
        # O(document) snapshot.  Only when a render already consumed the
        # range do we fall back to the exact compare; a false-positive arm
        # (edit then undo) is harmless because _flush_change re-compares
        # and sends nothing.
        if (
            doc.buffer.dirty_range is None
            and tuple(doc.buffer.lines) == state.last_synced_lines
        ):
            return
   ```

   正确性论证：`last_synced_version` 只在 flush 物化时推进（F16），其后
   version 前进必伴随 `_note_dirty`（F14，覆盖用户编辑 / chunked fill /
   out-of-band）。pending ⇒ 自上次消费后有内容变更 ⇒ 与 last_synced_lines
   可能相等（edit+undo）也可能不等；相等时 flush 短路不发包（F16），
   不等时正常发送——两分支均不丢不发错。None ⇒ 区间已被渲染消费，
   无法廉价判定 ⇒ 回退精确比对（现状路径，零回归）。

2. `sync.py` `OpenDocState` docstring（line 43-49）末尾补一句：
   ```:meth:`...notify_edit` additionally peeks ``buffer.dirty_range`` as a
   zero-cost gate before the row-snapshot compare.``（不改任何签名。）

3. 行数同步：同 plan-d 第 4 步模式（manager.py 实测 → `SIZE_EXEMPT_LINE_COUNTS`
   + 注释块 + rule 文档 §三.7 manager 条目与表行）。

**新增测试**（`tests/test_lsp.py`，`ManagerSession` fixture）：

| 用例 | 前置 / 操作 / 断言 |
|---|---|
| `test_notify_edit_arms_debounce_on_pending_dirty_range` | arrange：didOpen 同步后 `doc.buffer.insert_text("x")`（version 前进、dirty pending）；act：`mgr.notify_edit(doc)`；assert：`_change_timers[uri]` 非空（布防成功），且未调用 `buffer.get_text`（沿用 P5 计数桩）——证明跳过 O(N) 比对仍正确布防 |
| `test_notify_edit_falls_back_to_snapshot_after_dirty_consumed` | arrange：didOpen 后 `buf.fill_lines(0, [与占位相同内容])`（version 前进、行内容等值）→ `buf.take_dirty_range()` 模拟渲染消费；act：`mgr.notify_edit(doc)`；assert：无 timer 布防（回退精确比对判等跳过）——锁死"chunked fill 等值前进"这一 double-insurance 场景 |
| `test_notify_edit_undo_false_positive_sends_nothing` | arrange：didOpen（synced L0）→ `insert_text("x")` → 立即 undo（lines 回到 L0、dirty pending）；act：`notify_edit`（布防）→ `_flush_change`；assert：`state.last_synced_lines == L0` 不变、`state.version` 不变（等值短路未发包），`_change_timers` 清空 |

既有 `test_notify_edit_skips_full_text_materialization_on_same_version`
（test_lsp.py:2099）与 `test_no_did_change_after_did_open_without_edits`
（2493）作为回归一并跑绿。

**验收命令**：

```powershell
Set-Location D:\Programming\yate-perf-render-hotpath
.venv\Scripts\python.exe -m pyright yate/editor_lsp/manager.py yate/editor_lsp/sync.py tests/test_lsp.py tests/test_architecture.py
.venv\Scripts\python.exe -m pytest tests/test_lsp.py tests/test_editor_core.py -q -n 1
.venv\Scripts\python.exe -m pytest tests/test_lsp.py --cov=yate.editor_lsp.manager --cov=yate.editor_lsp.sync --cov-branch --cov-fail-under=0 -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -c "from pathlib import Path; print(len(Path('yate/editor_lsp/manager.py').read_text(encoding='utf-8').splitlines()))"
```

通过判定：退出码全 0（`test_lsp.py` 含时序敏感用例，按 §4.7 先 `-n 1` 复核）。

---

### wave-4 收尾门禁 + 文档回填 + 提交（串行）

- **输入**：wave-1..3 全部验收通过。
- **改动文件**：本文档（回填真实结果与偏离记录）。
- **操作与验收命令**（与 task-orchestration §二.7 并行口径一致）：

  ```powershell
  Set-Location D:\Programming\yate-perf-render-hotpath
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/ -q -n auto
  .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
  .venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
  .venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
  ```

- 通过判定：五条命令退出码全 0；分支覆盖率 ≥ `fail_under=75`；
  时序 flake 用 `-n 1` 复核并修用例，不得记"偶发"。
- **手工验证**（无法自动化部分，textual-pilot-smoke 或人工冒烟）：
  1. 打开一个有未提交改动的仓库文件 → 状态栏/侧边栏 git 信息出现后，
     gutter 的 `│` 改动标记正常出现（无卡顿；首帧可能短暂无标记、
     下帧补齐——预期行为）；
  2. 切换 tab 激活另一脏文件 → gutter 标记一帧内补齐，无可感知卡顿；
  3. 打开终端面板跑 `ls`/`cl.exe` 等高频输出 → 滚屏流畅（Style memo 生效）；
  4. `:theme` 切换 → 终端与语法配色立即跟随（缓存失效路径）。

---

## 六、架构边界合规对照

| 条款 | 本方案触碰情况 | 守卫 |
|---|---|---|
| R1/R3 | 无新增连线：themes/terminal/view 仍为 L2 自持，`editor.py:329` 是既有 L3→L2 注入方向（L3 持有 flows 并把 callable 注入 L2，方向合法） | `test_ui_free_layers_do_not_import_*`、R3 AST 守卫 |
| R2/R8 | 不新增 Protocol / 窄协议；`git_marks` 仍是构造注入的具体 `Callable` | `test_no_new_protocols`（既有） |
| R4/L0 | `services/git.py`、`editor_lsp/*` 不新增向上依赖：`line_marks_cached` 纯缓存读；`manager` 只读 `buffer.dirty_range`（L1 模型既有属性） | `test_ui_free_packages` |
| R11 | `flows/git_flows.py` 仍不 import `editor_components`（新增方法只消费 `Document` 与注入回调） | `UI_FROZEN_FILES` 守卫（无需新键） |
| R12 | 新增代码无日志；如需（不计划）必须 `log.debug("%s", ...)` 惰性 | R12 四用例 |
| §三.7 | view.py / manager.py 豁免行数变化 → 每波同步 rule 表 + `SIZE_EXEMPT_LINE_COUNTS`（plan-d / plan-e 各自内嵌） | `test_size_exemption_line_counts_match_rule`、`test_source_files_within_size_threshold` |
| §三.5 | 无包 `__init__.py` 改动；themes.py 新增的是实例字段非 re-export | 既有惰性守卫 |
| §三.6 | 新增逻辑全部为方法/函数，不造类 | — |

---

## 七、Mermaid 图

### 7.1 git marks 渲染路径（plan-c 后）

```mermaid
sequenceDiagram
    participant V as EditorView.render_line
    participant F as GitFlows.line_marks_read_only
    participant S as GitService
    participant W as git worker (asyncio.to_thread)

    V->>F: line_marks_read_only(doc)  # 每可见行
    F->>S: line_marks_cached(path)
    alt 缓存命中
        S-->>F: LineMarks（含 _EMPTY_MARKS 恒空情形）
        F-->>V: LineMarks（零子进程）
    else 可预热 miss（脏文件未缓存）
        S-->>F: None
        F->>F: pending.add(path); force_repaint=True
        F->>W: poll()（自守卫，同帧去重）
        F-->>V: None（本帧无 git 标记）
        W->>S: refresh() + line_marks(active) + line_marks(pending)
        W->>W: force repaint → views 重绘
        V->>F: 下一帧再查 → 命中
    end
    Note over S: diff 失败也入缓存（_EMPTY_MARKS），<br/>下一 invalidate 才重试 → 补热循环必然收敛
```

### 7.2 didChange 布防门（plan-e 后）

```mermaid
flowchart TD
    A[notify_edit] --> B{content_version ==<br/>last_synced_version?}
    B -- 是 --> Z1[return, O(1)]
    B -- 否 --> C{dirty_range pending?}
    C -- 是 --> D[布防 debounce timer<br/>跳过 O(N) 快照]
    C -- 否 --> E{tuple(lines) ==<br/>last_synced_lines?}
    E -- 相等 --> Z2[return（罕见: 区间已被<br/>渲染消费且行未变）]
    E -- 不等 --> D
    D --> F[debounce 到点 _flush_change]
    F --> G{new_lines ==<br/>last_synced_lines?}
    G -- 是（误布防: edit+undo）--> Z3[不发包]
    G -- 否 --> H[didChange 上线, 成功后推进 synced*]
```

### 7.3 波次依赖

```mermaid
flowchart LR
    W0[wave-0 环境修复] --> W1A[wave-1 plan-a themes]
    W0 --> W1B[wave-1 plan-b terminal]
    W1A --> W2A[wave-2 plan-c git 服务+flows+接线]
    W1B --> W2A
    W1A --> W2B[wave-2 plan-d view clamp + 行数同步]
    W1B --> W2B
    W2A --> W3[wave-3 plan-e manager 门 + 行数同步]
    W2B --> W3
    W3 --> W4[wave-4 全量门禁 + 回填]
```

---

## 八、风险清单与回滚

| 风险 | 等级 | 缓解 | 回滚 |
|---|---|---|---|
| 渲染路径 `poll()` spawn worker（新调用时机）在退出批次/未挂载时异常 | 中 | `poll()` 自守卫（mounted / in-flight / root，F8）；view 对 leaf 已删场景早返回（view.py:542）；plan-g 既有测试覆盖 spawn-同批-exit | 回滚 `editor.py:329` 单行（恢复 `line_marks`），plan-c 其余保留 |
| diff 持续失败引发补热自旋 | 中 | 失败入缓存为 `_EMPTY_MARKS`（F6 修复），miss→preheat 每代至多一轮，invalidate 才重试 | 同上，或单独 revert git.py 失败分支 |
| pending 集合 UI/worker 双线程竞争 | 低 | 仅 set add/difference_update（GIL 原子）；drain 按 snapshot 回删，重加路径自愈；极端后果=下一帧再排 | — |
| memoize 引入陈旧样式（主题切换后旧色） | 低 | #1：frozen 实例永 stale 不可达；#3：主题身份失效（F12），`test_style_cache_invalidates_when_theme_identity_changes` 锁死 | revert 对应单文件 |
| #4 廉价门漏报/误报 didChange | 中 | 漏报不可能（pending ⇒ 有内容变更；None 回退精确比对，F14/F15）；误报（edit+undo）由 flush 等值短路兜底（F16）；三条新测试 + 两条 P5 既有回归 | revert manager.py 门重构（保留 1249 行基线行数需同步回滚 rule 表） |
| 豁免行数三处不同步 → 架构守卫红 | 低 | plan-d/plan-e 内嵌同步步骤 + 验收命令含 `test_architecture.py` | 按守卫报错修正数字 |
| 覆盖率 <75% / pyright strict 诊断 | 低 | 每步局部 cov + pyright 命令；wave-4 全量 | 按报告补测/修型 |
| worktree venv 污染主仓（F18） | 高（已存在） | wave-0 重装并自证 | 无需（重装即修复） |

整体回滚：各计划独立成一笔提交（提交纪律见下），`git revert <sha>` 按波次
逐个撤销；全程只提交不推送，分支不自动合流。

---

## 九、提交纪律（每计划一笔，只提交不推送）

| wave | 提交 | scope |
|---|---|---|
| 1 | plan-a | `perf(theme): memoize syntax_style by (kind, bgcolor)` |
| 1 | plan-b | `perf(terminal): memoize cell styles and compare by identity` |
| 2 | plan-c | `perf(git): read-only marks cache with async preheat for render path` |
| 2 | plan-d | `perf(view): memoize clamped git deletion rows`（含 rule/test 行数同步） |
| 3 | plan-e | `perf(lsp): cheap dirty-range gate for notify_edit`（含 rule/test 行数同步） |
| 4 | 收尾 | `docs(plan): backfill perf-render-hotpath results` |

---

## 十、执行回填区（执行者填写，禁止预填）

### 提交清单（全部只提交未推送）

| 提交 | 内容 |
|---|---|
| `c116f161` | docs(plan): 本方案落盘 |
| `5ad11c76` | plan-a：Theme.syntax_style memoize |
| `c24787e8` | plan-b：terminal cell Style memo |
| `76d617e8` | plan-c：git 仅读缓存 + 异步补热 |
| `4855a45a` | plan-d：view clamp 集合缓存 + 行数同步 |
| `22612c4b` | plan-e：LSP dirty_range 廉价门 + 行数同步 |
| `6e3067ab` | 评审 minor #1：git.py:457 补覆盖 |
| `b05d3f3f` | 评审 minor #2：terminal 同一性注释措辞修正 |
| `022a57f8` | 计划外：file-manager pop 后 deferred 回复守卫（is_mounted→is_attached）+ 测试谓词加固 |
| （本笔） | docs(plan): backfill perf-render-hotpath results（即本回填提交） |

### 验收命令实测（主代理独立复核，非成员自述）

- wave-0：`.venv\Scripts\python.exe -c "import yate; print(yate.__file__)"`
  → `D:\Programming\yate-perf-render-hotpath\yate\__init__.py`（退出码 0）。
- 各 plan 四条验收命令：plan-a / plan-b / plan-c / plan-d / plan-e
  全部退出码 0（pyright 0 errors；定向 pytest 全绿；局部 cov 通过；
  test_architecture.py 49 passed）。成员报告由主代理重跑复核确认。
- wave-4 全量门禁（主代理亲跑，退出码全 0）：
  1. `pyright yate/ tests/ tools/ pack/` → 0 errors, 0 warnings, 0 informations
  2. `pytest tests/ -q -n auto` → **4284 passed, 10 skipped**
  3. `pytest tests/test_architecture.py -q` → 49 passed
  4. `pytest tests --cov=yate --cov-branch --cov-fail-under=75 -n auto`
     → 分支覆盖率 **92.86%**（门禁 75）
  5. `tools.smoke_test run --jobs 4` → **129/129 场景、1579/1579 checks**

### 豁免行数实测值（splitlines 口径）

- `editor_components/view.py`：932（916 → 932，plan-d）
- `editor_lsp/manager.py`：1258（1249 → 1258，plan-e）
- `editor_components/file_manager/screen.py`：1049（1047 → 1049，计划外 flake 修复连带）
- rule 表 / `SIZE_EXEMPT_LINE_COUNTS` / 实测三处一致，`test_size_exemption_line_counts_match_rule` 绿。

### 性能佐证

- plan-a 微基准（评审者实测）：`syntax_style` 冷路径 3.61µs/次 → 命中
  0.246µs/次（14.7x）；80×40 视口每帧 ≈8.9ms 的 Style 构造降到 <1ms。
- plan-b/c/d/e 为结构性消除：终端逐 cell 构造改查表；git diff 子进程退出
  渲染线程（miss 走 pending 异步补热，失败 diff 入缓存杜绝自旋）；
  逐行 clamp 集合重建改单槽缓存；每击键 O(N) 快照改 O(1) 门。

### 偏离记录

1. **plan-a**：`_style_cache` 的 `default_factory` 用参数化
   `dict[tuple[str, str | None], Style]`（pyright strict 对裸 dict 报
   reportUnknownVariableType）；`fields()` 迭代 3 处加 `f.init` 过滤
   （init=False 字段会混入 validate/构造路径）。
2. **主代理（plan-a 连带）**：tests/test_app_manual.py 两处
   `Theme(**d)` 构造同步加 `if f.init` 过滤（该文件不在成员独占清单，
   实测不加则 2 用例 TypeError）。
3. **plan-c**：`make_service` harness 增加 `diff_code: int = 0` 默认参数
   （失败 diff 用例必需，默认值不影响既有用例）。
4. **评审后修复**：git.py:457（root 外路径分支）补断言；terminal.py
   同一性比较注释措辞由"exact equality proxy"改为如实单向表述。
5. **计划外（flake 修复，依 §4.7 不得记偶发）**：全量门禁并行下
   `test_fullscreen_open_file_switches_workspace` 复现
   NoMatches（`#file-manager-list`）；`-n 1` 复核通过判定为时序问题，
   根因为 [screen.py]`_restore_index` 的 `is_mounted` 守卫（同文件
   `_wire_mount` 注释明确记载 is_mounted 在 unmount 后不复位）——
   pop 后 deferred 回调命中 detached DOM。修复：守卫改 `is_attached`
   （与 9188d54c 同型先例）+ 测试谓词改为 query 非抛探测；连带
   screen.py 豁免行数 1047→1049 三处同步。修复后全量并行跑 2 轮全绿。
6. **用例计数**：新增测试共 21 条（评审者核验，方案分表合计一致），
   非任务书早先口径的 16 条。
7. **pr-review 两条 minor 顺手修（2026-12-04，快速通道）**：
   terminal `_style_cache` 加 `_STYLE_CACHE_LIMIT=4096` 上限
   （truecolor 高频输出下的无界增长）+ 上限行为测试；
   rule 文档 §三.7 screen.py 正文补 1049 re-measure 登记。
