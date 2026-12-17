# file-watcher plan-c：L3 FileWatchFlows 轮询 flow + DOCUMENT_RELOADED 事件

所属波次：**wave-2**（依赖 wave-1 的 plan-a `Document.reload()`/`fingerprint`
与 plan-b 的 `file_watch*` config 字段全部验收通过后才开工）。
issue：IL1YIP §三.2-§三.5 / §三.7 / §四路线 A。总纲见 `overview.md`。

## 输入

- plan-a 产物：`Document.fingerprint`（读前捕获 / 写后推进）、`Document.reload()`。
- plan-b 产物：`YateConfig.file_watch` / `file_watch_interval`。
- 代码取证（当前行号，已逐条复核）：
  - [git_flows.py](../../../yate/flows/git_flows.py)：`GitFlows.__init__` 59-121
    （注入形态）、`poll()` 123-142（自守卫三连 + in-flight 去重）、
    `_refresh_and_apply` 164-183（to_thread + mounted 复查）、`close()` 217-234
    （worker 取消 + 协程收尾）、事件订阅仅在需要即时刷新时才挂（本 flow 不需要）；
  - [flows/\_\_init\_\_.py](../../../yate/flows/__init__.py)：共享能力词汇
    `MessageFn` / `SpawnFn` / `StateQuery`（PEP 695 type 语句，33/37/47），
    包根惰性（本计划零改动该文件）；
  - [session.py](../../../yate/session.py)：`docs` 335、`doc_by_uid` 473-478、
    `reset_search` 469-471；
  - [events.py](../../../yate/services/events.py)：`EditorEvent` 42-59、payload
    dataclass 62-108、`EventHub.emit` 145-166（同步同线程、监听器隔离）；
  - [editor.py](../../../yate/editor.py)：`_refresh_lsp` 599-603 —— 重载后 LSP
    自愈证据：`refresh_ui` → `_refresh_lsp` → `lsp.notify_edit(active doc)`
    以「行快照不一致」触发去抖 didChange，重载换内容必然命中；后台文档在下次
    激活时同路径自愈。**因此本计划不改 lsp_sync / LspManager**；
  - [editor_lsp/manager.py](../../../yate/editor_lsp/manager.py)：`on_document_shown`
    423-450、`notify_edit` 533-557（content_version + 行快照双闸）；
  - [overlay_flows.py](../../../yate/flows/overlay_flows.py)：指纹契约先例
    （加载 stat 217-222、写后新指纹 297-298）；
  - 测试先例：[test_git_flows.py](../../../tests/test_git_flows.py) `_SpawnLog`
    43-61、`_RecordingSpawn` 79-91、harness `make_flows` 129-191、
    guard 用例 194-226、`asyncio.run(flows._refresh_and_apply())` 驱动模式 287+。

## 目标

1. 新增 `yate/flows/file_watch_flows.py`：`FileWatchFlows` 类，git_flows 同形
   （注入协作对象与回调、自守卫 poll、单 worker 上限、close 收尾）；
2. 检测决策（去重键 = doc uid + 新指纹，一次性语义）：
   - 漂移 + 无本地编辑 + 非 chunked → `Document.reload()` 自动重载 +
     `DOCUMENT_RELOADED` 事件 + 聚合消息 + `refresh_ui`；
   - 漂移 + 有本地编辑 → 一次性 warn 冲突提示（点名 `:reload`）；
   - 漂移 + chunked → 一次性提示（`:fullload` 或重开），零自动重填；
   - stat `OSError` → 一次性删除提示；
   - 同一外部状态重复 tick → 静默（不刷屏）；外部再变 → 再提示；
   - 文档关闭 → 通知状态条目清理；
3. 新增公共入口 `reload_active()`（`:reload` 命令落点，plan-d 接线）；
4. 新增对称事件 `EditorEvent.DOCUMENT_RELOADED` + `DocumentReloaded(doc)` payload
   （同一 EventHub，扩展可订阅）。

## 非目标

- 不动 lsp_sync / LspManager（didChange 去抖自愈，见取证）；
- 不做消息行以外的 UI（无 prompt bar、无 modal）；
- 不做保存前 TOCTOU gate；
- 不订阅 DOCUMENT_SAVED / DOCUMENT_ACTIVATED（去重按「uid + 新指纹」值比较，
  save 后基线在 L0 推进、新外部状态值必然不同即再提示——无需事件钩子，
  比 git_flows 少两个订阅，close() 只收尾 worker）。

## 备选方案与否决理由

