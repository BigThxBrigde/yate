# fix-smoke-worker-teardown-plan

> 任务：修复 CI pipeline 冒烟步骤的「Task was destroyed but it is pending!」/
> 「active_message_pump ... was created in a different Context」门禁红。
> 分支：`feature/fix-smoke-worker-teardown`（worktree `D:/Programming/yate-smoke-worker-teardown`，
> parent master 4d82e05a）。
> 执行模式：用户显式无人值守（「无须过问」），批准步骤按通过处理；规划与实现由
> 主代理代笔（规划角色历史两次 spawn 零产出，本轮调查已在主会话完成，见
> task-orchestration.md §三 兜底条款），评审角色仍派 `code-review-expert`。

## 一、故障事实（CI 实证）

- GitHub Actions Windows py3.12 腿 `ui smoke (pilot, windows-latest)`：
  冒烟本体 **129/129 场景、1579/1579 检查全绿、exit 0**；紧跟的
  "Assert no LSP worker teardown warnings" 门禁从 `smoke.stderr.log` 检出两条
  needle 后 exit 1。
- stderr 原文（要点）：

  ```text
  Task was destroyed but it is pending!
  task: <Task pending name='Task-6517' coro=<Worker._run() running at
        ...textual/worker.py:370>
        wait_for=<Task finished name='Task-6518'
        coro=<LspManager._start_client() done, ...yate/editor_lsp/manager.py:393>
        result=None> cb=[Worker._start.<locals>.task_done_callback() ...]>
  Exception ignored in: <coroutine object Worker._run ...>
  ValueError: <Token var=<ContextVar name='active_message_pump' ...>> was
  created in a different Context
  ```

- 复现面：CI Windows + py3.12.10 + `--jobs 4`（4 进程负载）；本地 py3.13 串行
  冒烟从未复现（见既有记忆）。这是 `feature/fix-lsp-worker-teardown`
  （`_drain_workers` 已随 master 在库）预测过的后续：CI 3.12 腿仍告警。

## 二、根因链（证据齐全，逐条带 文件:行号）

1. **裸 `asyncio.TimerHandle` 不是 task，`asyncio.run` 的 `_cancel_all_tasks`
   取消不到它**。补全防抖是裸句柄：
   `yate/flows/completion_flows.py:148-151`（`loop.call_later(0.12, self.request, ...)`）。
   同类裸句柄还有 `flows/prompt_flows.py:81`、`flows/hover_flows.py:104`、
   `flows/completion_flows.py:149`；`editor_lsp/manager.py:562`（`notify_edit`）
   的句柄在触发端有 `_shutting_down` 门（manager.py:569），其余没有。
2. **场景末键 0.12s 内退出**：防抖句柄在拆解窗口内才到期。Textual `Timer`
   （widget 侧防抖）stop 会随泵取消、回调不会再跑（textual/timer.py:93-100 取消
   task；回调在 task 内执行），裸句柄则独立存活，可在
   `_drain_workers` 的 await 窗口、`await app_task` 尾巴、乃至 `asyncio.run`
   收尾的 `run_until_complete(shutdown_asyncgens/shutdown_default_executor)`
   窗口内触发。
3. **`CompletionFlows.request` 的 mounted 门是死的**：
   `yate/flows/completion_flows.py:94-96` `_mounted` 委托
   `self.popup.is_mounted`；而 Textual 的 `_is_mounted` 在泵关闭时**从不回翻**
   （message_pump.py:612 只置 True；`_close_messages`/`_process_messages` 均不
   回翻；`highlighting.py:412` 注释已在案："is_mounted never resets on
   unmount"）。于是拆解期 `request()` 通过门控。
4. **spawn 落在 drain 快照之后**：`_drain_workers`（yate/app.py:278-300）先
   `list(self.workers)` 快照再 cancel+await；窗口期新 spawn 的 worker 不在
   快照里，永远无人取消。CI repr 里 W 是 `<Task pending ...>`（无 cancelling
   标记）⇒ **W 从未被 cancel** ⇒ 只能是快照后 spawn。
5. **worker 体内无视 `_shutting_down` 新建客户端裸任务**：
   `completion_flows.py:229` `await self.lsp.on_document_shown(doc)` →
   `manager.py:435` `ensure_client` → `manager.py:381`
   `asyncio.create_task(self._start_client(...))`。`shutdown_all`
   （manager.py:1201-1243）已清 `_clients`/`_starting` 并置
   `_shutting_down=True`，但 `ensure_client` 不检查该旗标 → 为假服务器又起新
   客户端；T 完成（`result=None`，与 CI repr 一致；已本地探针验证
   cancelled task 的 repr 是 `<Task cancelled ...>` 而非 `<Task finished ...
   result=None>`）。
