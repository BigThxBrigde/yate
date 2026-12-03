# git-integration plan-g：清零 smoke 残留的 never-awaited 告警（overview §七.5 M1 收尾）

- 任务来源：[overview.md](overview.md) §七.5 末尾登记项与 §七.6「评审结论」——
  smoke 场景存在 1 条已挂载 worker 在 app 退出前未步进的
  `coroutine 'GitFlows._refresh_and_apply' was never awaited` 告警（信息级 M1）；
  用户指令：无人值守闭环修复（不推送远端）。
- 基线：worktree `D:\Programming\yate-git-integration`，分支 `feature/enh-git-integration`，
  HEAD `729eeb56`（主波 + plan-f 已落地；全量 pytest 两口径 never-awaited=0）。
- 规模判定：**小任务**（改动源文件 2 个：`yate/flows/git_flows.py` + 测试文件
  `tests/test_git_flows.py`；不触碰豁免文件 editor.py / commands.py，不回填体量表），
  按 `plan-before-execute.md` §一 判据 3/4（多方案裁决 + 需调研）走方案先行，
  单文档不拆子计划。

## 一、目标与非目标

### 批准记录

- 2026-12-02：用户指令「先不推送，继续修复剩余的 smoke 告警」构成
  `plan-before-execute.md` §二.3 与 `task-orchestration.md` §二.3 所需批准
  （无人值守预授权）；§七 开放点已直接定案。批准状态：**已批准（预授权）**。

### 目标

1. `tools.smoke_test run --jobs 4` 全量运行中 never-awaited 告警计数从 1 → **0**
   （smoke exit 0、129/129 不回退）；
2. 修复落在**产品代码**（GitFlows 自身的 close/unmount 链），使用户真实
   「保存后立即退出」同样不再产生该告警，而非只在测试工具面掩盖；
3. 全量 `pytest tests/ -q -n auto` 与 `-n 1` 两口径 never-awaited 计数保持 **0**
   （plan-f 基线不回退；`pyproject.toml:133` `filterwarnings = ["error::RuntimeWarning"]`
   下全绿）；
4. 新增测试锁定「spawn 后未步进即 close」的归零行为（单元级 + App 级双锁）。

### 非目标

- 不改 `.venv` 内 Textual 源码（8.2.8，实测 `textual.__version__`）；
- 不改 `tools/smoke_test*`（告警根因在产品侧 close 链，工具面无需动）；
- 不改 `yate/editor.py`（on_unmount 链已调用 `git_flows.close()`，实测确认）；
- 不改 `yate/commands.py`、不回填 §三.7 体量表（本波不触碰豁免文件）；
- 不弱化既有用例断言（42 个既有 git 用例 + `_SpawnLog` 现有行为零修改）；
- 不治理其他 flows 的同形态模式（实测全仓仅 GitFlows 有该告警，见 §二.1）；
- 不改生产行为：poll 守卫顺序、在途去重、repaint 语义、`group="git"` /
  `exclusive=True` / `exit_on_error=False` 全部保持。

## 二、实测证据（2026-12-02，本 worktree 实跑）

### 2.1 复现与涉事场景名单

| 实验 | 命令 | 结果 |
|---|---|---|
| 全量 smoke #1 | `.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4 --quiet`（`PYTHONWARNINGS=always`，stderr 并入日志） | exit 0、129/129、never-awaited **1** 条：`coroutine 'GitFlows._refresh_and_apply' was never awaited` |
| 全量 smoke #2 | 同上重跑 | exit 0、never-awaited **1** 条（计数稳定） |
| 标签收敛 | `run --tag files --jobs 1 --quiet` | never-awaited **1** 条（34/34 通过） |
| 逐场景扫描 | 对 files 标签 34 个场景逐一 `run --scenario <name>` | **仅 `quit_guard_wq` 命中**，其余 33 个场景 0 条 |
| 确定性验证 | `run --scenario quit_guard_wq --quiet` ×3 | 3/3 各 1 条，**确定性复现**（非浮动） |

