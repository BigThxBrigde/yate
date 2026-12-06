# LSP Worker Teardown 告警根因与修复方案

> 分支：`feature/fix-lsp-worker-teardown`（基线 `master@8f4f8d64`）
> 唯一规范来源：`.trae/rules/`（task-orchestration / plan-before-execute /
> subagent-workflow / architecture-boundaries / python-coding-style /
> doc-conventions / git-commit-message / misc-rules）
> 状态：方案待评审，未经批准不得进入实施。

## 0. 任务判据与规模结论

- 命中 `plan-before-execute.md` §一 判据 3（多方案选型：产品侧 / harness 侧 / 源头侧）
  与判据 4（需先调研代码才能定做法）→ **必须方案先行**。
- 大任务判据复核（`plan-architect-designer`「子计划拆分与执行波次」）：
  - 预计产品代码改动文件：`yate/app.py`（核心修复）+ `tools/smoke_test/harness.py`
    （兜底，可选）= 2 个，测试文件不计入 → **< 3**；
  - 改动层级：L4 外壳 `app.py` + `tools/` 工具，**不横跨 L0–L4 多层级**；
  - 底层 / 共享模型多处修改：无（`editor_lsp/manager.py` 不改）。
  - 结论：**非大任务**，落盘单一主计划 `lsp-worker-teardown-plan.md`，不拆子计划；
    但在 §5 内按可执行波次拆成 5 个步骤，每步独立输入 / 输出 / 验收命令。

---

## 1. 目标与非目标

### 1.1 目标（G）

- **G1**：钉死这条 `Task was destroyed but it is pending!` + `ValueError: Token ...
  was created in a different Context` 的完整根因链——哪个场景 / 哪条路径启动 LSP
  worker、为何收尾时仍 pending、为何 reset(token) 跨 Context（全部定位到 `文件:行号`）。
- **G2**：在**拥有 worker 资源的模块内**做正确的 await/cancel 收尾，使 worker
  coroutine 在事件循环仍存活时被调度收敛，从根源消除告警；遵循
  `architecture-boundaries.md` §四（能力注入 / 分层边界），不新增协议、EventBus、
  字符串事件名。
- **G3**：不改变冒烟断言、不降低检查覆盖（保持 `129/129 scenarios`、
  `1579/1579 checks`、`exit 0`）、不改变 LSP 正常行为（server 注册 / 失败降级 /
  诊断 / 补全 / 导航语义不变）。
- **G4**：给出可执行的**负向复现**与**正向证明**：修复前能稳定观察到告警，
  修复后零告警且冒烟全绿；必要时给出 harness 侧兜底，并论证它不是掩盖产品缺陷。

### 1.2 非目标（N）

- N1：不升级 Textual（保留 8.2.8）、不改 `editor_lsp/manager.py` 的启动 / 去重 /
  诊断语义。
- N2：不修改 `tests/` 下既有测试与冒烟场景断言（`tools/smoke_test/scenarios/**`）。
- N3：不清理主仓（相邻 worktree）的 2 个无关未提交改动，不读取后改写它们。
- N4：不在本次改 `.venv`（Textual 源码只读取证，绝不 patch site-packages）。
- N5：不追求"全局消灭所有 asyncio 告警"，仅针对本条 LSP worker 链，避免扩大范围。

---

## 2. 关键发现（每条带 `文件:行号`）

### 2.1 告警本体与跨 Context 点

- **F1** `Worker._run(app)` 的函数体整体包在 `with app._context():` 里，
  `self._result = await self.run()` 位于该 `with` 内：
  `.venv/Lib/site-packages/textual/worker.py:358-370`（`worker.py:364` 为 `with`，
  `worker.py:370` 为 `await self.run()`）——与告警 `coro=<Worker._run() ... worker.py:370>`
  完全一致。
- **F2** `app._context()` 是 generator-based contextmanager：`__enter__` 里
  `message_pump_reset_token = active_message_pump.set(self)`，
  `__exit__`/`finally` 里 `active_message_pump.reset(message_pump_reset_token)`：
  `.venv/Lib/site-packages/textual/app.py:1099-1108`（`app.py:1107` 即告警栈里的
  `app.py:1107`）。`active_message_pump` / `active_app` 是 `contextvars.ContextVar`
  （`.venv/Lib/site-packages/textual/_context.py`，经 `message_pump.py:35` 与
  `app.py:80` 导入）。Python 3.12 规定 `ContextVar.reset(token)` 必须在 set 时的
  同一 `Context` 调用，否则抛 `ValueError: <Token ...> was created in a different
  Context`——这就是告警尾部异常的来源。