- **同步 stat（不 spawn worker）**：否决——Windows 死网络挂载（UNC 断连）上
  `stat` 可阻塞数秒，输入线程不能冒险；git_flows 用 to_thread 的同一理由。
  单 tick N 次 stat 本身廉价，代价只是 worker 生命周期管理（先例现成）。
- **去重键仅 doc uid（集合）**：否决——同 uid 的第二次外部变更会被误吞；
  「uid → 已上报的新指纹」dict 让「同状态静默 / 新状态再报 / 删除后重建再报」
  三种语义都由值比较天然表达。
- **keep-local 时推进基线**：否决——消息行形态没有显式 keep 动作；基线推进
  会让「同一外部状态」的判定失真。dict 去重已覆盖防刷屏；用户 save 时基线由
  L0 推进、状态自然重整。
- **watchdog 线程回调**：总纲已裁决路线 A，不再展开。
- **FileWatchFlows import PromptBar 做 confirm**：否决——见总纲 UX 裁决；
  免登记 `UI_FROZEN_FILES`、零抢占焦点。

## 分步实施

### 步骤 1：events.py 追加事件

- 改动文件清单：`yate/services/events.py`（170 行）。
- 具体修改：
  - `EditorEvent` **末尾**（`THEME_CHANGED` 之后）追加
    `#: A document was re-read from disk (watcher auto-reload / ``:reload``).\n    DOCUMENT_RELOADED = auto()`
    —— 追加在末尾避免 auto() 值位移（extensions/_yate.lua 按名映射，仓库内
    无按值消费者，但追加末尾是零风险形态）；
  - 文件 payload 区（`ThemeChanged` 之后）追加：

```python
@dataclass(frozen=True)
class DocumentReloaded:
    """Payload of :attr:`EditorEvent.DOCUMENT_RELOADED`."""

    doc: Document
```

- 输出：扩展经 `api.events` 可订阅 reload；hub 机制零改动（§四既定机制）。

### 步骤 2：新建 flows/file_watch_flows.py

- 改动文件清单：`yate/flows/file_watch_flows.py`（新增，预计 ≤ 260 行，
  远低于 800 阈值，**无需豁免**；单一职责：外部变更检测与分流通知）。
- 模块 docstring 要点（英文 ASCII）：轮询形态对齐 git_flows（间隔 = 检测延迟
  上限 + poll 自守卫）；stat 在 to_thread（死网络挂载不阻塞输入线程）；分流
  规则与一次性语义；无 `editor_components` import（R11 免登记）。
- 依赖（全部既有合法边）：`asyncio`、`inspect`、`collections.abc.Callable/
  Coroutine`、`pathlib.Path`、`textual.worker.Worker`、`yate.config.YateConfig`、
  `yate.editor_core.Document`、`yate.flows`（MessageFn/SpawnFn/StateQuery）、
  `yate.logs.tracing`、`yate.services.events`（EventHub/EditorEvent/
  DocumentReloaded）、`yate.session.EditorSession`。
- 模块级：`log = tracing.get_logger(__name__)`（R12，惰性 `%` 占位）。
- 类骨架（签名定案，执行者按此实现）：

```python
class FileWatchFlows:
    """Polls open documents' disk fingerprints and fans the verdicts out."""

    def __init__(
        self,
        config: YateConfig,
        session: EditorSession,
        events: EventHub,
        spawn: SpawnFn,
        mounted: StateQuery,
        *,
        message: MessageFn,
        refresh_ui: Callable[[], None],
    ) -> None:
        self._config = config
        self._session = session
        self._spawn = spawn
        self._mounted = mounted
        self._message = message
        self._refresh_ui = refresh_ui
        self._in_flight = False
        self._worker: Worker[object] | None = None
        self._worker_coro: Coroutine[None, None, None] | None = None
        #: uid -> fresh fingerprint already reported (one-shot per distinct
        #: external state; a ``None`` value = the deleted notice was told).
        self._notified: dict[int, tuple[float, int] | None] = {}
```

- `poll()`：守卫序 = `file_watch` 开关 → `_in_flight` → `_mounted()`；
  通过后**在主线程**快照
  `targets: list[tuple[int, Path, tuple[float, int]]]`
  （`for d in self._session.docs if d.path is not None and d.fingerprint is not None`
  收 `(d.uid, d.path, d.fingerprint)`；线程只摸 Path，不摸会话可变列表）；
  空表返回；随后 `self._in_flight = True`，构造
  `self._check_and_apply(targets)` 协程，`self._worker = self._spawn(coro,
  group="file-watch", exclusive=True, exit_on_error=False)`，
  `self._worker_coro = coro`（git_flows poll 同款三行）。
