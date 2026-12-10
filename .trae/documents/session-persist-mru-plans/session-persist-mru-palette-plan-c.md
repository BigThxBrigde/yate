# 子计划 c：L2 MRU UI（palette 最近分组 / `:recent` 模式）— wave-2

前置：wave-1 plan-a 已验收（`EditorSession.recent: RecentFiles`、
`config.mru_size` 就位）。与 plan-b 同波并行，文件互不重叠。
必读 [overview.md](overview.md)。

## 1. 输入与取证事实（worktree @ 67ec1b13 实读）

- [palette.py](../../../yate/editor_components/palette.py)（601 行）：
  `MAX_VISIBLE = 12` :47；`fuzzy_match`/`_match_lowered` :56-98（预小写优化核心）；
  `PaletteScreen.__init__` :122-171（`mode` "files"|"commands"、`_entries`/
  `_entries_lower`/`_hints_lower` :156-161、`_filtered` :162）；`_collect_file_entries`
  :185-204（workspace 遍历，线程内执行）；`_set_entries` :234-250（镜像重建）；
  `_index_files` :252-270（worker + `_set_entries` + `refilter`）；
  `refilter` :272-302（排序键 :298 `(score, self._entries_lower[item[2]])`）；
  `_render_results` :306-346；`on_mount` :464-485（files 模式起 worker）；
  `_choose` :530-562（files 分支 `open_path(payload)`）；
  `_selected_path` :358-368。
- [overlay_flows.py](../../../yate/flows/overlay_flows.py)（352 行）：
  `__init__` 已持 `session: EditorSession` :55/78；`_palette(mode)` :329-342
  构造 `PaletteScreen`（`open_path=self._open_path` 等）。
- [session.py](../../../yate/session.py)：`EditorSession.recent`（plan-a 产物）；
  [editor_compose.py](../../../yate/editor_compose.py) :55 `OverlayFlows` 构造时已传 `session=ed.session`。
- 触发的架构条款：R3/R8（`editor_components` 只接受具体协作者 —— 注入
  `EditorSession` 与 `RecentFiles` 具体对象，panes.py :43-57 import session 先例）；
  `overlay_flows.py` 已在 `UI_FROZEN_FILES`（`flows/overlay_flows.py` 键）登记，
  本计划不新增 editor_components 导入（palette 已 import）。

## 2. 独占文件清单（wave-2 与 plan-b 不重叠）

| 文件 | 操作 |
|---|---|
| `yate/editor_components/palette.py` | 修改（recent 注入 + 分组 + 排序 + recent 模式，约 +90 行） |
| `yate/flows/overlay_flows.py` | 修改（`_palette` 透传 recent + `open_recent`，约 +15 行） |
| `tests/test_recent_files.py` | 修改（palette 集成用例） |
| `tests/test_palette.py` | 只读回归（不改） |

## 3. 具体修改

### 3.1 `palette.py`

1. **构造注入**（:122-144）：新增 kw-only 参数 `recent: RecentFiles | None = None`
   （默认 None 保持既有测试/调用点行为不变；L2 import
   `from yate.session import RecentFiles` — R3 合法向下）。
   存 `self.recent = recent`；`__init__` 尾部加：
   `self._recent_ranks: dict[Path, int] = {}`（entry 顺序无关的 rank 快照）。
2. **模式集合**：`self.mode` 允许 `"recent"`；新增属性
   `self._files_like: bool = self.mode in ("files", "recent")`，把
   :281（`commands_mode` 判定不变）、:323-324（图标分支 files→files_like）、
   :358-368 `_selected_path` 的 `self.mode != "files"` 改 `not self._files_like`、
   :377 `_update_preview` 同步、:542 `_choose` files 分支改 files_like ——
   逐点小改，行为对 "files"/"commands" 完全不变（回归由 test_palette.py 锁定）。
3. **recent 条目构造**（新私有方法，UI 线程内、纯数据）：

