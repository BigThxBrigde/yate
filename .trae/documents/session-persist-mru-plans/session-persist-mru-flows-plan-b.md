# 子计划 b：L3 流程接线（SessionFlows / Editor 挂点）— wave-2

前置：wave-1 plan-a 已验收（`session_snapshot.py`、`EditorSession.recent`、
`config.session_persist` / `config.mru_size` 就位）。必读
[overview.md](overview.md) 与 `architecture-boundaries.md` §三.8（新增流程模块
接入清单六条）、R11（先登记 `UI_FROZEN_FILES` 再加 import）、R12（tracing 日志）。

## 1. 输入与取证事实（worktree @ 67ec1b13 实读）

- [editor.py](../../../yate/editor.py)（实测 935 行，§三.7 豁免中）：
  类属性区 :115-159；`__init__` 组装序列 :210-216（`_build_models` →
  `_build_git_flows` → `_build_macro_flows` → `_build_widgets` →
  `_open_startup_target` → `_build_pane_stack` → `_build_key_ui`）；
  `on_mount` :370-416（`self._mounted = True` :372、explorer 同步 :384、
  **chunked 扫描循环 :391-393 遍历 `session.docs` —— 恢复必须在此之前完成**、
  pending hex :414-416）；`on_unmount` :418-444（git timer 先停 :423-426，
  随后 extension/terminal/LSP teardown）；`quit` :895-903（`:q` 拦截未保存，
  `app.exit()` 走 Textual unmount）。
- [editor_compose.py](../../../yate/editor_compose.py)（514 行）：
  `_build_models` :75-133；`_build_widgets` :176-263（`document_flows` :243-258）；
  `_open_startup_target` :266-276（无 target 时 `session.new_buffer()` 种子 ：275-276）；
  `_build_pane_stack` :279-488（`PaneManager` :292-298、`OverlayFlows` :327-353、
  `document_flows.attach_pane_stack` :457）。
- [panes.py](../../../yate/editor_components/panes.py)（698 行）：
  `PaneManager` :65（`root`/`active`/`views`/`pending_restores` :86-97）；
  `capture_active` :167-187（活跃 leaf 的 buffer/scroll 写回 ViewState，
  含 S17 pending_restores 守卫）；`apply_doc` :189-212（cursor/anchor 钳制、
  `session.index` 同步 :202-203、经 `host.restore_scroll` 布局感知滚动恢复）；
  `split_active` :254-275（`reconcile` → `apply_doc` → `after_pane_focus`
  时序先例）；`PaneHost.reconcile` :564-601（重建 widget 子树 + 非 focus leaf
  滚动恢复 + focus）。
- [document_flows.py](../../../yate/flows/document_flows.py)（480 行）：
  `activate_doc` :176-187（pre-mount 分支只 `session.activate` + 发
  `DOCUMENT_ACTIVATED`）；`_open_document` :203-230（`session.open`、
  readonly 应用、发 `DOCUMENT_OPENED` :227、再 `activate_doc`）；`workspace`
  成员可 `set_root`。
- [events.py](../../../yate/services/events.py)：`EditorEvent.DOCUMENT_ACTIVATED`
  :52；`EventHub.subscribe` :124-143（git_flows 订阅先例见 editor_compose.py
  :145-173 注释）。
- [data_store.py](../../../yate/services/data_store.py) :90-163（read/write/
  remove/names）。
- 触发的架构条款：**R11**（`flows/session_flows.py` 需 import
  `yate.editor_components.panes` 类型 → 先登记 `UI_FROZEN_FILES` 新键）、
  §三.8 六条接入清单、§四「L3 需要外壳能力」= 动词/状态查询注入
  （`test_flow_modules_hold_no_app_handle`）、R12（`log = tracing.get_logger(__name__)`）。

## 2. 独占文件清单（wave-2 与 plan-c 不重叠）

| 文件 | 操作 |
|---|---|
| `yate/flows/session_flows.py` | 新增（约 330 行） |
| `yate/flows/document_flows.py` | 修改（新增 `open_for_restore`，约 +25 行） |
| `yate/editor_compose.py` | 修改（`_build_session_flows` 工厂，约 +30 行） |
| `yate/editor.py` | 修改（import / 类属性 / 组装 / on_mount / on_unmount，约 +15 行） |
| `tests/test_architecture.py` | 修改（UI_FROZEN_FILES 新键 + editor.py 豁免行数同步） |
| `tests/test_session_persistence.py` | 修改（flows/集成用例） |