- **F3** `Worker._start` 用 `asyncio.create_task(self._run(app))` 把 `_run` 调度为独立
  Task（Task 持有自己的 `Context`），并挂 `add_done_callback`（`worker.py:389-414`）：
  告警中的 `name='Task-5399'` 即此 task；`cb=[Worker._start...]` 即
  `task_done_callback`。
- **F4** `Exception ignored in: <coroutine object Worker._run>` 表明 `_run` 的
  coroutine 对象是被 **GC 时 `close()`** 触发的 `contextlib.__exit__`（
  `GeneratorExit` 注入 `with`），在 GC 所处的**另一个 Context** 中 `reset(token)`
  抛错——与 F2/F3 构成完整的跨 Context 链。

### 2.2 哪个场景 / 哪条路径启动了 LSP worker

- **F5** 冒烟每个场景在**独立事件循环**中运行：
  `result = asyncio.run(_timed(scenario, sub, options.timeout))`
  （`tools/smoke_test/harness.py:496`）；`--jobs 4` 用 `ProcessPoolExecutor` 并行
  跑场景（`harness.py:683`），多子进程共享 stderr，故告警行与父进程打印的
  `[113/129] finished regress_completion_staleness` 只是**时间上相邻**，并非同一场景。
- **F6** `regress_completion_staleness` 场景用 `.txt`（
  `tools/smoke_test/scenarios/regression.py:203-204`），其 docstring 明确 `.py`
  才会路由 python LSP（`regression.py:198-201`）——所以该场景本身**不是**告警源头。
- **F7** `python_lsp` 扩展随包自动加载并为 `.py`/`.pyi` **始终注册**一个 server
  （`yate/extensions/python_lsp.py:98-117`）：当 `YATE_PYTHON_LSP=off` 或环境无
  `pyright-langserver`/`pylsp` 时，`discover_command()` 返回 `("", [])`
  （`python_lsp.py:67-69`、`python_lsp.py:95`），但仍 `register_server`。
- **F8** 任一打开 `.py` 文档的场景经 `LspSync.doc_shown_later()`
  （`yate/flows/lsp_sync.py:77-85`）以 `_spawn`（=`app.run_worker`，注入见
  `yate/editor_compose.py:419-432`）spawn `partial(lsp.on_document_shown, doc)`，
  `group="lsp-sync"`；补全路径 `CompletionFlows._worker`（
  `yate/flows/completion_flows.py:178-183`，`group="lsp-completion"`）亦同。
- **F9** `on_document_shown` → `ensure_client`（`yate/editor_lsp/manager.py:424-436`）
  → `task = asyncio.create_task(self._start_client(...))`（`manager.py:382`）→
  `await task`（`manager.py:385`）。`_start_client` 因 `not config.command` 构造
  FAILED client 并 `return None`（`manager.py:397-408`）——**精确对应告警
  `coro=<LspManager._start_client() done ... result=None>`**。补全路径
  `request_completion → ensure_client` 同链（`manager.py:617-620`）。
- **F10** 除 `lsp-sync`/`lsp-completion` 外，同类 worker 还有 `lsp-hover`
  （`yate/flows/hover_flows.py:156-159`）、`lsp-navigation`
  （`yate/flows/lsp_navigation_flows.py:152-205`）——均属可能 pending 的 Textual worker。

### 2.3 为何收尾时 worker 仍 pending

- **F11** `run_test` 退出时 finally 顺序：`await app._shutdown()` 然后
  `await app_task`（`.venv/Lib/site-packages/textual/app.py:2211-2215`）。
- **F12** `_shutdown()` 内 `await self._dispatch_message(events.Unmount())`
  （`app.py:3737-3746`），触发 `YateApp.on_unmount`（`yate/app.py:240-248`）→
  `await self.editor.on_unmount()`（`app.py:248`）→ `Editor.on_unmount`
  （`yate/editor.py:418-444`）依次做 extension / terminal / `await lsp.shutdown_all()`
  （`editor.py:442`）。
- **F13** `LspManager.shutdown_all()`（
  `yate/editor_lsp/manager.py:1191-1234`）只收拢 manager **自有**的裸 task
  （`_change_timers`、`_clients`、`_starting`、`_bg_tasks`）——**它不知道也不清理
  Textual worker task**（L0 不应 import Textual，架构规则 R4 / R12）。