```python
def _recent_entries(self) -> list[tuple[str, str, Any]]:
    """Build ``(label, hint, path)`` rows from the MRU snapshot (newest first)."""
```

   - `self.recent is None` → `[]`；`items()` 为空 → `[]`；
   - 逐条：跳过不存在路径（`path.exists()` False → 跳过，AC3 精神）；
     label 复用 `_collect_file_entries` :199-203 的相对化逻辑（root 内相对
     posix，外部用绝对 posix）；hint 固定 `"recent"`；
   - 同时填充 `self._recent_ranks[path] = 序号`（0 = 最新）。
4. **files 模式索引管线**（`_index_files` :252-270）：worker 返回的
   workspace entries 之后、`self._set_entries(entries)` 之前合并：
   `entries = self._recent_entries() + [e for e in workspace_entries
   if e[2] 不在 recent 已列路径集合]`（按 `Path` 等值去重，最近分组优先，
   其后工作区文件不重复出现 —— 概括 issue 4.5「其后照常显示全部工作区文件」
   并消除同屏重复）；`"recent"` 模式则 `entries = self._recent_entries()`，
   为空时 `self._status_message = " no recent files"`。
   `_collect_file_entries` 本体不动（线程安全边界保持）。
5. **空查询分组**（`refilter` :272-302 开头）：

```python
if self._files_like and not q and self.recent is not None and self._recent_rows:
    self._filtered = scored[:0] ...  # 实现为：直接取 _entries 前 min(len(recent_rows)+workspace..., MAX_VISIBLE) 条
```

   精确语义：`q == ""` 且 recent 组非空 → `_filtered = [(0, [], i) for i in
   range(min(len(self._entries), MAX_VISIBLE))]`（entries 已按「recent 在前」
   构造，天然实现「顶部 Recent files 分组 + 其后工作区文件」）；否则走原
   评分路径。`self._recent_rows: int` 在 `_index_files`/`_recent_entries`
   里记录 recent 组长度，供 `_render_results` 分组标题使用。
   commands 模式空查询行为不变（走原路径，score 全 0 按名字排序）。
6. **排序键**（:298）改为
   `scored.sort(key=lambda item: (item[0], self._recency_of(item[2]), self._entries_lower[item[2]]))`
   其中 `_recency_of(idx) -> int`：payload 是 Path 且在 `self._recent_ranks`
   → rank；否则 `10**9`。实现 `(score, recency_rank, display)` 主次序（issue 4.5）。
   空查询分支直接 return，不受此键影响。
7. **分组标题渲染**（`_render_results` :306-346）：迭代行前若
   `self._recent_rows > 0` 且 files_like：在第 0 行前插入 dim 文本
   `"  Recent files"`、在 `row == self._recent_rows` 行前插入 dim 文本
   `"  Files"`（仅当存在工作区行）；标题行不占 `_filtered` 游标位（只改渲染，
   `_cursor` 语义不变）。hint 列已有 `"recent"` 标注保留。
8. **`_choose`/`_selected_path`**：payload 仍为 `Path`，无需改动除模式判定外
   的逻辑；preview 对 recent 条目照常工作（`_selected_path` 返回 Path）。

### 3.2 `overlay_flows.py`

1. `_palette(mode)`（:329-342）追加一行 `recent=self.session.recent,`。
2. 新方法：

```python
def open_recent(self) -> None:
    """``:recent``: files-style palette over the MRU list only."""
    if self._mounted():
        self.push(self._palette("recent"))
```

   （不新增按键绑定 —— issue 4.4；无 keymaps/keys.py 改动，无需漂移守卫。）

## 4. 新增测试与验证方案

### 4.1 `tests/test_recent_files.py` 追加（palette 集成）

沿用 `tests/test_palette.py` 的构造惯例（先读该文件确认 fixture 形态；无
workspace 时 PaletteScreen 以 `Path.cwd()` 兜底 —— 测试统一传
`workspace=Workspace(root=tmp_path)` 避免 cwd 污染）。