## 3. 具体修改

### 3.1 §三.8 接入清单执行（六条逐条）

1. 模块命名 `flows/session_flows.py`、类名 `SessionFlows` ✓；
2. `editor.py` 声明类属性 `session_flows: SessionFlows`（:159 `git_flows` 之后）；
3. `_build_session_flows` 工厂（editor_compose.py，`_build_pane_stack` 内
   `ed.panes` 构造 :298 之后、`OverlayFlows` :327 之前构造 —— 它只被
   editor/editor 内部消费，不依赖 overlays）构造，注入具体协作者与回调，
   **不持 App 句柄**；
4. `Editor.__init__` 组装顺序注释补一行（session_flows 在 _build_pane_stack 内
   panes 之后构建，承担默认槽保存/恢复与 MRU 编排）；
5. 先登记 `tests/test_architecture.py` 的 `UI_FROZEN_FILES` 新键
   `"flows/session_flows.py": {"yate.editor_components", "yate.editor_components.panes"}`
   （import `PaneManager` 类型 + 运行期调用），**登记先落盘再加 import**；
6. 同步规则 §一 L3 清单（`architecture-boundaries.md` flows 枚举追加
   `session_flows.py`，注明 import editor_components.panes、已登记
   UI_FROZEN_FILES）与本清单（模仿 macro_flows/navigation_flows 的括号补登格式）。

### 3.2 `yate/flows/session_flows.py`（L3）

```python
"""Session persistence flows: default-slot save/restore, named sessions, MRU.

Constructed by the editor (architecture-boundaries section 3.8); the snapshot
model and codec live in :mod:`yate.session_snapshot` (L1) and the writable
bytes go through :mod:`yate.services.data_store` (L0) -- nothing here holds an
App handle and no upward import exists.
"""

DEFAULT_SLOT: str = "default"          # sessions/default.json
SESSIONS_DIR: str = "sessions"
RECENT_DOC: str = "recent.json"
#: Empty-query recent rows cap: min(mru_size, RECENT_GROUP_CAP).
RECENT_GROUP_CAP: int = 10

class SessionFlows:
    def __init__(
        self,
        config: YateConfig,
        session: EditorSession,
        workspace: Workspace,
        events: EventHub,
        open_for_restore: Callable[[Path], Document | None],
        panes: PaneManager,
        reconcile: Callable[[Leaf], Awaitable[None]],   # = pane_host.reconcile
        close_documents: Callable[[list[Document]], None],  # = editor.documents_closed
        refresh_explorer: Callable[[], None],
        message: MessageFn,
        mounted: StateQuery,
    ) -> None: ...
```

依赖边（全部向下）：`yate.config`、`yate.session`、`yate.session_snapshot`、
`yate.services.data_store`、`yate.services.workspace`、`yate.services.events`、
`yate.editor_core.document`、`yate.editor_components.panes`（R11 已登记）、
`yate.flows`（MessageFn/StateQuery 词汇表）。

公共 API 与行为（全部先读 `config.session_persist` / `config.mru_size`）：

- `record_document(self, payload: object) -> None` —— 订阅
  `DOCUMENT_ACTIVATED` 的回调（`Editor.on_mount` 里
  `self.events.subscribe(EditorEvent.DOCUMENT_ACTIVATED, self.session_flows.record_document)`
  由 `_build_session_flows` 返回后、`Editor.on_mount` 前完成订阅；订阅动作放
  `_build_session_flows` 尾部更稳 —— **定稿：工厂尾部直接订阅**，无需 editor
  参与）。实现：payload 为 `DocumentActivated`；`doc.path is None` 或
  `not doc.path.exists()` → 跳过（欢迎页/未命名 buffer/新建文件/已删路径）；
  否则 `session.recent.record(doc.path, cap=config.mru_size)`。