- **F14** Textual 自身的 worker 收尾在 `_process_messages` 的 finally：
  `self.workers.cancel_all()`（`app.py:3460-3470`），且 `cancel_all()` 仅遍历
  `worker.cancel()`（`.venv/Lib/site-packages/textual/worker_manager.py:134-137`）；
  `Worker.cancel()` 只置 `_cancelled`、调 `_task.cancel()`、`cancelled_event.set()`
  （`worker.py:416-421`）——**fire-and-forget，不 await worker 收敛**。
- **F15** 因此 `await app_task`（F11）返回时，被 cancel 的 worker task 可能尚未被
  调度去执行 `except asyncio.CancelledError`（`worker.py:371-374`）与 `with
  app._context()` 的 `__exit__`；随后 `asyncio.run()` 结束（F5）关闭事件循环，
  残余 task 被销毁 → `Task was destroyed but it is pending!`（Task-5399），其
  coroutine 被 GC → F4 的跨 Context reset。

### 2.4 架构约束取证

- **F16** `YateApp` 是 L4 外壳，拥有 Textual 生命周期：`on_mount`（`yate/app.py:195-231`）
  / `on_unmount`（`app.py:240-248`）；`App.workers` 是公开 WorkerManager 属性
  （`app.py:959-965`）。L4 收拢自己启动的 worker 合规，不触碰 R1–R15。
- **F17** 文件体量（处决 800 行阈值）：`yate/app.py` 352 行、`tools/smoke_test/harness.py`
  770 行、`yate/editor.py` 935 行（已在 `SIZE_EXEMPT_FILES` 豁免名单）。本次
  `app.py` 小幅增行仍远低于 800；`harness.py` 770 行，若走兜底方案须复核不得越线
  （接近阈值，改动需极简，越线则按 `architecture-boundaries.md` §三.7 拆分或登记豁免）。
- **F18** 架构守卫覆盖：`tests/test_architecture.py` 现有 49 用例；本方案不新增跨层
  import，不触发新 R 条款；须回归 #15/#16（R12 不直连 devtools）、#21/#23（能力注入）、
  #28/#46（体量阈值与行数表）、#33（无未登记向上连线）。

---

## 3. 根因结论（一句话）与 Mermaid 时序图

**根因**：`python_lsp` 在 `command=""` 时仍注册 server（F7），任一 `.py` 文档场景经
`lsp-sync`/`lsp-completion` worker（F8-F9）启动 `ensure_client → _start_client`（done,
result=None，F9）；收尾时 Textual 的 `workers.cancel_all()` 是 fire-and-forget
（F14），`LspManager.shutdown_all()` 不覆盖 Textual worker（F13），且 `run_test` 的
`asyncio.run` 每场景独立 loop（F5）——worker task 尚未走到 `with app._context()` 的
正常退出就被 loop 关闭销毁（F15），coroutine 被 GC 时在**错误 Context** 执行
`active_message_pump.reset(token)`（F1-F4），抛出告警尾部 `ValueError`。

```mermaid
sequenceDiagram
    participant H as harness._run_one<br/>(harness.py:496)
    participant S as Scenario (.py 打开)
    participant W as Textual Worker<br/>(lsp-sync, worker.py:358)
    participant M as LspManager<br/>(manager.py)
    participant A as YateApp/Editor<br/>on_unmount
    participant T as Textual App<br/>(app.py)

    H->>S: asyncio.run(_timed(scenario))<br/>新建事件循环
    S->>W: spawn partial(on_document_shown)<br/>lsp_sync.py:82
    W->>M: ensure_client(doc) manager.py:436
    M->>M: create_task(_start_client) manager.py:382
    M-->>W: result=None (command 为空) manager.py:408
    Note over W: await self.run() worker.py:370<br/>停在 with app._context() 内
    S->>T: 退出 async with run_test
    T->>A: _dispatch_message(Unmount) app.py:3746
    A->>A: editor.on_unmount → lsp.shutdown_all<br/>editor.py:442 (不覆盖 Textual worker)
    T->>W: workers.cancel_all() app.py:3465<br/>fire-and-forget (不 await)
    Note over W: 尚差一个 step 执行<br/>except CancelledError / __exit__
    H->>H: asyncio.run 结束 → loop.close()
    W--xH: Task was destroyed but it is pending!
    Note over W: coroutine GC → close() →<br/>__exit__ 在错误 Context reset token
    W--xH: ValueError: Token was created<br/>in a different Context (app.py:1107)
```