| 用例名 | 前置 / 操作 / 断言 |
|---|---|
| `test_empty_query_shows_recent_group_first_then_workspace` | recent=[b.py, a.py]（已存在）；workspace 含 a.py、b.py、c.py；构造 files 模式 palette（recent 注入）、`refilter("")`；assert `_filtered` 首两条 payload 为 b.py、a.py（最新在前），第 3 条为 c.py，无重复条目；渲染文本含 `Recent files` 与 `Files` 分组标题 |
| `test_recent_group_capped_at_min_mru_size_10` | recent 12 条、mru cap=12；`refilter("")`；assert recent 组渲染行数 ≤ 10（`RECENT_GROUP_CAP`），总行数 ≤ `MAX_VISIBLE` |
| `test_mru_size_zero_no_recent_group_and_order_unchanged` | recent 空（cap=0 时 record 全清）；`refilter("")`；assert 无 Recent files 标题、行序为纯 workspace 文件且与现状一致（按 `_entries_lower` 字典序） |
| `test_nonempty_query_sorts_by_score_then_recency_then_display` | recent=[slow.py]（rank 0）；query `"a"` 对两个同分候选 `xa.py`（recent 命中）与 `ya.py`（未命中）：assert 同分时 recent 命中排前；再对两个都命中 recent 的候选 assert rank 小者前 |
| `test_recent_entries_skip_missing_paths` | recent 含已删路径 tmp_path/"gone.py"；`refilter("")`；assert 无该条目、无空 payload 行 |
| `test_choose_recent_entry_opens_path` | 空查询高亮第 0 行（recent）→ `_choose()`；assert 注入的 `open_path` 收到对应 Path |
| `test_recent_mode_lists_only_recent_files` | `PaletteScreen("recent", workspace=..., recent=...)`；`on_mount` 后（或直接调 `_recent_entries`+`refilter("")`）；assert `_entries` 只含 recent 条目、workspace 中不在 recent 的文件不出现；recent 为空时 `_status_message == " no recent files"` |
| `test_commands_mode_empty_query_order_unchanged` | commands 模式 `refilter("")`；assert 行序仍按 `_entries_lower` 字典序（第 3.1.5 分支不波及 commands） |
| `test_palette_without_recent_keeps_legacy_behavior` | `recent=None` 构造（既有调用点形态）；`refilter("")` 与 `"x"` 均与现状一致（无分组标题、排序键退化为 `(score, display)`） |

验证目标：AC6、AC7（即时反映由 plan-b 的 DOCUMENT_ACTIVATED 记录 + 本处读取
`session.recent` 保证：`open_path_later` 完成后 `activate_doc` 已发事件，
palette 每次打开时读 `items()` 快照即为最新）。
命令：`.venv\Scripts\python.exe -m pytest tests/test_recent_files.py tests/test_palette.py tests/test_palette_preview.py tests/test_app_palette.py -q -n auto`（退出码 0）。

### 4.2 手工验证

- 按 `textual-pilot-smoke` 技能：打开 2 个文件 → Ctrl+P → 观察顶部
  Recent files 分组（2 条、最新在前）→ 输入部分文件名 → 同分候选按最近
  优先 → `:recent` 打开仅含 MRU 的面板 → Enter 正确打开。
- 冒烟：`.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4`。

## 5. 输出

- Ctrl+P 空查询最近分组 + 非空查询 `(score, recency_rank, display)` 排序；
  `:recent` 命令所需的 `"recent"` 面板模式与 `OverlayFlows.open_recent`；
  预小写镜像优化保持（refilter 仍只 lower 一次 query，候选走镜像）。

## 6. 风险与回滚（本计划局部）

- 风险：`_recent_entries` 在 worker 线程外调用（UI 线程）但读取
  `RecentFiles.items()` —— 返回 tuple 快照，线程安全够用；
  `_filtered` 元组形态变化波及 `_choose`/预览 → 本计划不改元组形态（仍
  `(score, hits, idx)`）；空查询分支仅 files_like 生效，commands 回归用例锁定。
- 回滚：palette.py / overlay_flows.py 还原即回原状（recent=None 默认参数保证
  调用点兼容是单向新增，回滚无残留）。