- `save_default_session(self) -> None` —— `on_unmount` 挂点：
  1. `config.session_persist` 为 False → return（AC5）；
  2. `panes.capture_active()`（把活跃 buffer/scroll 写回 ViewState，panes.py
     :167 已有）；
  3. 组快照：`docs` = `[relative_path(doc.path, workspace.root) for doc in session.docs if doc.path is not None]`；
     无 path 的 tab 不入库；`active` = `session.index` 映射到入库列表的
     下标（映射不到取 0）；`tree`/`active_leaf` =
     `panes.snapshot()`（见 3.3）—— 若树中存在无 path doc（欢迎页），该 leaf
     的 `doc_index` 为 None → 由 `PaneManager.snapshot` 按「该 leaf 无 doc 索引
     则整快照降级为 None」处理，本次退出不写文件（保守：欢迎页会话不留快照）；
  4. `data_store.write_text("sessions/default.json", encode_snapshot(snap))`
     与（`config.mru_size > 0` 且 recent 非空时）
     `data_store.write_text("recent.json", encode_recent(session.recent.items()))`；
  5. 全程 try/except `Exception`（`noqa: BLE001`，退出路径绝不抛）→
     `log.warning`。
- `restore_last_session(self) -> None`（sync 方法；`on_mount` 挂点）：
  1. `config.session_persist` False → return；
  2. `text = data_store.read_text("sessions/default.json")`；None → return；
  3. `snap = decode_snapshot(text)`；None → `log.warning` 后 return（AC9）；
  4. `snap.workspace_root` 非 None 且 `Path(snap.workspace_root).is_dir()` →
     `workspace.set_root(...)`（root 已不同时）+ `refresh_explorer()`；
  5. 逐条 `open_for_restore(resolve_path(raw, workspace.root))`：解析失败 /
     文件不存在 / 打开失败（含 OSError、二进制返回 None）→ `log.warning`
     并跳过该条（AC3），保留下标重映射表；一条都没开成 → return（种子
     欢迎页原样保留）；
  6. `close_documents`？—— 启动场景当前 docs 只有种子 buffer（无 LSP/lsp 状态
     尚未建立 server），直接 `session.docs = [新 docs]`、
     `session.index = clamp(snap.active, 0, len-1)`；种子 Document 无需
     didClose（尚未 didOpen）。`session.welcome_visible = False`；
  7. `panes.restore(tree_spec, resolve_doc)`（见 3.3）建立模型树 →
     `session.index` 由 `apply_doc` 再校准；
  8. `await self._reconcile(panes.active)`（异步，经注入动词）→
     `panes.apply_doc(panes.active)`（cursor/scroll 落位，panes.py :189）；
  9. 加载 MRU：`data_store.read_text("recent.json")` → `decode_recent` →
     `session.recent.replace_all(paths)`（放在最后，天然不被恢复过程污染）；
  10. 全程 try/except → warning，绝不抛出阻塞启动。
- `save_named_session(self, name: str) -> None` —— `:mksession`：
  `is_valid_session_name` 拒绝 → `message(f"invalid session name: {name}", "warn")`；
  否则同 save_default 的 2-3 步（不写 recent），写
  `sessions/{name}.json`，成功 `message(f"session saved: {name}", "ok")`。
- `load_named_session(self, name: str) -> None` —— `:loadsession`：
  名字校验失败 → warn；`read_text` 缺失 / `decode_snapshot` None →
  `message(f"cannot load session: {name}", "warn")` 并保持当前会话不变（issue 4.4）；
  成功路径 = `restore_last_session` 的 4-8 步 + **先 teardown 当前会话**：
  `close_documents(list(session.docs))`（= `Editor.documents_closed`，发
  `DOCUMENT_CLOSED` + `lsp_sync.documents_closed` → didClose，editor.py :307-315）
  + 逐 doc `doc.chunked = None; session.marks.drop_doc(doc.uid)`；
  `session.docs = []` 后走同一恢复管线；成功
  `message(f"session loaded: {name}", "ok")`。
- `list_sessions(self) -> list[str]` —— `[n[:-5] for n in data_store.names(SESSIONS_DIR) if n.endswith(".json")]`。
- `delete_session(self, name: str) -> bool` —— 名字校验 + `data_store.remove(f"sessions/{name}.json")`。
- `persist_recent(self) -> None` / `load_recent(self) -> None` —— recent.json
  编解码（`{"version": 1, "paths": [...]}`，`decode_recent(text) -> list[Path] | None`
  私有函数，坏数据 warning 返回 None）。

### 3.3 `yate/editor_components/panes.py` 新增 `PaneManager.snapshot()` / `PaneManager.restore()`