```mermaid
flowchart TD
    A["场景打开 .py 文档"] --> B["python_lsp 已注册<br/>command='' (YATE_PYTHON_LSP=off)"]
    B --> C["lsp-sync / lsp-completion worker<br/>ensure_client → _start_client = None"]
    C --> D{"app 收尾时 worker 是否<br/>已 await 收敛?"}
    D -->|"否 (现状: cancel_all 不 await)"| E["loop 关闭 → pending task 销毁<br/>→ coroutine GC → 跨 Context reset"]
    E --> F["告警: Task was destroyed<br/>+ ValueError"]
    D -->|"是 (本方案: on_unmount drain)"| G["worker 在 loop 存活期<br/>处理 CancelledError 并正常退出 with"]
    G --> H["零告警, exit 0"]
    style F fill:#ffcdd2,color:#b71c1c
    style H fill:#c8e6c9,color:#1b5e20
```

---

## 4. 备选方案与否决理由

| 方案 | 做法 | 结论 | 理由 |
|---|---|---|---|
| **A（采纳）** | L4 `YateApp.on_unmount` 内在 `editor.on_unmount()` 之后 cancel + await drain 所有 Textual worker | **采纳** | worker 由 App 的 `run_worker` 启动、WorkerManager 归 App（F16），owner 收尾最符合 §四；在 loop 仍存活时让 coroutine 正常退出 `with`，同时消除 pending 与跨 Context reset；不改 LSP 语义、不改断言 |
| **B（兜底，可选）** | `harness._run_one` 用显式 loop 管理，scenario 结束后 cancel + drain `asyncio.all_tasks()` | **不作主修复，登记为可选兜底** | 能掩盖告警，但真实 CLI 退出路径（`app.run()`）不经过 harness，产品缺陷仍在；仅作为"测试进程内其他失控裸 task"的兜底，须在文档中明确它不替代 A |
| **C** | 让 `supports()`/`doc_shown_later()` 在 `command=""` 时不 spawn worker | **否决** | 改变 LSP 行为（违反 G3/N1）：状态栏状态、失败降级可观测性受影响；且只堵住一个触发源，有 command 但启动失败的 server 仍会产生 pending worker，不治本 |
| **D** | `manager.ensure_client` 去掉 `asyncio.create_task`，直接 `await _start_client` | **否决** | 告警 pending 的是 `Worker._run`（F3/F15），`_start_client` 已 done（F9）；去掉裸 task 不解决 worker 未收敛；反而破坏 `_starting` 去重语义（manager.py:378-392） |
| **E** | 升级 / patch Textual（修 `Worker._run` 或 `app._context`） | **否决** | 违反 N1/N4；不可控、不可移植；Textual 的 fire-and-forget cancel 是其设计选择，应由上层 owner 收敛 |
| **F** | 全局抑制 `asyncio` 的 "Task was destroyed" 日志 / 过滤 stderr | **否决** | 纯掩盖，违反 G1/G4；降低可观测性等同降低覆盖 |

---

## 5. 分步实施计划

### Step 0 — 负向演练：先稳定复现告警（不改动产品代码）

- **输入**：当前 worktree（未修改），`.venv` 已自证指向本 worktree。
- **改动文件清单**：无（如需临时探针脚本，用临时文件，验证后删除，不入库）。
- **操作**：在仓库根执行（PowerShell）：
  ```powershell
  .venv\Scripts\python.exe -m tools.smoke_test run --jobs 4 --json smoke-before.json 2>&1 | Tee-Object -FilePath smoke-before.stderr.log
  ```
  再统计告警：
  ```powershell
  Select-String -Path smoke-before.stderr.log -Pattern "Task was destroyed but it is pending","was created in a different Context"
  ```
  读取 `smoke-before.json` 确认基线 `129/129`、`1579/1579`、`exit 0`。
- **输出**：`smoke-before.stderr.log` 中至少 1 条 `Task was destroyed` + 1 条
  `different Context`（CI 事实给出该告警确实出现）；基线数字记录。
- **可执行的验收命令**：即上面两条；**通过判定**：grep 命中 ≥1（证明可复现），
  JSON 检查项 1579/1579。
- **说明**：告警依赖 `YATE_PYTHON_LSP=off` / 无 server 的 `command=""` 路径（F7）
  与 `--jobs 4` 时序（F5）；若本机装有 `pyright-langserver` 可显式设
  `$env:YATE_PYTHON_LSP="off"` 强制走 F7 分支。偶发时用
  `--scenario` 多选打开 `.py` 的场景或 `--repeat 3` 提高命中率。

### Step 1 — 核心修复：L4 `YateApp.on_unmount` 收拢 Textual worker（方案 A）