> 与任务书描述不符：任务书称告警「出现在 [34-36/129] 的 quit_guard_wq /
> save_as_flow / open_path_prompt 附近，位置浮动」。实测涉事场景**只有
> `quit_guard_wq` 一个且每次必现**；「位置浮动」是 `--jobs 4` 并行 worker 进程
> stderr 汇入父进程时的**输出顺序假象**（告警在 GC 时刻打印，与场景执行时刻解耦）。
> save_as_flow / open_path_prompt 单独运行均 0 条。

### 2.2 pytest 基线（不得回退口径）

| 命令 | 结果 |
|---|---|
| `pytest tests/ -q -n auto`（`PYTHONWARNINGS=always`） | EXIT=0，never-awaited **0** |
| `pytest tests/ -q -n 1` | 本波复跑确认（plan-f 实录为 0；见文末执行前复核记录） |

### 2.3 退出时序与根因（文件:行号）

泄漏链（`quit_guard_wq` 的 `:wq` 一个消息批处理内完成「保存→退出」）：

1. `:wq` → 保存发 DOCUMENT_SAVED（`yate/flows/document_flows.py`）→
   `GitFlows._on_saved` → `poll()`（[git_flows.py:L92-109](file:///D:/Programming/yate-git-integration/yate/flows/git_flows.py#L92-L109)）：
   守卫全过（enabled / in-flight 空闲 / mounted / root 非 None）→
   L104-109 `self._spawn(self._refresh_and_apply(), group="git", ...)`——
   **协程对象在 spawn 时刻即创建**，`run_worker` 返回值（Worker 句柄）当前被丢弃；
2. 同一批处理内 `Editor.quit`（[editor.py:L895-903](file:///D:/Programming/yate-git-integration/yate/editor.py#L895-L903)）→
   `app.exit()`；消息循环随即结束，**handler 返回与循环 finally 之间无 await 让出点**；
3. Textual 循环 finally：`self.workers.cancel_all()`
   （[app.py:L3460-3466](file:///D:/Programming/yate-git-integration/.venv/Lib/site-packages/textual/app.py#L3460-L3466)）→
   `Worker.cancel()` → `task.cancel()`——worker task
   （`asyncio.create_task(self._run(app))`，[worker.py:L389-414](file:///D:/Programming/yate-git-integration/.venv/Lib/site-packages/textual/worker.py#L389-L414)）
   **在首次步进前被 cancel**；
4. task 步进时 CancelledError 抛入 `Worker._run` 协程起点，`_run` 干净终结，
   但 `Worker._work`（[worker.py:L164](file:///D:/Programming/yate-git-integration/.venv/Lib/site-packages/textual/worker.py#L164)，
   即 `_refresh_and_apply()` 协程对象）**从未被 await、也无人 close** →
   GC 时 `RuntimeWarning: coroutine ... was never awaited`；
5. 随后 pilot 退出走 `App._shutdown()`
   （[app.py:L3737-3746](file:///D:/Programming/yate-git-integration/.venv/Lib/site-packages/textual/app.py#L3737-L3746)）→
   dispatch Unmount → `Editor.on_unmount`（[editor.py:L418-426](file:///D:/Programming/yate-git-integration/yate/editor.py#L418-L426)）
   → 停 timer → `git_flows.close()`（现仅退订事件，
   [git_flows.py:L158-161](file:///D:/Programming/yate-git-integration/yate/flows/git_flows.py#L158-L161)）。
   **close() 在循环仍存活时被调用**——这是可用的收尾点。

```mermaid
sequenceDiagram
    participant H as :wq handler（同一消息批）
    participant GF as GitFlows
    participant T as Textual WorkerManager
    participant L as event loop
    H->>GF: poll()（守卫全过）
    GF->>GF: coro = _refresh_and_apply()  %%%% 协程对象此刻创建
    GF->>T: run_worker(coro) -> create_task(_run)
    Note over GF: 返回值 Worker 被丢弃（现状）
    H->>L: app.exit()
    L->>T: 循环 finally: cancel_all() -> task.cancel()
    Note over T: _run task 首次步进前被 cancel<br/>_work 协程从未 await -> GC 时告警
    L->>GF: _shutdown -> Unmount -> close()（现状仅退订）
    rect rgb(235, 245, 235)
        Note over GF: plan-g：close() 对登记的 worker cancel<br/>+ 对 CORO_CREATED 协程显式 close() -> 告警归零
    end
```

### 2.4 补丁实验（决定性证据，一次性脚本于 %TEMP%，未改仓库源码）

| 实验 | 形态 | never-awaited 计数 |
|---|---|---|
| exp1 BASE | 原样跑 `quit_guard_wq`（in-process） | **1** |
| exp1 PATCH | 候选修复 (a)：poll 存 `coro`/`worker` 句柄；close 退订后 `worker.cancel()`（未 finished 时）+ `getcoroutinestate==CORO_CREATED` 时 `coro.close()` | **0**，且取证 `close(): coro_state=CORO_CREATED worker=Worker worker_state=RUNNING`——证实 close() 到达时协程仍未步进 |
| exp2 DFUN | 候选 (d')：poll 改传协程**函数**（延迟建协程） | 0（但破坏既有用例断言，见 §三否决） |
| exp2 PATCH_A_FULL | 候选 (a) 补丁下**全量 smoke 串行**（129 场景） | exit 0、**0 条**（全量清零确认） |
| exp3 BASE | App 级回归锁形态（pilot 键入 `hello` → F5 → `wq` → enter → 退出 run_test 块）×5 | **[1,1,1,1,1]**（确定性，可作回归锁） |
| exp3 PATCH | 同形态 + 候选 (a) ×5 | **[0,0,0,0,0]** |

结论：修复路径 (a) 实测有效、全量 smoke 清零、App 级回归锁形态正反双向确定性成立。

## 三、备选方案与否决表

| 方案 | 内容 | 裁决 | 实测依据 |
|---|---|---|---|
| **(a) poll 登记句柄 + close 收尾** | `poll()` 保存 `_spawn` 返回的 Worker 与协程对象；`close()`（on_unmount 链，实测被调）对未 finished worker `cancel()`，对 `CORO_CREATED` 协程显式 `close()` | **采纳** | exp1 PATCH：quit_guard_wq 1→0；exp2 PATCH_A_FULL：全量 smoke 1→0；exp3 PATCH：App 级形态 5/5→0/5；协程对象由本模块创建（git_flows.py L105），close-if-CREATED 语义自洽，不依赖 Textual 私有属性 |
| (b) smoke 场景/harness 层 drain | 在 `tools/smoke_test` 场景退出前 `await app.workers.wait_for_complete()` 或 cancel_all | **否决** | 根因在产品侧（用户真实 `:wq` 同样触发，告警会打到用户日志）；且未步进 task 的 drain 不 close 内层协程——`Worker._work` 仍泄漏（机制同 exp1 BASE，Textual 自身 cancel_all 已在做 cancel，缺的只是协程收尾）；改动面扩大到 129 场景的退出时序 |
| (c) Editor.on_unmount 顺序调整 | 调整 close 在 unmount 链中的位置 | **否决** | 实测 close() 已在 on_unmount 首位（[editor.py:L420-426](file:///D:/Programming/yate-git-integration/yate/editor.py#L420-L426)），且到达时机（循环存活、协程 CORO_CREATED）正合适——时序无需调整，改 editor.py 反而触碰 935 行豁免文件需回填两处体量表 |
| (d') poll 改传协程函数 | `self._spawn(self._refresh_and_apply, ...)`，延迟到 `_run` 步进才建协程 | **否决** | exp2 DFUN 虽 0 条，但破坏既有断言 `test_poll_spawns_async_worker_coroutine`（tests/test_git_flows.py:239 `inspect.iscoroutine(...)`——硬约束「不弱化既有用例断言」）；且 plan-f 执行实录已证该形态在构造期场景无收益（泄漏对象改名 `Worker._run` 依旧存在）；收益场景与 (a) 重叠而代价更高 |
| (e) close() 改 async + await 收尾 | `on_unmount` 里 `await` worker 终结 | **否决** | exp1 取证表明 close-if-CREATED + cancel 已足够归零（await 不必要）；改 close 签名波及 `Editor.on_unmount`、既有测试 `test_close_unsubscribes_events` 的同步调用点，改动面大而无额外收益 |
| (f) quit 路径抑制 poll | `:wq` 保存后不再触发即时刷新 | **否决** | 违反硬约束「生产行为不变（repaint 语义）」；且泄漏路径是通用的（任何「事件驱动 spawn + 立即退出」竞态），按入口打补丁治标不治本 |

## 四、分步实施

### Step 1：`yate/flows/git_flows.py` 收尾链（独占文件）

输入：§2.3 时序结论。改动清单（行号为 HEAD 729eeb56 实测）：

1. **导入区**（L21-43）：
   - L21 `import asyncio` 后加 `import inspect`（stdlib 组，字母序）；
   - L22 `from collections.abc import Callable` 改为
     `from collections.abc import Callable, Coroutine`；
   - 项目组（L25 `from yate.config import ...`）之前新增第三方组：
     `from textual.worker import Worker`——flows 域 import textual 模块有既有先例
     （`yate/flows/__init__.py:25-26` 即 import `textual.screen` / `textual.worker`，
     R12 只禁 UI-free 层 import `textual.app`，L3 flows 不在拦截面；
     不新增依赖边类型，架构守卫 #23/#33 不受影响）。
2. **`__init__`**（L81 `self._in_flight = False` 之后）新增两个句柄属性：

   ```python
   # Handles for the one in-flight refresh: close() (the unmount chain)
   # cancels the worker and finalizes the coroutine object.  A worker
   # spawned in the same message batch as app.exit() has its task
   # cancelled by Textual before its first step; the task dies cleanly
   # but the coroutine handed to run_worker is never awaited, which
   # surfaces as a never-awaited RuntimeWarning at GC (plan-g).
   self._worker: Worker[object] | None = None
   self._worker_coro: Coroutine[None, None, None] | None = None
   ```

   （`SpawnFn = Callable[..., Worker[object]]`，`yate/flows/__init__.py:37`，
   句柄类型直接沿用该别名返回型；协程体返回 None。）
3. **`poll()`**（L103-109 替换）——守卫顺序与置位时机逐字不变，仅登记句柄：

   ```python
   self._in_flight = True
   coro = self._refresh_and_apply()
   self._worker_coro = coro
   self._worker = self._spawn(
       coro,
       group="git",
       exclusive=True,
       exit_on_error=False,
   )
   ```

   注意：协程创建仍在全部守卫之后（plan-f 的 `_mounted()` 前置守卫不动），
   构造期零泄漏口径不回退；`test_poll_skips_before_mount` 等既有断言
   （spawn.coros == []）继续成立。
4. **`close()`**（L158-161 替换）——退订之后追加收尾：

   ```python
   def close(self) -> None:
       """Unsubscribe event hooks and finish the in-flight worker.

       Called from the editor's unmount chain while the loop still runs.
       A refresh spawned in the same batch as the exit has its task
       cancelled before its first step, so Textual never awaits the
       coroutine handed to run_worker: close that never-started coroutine
       here (a started worker is cancelled and unwinds itself), which
       zeroes the never-awaited RuntimeWarning at GC.
       """
       for unsub in self._unsubs:
           unsub()
       worker = self._worker
       if worker is not None and not worker.is_finished:
           worker.cancel()
       coro = self._worker_coro
       if coro is not None and inspect.getcoroutinestate(coro) is inspect.CORO_CREATED:
           coro.close()
   ```

   设计裁决（无人值守定案，见 §七）：
   - 只 close **从未步进**（`CORO_CREATED`）的协程——已步进的协程归 task
     cancel 管（CancelledError 在 await 点解链，`finally: _in_flight = False`
     照常执行），对运行中协程调 `close()` 是非法操作，必须按状态分流；
   - 不在协程体内清空句柄：worker 完成后 `is_finished` / `CORO_CLOSED` 两个
     守卫自然跳过，保留最后一次句柄仅多持有一个 Worker 对象（随 flow 一起
     由 Editor 释放），换取最小 diff；
   - `close()` 幂等：二次调用时 task 已终结、`worker.cancel()` 为 no-op
     （Textual 8.2.8 实测：首步前被 cancel 时 state 永停 RUNNING、
     `is_finished` 为 False，故走 cancel 分支而非跳过；`Task.cancel()` 对
     已终结 task 返回 False，`_cancelled`/event set 幂等），协程已 CLOSED
     走跳过分支。

体量结论：git_flows.py 169 → 约 195 行，远低于 800（守卫 #28），无需豁免登记。
新增注释/docstring 全 ASCII（守卫 #34）。

### Step 2：`tests/test_git_flows.py` 回归锁（独占文件）

输入：Step 1 形态。改动清单（行号为 HEAD 729eeb56 实测，现 389 行）：

1. `_SpawnLog`（L43-61）**不改动**；其后新增两个 fixture：

   ```python
   class _FakeWorker:
       """Worker stand-in: records cancel(), mirrors the is_finished seam."""

       def __init__(self) -> None:
           self.cancelled = 0
           self.finished = False

       @property
       def is_finished(self) -> bool:
           return self.finished

       def cancel(self) -> None:
           self.cancelled += 1


   class _RecordingSpawn(_SpawnLog):
       """Spawn fake that also hands back a Worker stand-in (plan-g)."""

       def __init__(self) -> None:
           super().__init__()
           self.workers: list[_FakeWorker] = []

       def __call__(self, worker: object, **kwargs: object) -> object:
           super().__call__(worker, **kwargs)
           fake = _FakeWorker()
           self.workers.append(fake)
           return fake
   ```

2. `make_flows`（L95-152）**加性**扩展：签名末尾加
   `spawn: _SpawnLog | None = None`，L129 改为
   `spawner = spawn if spawn is not None else _SpawnLog()`（其余引用点同步换名）。
   既有调用点（全部不传 spawn）行为不变，零断言修改。
3. 文件末尾追加 5 个用例（§五详表）。

体量结论：389 → 约 500 行，无阈值问题。

## 五、测试用例详表与验证方案

命名遵循 `test_<behavior>_<condition>_<expected>`（python-coding-style §4.7）。
所有用例在 `filterwarnings = ["error::RuntimeWarning"]`（pyproject.toml:133）下运行，
告警类断言一律走 `warnings.catch_warnings(record=True)` + `simplefilter("always")`
（plan-f `test_app_construction_with_file_target_leaks_no_coroutine` 同型先例，
L201-225）。

| # | 用例 | 前置/fixture | 操作（arrange/act） | 断言（可观测期望） | 锁定行为 |
|---|---|---|---|---|---|
| T1 | `test_close_closes_never_started_coroutine_without_warning` | `make_flows(["# branch.head main"])`（默认 `_SpawnLog`，fake 不运行协程） | `poll()` → 取 `spawn.coros[0]` → `close()` → 清空 fake 引用 → `gc.collect()`（全程 catch_warnings） | (1) `inspect.getcoroutinestate(coro) is inspect.CORO_CLOSED`；(2) 捕获的 `RuntimeWarning` 中 `"never awaited"` 计数 `== 0` | 根因锁定：未步进协程由 close() 显式收尾。修复前确定性失败（exp1 BASE 同机制 1 条） |
| T2 | `test_close_cancels_in_flight_worker_handle` | `make_flows([...], spawn=_RecordingSpawn())` | `poll()` → `close()` | `spawner.workers[0].cancelled == 1`（恰好一次） | close 链对 in-flight worker 执行 cancel（不依赖 App 级 cancel_all 兜底） |
| T3 | `test_close_skips_finished_worker` | 同 T2；`records` 含一条脏文件记录，`active_path` 缺省 None | `poll()` → `asyncio.run(spawn.coros[0])`（协程体跑完，`_in_flight` 复位）→ 置 `workers[0].finished = True` → `close()` | (1) `workers[0].cancelled == 0`；(2) `flows._in_flight is False` | 边界：已终结 worker 不被二次 cancel；协程正常完成路径无残留状态 |
| T4 | `test_close_without_poll_leaves_no_trace` | `make_flows([...])`，不调 poll | `close()` | (1) 不抛异常（空句柄路径）；(2) `events.listener_count(DOCUMENT_SAVED) == 0` 且 `DOCUMENT_ACTIVATED == 0` | 异常路径：未 spawn 即 close（正常退出无在途 worker 的主路径） |
| T5 | `test_app_wq_quit_batch_leaks_no_coroutine` | `tmp_path` 写 `quit.txt`；`YateApp(target=...)`；pilot `run_test(size=(100,30))` | `pause` → 键入 `hello` → `pause` → `f5` → `pause` → 键入 `wq` → `enter` → `pause` → 退出 run_test 块（catch_warnings 包住 `asyncio.run` + `gc.collect()`） | 捕获告警中 `"never awaited"` 计数 `== 0` | App 级回归锁：复刻 smoke `quit_guard_wq` 退出竞态。实测修复前 [1,1,1,1,1]、修复后 [0,0,0,0,0]（exp3），非假阳性 |

配套验证（执行者跑）：

```powershell
# 目标：新增 5 用例全绿 + 既有 git 用例零回归
.venv\Scripts\python.exe -m pytest tests/test_git_flows.py -q -n 1
# 判定：退出码 0；该文件 19 个既有用例 + 5 个新增全绿
# （全仓 42 个 git 用例经 Step 2 的加性改动零修改，由验收命令 3/4 全量回归）
# 负向演练（锁定用例判别力，T1/T5 必做其一）：临时把 close() 的
#   coro.close() 分支注释掉 -> T1 与 T5 必须失败（never-awaited 计数 >0）
#   -> 还原后全绿。演练记录回填本文档。
.venv\Scripts\python.exe -m pytest tests/test_git_flows.py::test_close_closes_never_started_coroutine_without_warning tests/test_git_flows.py::test_app_wq_quit_batch_leaks_no_coroutine -q -n 1
```

架构守卫归属：本改动不新增 `test_architecture.py` 守卫（无新 R 条款：不新增依赖边
类型、不触 `self.app`（#23）、体量 <800（#28）、注释 ASCII（#34）、豁免表未动（#46））；
回归要求 `pytest tests/test_architecture.py -q` 保持 **49 passed**。

## 六、可执行验收命令（全量门禁，全部退出码 0）

```powershell
# 0) 环境：worktree 根目录，解释器 .venv\Scripts\python.exe
# 1) pyright strict 零诊断
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/

# 2) 架构守卫 49 passed
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q

# 3) 全量 -n auto：全绿且 never-awaited 计数 0
$env:PYTHONWARNINGS="always"
.venv\Scripts\python.exe -m pytest tests/ -q -n auto > $env:TEMP\g_pytest_auto.log 2>&1
"auto exit=$LASTEXITCODE leaks=$((Select-String -Path $env:TEMP\g_pytest_auto.log -Pattern 'never awaited' | Measure-Object).Count)"

# 4) 全量 -n 1：全绿且 never-awaited 计数 0
.venv\Scripts\python.exe -m pytest tests/ -q -n 1 > $env:TEMP\g_pytest_n1.log 2>&1
"n1 exit=$LASTEXITCODE leaks=$((Select-String -Path $env:TEMP\g_pytest_n1.log -Pattern 'never awaited' | Measure-Object).Count)"

# 5) 覆盖率门槛
.venv\Scripts\python.exe -m pytest --cov=yate --cov-fail-under=75 -q -n auto

# 6) smoke 全量：exit 0、129/129、never-awaited 计数 0（本波核心指标）
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4 > $env:TEMP\g_smoke.log 2>&1
"smoke exit=$LASTEXITCODE leaks=$((Select-String -Path $env:TEMP\g_smoke.log -Pattern 'never awaited' | Measure-Object).Count)"

# 7) 涉事场景单跑（快速复核）
.venv\Scripts\python.exe -m tools.smoke_test run --scenario quit_guard_wq > $env:TEMP\g_qgw.log 2>&1
"qgw exit=$LASTEXITCODE leaks=$((Select-String -Path $env:TEMP\g_qgw.log -Pattern 'never awaited' | Measure-Object).Count)"
```

通过判定：1-7 全部 exit=0 且 3/4/6/7 的 `leaks=0`；smoke 报告 129/129。
手工验证（不可自动化部分）：无——本波无 UI/交互面改动，T5 已在 pilot 层复刻。

## 七、无人值守裁决（开放点直接定案）

| 开放点 | 裁决 | 依据 |
|---|---|---|
| close() 是否需要 await worker 收尾（任务书原文「cancel + await 收尾」） | **不需要 await**：cancel + close-if-CREATED 即归零 | exp1/exp3 取证 close() 到达时协程 `CORO_CREATED`、worker `RUNNING`（Textual `_start` 置位），close() 后 pilot `await app_task` 期间 loop 仍存活，被 cancel 的 task 自行解链；全量 smoke 串行 0 条（exp2 PATCH_A_FULL） |
| 协程完成后是否清空 `_worker` / `_worker_coro` | **不清空** | `is_finished` 与 `CORO_CREATED` 双守卫天然跳过；清空需在协程体注入生命周期耦合代码，违背最小 diff；滞留上限 1 个 Worker 对象，随 flow 释放 |
| 是否在 smoke harness 加 never-awaited 门禁 | **不加** | 验收命令 6 已含 stderr 计数口径；tools 面改动超出本波独占清单 |
| 其他 flows 是否同批登记句柄 | **不做** | 实测全仓告警仅 `GitFlows._refresh_and_apply` 一个对象名（§2.1 逐场景扫描）；其余 flows 无「事件批内 spawn + 立即 exit」触发面，不为假设性需求预造抽象 |
| T5 是否依赖真实 git | **不依赖** | 泄漏在 spawn 侧（协程创建即泄漏），tmp 目录非 git 仓库时 `run_git` 失败降级不影响复现（exp3 即在此环境跑出 [1,1,1,1,1]） |

## 八、风险清单与回滚

| 风险 | 等级 | 缓解 | 回滚 |
|---|---|---|---|
| close() 对已步进协程误调 close()（RuntimeError） | 低 | 仅 `CORO_CREATED` 分支才 close；T3 覆盖完成态路径 | revert 单 commit |
| worker.cancel() 与 Textual cancel_all 双重 cancel | 无 | `Task.cancel()` 幂等；Textual 自身 `Worker.cancel` 可重入（worker.py:416-421） | 同上 |
| to_thread 线程在 cancel 后继续跑完 git 子进程 | 低 | 与现状（cancel_all）完全一致，非本波引入；subprocess timeout 5s 兜底 | 同上 |
| T5 在 -n auto 并行负载下时序抖动 | 低 | 断言方向是「无告警」——负载只会让协程更可能正常步进，不会新增告警；exp3 五连跑稳定 | 同上 |
| 新增 textual.worker import 触架构守卫 | 无 | flows 域先例 flows/__init__.py:26；验收命令 2 回归 49 条 | 同上 |
| pytest 两口径 never-awaited 回退 | 低 | poll 协程创建仍在守卫之后（plan-f 构造期口径不动）；验收命令 3/4 把关 | 同上 |

回滚路径：本波独立单 commit（前缀 `enh(git-integration)`），`git revert` 即净
（无持久化状态、无豁免表联动、无文档联动）。

## 九、独占文件清单与并行性

| 文件 | 层 | 角色 |
|---|---|---|
| `yate/flows/git_flows.py` | L3 | 修改（Step 1） |
| `tests/test_git_flows.py` | tests | 修改（Step 2） |

与 overview 既有文件无交集；单波次（wave：plan-g 独享），无需并行拆分。

## 十、与任务书描述不符的事实（上报）

1. **涉事场景**：任务书称「quit_guard_wq / save_as_flow / open_path_prompt 附近，
   位置浮动」——实测唯一涉事场景是 `quit_guard_wq`，**每次运行必现 1 条**（确定性）；
   「浮动」为 `--jobs 4` 并行进程 stderr 汇入顺序假象（§2.1）。
2. **「await 收尾」必要性**：任务书/overview M1 原文要求「cancel + await 收尾」——
   实测 close() 到达点循环仍存活、协程仍 `CORO_CREATED`，**cancel + close-if-CREATED
   即足够归零**，无需把 close() 改 async 或 await worker（§七条 1）。
3. **poll 行号**：任务书「git_flows.py L92-110」——实测 poll() 为 L92-109。
4. **plan-f 否决「close() 取消 worker」的结论不适用于本波**：plan-f 否决的是构造期
   无循环形态；本波为有循环、task 已创建未步进的退出竞态，exp1/exp3 实测该形态下
   close() 收尾**有效**（1→0），两形态机制不同、结论不冲突。
5. 其余核对项全部吻合：HEAD 729eeb56；git_flows.py 169 行 / editor.py 935（豁免）/
   commands.py 795；`_spawn` 注入 `ed.app.run_worker`（editor_compose.py:157）且返回值
   被丢弃（git_flows.py:104-109）；`GitFlows.close()` 由 on_unmount 链调用
   （editor.py:426，实验 EVIDENCE 证实在调）；全量 pytest `-n auto` never-awaited=0。

## 附：执行前基线复核记录（2026-12-02，方案阶段实测）

- smoke `run --jobs 4`：exit 0、129/129、never-awaited 1 条（两轮一致）；
- smoke `run --scenario quit_guard_wq`：3/3 各 1 条；
- `pytest tests/ -q -n auto`：EXIT=0、never-awaited 0 条；
- `pytest tests/ -q -n 1`：EXIT=0、never-awaited 0 条（两口径基线实测确认，
  plan-f 记录未回退）。

## 附二：执行与评审实录（2026-12-02，plan-g 波）

执行（plan-executor，独占 2 文件）：
- git_flows.py 169→196：`__init__` 加 `_worker`/`_worker_coro` 句柄、`poll()`
  登记句柄（守卫顺序与置位时机逐字不变）、`close()` 退订后 cancel 未终结
  worker + 仅对 `CORO_CREATED` 协程显式 close；
- test_git_flows.py 389→537：`_FakeWorker`/`_RecordingSpawn`/`make_flows(spawn=)`
  加性扩展 + T1-T5 五用例；既有 19 用例零修改（diff 删行仅 import/docstring/
  接线）；
- 负向演练：注释 `coro.close()` 分支 → T1（`CORO_CREATED is not CORO_CLOSED`）
  与 T5（never-awaited 计数 2>0）双双判红；还原后全绿——判别力正反双向成立；
- 偏差 4 项（`@override` 补正、make_flows docstring、覆盖率取 `--cov-branch`
  严口径、本实录由主代理回填）均经评审核实合规。

评审（code-review-expert）：APPROVE，无 blocker/major。独立复现负向演练
（T1/T5 判红）证实执行者结论；穷举 (worker state, coro state) 组合确认
close() 收尾无误 close 风险；确认 `_refresh_and_apply` finally 后无 await 点、
二次 poll 不可能覆盖存活句柄；`exclusive=True` 与手工 cancel 无冲突；
`getcoroutinestate` 口径与 Textual 8.2.8 `Worker._work` 原样传入行为一致。
评审 M1（close 幂等依据表述）已按 Textual 实测修正于 §四 设计依据。

门禁（执行者/评审者/主代理三方实测一致）：pyright 0 诊断；pytest `-n auto`
与 `-n 1` 全绿且 never-awaited 两口径 0；架构 49 passed；覆盖率 92.83-92.88%；
smoke `--jobs 4` 两轮 129/129、never-awaited **0**（修复前恒为 1）；
smoke `--scenario quit_guard_wq` 12/12、0 条。overview §七.5 的 M1 待办就此清零。