- `snapshot(self) -> tuple[NodeSpec, int] | None`：捕获后调
  `session_snapshot.tree_to_spec(self.root, doc_index=lambda doc: (self.session.docs.index(doc) if doc.path is not None and doc in self.session.docs else None), state_of=...)`；
  返回 `(spec, leaves(self.root).index(self.active))`；任一 leaf 绑定无 path doc
  （欢迎页）→ None（3.2 第 3 步据此不写文件）。
  `state_of(leaf, doc)`：`state = leaf.states.get(doc.uid)`；None 时以
  `ViewState(cursor=doc.buffer.cursor, anchor=doc.buffer.anchor)` 为准（与
  `Leaf.state_for` :586 同语义，但**不写入**）。
- `restore(self, spec: NodeSpec, resolve_doc: Callable[[int], Document | None]) -> bool`：
  调 `session_snapshot.restore_tree(spec, resolve_doc)`；None → False；
  否则 `self.root = tree`、`self.active = leaves_list[active_ordinal]`
  （ordinal 由 SessionFlows 从快照传出并钳制）、`return True`。
  widget 重建由调用方 `await reconcile(active)` 完成（与 `split_active` :268-274
  同形）。**不改** `self._ids`（新 leaf id 由 restore_tree 内
  `next(self._ids)` 分配 —— restore_tree 需接收 id 分配器
  `Callable[[], int]`，传 `lambda: next(self._ids)`，避免 id 撞车已有 views）。

### 3.4 `yate/flows/document_flows.py` 新增 `open_for_restore`

紧邻 `_open_document` :203 之后：

```python
def open_for_restore(self, path: Path) -> Document | None:
    """Open *path* for session restore without user-facing side effects.

    Reuses the :meth:`_open_document` open lifecycle (readonly flag,
    ``DOCUMENT_OPENED`` emission for LSP didOpen) but skips the message
    line, the explorer refresh and -- crucially -- the activation event,
    so the restored tab order never rewrites the persisted MRU order.
    Returns ``None`` when the path is gone, unreadable or binary.
    """
```

实现体：`reused` 判断 + `session.open(path)`（OSError → `log.warning` 返回
None）+ binary None + `_apply_session_readonly` + 发
`EditorEvent.DOCUMENT_OPENED`。**不发** `DOCUMENT_ACTIVATED`（MRU 挂在该事件上，
见 overview D2）。

### 3.5 `yate/editor_compose.py` 新增 `_build_session_flows`

- `__all__` :64-72 追加 `"_build_session_flows"`。
- 函数体（`_build_pane_stack` :299 `ed.pane_host = PaneHost(...)` 之后调用）：

```python
def _build_session_flows(ed: yate.editor.Editor) -> None:
    """Build the session persistence flows and subscribe the MRU hook."""
    ed.session_flows = SessionFlows(
        ed.config,
        ed.session,
        ed.workspace,
        ed.events,
        open_for_restore=ed.document_flows.open_for_restore,
        panes=ed.panes,
        reconcile=ed.pane_host.reconcile,
        close_documents=ed.documents_closed,
        refresh_explorer=ed.explorer_tree.refresh_tree,
        message=ed.message,
        mounted=lambda: ed.mounted,
    )
    ed.events.subscribe(
        EditorEvent.DOCUMENT_ACTIVATED, ed.session_flows.record_document
    )
```

调用位置：`_build_pane_stack` 内、`ed.document_flows.attach_pane_stack(...)`
:457 之后（保证 document_flows/panes/pane_host 均就绪）；并同步
`Editor.__init__` 组装顺序注释（editor.py :187-209 区段追加一行）。

### 3.6 `yate/editor.py` 挂点

- import 区：`from yate.flows.session_flows import SessionFlows`（:72-89 flows
  导入组，字母序插入）；
- 类属性 :159 后加 `session_flows: SessionFlows`；
- `on_mount`（:370-416）：在 :384 `self.sync_explorer_visibility()` 之后、
  :385 `view = self.panes.active_view` 之前插入：
  ```python
  # Session restore runs before the chunked-scan loop below so restored
  # chunked documents start their scans with the rest (issue IL0UVG).
  self.session_flows.restore_last_session()
  self._reconcile_restored_session()
  ```
  其中 `_reconcile_restored_session` 是 editor.py 的薄方法（~12 行）：
  restore 真正换了树时（由 restore 返回值或 `panes.root` 变化判断 ——
  **定稿：`SessionFlows.restore_last_session` 返回 `bool`**，True 表示树被
  替换）`await self.pane_host.reconcile(self.panes.active)` +
  `self.panes.apply_doc(self.panes.active)` + `self.after_pane_focus()`；
  editor.on_mount 是 async 函数，可直接 await。
