# plan-d：L3 接线（GitFlows + Editor 组装 + 轮询生命周期）— wave-3

- 所属波次：**wave-3**（依赖 plan-a/b/c 全部落地；与 plan-e 并行，文件互不重叠）
- 触发条款：architecture-boundaries.md §三.8（新增流程模块六步接入清单）、
  R11（GitFlows 不 import editor_components → **免登记** UI_FROZEN_FILES，macro_flows 先例）、
  守卫 #23 `test_flow_modules_hold_no_app_handle`、守卫 #46（editor.py 行数回填）、
  issue §二 硬约束 3（轮询 L3/L4 驱动、不阻塞输入线程、取消在途）。

## 一、输入

- plan-a `GitService`、plan-b `config.git_enable/git_poll_interval`、plan-c 四组件注入端点；
- 调研事实：app.py:214（set_interval 先例）、editor.py:112-155/:199-204/:305-317/:357-397/:399-418、
  editor_compose.py:72-131/:142-227/:367-381、lsp_sync.py:34-85（flows 注入范本）、
  chunked_flows.py:149-158（async worker + asyncio.to_thread 先例）、
  flows/__init__.py（SpawnFn/MessageFn/StateQuery 别名）、document_flows.py:431（DOCUMENT_SAVED 发射点）、
  events.py:124-143（subscribe 返回退订 thunk）。

## 二、独占文件清单

| 文件 | 动作 | 行数影响 |
|---|---|---|
| yate/flows/git_flows.py | 新增（预计 ~170 行） | — |
| yate/editor.py | 修改 | 881 → 实测 N3（回填两处表） |
| yate/editor_compose.py | 修改（新工厂 + 3 处接线） | 452 → ~480（<800 ✓） |
| yate/flows/file_manager_flows.py | 修改（透传 git_kind） | 212 → ~220（<800 ✓） |
| tests/test_git_flows.py | 新增 | — |
| tests/test_architecture.py | 仅 SIZE_EXEMPT_LINE_COUNTS["editor.py"] 数值 | — |
| .trae/rules/architecture-boundaries.md | §一 L3 flows 枚举追加 git_flows.py；§三.8 接入注记；§三.7 表 editor.py 行 + bullet 注记 | — |

## 三、具体修改

### 3.1 yate/flows/git_flows.py（新增）

```python
"""Git status polling flow: drives the L0 GitService from the event loop.

Passive visualization only (issue IKZ3YP): never writes the repo, never
touches buffer content.  The blocking subprocess work runs inside an async
worker via ``asyncio.to_thread`` (chunked_flows precedent), so the input
thread is never blocked; the interval timer is owned by ``Editor`` (L3,
IdleTracker shape) and cancelled on unmount.
"""

from __future__ import annotations

import asyncio

from yate.config import YateConfig
from yate.editor_core import Document
from yate.flows import MessageFn, SpawnFn, StateQuery
from yate.logs import tracing
from yate.services.events import DocumentActivated, DocumentSaved, EditorEvent, EventHub
from yate.services.git import GitFileKind, GitSegment, GitService, LineMarks
from yate.session import EditorSession

log = tracing.get_logger(__name__)


class GitFlows:
    """Polls git, fans state changes out through injected repaint callbacks."""

    def __init__(
        self,
        git: GitService,
        config: YateConfig,
        session: EditorSession,
        events: EventHub,
        spawn: SpawnFn,
        message: MessageFn,
        mounted: StateQuery,
        refresh_status: Callable[[], None],
        refresh_views: Callable[[], None],
        refresh_explorer: Callable[[], None],
    ) -> None:
        ...
        # subscribe here; keep both unsubscribe thunks for close()
        self._unsubs = (
            events.subscribe(EditorEvent.DOCUMENT_SAVED, self._on_saved),
            events.subscribe(EditorEvent.DOCUMENT_ACTIVATED, self._on_activated),
        )

    def poll(self) -> None:
        """Interval tick: skip unless enabled, rooted and idle; else spawn."""
        if not self.config.git_enable or self._in_flight:
            return
        if self._git.workspace_root() is None:   # via provider; no folder open
            return
        self._in_flight = True
        self._spawn(self._refresh_and_apply(), group="git", exclusive=True,
                    exit_on_error=False)

    async def _refresh_and_apply(self) -> None:
        """Worker body: blocking refresh off-loop, repaint on-loop."""
        try:
            state = await asyncio.to_thread(self._git.refresh)
        finally:
            self._in_flight = False
        if not self._mounted():
            return
        if state is self._last_state:
            return                      # identical snapshot: zero repaint cost
        self._last_state = state
        self._refresh_status()
        self._refresh_views()
        self._refresh_explorer()

    def status_segment(self) -> GitSegment | None:
        """Status-bar chip (``None`` when disabled or no repo state)."""
        return self._git.segment() if self.config.git_enable else None

    def line_marks(self, doc: Document) -> LineMarks | None:
        """Gutter marks for *doc* (None path / disabled -> None)."""
        if not self.config.git_enable or doc.path is None:
            return None
        return self._git.line_marks(doc.path)

    def kind_for(self, path: Path) -> GitFileKind | None:
        """Tree coloring lookup (None when disabled / outside repo)."""
        return self._git.kind_for(path) if self.config.git_enable else None

    def close(self) -> None:
        """Unsubscribe event hooks (called from Editor.on_unmount)."""
        for unsub in self._unsubs:
            unsub()
```