6. **循环关闭**：W 挂起在 `await task(T)`（worker.py:370）上，恢复回调排在
   队列里，loop close 前未执行；GC 销毁 pending task → 两条 needle。
   另已排除：`asyncio.run` 收尾会取消并收齐同 loop 全部 pending task（干净），
   故被销毁的 task 必然产生于收尾窗口（第 2 条），与非 task 的裸句柄吻合。

```mermaid
sequenceDiagram
    participant K as 最后一次按键
    participant CF as CompletionFlows._timer(裸句柄)
    participant DR as YateApp._drain_workers(快照)
    participant W as 补全 worker(lsp-completion)
    participant M as LspManager(_shutting_down=True)
    participant L as event loop close

    K->>CF: schedule() 武装 0.12s 裸句柄
    Note over CF: 场景 0.12s 内结束，句柄未到期
    DR->>DR: 快照(不含未来的 W)
    CF->>W: 拆解窗口到期 → request() → spawn
    Note over W: 快照后 spawn，无人 cancel
    W->>M: on_document_shown → ensure_client
    M->>M: 未检查 _shutting_down → create_task(_start_client)
    Note over M: 新客户端启动成功(T result=None)
    L->>W: loop close，恢复回调未跑
    Note over W: GC: Task was destroyed + different Context
```

## 三、目标与非目标

**目标**：CI "Assert no LSP worker teardown warnings" 门禁确定性转绿：
拆解开始后不再可能 spawn 新后台 worker；拆解开始后 LSP 不再新建客户端裸任务。

**非目标**：
- 不动 CI 门禁本身（告警是真实缺陷信号，不是 flake）；
- 不重构 Textual worker 生命周期、不改 `_drain_workers` 的两秒超时语义；
- 不处理与 LSP 无关的历史遗留项（见记忆里 arch-sec-audit 遗留清单）。

## 四、备选方案与否决理由

| 方案 | 裁决 | 理由 |
|---|---|---|
| A. 只修 `ensure_client`（`_shutting_down` 早退） | 否决（单独不够） | 能阻止 T（CI 的 `_start_client`），但 W 本身仍会在收尾窗口 spawn+pending → 「Task was destroyed」单条 needle 依旧命中 |
| B. 只修 CompletionFlows（加真 mounted 查询） | 否决（不系统） | hover/prompt/find_replace/manual 的裸句柄同型；逐点修会漏；且 completion 构造器无 mounted 注入，需改构造面 |
| C. 换用 Textual `set_timer` 替换裸句柄 | 否决 | 触发面大、行为面广（多处防抖语义），且 widget 卸装时序与泵关闭耦合，回归面不可控 |
| D. **App 级 spawn 闸门 + LSP 旗标门控 + editor 卸装态回翻**（本方案） | 采纳 | 单点闸门覆盖全部 9 处 `spawn=ed.app.run_worker` 流程注入（editor_compose.py:96/159/246/309/392/428/442/453/475）；LSP 旗标门控挡住 worker 体内的客户端裸任务（可单测钉住）；`editor._mounted` 回翻让全部既有 `self._mounted()` 门在拆解期生效 |
| E. `_drain_workers` 多趟扫描 | 否决 | D 之后拆解期 spawn 已不可能，多趟属于无收益churn，还会破坏既有 fake-list 测试语义 |

## 五、分步实施

### 步骤 1：LSP 管理器旗标门控（根因第 5 条）

- 文件：`yate/editor_lsp/manager.py`
- 改动：
  1. `ensure_client`（:362）在 `doc.path is None` 早退后加
     `if self._shutting_down: return None`（附注释：拆解后拒绝新客户端）；
  2. `on_document_shown`（:423）在 path 早退后加
     `if self._shutting_down: return`（置于 `_uri()` 之前，避免拆解期做
     路径 canonical 化与 `_opening` 登记）；
  3. `notify_edit`（:533）在 `state is None` 早退后加
     `if self._shutting_down: return`（不再武装新裸句柄）。
- 输出：拆解后 `ensure_client` 返回 None、不再产生 `_starting` 裸任务；
  `_opening`/`_change_timers` 不再增长。
- 验收：`tests/test_lsp.py` 新增 3 用例（见步骤 4）；先红后绿演练至少一次
  （临时回退门控确认用例判红）。

### 步骤 2：App 级拆解 spawn 闸门（根因第 3、4 条）

- 文件：`yate/app.py`
- 改动：
  1. 新增类属性 `_shutdown_started: bool = False`（docstring 说明语义：
     on_unmount 起为 True，一次性行）；
  2. `@override def run_worker[ResultType](...)`：镜像 `DOMNode.run_worker`
     签名；当 `self._shutdown_started` 时把 `start=False` 传给 super——
     复用 Textual 既有管道，worker 登记但不创建 task（永不运行、不 pending）；
  3. `on_unmount`（:267）首行置 `self._shutdown_started = True`。