- `on_unmount`（:418-444）：git timer 停止块 :426 之后、extension teardown
  之前插入 `self.session_flows.save_default_session()`（状态完整时尽早保存；
  纯模型读取 + 一次原子写，毫秒级）。
- 行数预估：935 + ~18 ≈ 953 → **必须**同步两处豁免（3.7）。

### 3.7 `tests/test_architecture.py` 本波修改

- `UI_FROZEN_FILES` :199- 追加键
  `"flows/session_flows.py": {"yate.editor_components", "yate.editor_components.panes"}`；
- `SIZE_EXEMPT_LINE_COUNTS["editor.py"]` :436 改为实测值（执行时以
  `splitlines()` 实测回填，预估 953）；
- `architecture-boundaries.md` §三.7 表 `editor.py` 行同步同值（规则文档在
  本计划一并改，属同一提交）。

## 4. 新增测试与验证方案

### 4.1 `tests/test_session_persistence.py` 追加（flows 层，headless 构造）

Fixture：`make_editor(pilot)` 沿用 `tests/test_app_panes.py` /
`test_app_palette.py` 的 pilot 构造惯例（`YateApp(target=tmp_path...)` +
`async with pilot.run_test()`）；数据目录隔离沿用 `tests/conftest.py` 对
`~/.yate` 的既有做法（若 conftest 无隔离 fixture，则
`monkeypatch.setattr(yate.paths, "yate_home", lambda: tmp_path)` —— 以
conftest 实际为准，plan-a/b 执行时先读 `tests/conftest.py` 确认）。

| 用例名 | 前置 / 操作 / 断言 |
|---|---|
| `test_quit_persists_default_slot_with_tabs_and_pane_tree` | pilot 打开 3 个文件、`:vsplit` + `:split`、切到第 2 个 tab；退出 pilot（app.exit → on_unmount）；读 `sessions/default.json`：assert docs=3 条、active=1、tree 为 split 结构、active_leaf 与退出时一致 |
| `test_restart_restores_tabs_active_and_viewstates` | 上例保存后新建 App（无 target）：assert `session.docs` 路径序一致、`session.index` == 1、每个 leaf 的 `states[doc.uid].cursor` 与退出前相同、`workspace.root` 被恢复 |
| `test_restore_skips_missing_files_with_warning_and_no_blank_leaf` | 快照中 1 条路径指向已删文件（保存后 `tmp_path/"gone.py".unlink()`）；重启；assert 其余 2 条恢复、`caplog` 有该文件的 warning、`panes.leaf_count == 2`、无 doc 为 None 的 leaf |
| `test_restore_corrupt_json_starts_pristine` | 手写 `"sessions/default.json"` 内容为 `"{oops"`；重启；assert 启动正常（pilot 不抛）、`session.docs` 只有种子 buffer、caplog 有 warning |
| `test_session_persist_off_skips_save_and_restore` | yaterc 写 `session_persist = False`（用 `YateApp(config=cfg)`，`cfg.session_persist = False`）；退出后 assert `data_store.resolve("sessions/default.json")` 不存在；重启后 docs 只有种子；再 `cfg.session_persist = True` + 手写合法快照 → `loadsession` 路径仍可恢复（AC5 显式命令可用） |
| `test_q_block_and_q_force_snapshot_excludes_unsaved_text` | 打开文件输入文本不保存 → `:q` 被拦截（screen 仍在）；`:q!` 退出后读快照：assert docs 含该路径但 JSON 全文不含未保存文本串（AC4） |
| `test_mksession_loadsession_listsession_delsession_roundtrip` | `:mksession demo` → 改布局（关一个 leaf、换 active）→ `:loadsession demo` → assert `panes.root` 结构/active/`session.index` 与 mksession 时一致；`:listsession` 输出含 `demo`（`editor.overlays` 的 OutputScreen 或 message 断言，见 plan-d 实现）；`:delsession demo` 后 `list_sessions() == []` |
| `test_loadsession_missing_name_keeps_current_session` | 无任何快照时 `:loadsession nope`；assert docs/panes 不变 + warn 消息 |
| `test_mksession_rejects_illegal_name` | `:mksession "bad name"`；assert warn 且 `sessions/` 无新文件 |
| `test_restore_does_not_rewrite_recent_order` | 预置 recent.json 顺序 [c, a, b]；快照 docs=[a, b, c]；重启；assert `session.recent.items()` 仍是 [c, a, b]（D2 关键回归） |
| `test_document_activation_records_mru_with_skips` | 驱动 `open_path_later` 打开存在文件、`:enew` 未命名、`welcome`；assert recent 只含存在文件的 resolved path，无 `[no name]`/None 路径 |