- **输入**：F1–F18 取证结论；Step 0 的负向基线。
- **改动文件清单**：`yate/app.py`（唯一产品代码改动）。
- **具体修改（定位到行号）**：
  1. 在 `yate/app.py:240-248` 的 `YateApp.on_unmount` 内，将现有顺序调整为：
     先 `await self.editor.on_unmount()`（保持 LSP manager / terminal 收尾优先），
     再调用新增的私有异步方法 `await self._drain_workers()`。
  2. 新增私有 async 方法 `YateApp._drain_workers(self) -> None`（建议放在
     `on_unmount` 之后、`on_event` 之前，即 `app.py:249` 附近）：
     - 取 `workers = list(self.workers)`（`WorkerManager` 可迭代，见
       `worker_manager.py:172-181` 的 `wait_for_complete` 用法）。
     - 先对每个 `worker.cancel()`（复用 `worker_manager.cancel_all()` 亦可，
       但直接遍历便于与 wait 配对）。
     - 再 `await asyncio.gather(*(worker.wait() for worker in workers),
       return_exceptions=True)`——**必须 `return_exceptions=True`**，因为
       `Worker.wait()` 对被 cancel 的 worker 抛 `WorkerCancelled`
       （`worker.py:423-455`、`worker_manager.py:172-181` 未吞该异常）。
     - 用 `asyncio.wait_for(..., timeout=2.0)` 包住 gather，超时记录
       `log.warning("timed out draining %d worker(s)", n)` 并返回（避免 teardown 挂死）。
     - 需要 `import asyncio`（`app.py` 顶部已导入，见 `app.py:10`）；日志遵循 R12
       用模块级 `log = tracing.get_logger(__name__)`（若 `app.py` 尚无 `log`，按
       R12 模式新增，禁止 `self.log` / devtools 直连）。
     - docstring 用英文、散文式，说明"drain workers while loop is alive so their
       `_context()` tokens reset in the correct `Context`"；签名含完整注解
       `-> None`；遵守 `from __future__ import annotations`（`app.py:8` 已有）。
  3. 不改 `editor.py`、不改 `manager.py`、不改 `editor_compose.py`；不新增
     `Protocol` / `TYPE_CHECKING` / `Any` / `# type: ignore`。
- **输出**：`yate/app.py` 的 `on_unmount` 具备"先业务收尾、后 worker 收敛"两段式；
  文件体量仍 < 800 行（F17）。
