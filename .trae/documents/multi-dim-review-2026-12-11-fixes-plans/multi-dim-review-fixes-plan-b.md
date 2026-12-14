# 子计划 b（wave-2）：文件管理器 git 重绘的陈旧屏守卫

> 主计划：[`../multi-dim-review-2026-12-11-fixes-plan.md`](../multi-dim-review-2026-12-11-fixes-plan.md) ·
> 总纲：[`overview.md`](overview.md)
> 覆盖 finding：**2（MAJOR，L3 flow + L2 component 两处守卫）**。
> 波次：wave-2。执行者文件与 wave-1 / wave-3 完全不重叠，可并行下发。

## 1. 输入

- 主代理分诊结论：`is_mounted` 在 Textual 卸载后不复位；git 轮询在文件管理器 pop 之后
  仍会对 detached DOM 调 `query_one`。
- 取证事实（主计划 §三 #2–#2f）：
  - `yate/flows/file_manager_flows.py:156-160`（`:159` `screen.is_mounted`）；
  - `yate/editor_components/file_manager/screen.py:454-465`（`:461` `self.is_mounted`）；
  - `screen.py:251-260` 已写明 `is_mounted` 卸载后不复位；
  - `screen.py:582-594`（`:593` `is_attached`）和 `:301-316`（`_restore_index` 用 `is_attached`）
    是既定正例；
  - `file_manager_flows.py:73-74` 注释点名 `is_mounted`；
  - Textual 8.2.8 只读探针：`is_mounted` 读粘性 `_is_mounted`；`is_attached` 沿 `_parent`
    走到 DOM root，无活动 App 时返回 False。
- 既有测试：`tests/test_git_file_manager.py:129-217`（4 个相关用例）、
  `tests/test_app_file_manager.py:153-171`（真实 app 的 detached 守卫先例）。

## 2. 独占文件清单（执行者）

产品代码：

1. `yate/flows/file_manager_flows.py`（L3，finding 2 守卫 + 注释）
2. `yate/editor_components/file_manager/screen.py`（L2，finding 2 守卫）

测试：

3. `tests/test_git_file_manager.py`（更新 3 个既有用例 + 新增 1 个 headless 回归）
4. `tests/test_app_file_manager.py`（新增 1 个真实 app pop/detach 回归）

主代理协调文件（执行者**不得触碰**）：`tests/test_architecture.py`、
`.trae/rules/architecture-boundaries.md`（本波仅复核行数不变，预期无需改数字）。

## 3. 具体修改（定位到文件:行号）

### 3.1 L3 flow 守卫 — `yate/flows/file_manager_flows.py`

`:156-160`：

```python
# 改前
def refresh_git_colors(self) -> None:
    """Repaint the current screen after a git snapshot change (plan-h)."""
    screen = self._screen
    if screen is not None and screen.is_mounted:
        screen.refresh_git_colors()

# 改后
def refresh_git_colors(self) -> None:
    """Repaint the current screen after a git snapshot change (plan-h)."""
    screen = self._screen
    if screen is not None and screen.is_attached:
        screen.refresh_git_colors()
```

`:73-74` 注释同步（措辞与 `screen.py:591-592` 的既有说明一致）：

```python
#: Most recently built screen, used for lightweight git repaints.
#: Staleness is guarded by the screen's own ``is_attached`` check.
```

两处均为**原地替换，行数不变**（该文件不在体量豁免名单，行数仍低于 800）。

### 3.2 L2 screen 守卫 — `yate/editor_components/file_manager/screen.py`

`:454-465`：

```python
# 改前（:461）
        if not self.is_mounted or not self._entries:
            return
# 改后
        if not self.is_attached or not self._entries:
            return
```

其余三行（docstring、`_rebuild_rows`、`_render_list`、`_refresh_status`）不动。
`:251-260` 与 `:591-593` 的说明性注释保持不变——本次修改使**所有** git/DOM 相关守卫
统一到 `is_attached`，与这些注释完全一致。原地替换，文件行数仍为 **1051**（体量豁免，
主代理收口时用 `splitlines()` 复核；若因折行意外变化，按总纲 §四.3 同步两处数字）。

### 3.3 架构边界核对（无新增越线）