验证目标：AC1-AC5、AC8、AC9 的行为面 + D2 顺序保护。
命令：`.venv\Scripts\python.exe -m pytest tests/test_session_persistence.py -q -n auto`（退出码 0；
flake 时 `-n 1` 复核）。

### 4.2 架构守卫（落 `tests/test_architecture.py`）

- 无新增守卫用例：R11 由既有 `test_collaborators_keep_widget_coupling_frozen`
  （读取 `UI_FROZEN_FILES`）自动覆盖新键；流程模块无 App 句柄由
  `test_flow_modules_hold_no_app_handle` 覆盖（SessionFlows 不写 `self.app`）；
  层秩由 plan-a 已登记的 `session_snapshot.py` + 既有 `flows/` 前缀秩覆盖。
- 手工验证（UI 时序类，无法纯 headless 断言的部分）：
  按 `textual-pilot-smoke` 技能跑一次「打开 → 分屏滚动到中部 → 退出 → 重启 →
  观察滚动位置」，预期光标/滚动与退出前一致（AC2 的可见面）。

### 4.3 验收命令（本计划整体）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/
.venv\Scripts\python.exe -m pytest tests/test_session_persistence.py tests/test_panes.py tests/test_document_flows_saveas.py tests/test_app_panes.py tests/test_architecture.py -q -n auto
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

全部退出码 0（含 `-n 1` 复核口径）。

## 5. 输出

- `SessionFlows` 完成保存/恢复/命名会话/MRU 编排；editor.py 两个生命周期挂点
  就位；`DocumentFlows.open_for_restore` 供恢复复用；panes 快照/恢复落地；
  R11 登记与 §三.8 清单同步完成；editor.py 豁免行数两处同步。

## 6. 风险与回滚（本计划局部）

- 风险：on_mount 恢复时序错位（在 chunked 扫描之后跑会漏 restored 大文件的
  后台扫描）→ 已在 3.6 固定插入点；reconcile 与 focus 竞争 → 沿用
  `split_active` 时序；`_ids` 撞车 → restore_tree 注入 id 分配器。
- 回滚：`session_flows.py` 删除、editor.py/compose/document_flows/panes 改动
  还原即回原状；`sessions/`、`recent.json` 数据文件残留无行为（下次代码仍在时
  也可直接使用）。

## 7. 执行记录（wave-2 plan-b 实施落盘，供 context 压缩后续作）

### 7.1 已完成（落盘为证，勿凭记忆重建）

1. **R11 先登记**：`tests/test_architecture.py` `UI_FROZEN_FILES` 已追加键
   `"flows/session_flows.py": {"yate.editor_components", "yate.editor_components.panes"}`
   （带注释，位于 lsp_navigation_flows 键之后）。
2. **新增 `yate/flows/session_flows.py`**（约 430 行）：常量
   DEFAULT_SLOT="default" / SESSIONS_DIR="sessions" / RECENT_DOC="recent.json" /
   RECENT_GROUP_CAP=10；私有 `_slot(name)`、`_encode_recent`、`_decode_recent`
   （`{"version":1,"paths":[...]}`，坏数据 warning 返 None）；
   `SessionFlows.__init__` 签名与计划 §3.2 一致（config/session/workspace/events/
   open_for_restore/panes/reconcile/close_documents/refresh_explorer/message/
   mounted，回调存 `self._*`）；公共 API：`record_document`（isinstance 守卫
   DocumentActivated + path None/not exists 跳过 + recent.record(cap=mru_size)）、
   `save_default_session`（try/except→log.warning，`_capture_snapshot` None 不写）、
   `restore_last_session -> bool`（session_persist 门 + read_text + decode_snapshot
   + `_restore_snapshot`）、`save_named_session`、`async load_named_session`
   （teardown → `_restore_snapshot` → await reconcile + apply_doc + message）、
   `list_sessions`、`delete_session`、`persist_recent`、`load_recent`；
   私有 `_capture_snapshot`（capture_active→panes.snapshot()、remap 下标、
   active_leaf 由 panes.snapshot 传出）、`_restore_snapshot(_inner)`（root 恢复
   + set_root/refresh_explorer、逐条 resolve_path/exists/open_for_restore +
   remap、全空返 False、panes.restore(tree, active_leaf, resolve_doc)、
   session.docs/index/welcome_visible 赋值、load_recent 收尾）、
   `_teardown_current_session`（close_documents + doc.chunked=None +
   marks.drop_doc + docs=[]）。