- **可执行的验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/app.py
  .venv\Scripts\python.exe -m pytest tests/test_app_lsp.py tests/test_app_textual.py -q -n 1
  .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
  ```
- **通过判定**：pyright 零诊断；上述 pytest 全绿；架构测试 49 passed（无新增越线）。
- **风险与缓解**：
  - `worker.wait()` 可能抛 `WorkerFailed`（worker 出错）——`return_exceptions=True`
    已吞；teardown 不因单个 worker 失败中断。
  - `wait_for` 超时后仍有 pending——记录 warning，不静默；Step 3 的 harness 兜底
    作为测试进程内的第二道保险。
  - cancel 与 `editor.on_unmount` 并发：顺序为"先 editor 后 drain"，
    `lsp.shutdown_all()` 在 drain 前完成，避免竞态。

### Step 2 — 新增回归测试（负向/正向单元级）

- **输入**：Step 1 后的 `_drain_workers` 行为；Textual `run_test` 生命周期。
- **改动文件清单**：新增 `tests/test_lsp_worker_teardown.py`（测试文件不计入大任务判据）。
- **需新增的测试用例（命名 `test_<behavior>_<condition>_<expected>`）**：

  1. `test_on_unmount_drains_lsp_sync_worker_before_loop_close`
     - 前置 / fixture：`YateApp()`；`async with app.run_test(size=(100, 30))`；
       用 `monkeypatch` 记录一个 `group="lsp-sync"` worker 的 `asyncio.Task` 句柄
       （spawn 一个 `async def` worker：先 `await` 一个已完成 future 再返回，模拟
       `_start_client` done 后 worker 尚差一个 step 的场景）。
     - 操作 / arrange-act：在 `run_test` 内 spawn 该 worker 并
       `await pilot.pause()`，随后退出 `async with`。
     - 断言 / expected：退出后记录到的 `worker_task.done() is True`；
       `app.workers` 中该 worker 已移除（`worker not in list(app.workers)`）；
       无残留 `asyncio.all_tasks()` 属于该 app 的 pending worker。

  2. `test_on_unmount_drain_swallows_worker_cancelled_and_failed`
     - 前置：两个 fake worker（一个 `wait()` 抛 `WorkerCancelled`，一个抛
       `WorkerFailed`），用 `monkeypatch` 替换 `app.workers` 的可迭代内容。
     - 操作：`await app._drain_workers()`。
     - 断言：调用返回 `None`（不抛异常）；两个 fake worker 的 `cancel()` 均被调用
       1 次、`wait()` 均被 await 1 次（用计数 spy）。

  3. `test_on_unmount_drain_times_out_without_raising`
     - 前置：一个 fake worker 的 `wait()` 为永不完成的 coroutine
       （`asyncio.Event().wait()`），`monkeypatch` 把 `app.py` 中 drain 超时常量降到
       极小值（如 `0.01`，避免依赖真实睡眠——`python-coding-style.md` §4.7）。
     - 操作：`await app._drain_workers()`。
     - 断言：在 < 1s 内返回；触发 `log.warning`（用 `caplog` 断言
       `"timed out draining"` 出现 1 次）。

  4. `test_teardown_emits_no_pending_worker_or_contextvar_error`
     - 前置：`capsys` 捕获 stderr；`asyncio.run` 内建 `YateApp` 并 spawn 一个
       `lsp-sync` worker（`await asyncio.Event().wait()` 后正常返回路径由 drain
       cancel），退出 `run_test`。
     - 操作：运行整个 `asyncio.run(...)` 探针。
     - 断言：`capsys.readouterr().err` 不含 `"Task was destroyed but it is pending"`
       且不含 `"was created in a different Context"`；进程返回码语义正常（无未捕获异常）。

- **验证方案**：
  - 验证目标：证明 G2（worker 在 loop 存活期收敛）、G4（零告警）、
    异常/边界路径（WorkerCancelled/WorkerFailed/超时）均被覆盖。
  - 可执行命令：
    ```powershell
    .venv\Scripts\python.exe -m pytest tests/test_lsp_worker_teardown.py -q -n 1
    .venv\Scripts\python.exe -m pyright tests/test_lsp_worker_teardown.py
    ```
  - 通过判定：4 个用例全绿、pyright 零诊断；`-n 1` 与 `-n auto` 结果一致
    （时序敏感用例按 `python-coding-style.md` §4.7 用 `-n 1` 复核）。

### Step 3 — （可选兜底）harness 显式 drain pending tasks

> **默认不启用**；仅在 Step 1+2 后冒烟仍偶发告警、且经确认告警来自测试进程内
> 其他失控裸 task 时启用。启用须在本计划回填实测依据。

- **输入**：Step 2 结果；若仍有告警的 stderr 取证。
- **改动文件清单**：`tools/smoke_test/harness.py`（`_run_one`，约 `harness.py:487-542`）。
- **具体修改**：把 `asyncio.run(_timed(...))`（`harness.py:496`）替换为显式 loop：
  `loop = asyncio.new_event_loop()`；`loop.run_until_complete(...)` 得到 result 后，
  `pending = asyncio.all_tasks(loop)`；对每个 `t.cancel()`；
  `loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))`；
  `finally: loop.close()`。`_timed` 逻辑（`harness.py:545-561`）保持不变。
- **论证为什么不是掩盖**：Step 1 已在产品侧 owner 内修复，CLI 真实退出路径
  （不经 harness）已无告警；harness 侧 drain 只清**测试进程**内由场景自身创建的
  其它裸 task，作用是隔离场景间状态、保护并行进程，不修改任何断言、不降低
  `1579` 项覆盖，也不替代产品侧修复（两者独立可验证）。
- **可执行的验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pytest tests/test_smoke_harness.py -q -n 1
  .venv\Scripts\python.exe -m pyright tools/smoke_test/harness.py
  .venv\Scripts\python.exe -c "from pathlib import Path; print(len(Path('tools/smoke_test/harness.py').read_text(encoding='utf-8').splitlines()))"
  ```
- **通过判定**：pyright 零诊断；harness 测试全绿；`harness.py` 行数 ≤ 800
  （当前 770，F17；若越线按 §三.7 登记豁免或拆出 `_drain_loop` 辅助模块）。

### Step 4 — 正向证明 + 全量门禁