| 条款 | 状态 |
|---|---|
| R11（`flows/file_manager_flows.py` 的 `editor_components` 导入冻结） | 已登记 `UI_FROZEN_FILES`；本次**只改属性读取**，不新增 import，守卫 `test_collaborators_keep_widget_coupling_frozen` 保持不变 |
| R3（L2 不 import `yate.editor` / `yate.app`） | 未触碰 import |
| §四「跨模块交互」 | 仍是 L3 直接调用注入的具体协作者方法（`self._screen.refresh_git_colors()`），无新回调、无协议、无 EventBus |
| §三.7 体量阈值 | `screen.py` 1051 行为既有豁免，原地替换不增减行；无需新增豁免或修改 `SIZE_EXEMPT_FILES` |
| 架构守卫用例 | 无**新增**守卫需求；本波回归依赖既有 `tests/test_architecture.py::test_collaborators_keep_widget_coupling_frozen`（#9）与 `::test_size_exemption_line_counts_match_rule`（#46） |

## 4. 备选方案与否决理由

| 备选 | 否决理由 |
|---|---|
| pop 时把 `flows._screen` 置 `None`（新增卸载回调） | 需新增 L2→L3 回调边，触发 R11 登记与 §三.8 接入清单；改动面远大于两行守卫 |
| 在 `query_one` 外包 `try/except NoMatches` | 掩盖真实 DOM 错误，违反 PEP 20「Errors should never pass silently」；且 screen 层已有 `is_attached` 先例 |
| 用 `is_mounted and is_attached` 双守卫 | `is_mounted` 卸载后恒 True，双守卫等于单守卫，徒增误导 |
| 把 `refresh_git_colors` 整体移入组件、flow 不再缓存 screen | 改变既有职责分配与 R11 冻结面，属于架构变更，超出 finding 范围 |
| 等 Textual 修 `is_mounted` 语义 | 外部依赖不可控；仓库已用 `is_attached` 规避（同文件 `:258-259` 有取证） |

## 5. 新增 / 更新测试（详细三要素）

### 5.1 更新 `tests/test_git_file_manager.py::test_screen_refresh_git_colors_repaints_in_place_when_attached`

（原 `test_screen_refresh_git_colors_repaints_in_place`，`:129-166`）

- **验证目标**：正路径——attached 的 screen 仍能原地重绘 git 行，保留 filter / cursor / 缓存。
- **fixture / 前置**：`tmp_path` + 写入 `a.py`；`_screen(tmp_path, git_kind)`；
  `monkeypatch` fixture。
- **arrange**：`screen._entries = [Entry(f, "a.py", False)]`；`_all` / `_stats` / `_filter = "keep-me"`；
  **改** `screen._is_mounted = True` → `monkeypatch.setattr(FileManagerScreen, "is_attached", property(lambda self: True))`；
  记录 `_render_list` / `_refresh_status` 调用；先 `_rebuild_rows()` 取 plain 行。
- **act**：`kinds[0] = GitFileKind.MODIFIED`；`screen.refresh_git_colors()`。
- **assert**：`_rows[0].spans[-1].style == theme.active().yellow`；`rendered == [{"previous": f}]`；
  `status == [True]`；`_filter == "keep-me"`；`_all == [Entry(f, "a.py", False)]`。
  关键差异：若守卫仍是 `is_mounted`，headless screen 的 `_is_mounted` 现在不再被设置，
  重绘会被跳过、断言失败——这正是新旧守卫的可判别点。

### 5.2 更新 `tests/test_git_file_manager.py::test_screen_refresh_git_colors_skips_detached_screen_stub`

（原 `test_screen_refresh_git_colors_skips_unmounted`，`:169-174`）

- **验证目标**：边界——detached（或无 entries）的 screen 对 git 重绘是 no-op，且不触发 DOM 查询。
- **fixture / 前置**：`tmp_path`；`_screen(tmp_path, lambda p: GitFileKind.MODIFIED)`；`monkeypatch`。
- **arrange**：**改** `screen._is_mounted = False` →
  `monkeypatch.setattr(FileManagerScreen, "is_attached", property(lambda self: False))`；
  同时给有内容的 entries（`screen._entries = [Entry(...)]`），这样"跳过"只能归因于 detached 守卫，
  而不是空列表短路；把 `screen.query_one` 换成抛
  `AssertionError("detached screen must not query the DOM")` 的探针。
- **act**：`screen.refresh_git_colors()`。
- **assert**：`screen._rows == []`；探针未被调用（无异常即证明）；`_render_list` 记录为空。