- `_on_saved(payload: DocumentSaved)` / `_on_activated(...)`：调 `self.poll()`——保存/切 tab
  即时刷新（poll 自带在途去重，不会叠加 spawn）。
- 红线：无 `self.app`（#23）、无 editor_components import（免 UI_FROZEN_FILES）、
  无 Protocol/TYPE_CHECKING/Any、回调别名内联 `Callable[...]` 参数（flows/__init__ 已有
  SpawnFn 等别名复用；新增的 repaint 回调参数直接内联类型——一次性且参数名自解释，
  IKJUWP 三判据不起别名）。

### 3.2 yate/editor.py

1. 类属性区（:155 `quickfix_flows` 后）加 `git_flows: GitFlows`；
   导入 `from yate.flows.git_flows import GitFlows`、`from textual.timer import Timer`。
2. `__init__` 组装序列（:199 `_build_models` 之后）插入 `_build_git_flows(self)`，
   并在组装顺序注释块补一行（§三.8 第 4 步）。
3. `make_view`（:305-317）：EditorView 构造追加
   `git_marks=self.git_flows.line_marks,`。
4. `on_mount`（:391 `self.refresh_ui()` 前）：

```python
        if self.config.git_enable:
            # Git polling follows the IdleTracker shape (app.py:214): the
            # interval is the spawn-rate ceiling; poll() self-guards.
            self._git_timer = self.app.set_interval(
                float(self.config.git_poll_interval), self.git_flows.poll
            )
```

   实例属性声明 `self._git_timer: Timer | None = None`（__init__ 中 :174 附近）。
5. `on_unmount`（:399-418）teardown 链首（extension teardown 之前）：

```python
        if self._git_timer is not None:
            self._git_timer.stop()
            self._git_timer = None
        self.git_flows.close()
```

   （timer 停止 + 退订，在途 worker 由 Textual 随 App 生命周期取消，不留悬空回调。）
6. 行数回填：实测 N3 → `SIZE_EXEMPT_LINE_COUNTS["editor.py"]` 与 §三.7 表 editor.py 行，
   bullet 追加 `2026-11-30 git-integration plan-d re-measure N3 lines` 注记。

### 3.3 yate/editor_compose.py

1. `__all__`（:62-69）追加 `"_build_git_flows"`；导入 GitService/GitFlows。
2. 新工厂（`_build_macro_flows` 之后）：