- **输入**：Step 1（必做）、Step 2（必做）、Step 3（视实测决定）。
- **改动文件清单**：无（仅回填本计划文档的真实前后数字）。
- **可执行的验收命令**（并行口径，与 CI 一致，`task-orchestration.md` §二.7）：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/ -q -n auto
  .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
  .venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
  .venv\Scripts\python.exe -m tools.smoke_test run --json smoke-report.json --report smoke-report.html --jobs 4 2>&1 | Tee-Object -FilePath smoke-after.stderr.log
  Select-String -Path smoke-after.stderr.log -Pattern "Task was destroyed but it is pending","was created in a different Context"
  ```
- **输出 / 通过判定**：
  - pyright 零诊断；`pytest -n auto` 全绿；架构测试 49 passed；覆盖率达门槛；
  - `smoke-report.json`：`129/129 scenarios passed`、`1579/1579 checks (100%)`、
    `exit 0`（数字不得下降）；
  - `Select-String` **零命中**（零告警）——这是 G4 的核心正向判定。
- **回填**：把上述真实数字写入本计划 §6 与提交说明；若有偏离（如告警仍需 Step 3）
  显式记录实测依据。

---

## 6. 风险清单与回滚路径

| 风险 | 描述 | 缓解 | 回滚 |
|---|---|---|---|
| R-1 | `worker.wait()` 抛 `WorkerFailed`/`WorkerCancelled` 打断 teardown | `return_exceptions=True` 吞噬 | 撤销 Step 1 的 `_drain_workers` 调用 |
| R-2 | drain 卡死（worker 不响应 cancel） | `asyncio.wait_for` 超时 + warning | 降低超时常量；必要时回退到原 `on_unmount` |
| R-3 | 改变 LSP 行为 | 不改 `manager.py` / flows / 场景断言（N1/N3）；仅 teardown 阶段 cancel | 逐文件 `git checkout -- yate/app.py` |
| R-4 | `harness.py` 越过 800 行（770 基线） | 改动极简；越线按 §三.7 拆辅助模块或登记豁免并同步 `SIZE_EXEMPT_FILES` | 不启用 Step 3 |
| R-5 | 架构回归（误加跨层 import / devtools 直连） | 只改 L4 自身、用公开 `app.workers`；回归 `test_architecture.py` | 撤销越线 import |
| R-6 | 并行时序 flake（`-n auto` 与 `-n 1` 不一致） | 用 `-n 1` 复核（`python-coding-style.md` §4.7），不把 flake 记成偶发 | 固定时序用例后再合 |

**回滚路径**：每一步独立可回滚——Step 1/3 分别 `git checkout -- yate/app.py` /
`git checkout -- tools/smoke_test/harness.py`；Step 2 删除新增测试文件；
Step 4 仅回填文档。因每步单独提交（`git-commit-message.md`），可精确回退单步。

---

## 7. Mermaid 依赖与执行波次（供调度参考）

```mermaid
flowchart LR
    S0["Step0 负向复现<br/>(无改动)"] --> S1["Step1 产品修复<br/>yate/app.py"]
    S1 --> S2["Step2 新增测试<br/>tests/test_lsp_worker_teardown.py"]
    S2 --> S3{"Step3 harness 兜底<br/>(视实测, 默认跳过)"}
    S3 --> S4["Step4 正向证明 + 全量门禁"]
    S1 --> S4
    S2 --> S4