- `_check_and_apply(targets)`：`try: fresh = await asyncio.to_thread(
  self._stat_paths, [path for _, path, _ in targets])` / `finally:
  self._in_flight = False`；`if not self._mounted(): return`；
  `self._apply(targets, fresh)`。
- `_stat_paths(paths)`（staticmethod）：逐个 `path.stat()`，
  `OSError → None`，其余 `(st.st_mtime, st.st_size)`。
- `_apply(targets, fresh)`（zip `strict=True`）：
  1. `doc = self._session.doc_by_uid(uid)`，None（飞行中关闭）跳过；
  2. `current == baseline` → `self._notified.pop(uid, None)` 后跳过
     （外部状态回到基线：清理挂起通知）；
  3. `uid in self._notified and self._notified[uid] == current` → 跳过
     （同一外部状态已报）；
  4. 记录 `self._notified[uid] = current`；按序分类收集：
     `current is None` → `deleted.append(doc.name)`；
     `doc.chunked is not None` → `chunked.append(doc.name)`；
     `doc.modified` → `conflicted.append(doc.name)`；
     否则 `self._reload(doc)` 成功 → `reloaded.append(doc.name)`；
  5. 尾部聚合（每类至多一条消息行，多文档同 tick 聚合）：
     - `deleted`：`f"file deleted on disk: {', '.join(deleted)}"`（warn）
     - `chunked`：`f"file changed on disk: {', '.join(chunked)} (:fullload or reopen to refresh)"`（warn）
     - `conflicted`：`f"file changed on disk: {', '.join(conflicted)} -- buffer has unsaved edits; :reload discards them, keep editing to preserve"`（warn）
     - `reloaded`：`f"reloaded (changed on disk): {', '.join(reloaded)}"`（info）；
  6. `reloaded` 非空才 `self._refresh_ui()`（纯提示不需要视图重绘）；
  7. 末尾清理已关闭文档的通知条目：
     `self._notified = {uid: fp for uid, fp in self._notified.items()
     if self._session.doc_by_uid(uid) is not None}`。
- `_reload(doc) -> bool`：
  `try: doc.reload()` / `except OSError as exc:` 记
  `log.warning("watch reload failed: %s: %s", doc.path, exc)` + 消息
  `f"reload failed: {doc.name}: {exc}"`（warn）+ `return False`；
  `except RuntimeError: return False`（防御：chunked 恒走提示分支，不静默吞——
  注释说明该分支不可达；coding-style §4.5 禁静默）；
  成功则 `self._events.emit(EditorEvent.DOCUMENT_RELOADED, DocumentReloaded(doc))`
  + `self._session.reset_search()`（陈旧 match span 指向旧内容；
  document_flows._after_activate L199 同款语义）+
  `log.info("watch reloaded: %s", doc.path)` + `return True`。
- `reload_active()`（`:reload` 落点）：
  - `doc = self._session.doc`；`doc.path is None` →
    `"buffer has no file to reload"`（warn）返回；
  - `doc.chunked is not None` → `"chunked document: run :fullload instead"`
    （warn）返回；
  - `self._reload(doc)` 为真 → `"reloaded {doc.name}"`（ok）+
    `self._refresh_ui()`。
- `close()`：git_flows.close() 同款（worker 未完成则 cancel；
  `inspect.getcoroutinestate(coro) is inspect.CORO_CREATED` 则 `coro.close()`，
  防从未 await 的 RuntimeWarning——pytest `filterwarnings = error::RuntimeWarning`）。

### 步骤 3：新增测试

- 改动文件清单：`tests/test_file_watch_flows.py`（新增）。
- 头部 `# pyright: reportPrivateUsage=false` + 说明注释（test_git_flows.py:12-13
  原样先例）；harness 形态照抄 `make_flows`：`_SpawnLog`（记录协程不运行）、
  计数 closure（message 调用记录为 `(text, kind)` 列表、refresh 计数）、
  `EventHub()` + 监听器列表记录 `DOCUMENT_RELOADED` 载荷、真
  `EditorSession(YateConfig())` + `Document.open(tmp_path 文件)` 挂进
  `session.docs`；驱动：guard 用例 `poll()` 后断言 `spawn.coros`；
  决策用例 `asyncio.run(harness.spawn.coros.pop(0))` 驱动真协程
  （test_git_flows.py 287+ 的 asyncio.run 先例；收尾 `spawn.close_all()`）。