3. **`yate/session_snapshot.py` restore_tree 加 `next_id: Callable[[], int] | None
   = None` 参数**（§3.3 要求的 id 分配器；默认 count(1) 向后兼容 plan-a 测试）。
4. **`yate/editor_components/panes.py`**：import session_snapshot（NodeSpec/
   ViewStateSpec/restore_tree/tree_to_spec）；PaneManager 新增 `snapshot()`、
   `restore(spec, active_ordinal, resolve_doc)`（next_id=lambda: next(self._ids)、
   ordinal 钳制）、`_doc_index`、`_state_of`（不写入 states）。
5. **`yate/flows/document_flows.py`**：`_open_document` 之后新增
   `open_for_restore`（计划 §3.4 docstring 原文；OSError→warning 返 None；
   binary→info 返 None；不发 DOCUMENT_ACTIVATED）。
6. **`yate/editor_compose.py`**：import SessionFlows + EditorEvent；
   `__all__` 追加；新增 `_build_session_flows` 工厂（§3.5 原文 + 订阅
   DOCUMENT_ACTIVATED）；调用点在 `_build_pane_stack` 内
   `attach_pane_stack(...)` 之后、WindowFlows 之前（带注释）。
7. **`yate/editor.py`**（935→**实测 966 行**）：import `_build_session_flows`
   + `SessionFlows`；类属性 `session_flows: SessionFlows`；组装注释补
   session flows 一段；`on_mount` 在 sync_explorer_visibility 之后插入
   `restored = self.session_flows.restore_last_session()` +
   `await self._reconcile_restored_session(restored)`；新增 async
   `_reconcile_restored_session(restored: bool)`（False 早返回；reconcile +
   apply_doc + after_pane_focus，split_active 时序）；`on_unmount` 在
   git_flows.close() 之后、extension teardown 之前插入
   `self.session_flows.save_default_session()`。
8. **`tests/test_architecture.py` 豁免同步**：SIZE_EXEMPT_LINE_COUNTS
   `"editor.py": 966`（注释块追加 re-measure 注记）。
9. **中途验证**：`.venv\Scripts\python.exe -m pyright yate/` → 退出码 0，
   0 errors。

### 7.2 未完成（下一步）

- [ ] `tests/test_session_persistence.py` 追加 §4.1 的 11 个用例（pilot 构造
  惯例 `YateApp(target=...)` + `asyncio.run(scenario())` + `app.run_test`；
  conftest `isolated_home` autouse 已隔离 ~/.yate，无需再 monkeypatch；
  warning 断言用 `_LogCapture` handler 模式挂 `yate.flows.session_flows` /
  `yate.session_snapshot` logger）。**注意：:mksession/:loadsession/:delsession/
  :listsession 命令属 plan-d（wave-3）尚未注册——用例直接驱动
  `ed.session_flows` 公共方法**（save_named_session / load_named_session /
  list_sessions / delete_session），用例名保持计划表名称；roundtrip 用例的
  listsession 断言改为 `list_sessions()` 返回值断言。
- [ ] `architecture-boundaries.md` 四处同步：§一 L3 flows 枚举追加
  `session_flows.py`（模仿 navigation_flows 括号补登格式，注明 import
  editor_components.panes、已登记 UI_FROZEN_FILES）；R11 flows 枚举与登记
  记述追加；§三.7 表 `editor.py` 935→966 + 注记追加（2026-12-07 wave-2
  plan-b re-measure 966 lines）；§三.8 追加 wave 记录括号段（六条接入清单
  执行情况）。