```

执行波次：`wave-1: Step0`（取证）→ `wave-2: Step1` → `wave-3: Step2`（依赖 Step1 的
`_drain_workers`）→ `wave-4: Step3（条件）` → `wave-5: Step4`。波次间串行，
上一波验收命令退出码 0 才进入下一波。

---

## 8. 未解决项 / 需评审确认

1. **Step 3 是否启用**：取决于 Step 1+2 后 `--jobs 4` 冒烟是否仍零告警；
   默认跳过，若启用须在本计划回填"告警来自测试进程其它裸 task"的实测证据。
2. **`_drain_workers` 日志落点**：若 `yate/app.py` 当前无模块级 `log`，需按 R12
   新增 `log = tracing.get_logger(__name__)`；请评审确认该处日志命名不破坏既有
   caplog 断言。
3. **超时常量取值**：建议 2.0s（与 `manager.shutdown_all` 的 `timeout=2.0` 对齐，
   `manager.py:1219`）；测试用 monkeypatch 降为极小值，请评审确认。
4. **告警归属场景**：F5/F6 已论证 `[113/129] regress_completion_staleness` 只是
   时间相邻、非源头；根因场景是打开 `.py` 的场景（F7-F9）。若需在 CI 侧精确定位，
   可给 `--jobs 1` + `--scenario` 逐场景复现，但不影响修复方案。
5. **计划制定者未运行任何测试**：本方案所有命令由执行者按 §5 验收命令执行；
   本文所有数字为取证事实与验收目标，不代表实测通过。

---

## 9. 评审迭代、偏离记录与实测回填

### 9.1 评审迭代

- 首轮 `code-review-expert`：**REQUEST_CHANGES**（2 MAJOR / 2 MINOR）。
  - F1（MAJOR）：测试未覆盖方案 Step 2 承诺的真实 worker 与零告警用例。
  - F2（MAJOR）：CI 无 stderr 告警零命中门禁，唯一观察到告警的 3.12 环境无法背书修复。
  - F3（MINOR）：方案文档含本机绝对路径。
  - F4（MINOR）：测试有未用 `monkeypatch` 参数、未注释的 `Any` cast。
- 修复：测试由 4 例扩至 6 例（新增真实 `run_test` + `group="lsp-sync"` worker 的
  `task.done()` / 移除断言，以及 `capsys` 零告警断言）；CI 冒烟改用 Python
  `subprocess.run` 包装保留退出码并写 `smoke.stderr.log`，新增零命中门禁步骤；
  文档路径脱敏；测试签名与类型窄化清理。
- 聚焦复审：**APPROVE**（0 BLOCKER / 0 MAJOR / 0 MINOR）。复审以纯内存注入做过判死演练：
  「on_unmount 不调用 drain」与「drain 只 cancel 不 await」两种退化态下，新增真实
  worker 用例的 `task.done()` 与 worker 移除断言均翻转，证明守卫有效。

### 9.2 偏离计划之处与依据

- **Step 0 负向复现未在本地成立**：CI 告警来自 Python 3.12.10；本机为 3.13.2，
  两轮 `YATE_PYTHON_LSP=off --jobs 4` 冒烟均零告警（退出 0、`1579/1579`），
  无法稳定复现。负向证据以用户提供的 CI 日志为准。
- **Step 2 用例数从 4 增至 6**：首轮评审要求补齐被合并掉的真实 worker / 零告警
  用例，故保留 4 个行为单测并新增 2 个端到端用例；判死能力由真实 worker 用例承担。
- **Step 3（harness 兜底）按计划跳过**：产品侧已在 owner（L4）收敛，harness 只覆盖
  测试进程、会掩盖真实 CLI 路径；复审亦判定不启用。
- **新增 CI workflow 改动**：原文件清单不含 `.github/workflows/test.yml`，为闭合 F2
  而补入；仅增加告警门禁与日志上传，不改场景断言或覆盖数。
- **负向演练方式变更**：原计划用 `git checkout HEAD~1 -- yate/app.py` 临时回退，
  该命令因审批超时被取消、未执行；复审改用纯内存注入验证判死，未改工作树。
- **pytest 临时目录**：本机 `%TEMP%` 积压触发 safe-delete 拦截，后续 pytest 均设
  `PYTEST_DEBUG_TEMPROOT` 指向独立干净目录，未绕过用户拒绝的批量删除。
- **追加 `c48f7c58` file-manager 守卫修复**：用户要求把该 CI 失败修复借本分支合入；
  `_restore_index` 的延迟回调在 screen pop 后触发，Textual 的 `is_mounted` 卸载后
  不复位，改用 `is_attached` 沿 DOM 链判活；`tests/test_git_file_manager.py` 同步
  回归。该改动与 LSP worker teardown 主题独立，由合并前 pr-review 回填登记。

### 9.3 实测门禁（主代理亲跑，Python 3.13.2）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| `pytest tests/ -q -n auto` | 4279 tests, 0 failures, 0 errors, 10 skipped | 0 |
| `pytest tests/test_architecture.py -q` | 49 passed | 0 |
| `pytest tests/ --cov=yate --cov-branch -q -n auto` | 覆盖率 92.89% | 0 |
| `pytest tests/test_lsp_worker_teardown.py -q -n 1` | 6 passed | 0 |
| `smoke_test run --json ... --report ... --jobs 4` | 129/129 scenarios, 1579/1579 checks, 告警零命中 | 0 |
| `tools.changelog check` | released sections up to date | 0 |

### 9.4 分支状态

提交序列（7 笔）：`aa80ddb6`（方案）→ `a8a9da1c`（产品修复）→ `0f4f8809`（4 例单测）→
`ac105e0c`（6 例守卫）→ `ff0eb2e8`（CI 门禁）→ `2c674337`（文档回填）→
`c48f7c58`（file-manager 守卫修复，用户指定借道本分支）。
当前分支 `feature/fix-lsp-worker-teardown`，只提交、未推送、未合并。
CI 3.12 腿需在合并后由新增门禁复核零告警。