```python
def _build_git_flows(ed: yate.editor.Editor) -> None:
    """Build the passive git service and its polling flow (L0 + L3 pair)."""
    git = GitService(workspace_root=lambda: ed.workspace.root)
    ed.git_flows = GitFlows(
        git,
        ed.config,
        ed.session,
        ed.events,
        spawn=ed.app.run_worker,
        message=ed.message,
        mounted=lambda: ed.mounted,
        refresh_status=lambda: ed.status_bar.refresh_status(),
        refresh_views=ed.refresh_ui,
        refresh_explorer=lambda: ed.explorer_tree.refresh_git_colors(),
    )
```

   （repaint 回调全部 lambda 惰性解引用——widgets 尚未构造，事件/定时器只在构造后触发，
   与 :88-94 chunked_flows 注入同型。）
3. `_build_widgets`：
   - ExplorerTree 构造（:172-178）追加 `status_of=lambda path: ed.git_flows.kind_for(path),`；
   - StatusBar 构造（:189-195）追加 `git_segment=ed.git_flows.status_segment,`。
4. `_build_pane_stack`：FileManagerFlows 构造（:367-381）追加
   `git_kind=lambda path: ed.git_flows.kind_for(path),`。

### 3.4 yate/flows/file_manager_flows.py

- `__init__` 加参 `git_kind: Callable[[Path], GitFileKind | None] | None = None`
  （import GitFileKind 自 services.git，L3→L0 合法）；存 `self._git_kind`；
  `_build_screen`（:124-143）透传 `git_kind=self._git_kind`。

### 3.5 规则文档同步（§三.8 第 6 步）

- architecture-boundaries.md §一 L3 flows 枚举追加
  `git_flows.py（git-integration plan-d 接入：不 import editor_components，免登记 UI_FROZEN_FILES）`；
  §三.8 末尾追加一段接入实录（仿 macro_flows/navigation_flows 注记格式）。

## 四、测试用例（tests/test_git_flows.py）

fixture：`FakeSpawn`（记录协程、不真跑）、`make_flows(git_state=..., config=...)`——
GitService 用 plan-a 的 fake runner 构造；回调全部计数闭包。

| 用例名 | 三要素 |
|---|---|
| `test_poll_skips_when_git_disabled` | config.git_enable=False；poll；断言 spawn 计数 0 |
| `test_poll_skips_without_workspace_root` | root provider 返回 None；断言 spawn 0 |
| `test_poll_skips_while_in_flight` | 置 `_in_flight=True` 后 poll；断言 spawn 0 |
| `test_poll_spawns_async_worker_coroutine` | 正常态 poll；断言 spawn 收到协程对象且 group="git"（inspect.iscoroutine）——**输入线程零阻塞的结构证据** |
| `test_refresh_applies_callbacks_on_state_change` | 驱动协程完成（`asyncio.run` 或 await）；断言 refresh_status/views/explorer 各 1 次 |
| `test_refresh_skips_repaint_on_identical_state` | fake runner 两次同输出 → 同一 state 对象（服务缓存语义）；断言第二次回调 0 次 |
| `test_refresh_survives_runner_failure` | runner 返回 (128,"")；断言不抛、回调按 state 变化规则执行、`_in_flight` 复位 |
| `test_in_flight_flag_reset_after_failure` | 同上；断言 finally 后 poll 可再次 spawn |
| `test_document_saved_event_triggers_poll` | events.emit(DOCUMENT_SAVED, ...)；断言 spawn 计数 +1 |
| `test_close_unsubscribes_events` | close() 后 emit；断言 spawn 不再增长（`events.listener_count(DOCUMENT_SAVED)` 回落到 0） |
| `test_status_segment_none_when_disabled` | 断言 status_segment() is None（状态栏整段隐藏） |
| `test_line_marks_none_for_unnamed_buffer` | doc.path None；断言 None 且服务未被调用 |
| `test_kind_for_delegates_to_service` | 注入 MODIFIED 记录；断言 kind_for(root/"a.py") is MODIFIED |