- 输出：拆解开始后任何 `spawn=ed.app.run_worker` 注入点（全部 L3 流程）产出的
  worker 都不会创建 task；drain 语义不变。
- 验收：`tests/test_lsp_worker_teardown.py` 新增 2 用例（见步骤 4）。

### 步骤 3：editor 卸装态回翻（根因第 3 条，语义修正）

- 文件：`yate/editor.py`
- 改动：`on_unmount`（:470）在 git timer 停止之前置 `self._mounted = False`
  （注释：拆解期所有 `self._mounted()` 门立即生效——git 重绘、shell 输出、
  完成弹窗刷新等既有门不再空转）。
- 风险核查（已做）：`on_unmount` 链上的 save_default_session / git_flows.close /
  extension teardown / terminal shutdown / lsp.shutdown_all 均不读
  `editor.mounted`（session_flows.py、manager.py 全文检索）；窗格 reconcile、
  恢复会话均为 mount 期路径，不受影响。
- 验收：随步骤 4 的顺序用例钉住。

### 步骤 4：回归测试

- 文件：`tests/test_lsp.py`（复用 `ManagerSession`/`FakeClient`/
  `make_python_doc`/`PY_CONFIG` 既有助手）、`tests/test_lsp_worker_teardown.py`。
- 新增用例：
  1. `test_ensure_client_is_silent_after_shutdown`：`shutdown_all()` 后
     `ensure_client` 返回 None 且 fake 工厂零构造（无新 `_starting` 任务）；
  2. `test_on_document_shown_is_silent_after_shutdown`：shutdown 后调用
     `on_document_shown`，`_opening` 不登记、工厂零构造；
  3. `test_notify_edit_does_not_arm_after_shutdown`：didOpen 正常打开 →
     shutdown → 编辑 buffer 后 `notify_edit` 不武装 `_change_timers`；
  4. `test_run_worker_never_starts_after_shutdown_begins`：run_test 内置
     `_shutdown_started = True` 后 `run_worker` 返回的 worker `_task is None`；
  5. `test_on_unmount_flags_shutdown_before_editor_teardown`：spy
     `lsp.shutdown_all`，断言进入时 `editor.mounted` 已 False 且
     `_shutdown_started` 已 True（顺序敏感）。
- 命名遵循 `python-coding-style.md` §4.7；时序敏感断言全部用状态轮询/
  monkeypatch 常量，不用真实睡眠。

### 步骤 5：CHANGELOG 与提交

- CHANGELOG 不改（修正原计划）：`tools.changelog check` 对 Unreleased 段
  明确容忍滞后（"unreleased ... lags N commit(s) (refreshed at release)"），
  基线即绿；再生成属于发布期动作，不进本分支（已实测验证）。
- 提交按 git-commit-message.md：计划文档、代码修复、测试分笔提交。

## 六、验收门禁（主代理亲跑，worktree 内）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

- 冒烟需复核 stderr 两条 needle 零命中（CI 门禁等价检查，本地串行复跑一次
  `--jobs 1` 采样对照）。

## 七、风险与回滚

| 风险 | 缓解 |
|---|---|
| `run_worker(start=False)` 闸门吞掉拆解期「本应运行」的后台任务 | 拆解期既有 spawn 的产出本来就是被 drain cancel 丢弃（didClose/didOpen 等），语义等价；git poll timer 在置旗前已停 |
| `editor._mounted` 提前回翻影响拆解链上的既有消费者 | 已核查链上五步均不读该旗标（§步骤 3）；如回归，回滚点为单行删除 |
| 本地 py3.13 无法负向复现 CI 症状 | 修复点全部落在可单测的确定性门控上（旗标早退 / start=False），不依赖时序；门禁以单测 + 全量冒烟为准 |
| Textual 升级改变 `is_mounted`/Timer 语义 | 本方案不依赖 `is_mounted` 回翻（G2/G3 不经它），升级面收敛 |

回滚路径：整分支 `git worktree remove` + 删分支即可，无 master 侧副作用。

## 八、执行记录（回填）

- [x] 步骤 1-5 完成（2026-12-16）。提交序列：`62c5f425` 方案 → `7f306c3a`
  修复 → `9f71e080` 回归测试 → `76c60a69` 方案修订 → `4c6b7f5d`
  守卫行数同步 → `04b289e1` pymarkdownlnt 钉版。