用例三要素：

1. `test_poll_skips_when_file_watch_disabled`
   - 前置：`YateConfig(file_watch=False)`；harness 有带基线文档。
   - 操作：`flows.poll()`。
   - 断言：`spawn.coros == []`；`flows._in_flight is False`。
2. `test_poll_skips_before_mount`
   - 前置：`mounted=False` 的 harness + 带基线文档。
   - 操作：`poll()`。
   - 断言：`spawn.coros == []`（未置 in-flight，git_flows 218-226 同语义）。
3. `test_poll_skips_while_in_flight`
   - 前置：正常 harness；先 `flows._in_flight = True`。
   - 操作：`poll()`。
   - 断言：`spawn.coros == []`。
4. `test_poll_skips_when_no_document_has_baseline`
   - 前置：session 只有 `Document(None, TextBuffer())`（无指纹）。
   - 操作：`poll()`。
   - 断言：`spawn.coros == []`。
5. `test_unchanged_fingerprint_produces_no_message`
   - 前置：文档已 open，磁盘未动。
   - 操作：`poll()` → `asyncio.run(coros.pop(0))`。
   - 断言：messages 空；`refresh` 计数 0；无 `DOCUMENT_RELOADED`。
6. `test_external_change_without_edits_auto_reloads_and_emits_event`
   - 前置：`Document.open(p)`（`"v1\n"`）；外部重写 `p` 为 `"v2\n"`；
     hub 上挂记录监听器。
   - 操作：`poll()` → 驱动协程。
   - 断言：`doc.buffer.get_text() == "v2\n"`；`doc.modified is False`；
     `doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)`；
     messages 恰 1 条且 `kind == "info"`、文本以 `"reloaded"` 开头；
     事件载荷 `DocumentReloaded` 且 `.doc is doc`；`refresh` 计数 1。
7. `test_external_change_with_edits_conflict_notice_keeps_buffer`
   - 前置：`Document.open(p)`；`doc.buffer.insert("local")`；外部重写 p。
   - 操作：`poll()` → 驱动。
   - 断言：`doc.buffer.get_text()` 含 `"local"`（一字未动）；`doc.modified is True`；
     messages 恰 1 条 warn 且文本同时含 `"changed on disk"`、`":reload"`；
     无 reload 事件；`refresh` 计数 0。
8. `test_same_external_state_is_not_renotified`
   - 前置：同用例 7 完成第一轮。
   - 操作：再 `poll()` → 驱动一轮。
   - 断言：messages 总数仍 1（一次性；不刷屏）。
9. `test_new_external_state_renotifies`
   - 前置：同用例 7 后，把磁盘再改为 `"v3\n"`（尺寸可辨）。
   - 操作：再 poll+驱动。
   - 断言：messages 总数 2；第二轮文本仍为冲突提示。
10. `test_save_re_arms_conflict_document`
    - 前置：同用例 7 后执行 `doc.save()`（L0 推进基线）。
    - 操作：外部再改盘 → poll+驱动。
    - 断言：messages 总数 2（save 后新漂移再报）。
11. `test_deleted_file_reported_once_and_survives`
    - 前置：`Document.open(p)`；`p.unlink()`。
    - 操作：poll+驱动 两轮。
    - 断言：第一轮 messages 恰 1 条 warn 含 `"file deleted on disk"` 与
      `doc.name`；第二轮无新增；全程无异常、buffer 不变。
12. `test_deleted_file_reappearing_renotifies`
    - 前置：用例 11 第一轮后，重建 `p` 内容 `"back\n"`。
    - 操作：poll+驱动。
    - 断言：messages 总数 2；且（无本地编辑）buffer 已重载为 `"back\n"`。
13. `test_chunked_document_gets_prompt_only`
    - 前置：`doc = Document.open_chunked(p)`；记录 `total_before =
      doc.chunked.total_bytes` 与 `doc.fingerprint`；外部重写 p（更大内容）。
    - 操作：poll+驱动。
    - 断言：messages 恰 1 条 warn 含 `":fullload"`；
      `doc.buffer.locked is True`；`doc.chunked.total_bytes == total_before`；
      `doc.fingerprint == 原基线`（零重填、零基线篡改）；无 reload 事件。