- [x] 验收命令（§4.3）实测结果（2026-12-07，plan-b 执行收尾）：
  1. `.venv\Scripts\python.exe -m pyright yate/ tests/` → **退出码 0**，
     0 errors / 0 warnings / 0 informations。
  2. `.venv\Scripts\python.exe -m pytest tests/test_session_persistence.py
     tests/test_panes.py tests/test_document_flows_saveas.py
     tests/test_app_panes.py tests/test_architecture.py -q -n auto
     --cov-fail-under=0` → **退出码 0**（131 passed）。
  3. `.venv\Scripts\python.exe -m pytest tests/ -q -n auto
     --cov-fail-under=0` → **退出码 1**：唯一失败
     `tests/test_set_options.py::test_set_option_specs_cover_all_dispatched_options`
     （`SET_OPTION_SPECS` 含 `session_persist` / `mru_size` 而
     `commands.SET_APPLY` 未含）——wave-1 提交 84ec862a 改 `config.py`
     未改 `commands.py` 所致的**遗留失败**，`-n 1` 复核同样失败（非并行
     flake）；修复属 `commands.py`（plan-d wave-3 独占），plan-b 不碰，
     **上报主代理**。其余全部通过（含 plan-c 并行成员当前工作区状态的
     palette/overlay_flows/test_recent_files）。
  附：中途诊断性修复（均已随上述验收复验通过）——
  `session_snapshot.restore_tree` 的 `next_id` 约定统一为 callable
  （`allocate = next_id if next_id is not None else (lambda: next(ids))`，
  原「function object is not an iterator」崩溃根因）；
  `PaneManager.snapshot(doc_index)` 接收对齐回调（偏离项 ⑥）；
  `save_default_session` 补 `session_persist` 守卫（计划 §3.2 步骤 1，
  初版遗漏）；SessionFlows 增 `bind_event_subscription` / `close()`
  （偏离项 ⑦）；`_decode_recent` 保留 list 类型检查。
- [ ] 报告偏离项：① §2 独占清单遗漏 §3.3 明确要求的
  `yate/editor_components/panes.py`（已按计划正文执行，与 plan-c 文件不重叠）；
  ② §3.3 要求 restore_tree 接收 id 分配器 → 修改了清单外的
  `yate/session_snapshot.py`（加默认参数，向后兼容）；③ §3.6 代码片段
  `self.session_flows.restore_last_session()` 未接收返回值 → 按「定稿返回
  bool」改为 `restored = ...` 并作为 `_reconcile_restored_session` 参数；
  ④ roundtrip 用例的 :mksession 等命令驱动改为直接驱动 SessionFlows API
  （命令注册属 plan-d）；⑤ wave-1 `restore_tree` docstring 契约要求 caller
  先 prune（缺失 doc 的 leaf 剪除 + 下标重排，否则 AC3 部分恢复会被整树
  abort 打破）→ session_flows.py 新增模块级 `_prune_tree` 并在
  `_restore_snapshot_inner` 中接入（plan-b 职责范围内的契约履行）；
  ⑥ §3.3 的 doc_index lambda（`session.docs.index(doc)`）在目录启动场景
  （seed buffer 留在 docs[0]、无 path）下与 saved docs 列表错位（快照 tree
  leaf doc 下标越界，AC 全破）→ `PaneManager.snapshot(doc_index)` 改为接收
  对齐回调，由 `_capture_snapshot` 传入 saved-list 映射（saved_index），
  panes 侧 `_doc_index` 方法移除；⑦ 全量回归暴露 `_build_session_flows`
  订阅的 DOCUMENT_ACTIVATED 钩子在 unmount 后残留 listener
  （test_git_flows::test_editor_mount_starts_git_timer 断言 count==0）→
  SessionFlows 新增 `bind_event_subscription` / `close()`（unsubscribe
  thunk 惰性持有、幂等），`editor.on_unmount` 在 save 后调 close()
  （editor.py 最终实测 968 行，豁免两处已按 968 同步）；⑧
  `tests/test_editor_compose.py::test_editor_compose_exports_six_factories`
  断言 `__all__`/模块函数集合 → 补 `_build_session_flows`（该测试是
  __all__ 变更的直接同步义务，清单外但必要）；⑨ 全量 pytest 另有
  wave-1 遗留失败
  `tests/test_set_options.py::test_set_option_specs_cover_all_dispatched_options`
  （SET_OPTION_SPECS 已含 session_persist/mru_size 而 commands.SET_APPLY
  未含——commands.py 属 plan-d wave-3 独占，plan-b 不碰，上报主代理）。
- [ ] 最终报告（400 字内，不 git commit）。