- [x] 计划外发现与处置：
  - 全量 pytest 首轮 6 失败：`test_size_exemption_line_counts_match_rule`
    / `test_size_exemption_rule_and_guard_are_in_sync`（manager.py +16、
    editor.py +5 触发行数钉死）→ 已按 §三.7 同步回填规则表/映射/注释；
    `tests/test_pack_wiki_lint.py` 4 例 → **pymarkdownlnt 0.9.43 上游回归**
    （MD012 插件 next_token 抛 BadPluginError；全新安装即 0.9.43，CI 亦会
    踩中；主仓 0.9.41 同代码全绿）→ pyproject 钉 `==0.9.41` 后全绿。
  - `tools.changelog generate` 会产生 914 行 Unreleased 追账 diff（11-26 后
    未再生成 + 渲染器哈希格式变更）——但 `check` 门禁对 Unreleased 明确容忍
    （"lags N commit(s) (refreshed at release)"），基线即绿，已撤销，不改。
- [x] 门禁实测（worktree venv，py3.13.2，textual 8.2.8）：
  - pyright：0 errors / 0 warnings / 0 informations；
  - pytest 全量 `-n auto`：exit 0（含架构守卫）；
  - 覆盖率：92.77%（`--cov-fail-under=75` 通过）；
  - 冒烟 `--jobs 4`：129/129 场景、1579/1579 检查、exit 0、95.50s，
    **stderr 0 字节**（双 needle 零命中——CI 门禁等价条件）；
  - 冒烟串行采样 `--jobs 1`：129/129、exit 0、86.84s，stderr 0 字节；
  - changelog check：exit 0。
- [x] 评审（code-review-expert）结论回填：**APPROVE**（0 BLOCKER /
  0 MAJOR / 1 MINOR——`build` 提交类型越界，已当轮闭环：规则清单补录）；
  评审员运行时负向实证两项测试判红能力，Textual 8.2.8 兼容性逐点核实；
  记录见 `.trae/reviews/2026-12-16-pr-review-fix-smoke-worker-teardown.md`。

> 注：本地 py3.13 无法负向复现 CI py3.12 的原始症状；修复为确定性门控
> （旗标早退 / start=False），红绿证据由 5 个新回归用例在门控回退/施加两侧
> 提供。CI py3.12 腿的最终确认以推送后流水线为准。

## 九、2026-12-17 更新（任务续作）

- **协调发现**：兄弟分支 `feature/fix-ci-win-wiki-lint`（同日另一无人值守会话，
  已评审 APPROVE）针对**同四个** `test_pack_wiki_lint` 失败做了根因修复——
  pymarkdownlnt 0.9.42+ 的 MD012 fix pass 在 CRLF 输入上崩溃（CI fail.txt 实证），
  其方案在 `LintEngine.fix()` 入口归一化 CRLF，并**显式否决钉版本方案**
  （方案 A 否决；非目标"不钉死依赖版本"）。本分支的 `pymarkdownlnt==0.9.41`
  钉版属对同一根因的掩盖且与其评审裁决冲突。
- **处置**：撤销钉版（`7052cd5f` 恢复 `>=0.9.41,<1.0`），venv 升级回 0.9.43
  （CI 全新安装的解析结果），以真实环境复跑门禁。
- **复跑门禁（HEAD 7052cd5f，pymarkdownlnt 0.9.43）**：
  - pyright：0 errors / 0 warnings / 0 informations；
  - pytest 全量 `-n auto`：**恰好 4 failed**，全部为预存
    `test_pack_wiki_lint` 用例（master 基线同样失败、归属
    `feature/fix-ci-win-wiki-lint`；其修复落地 master 后即绿），**零新增失败**；
  - 覆盖率（同 4 例 deselect 口径测量）：TOTAL 93%（23499 stmts），
    ≥75 达标；
  - 冒烟 `--jobs 4`：129/129 场景、1579/1579 检查、exit 0、**stderr 0 字节**
    （CI stderr 门禁等价条件在 0.9.43 环境下保持成立）；
  - changelog check：exit 0。
- **合并协调事实**：本分支与 master `merge-tree` 零冲突；与
  `feature/fix-ci-win-wiki-lint`（仅动 `tools/mdlint/lint.py` /
  `tests/test_mdlint.py` / 其计划文档）零文件重叠；与
  `feature/enh-file-watcher`（其索引登记有未提交编辑，属其会话状态）无交集。
  两条兄弟分支均未推送，master 合流顺序由用户裁决；本分支不再携带任何
  wiki-lint 面改动。
- **2026-12-17 合流终态（上两条成文后的事实更新）**：兄弟修复已随 ！163
  并入 master（`bf27bf26`），其远端分支已删除；本分支已推送远端并把
  master 合入（`c516108b`，零冲突）。合入后在 pymarkdownlnt 0.9.43 环境
  复跑六道门禁**全绿**：pyright 0 / pytest 全量 `-n auto` exit 0
  （**四个 wiki-lint 预存失败已被 ！163 根因修复消除，零失败**）/
  覆盖率 92.69%（≥75，23484 stmts）/ 架构守卫随全量通过 /
  冒烟 `--jobs 4` 129/129 场景·1579/1579 检查·exit 0·**stderr 0 字节** /
  changelog check exit 0。