### 5.3 更新 `tests/test_git_file_manager.py::test_flows_delegate_git_repaint_only_when_attached`

（原 `test_flows_delegate_git_repaint_only_when_mounted`，`:177-198`）

- **验证目标**：L3 flow 只向 attached 的 screen 委派重绘；detached 的缓存 screen 不收到调用。
- **fixture / 前置**：`flows = FileManagerFlows.__new__(FileManagerFlows)`。
- **arrange**：`_FakeScreen` 的构造参数 `mounted: bool` 改为 `attached: bool`，
  实例属性 `self.is_mounted = mounted` 改为 `self.is_attached = attached`；
  `live = _FakeScreen(attached=True)`，`stale = _FakeScreen(attached=False)`；
  `setattr(flows, "_screen", live)`。
- **act**：`flows.refresh_git_colors()`；再 `setattr(flows, "_screen", stale)`；
  `flows.refresh_git_colors()`。
- **assert**：`live.calls == 1`；`stale.calls == 0`。
  关键差异：若 flow 守卫仍是 `is_mounted`，`stale` 没有该属性会 AttributeError，或旧测试
  仍用 `is_mounted=True` 掩盖问题——改后测试对新旧守卫有判别力。

### 5.4 新增 `tests/test_app_file_manager.py::test_screen_refresh_git_colors_noop_after_pop`

- **验证目标**：真实 Textual 生命周期下的核心回归——pop 后 `is_mounted` 仍 True 但
  `is_attached` 为 False，`refresh_git_colors`（screen 层与 flow 层）均不得触碰 DOM。
- **fixture / 前置**：`tmp_path` + 写入 `a.txt`；`YateApp(target=tmp_path, file_manager_dir=tmp_path)`；
  `asyncio.run(scenario())` 包装（同文件既有模式）；`monkeypatch` 从外层传入或直接在
  `scenario` 内用 `screen` 实例级替换。
- **arrange**：`async with app.run_test(size=(120, 36)) as pilot:`；
  `assert await wait_until(pilot, lambda: isinstance(app.screen, FileManagerScreen))`；
  `screen = app.screen`；`assert screen.is_attached is True`；
  注入虚拟 entries（`screen._entries = [Entry(tmp_path / "a.txt", "a.txt", False)]`、
  `screen._stats = {}`），让"跳过"不能归因于空列表；
  用 `monkeypatch.setattr(screen, "query_one", forbid_query)`（`forbid_query` 抛
  `AssertionError("detached screen must not query the DOM")`）；
  记录调用：`calls: list[str] = []`，monkeypatch `screen._render_list` 为
  `lambda **kw: calls.append("render")`、`screen._refresh_status` 为
  `lambda: calls.append("status")`。
- **act**：`app.pop_screen()`；`await pilot.pause()`；
  `assert screen.is_mounted is True and screen.is_attached is False`（钉住 Textual 语义差异，
  也是本回归的前提）；先 `screen.refresh_git_colors()`，再令
  `app.editor.file_manager_flows._screen = screen` 并调
  `app.editor.file_manager_flows.refresh_git_colors()`。
- **assert**：`calls == []`；探针未触发（无 AssertionError）；屏幕行未被改动
  （`screen._rows` 与 pop 前一致：可断言 pop 前快照 `rows_before = list(screen._rows)`，
  pop 后 `screen._rows == rows_before`）。若任一守卫仍是 `is_mounted`，`_render_list` 会被
  调用或 `query_one` 探针会抛错，测试判红。

> 说明：`app.pop_screen()` 是异步的，按同文件 `:213-234`（按 `q` 后 pause）的既有模式用
> `await pilot.pause()` 让屏幕栈与 DOM 完成卸载；若该版本需要 `await app.pop_screen()`
> 才生效，按实际 API 调整（Textual `App.pop_screen` 返回 `Awaitable`，两种写法均在
> `await pilot.pause()` 后稳定）。以 `assert screen.is_attached is False` 作为前置硬断言，
> 避免测试因时序而在错误前提下假绿。

### 5.5 回归范围说明

`tests/test_git_file_manager.py::test_restore_index_skips_detached_screen`（`:201-217`）
保持原样：它覆盖的是 `_restore_index`（已是 `is_attached` 守卫），本次不改；
它仍会在 wave-2 定点验收中运行，作为"同类守卫未回退"的旁证。