14. `test_reload_active_reloads_plain_document`
    - 前置：`Document.open(p)`（`"v1\n"`）；`doc.buffer.insert("local")`；
      磁盘未变。
    - 操作：`flows.reload_active()`。
    - 断言：`doc.buffer.get_text() == "v1\n"`；`doc.modified is False`；
      messages 恰 1 条 kind `"ok"`；`refresh` 计数 1。
15. `test_reload_active_chunked_points_to_fullload`
    - 前置：chunked 文档为活动文档。
    - 操作：`reload_active()`。
    - 断言：messages 恰 1 条 warn 含 `":fullload"`；`doc.chunked is not None`。
16. `test_reload_active_pathless_refuses`
    - 前置：活动文档 `Document(None, TextBuffer())`。
    - 操作：`reload_active()`。
    - 断言：messages 恰 1 条 warn 含 `"no file to reload"`。
17. `test_worker_close_cancels_inflight_worker`
    - 前置：`_RecordingSpawn` harness；`poll()` 产生 worker。
    - 操作：`flows.close()`。
    - 断言：`fake_worker.cancel_called == 1`（_RecordingSpawn 形态，
      test_git_flows.py 79-91 先例）；再次 poll 后 close 不重复 cancel
      （`is_finished` 缝按 git_flows 用例语义断言）。
18. `test_closed_document_notification_state_is_pruned`
    - 前置：冲突文档上报一轮后，把该 doc 从 `session.docs` 移除
      （模拟关闭；`doc_by_uid` 随即 None）。
    - 操作：poll+驱动一轮（session 里还有其他带基线文档或空表均可）。
    - 断言：`flows._notified` 不再含该 uid。

- 验证方案：
  - 验证目标：分流四分支 + 一次性/再报语义 + 自守卫 + 事件契约 +
    R11（无 editor_components import）与能力注入（无 App 句柄）合规面。
  - 命令：`.venv\Scripts\python.exe -m pytest tests/test_file_watch_flows.py tests/test_git_flows.py tests/test_events.py -q`（与同形态 git_flows、事件 hub 一并回归）。
  - 通过判定：退出码 0；`filterwarnings error::RuntimeWarning` 未触发。
  - 类型门禁：`.venv\Scripts\python.exe -m pyright yate/flows/file_watch_flows.py yate/services/events.py tests/test_file_watch_flows.py` → 0 diagnostics。

## 风险清单与回滚路径

| 风险 | 缓解 | 回滚 |
|---|---|---|
| to_thread stat 在飞行中文档被关闭（uid 失效） | 决策前 `doc_by_uid` 复查；线程只摸 Path | revert 单文件 + events.py 追加段 |
| 同 tick 多文档消息聚合覆盖前一条 | 聚合为每类一条；用例 6-13 锁行为 | — |
| auto-reload 读到外部「写一半」中间态 | 下一 tick 指纹再变 → 再次 reload 收敛；与 VS Code 行为一致 | — |
| 从未 await 的协程触发 RuntimeWarning 硬失败 | close() 的 CORO_CREATED 收尾照抄 git_flows；用例 17 锁 | — |
| `Any` 泄入注解位 | 签名全部具体类型；守卫 #50/#51 自动执法 | — |

## 触碰的架构边界

- **R11**：新 flow **不** import `editor_components` → 免登记
  `UI_FROZEN_FILES`；守卫 #9
  `test_collaborators_keep_widget_coupling_frozen` 自动扫描新文件（扫描面 =
  每个 `yate/flows/*.py`，test_architecture.py:925）。
- **能力注入**：`spawn=app.run_worker` 动词注入、`mounted` 状态查询注入；
  禁 `self.app`——守卫 #23 `test_flow_modules_hold_no_app_handle`（负向演练
  已在仓库历史完成，本计划不自证）。
- **层秩**：`_LAYER_RANKS` 的 `("flows/", 3)` 前缀覆盖新文件（守卫 #33
  `test_no_unregistered_upward_imports`；新增依赖边全部向下或同层）。
- **命名守卫**：`FileWatchFlows` 非 `*Feature/*Host/*Ops/*Delegate/*Controller`
 （守卫 #12）。
- **R12**：日志 `log = tracing.get_logger(__name__)` + 惰性 `%`（守卫 #14/#15）。
- **事件机制**：`DOCUMENT_RELOADED` 走既有 `EventHub`（§四既定机制），无新协议、
  无字符串事件名；issue §六「对称 reload 事件走同一枢纽并登记」由本文件与
  总纲、规则回填（plan-d）共同登记。
- 无需新增架构守卫用例（既有守卫面自动覆盖；不登记 `UI_FROZEN_FILES`
  即无键可断言）。