App 级集成（并入本文件或按 tests/test_app_idle.py 先例）：
`test_editor_mount_starts_git_timer`——YateApp(run_test) 挂载后断言
`editor._git_timer is not None`（config.git_enable 默认 True，workspace 指向 tmp git 假目录时
fake runner 注入需经构造参数——**若 pilot 构造无法注入 runner，则本用例降级为断言 timer
存在 + 立即 unmount 断言 stopped**，手工验证走 §五 冒烟）。

### 架构守卫回归

不新增守卫用例（保持 49）；本计划改动后必须全绿：#23（GitFlows 无 app 句柄）、
#33（层秩：git_flows L3→L0/L1 全向下）、#46（editor.py 行数三方一致）、
#8/#16（services/git.py 已在 wave-1 覆盖，此处回归）。

## 五、验收命令

```powershell
.venv\Scripts\python.exe -m pyright yate/flows/git_flows.py yate/editor.py yate/editor_compose.py yate/flows/file_manager_flows.py tests/test_git_flows.py
.venv\Scripts\python.exe -m pytest tests/test_git_flows.py tests/test_editor_compose.py tests/test_file_manager_flows.py tests/test_app_file_manager.py -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q     # 49 passed
.venv\Scripts\python.exe -m pytest tests/ -q -n auto                # 全量（含 plan-a/b/c 回归）
.venv\Scripts\python.exe -m tools.smoke_test                        # 冒烟
```

手工验证（无法自动化部分）：在真实 git 仓库目录启动 `.venv\Scripts\python.exe -m yate .`——
1) 状态栏出现 ` 分支名` 与黄点；`git commit -a` 后 ≤ 间隔+1s 变绿点；
2) 改一行保存，gutter 该行现黄色 `┃`；撤销后消失；LSP 诊断行显示 ✖ 而非 git 条；
3) 新建未跟踪文件，explorer 行橙色、file manager 同步；`theme latte` 切换后颜色随新主题；
4) 非 git 目录启动：状态栏无 git 段、树/ gutter 无变化、无错误栈。

## 六、风险与回滚

- 风险：`set_interval` 回调在 App 退出竞态中触发 → poll 首行守卫 + worker
  `exit_on_error=False`、group="git"（LspSync 同款收口）；on_unmount 先停 timer 再退订。
- 风险：切换工作区（`:cd`）后旧缓存误着色 → GitService.refresh 的 root 变更清缓存（plan-a
  用例 `test_root_change_clears_state` 锁定）。
- 风险：editor.py 行数超注记 → #46 兜底，同 commit 回填。
- 回滚：revert 本提交（flows/接线/规则注记/行数表一体），plan-a/b/c 端点缺省 None 自动回到零感知状态。

## 七、执行期偏差与主代理裁决（2026-12-01，wave-3）

1. GitFlows 未注入 session/message（计划草图列出但正文未用，死参数删除）；新增
   workspace_root provider 注入——已落地 git.py 将 provider 存为私有，无公开访问器，
   注入同源 lambda 是不改 L0 的唯一合规路径（pyright reportPrivateUsage）。
2. 快照比较用 `==` 而非草图 `is`：git.py refresh() 每次返回新 RepoState，`is` 永不
   短路；计划用例 `test_refresh_skips_repaint_on_identical_state` 语义按值相等落地。
3. spawn/mounted 之后加 `*` keyword-only（工厂本就以关键字传参，防位置错误）。
4. `tests/test_editor_compose.py::test_editor_compose_exports_six_factories` 断言
   恰 6 工厂，新增 `_build_git_flows` 后为 7。主代理裁决：expected 集合补入、
   用例 docstring six→seven、`test_editor_imports_factories_from_compose` 循环补名；
   该文件并入 plan-d 提交面。
5. git_flows.py:74 注释 `issue §二` → `issue IKZ3YP`（守卫 #34 ASCII 拦截）。

主代理独立复核：pyright 零诊断；定向与 test_architecture 49 passed。