### 5.6 验证方案

| 项 | 内容 |
|---|---|
| 验证目标 | 两条守卫（L3 委派 + L2 自身）在 pop/detach 后均 no-op；attached 正路径行为不变；R11 冻结边与体量行数未变 |
| 执行者验收命令 | `python -m pytest tests/test_git_file_manager.py -q -n 1`<br>`python -m pytest tests/test_app_file_manager.py -q -n 1`<br>`python -m pyright yate/flows/file_manager_flows.py yate/editor_components/file_manager/screen.py tests/test_git_file_manager.py tests/test_app_file_manager.py`<br>`python -c "from pathlib import Path; print(len(Path('yate/editor_components/file_manager/screen.py').read_text(encoding='utf-8').splitlines()))"` |
| 需一并回归 | 主代理收口跑 `tests/test_architecture.py`（49 passed，含 #9 R11 与 #46 行数守卫）；执行者不改该文件 |
| 通过判定 | 4 个更新/新增用例 + 同文件既有用例全绿；pyright 零诊断；打印行数 `1051`；退出码 0 |
| 手工验证 | 无（真实 app pop 路径已由 5.4 的 `run_test` 覆盖；如需人工复核，启动 `python -m yate --file-manager <dir>`，进入文件管理器后按 `q` 退出，观察控制台无 `NoMatches` / never-awaited 告警） |

## 6. 执行者定点验收命令（wave-2）

```powershell
python -m pytest tests/test_git_file_manager.py tests/test_app_file_manager.py -q -n 1
python -m pyright yate/flows/file_manager_flows.py yate/editor_components/file_manager/screen.py tests/test_git_file_manager.py tests/test_app_file_manager.py
python -c "from pathlib import Path; print(len(Path('yate/editor_components/file_manager/screen.py').read_text(encoding='utf-8').splitlines()))"
```

通过判定：全绿 / 零诊断 / `1051` / 退出码 0。全量六门禁由主代理在本波收口后运行。

## 7. 风险与回滚

| 风险 | 触发条件 | 影响 | 缓解 |
|---|---|---|---|
| headless 用例因 `is_attached` 恒 False 而正路径跳过 | 仍用 `_is_mounted = True` 设置 | 5.1 断言失败 | 按 §5.1 用 `property(lambda self: True)` monkeypatch |
| `_FakeScreen` 缺 `is_attached` | 只改 flow 不改 stub | 5.3 AttributeError | stub 同步改属性名 |
| `pop_screen` 时序导致 `is_attached` 仍 True | pilot 未 pause 够 | 5.4 前置断言失败 | 先断言 `is_attached is False`，再断言 no-op；按同文件既有 `await pilot.pause()` 模式 |
| 行数意外变化 | 折行或注释增减 | 体量守卫转红 | 原地替换；主代理用 `splitlines()` 复核，必要时按总纲 §四.3 同步 |
| 误改 `_restore_index` / `_wire_mount` | 顺手重构 | 超范围、回归风险 | 只改 `:159`、`:461`、`:73-74` 三处 |

回滚：

```powershell
git checkout -- yate/flows/file_manager_flows.py yate/editor_components/file_manager/screen.py tests/test_git_file_manager.py tests/test_app_file_manager.py
```

回滚后主代理重跑六门禁，确认回到基线（架构 49 / 覆盖率 92.69% 等）。

## 8. Mermaid：守卫形态与调用链

```mermaid
flowchart TD
    POLL["git snapshot change<br/>editor_compose.py:164 callback"] --> FLOW["FileManagerFlows.refresh_git_colors<br/>file_manager_flows.py:156"]
    FLOW --> G1{"screen.is_attached<br/>(was is_mounted) @ :159"}
    G1 -->|False| NOOP1["no-op: no delegation"]
    G1 -->|True| SCREEN["FileManagerScreen.refresh_git_colors<br/>screen.py:454"]
    SCREEN --> G2{"self.is_attached<br/>(was is_mounted) @ :461"}
    G2 -->|False| NOOP2["no-op: no DOM query"]
    G2 -->|True| PAINT["_rebuild_rows + _render_list(query_one) + _refresh_status"]
    STICKY["Textual: is_mounted reads sticky _is_mounted<br/>never False after unmount"] -.->|"被否决的守卫形态"| G1
```
