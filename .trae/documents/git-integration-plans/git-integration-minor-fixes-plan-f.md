# git-integration 评审遗留 MINOR 修复计划（plan-f：kind_for 目录索引 O(1) 化 + App 构造期 never-awaited 泄漏根治）

- 来源：PR 预评审（分支 `feature/enh-git-integration`，HEAD `13b326d2`）遗留两项 MINOR；
  上游登记见 [overview.md](overview.md) §七.5「执行实录·登记待办」。
- 规模判定：改动源文件 2 个（`yate/services/git.py`、`yate/flows/git_flows.py`），
  测试文件 2 个（`tests/test_git_service.py`、`tests/test_git_flows.py`）——
  按 `task-orchestration.md` §2.1 属小任务，单一计划文档，不拆子计划。
- 门禁口径（全量，上波教训：全量项不得缺席）见本文 §六。
- 行号引用一律为 HEAD `13b326d2` 实测；执行者动代码前先读目标段落实核对，不得盲改。

## 一、目标与非目标

### 批准记录

- 2026-12-01：用户指令「无人值守闭环修复minor项，严格按照纪律执行」构成
  `plan-before-execute.md` §二.3 与 `task-orchestration.md` §二.3 所需批准
  （预授权）；§九 开放点已直接定案。批准状态：**已批准（预授权）**。

### 目标

1. **MINOR-1**：`RepoState.kind_for` 的目录聚合从每次调用 O(|files|) 前缀扫描
  （`yate/services/git.py:L150-L158`）改为解析期预建目录聚合索引、查询期 O(1)
   查表；聚合语义逐字不变。
2. **MINOR-2**：消除 App 级测试全量运行时 warnings summary 中浮动的
   `coroutine ... was never awaited` RuntimeWarning（`GitFlows._refresh_and_apply`
   与 Textual `Worker._run` 两个对象名）。实测根因**不是** teardown 竞态，而是
   **`YateApp(target=<file>)` 构造期**的 DOCUMENT_ACTIVATED → poll → run_worker
   在无运行循环时必然抛 RuntimeError（被 EventHub 吞掉），协程对象确定性泄漏（§二 证据）。

### 非目标

- 不改 `GitFileKind` 枚举、`_AGGREGATION_ORDER` 权重表、rename 旧路径键语义；
- 不改渲染路径与 repaint 回调语义（`_refresh_and_apply` 的 mounted 检查保留为二道防线）；
- 不修改 `.venv` 内 Textual 源码；不删除/弱化既有用例断言；
- 不处理 overview 登记的其他待办（m5 rename 新路径着色、file manager 即时重绘）。

## 二、调研证据（全部为本 worktree 实测，2026-12-01）

### 2.1 MINOR-1 现状取证

- `RepoState` frozen dataclass：`yate/services/git.py:L124-L134`，字段
  `root/branch/detached/dirty/files`；唯一构造点 `_parse_status`
  （`yate/services/git.py:L247-L253`）。全仓 `RepoState(` 仅命中该一处（grep 实测），
  测试均经 fake runner 走 `refresh()`，无直接构造——新增必填字段不破坏任何既有构造点。
- `kind_for` 线性扫描：`yate/services/git.py:L136-L158`
  （exact 命中 → `rel + "/"` 前缀全表扫描取最重，`_AGGREGATION_ORDER` 定权重 L82-L89）。
- 热路径调用点：explorer 每次重着色对每个节点调 `status_of`
  （`yate/editor_components/explorer.py:L252-L259`，经
  `yate/editor_compose.py:L210` 接 `git_flows.kind_for`；`refresh_git_colors`
  全树 walk：`yate/editor_components/explorer.py:L331-L343`）；
  file manager 每行调 `git_kind`（`yate/editor_components/file_manager/screen.py:L440`，
  经 `yate/editor_compose.py:L416`）；另 `line_marks` 内部也调 `state.kind_for`
  （`yate/services/git.py:L393`）。
- 体量：git.py 实测 410 行（`splitlines()`），非豁免文件，800 行阈值余量充足；
  守卫 #28/#46 均不受影响（不新增豁免、不改豁免文件）。
- 未跟踪目录折叠形态 `? dir/`（键含尾斜杠）经前缀扫描命中目录行
  （`"dir/".startswith("dir/")` 为真）——索引方案必须等价覆盖（见 §四 步骤 1 草图，
  祖先枚举 `find("/")` 对 `"dir/"` 恰好产出父键 `"dir"`）。

### 2.2 MINOR-2 复现与根因（与任务书描述不符，见 §七）

**复现 A（全量，-n auto）**：`.venv\Scripts\python.exe -m pytest tests/ -q -n auto`
→ 全绿（进度字符实测 4251 个：4241 通过 / 10 skip / 0 F / 0 E，与 overview
§七.5 执行实录的 EXIT=0 结论一致）；warnings summary 实测 **34 条** `was never awaited`
（`GitFlows._refresh_and_apply` 头部行 28 处、`Worker._run` 头部行 12 处，
部分条目为同对象双列）。归属用例（test_app_terminal / test_macro_* / test_manual /
test_mdlint）是 **GC 触发点而非泄漏源**——unraisable 钩子把告警记到回收发生时
正在跑的用例名下，与 overview 登记一致地浮动。

**复现 B（tracemalloc 定位创建点，决定性）**：
`$env:PYTHONTRACEMALLOC="15"; .venv\Scripts\python.exe -m pytest tests/test_macro_integration.py -q -n 0`
→ 该单文件即产出 **32 条** `Exception ignored in: <coroutine ...>`；分配栈逐条指向：

```
tests/test_macro_integration.py:158  app = _app(tmp_path, "ac2_cmd3.txt")
tests/test_macro_integration.py:44   return YateApp(target=tmp_path / name)
yate/app.py:158                      self.editor = Editor(
yate/editor.py:214                   _open_startup_target(self, target)
yate/editor_compose.py:268           kind = ed.document_flows.open_target(Path(target))
yate/flows/document_flows.py:153/228 open_target -> activate_doc
yate/flows/document_flows.py:181     emit(DOCUMENT_ACTIVATED)   # 未挂载分支
yate/flows/git_flows.py:164/99/100   _on_activated -> poll -> self._spawn(self._refresh_and_apply())
```

**复现 C（构造期最小探针，确定性 100% 复现）**：同步构造 `YateApp(target=<tmp file>)`
（不 run_test）+ `gc.collect()`，`-X dev` 下每次构造稳定泄漏 1~2 个协程
（`Worker._run` + `GitFlows._refresh_and_apply`）；探针还实测
`app.workers` 中该 Worker 停在 `RUNNING` 态、其 task 从未步进。

**根因链**（全部有行号证据）：

1. `Editor.__init__` 先 `_build_git_flows`（`yate/editor.py:L211`，订阅
   DOCUMENT_ACTIVATED），后 `_open_startup_target`（`yate/editor.py:L214`）；
2. `open_target` 对文件目标 `set_root(path.parent)`
   （`yate/flows/document_flows.py:L152`）→ `_open_document` → `activate_doc`
   未挂载分支同步 emit DOCUMENT_ACTIVATED
   （`yate/flows/document_flows.py:L178-L182`）；
3. `GitFlows.poll()` 守卫只有 enabled / in-flight / root
   （`yate/flows/git_flows.py:L92-L104`），此刻三者全过 →
   `self._spawn(self._refresh_and_apply(), ...)`——**协程对象先于 run_worker
   被急切创建**；
4. 构造期无运行中的事件循环：Textual 8.2.8 `App._thread_id` 在 `__init__` 即等于
   主线程 id（探针实测），`run_worker` 走同步 `_new_worker` → `add_worker` →
   `Worker._start` → `asyncio.create_task(self._run(app))`（site-packages
   `textual/worker.py:401`）→ **RuntimeError: no running event loop**；
5. RuntimeError 上抛进 `EventHub.emit` 的 listener 隔离 except 被吞
   （`yate/services/events.py:L152-L166`）；两个协程对象（`_run`、
   `_refresh_and_apply`）就此无人 await，GC 时告警。

**结论**：泄漏与 teardown 竞态无关、与 GC 时机无关，是**构造期每次带文件 target
的 App 构造必漏 1~2 个协程**的确定性缺陷；全量计数浮动只因告警经 unraisable 钩子
延迟归属。任务书「已排除路径（协程函数替代）」的解释也吻合：改传协程函数后
`_refresh_and_apply` 不再创建，但 `Worker._run` 协程照样随失败的 task 泄漏，计数不变、
仅对象名迁移。tests 中 `YateApp(target=...)` 直接/经 helper 构造遍布 30 个文件
（grep 191 处命中；test_macro_integration 经 `_app` helper 每用例一次），
与「涉事用例名单」实测一致：**所有以文件为 target 同步构造 App 的用例都是泄漏源**，
GC 归属名单（test_app_terminal、test_macro_wiring、test_macro_integration、
test_macro_state、test_macro_statusbar、test_manual、test_mdlint）仅为回收点。

**反向对照（-n 0 单跑）**：`tests/test_app_explorer.py`（target 为目录，不触发
文档激活）、`tests/test_app_lsp.py`、`tests/test_diff_integration.py` 三文件合跑
**0 条** never-awaited——泄漏源精确锁定为「**同步构造 `YateApp(target=<file>)`**」
一类用例（test_macro_integration 的 `_app` helper 每用例一次，16×2=32 条与之吻合）。

**修复验证（探针实测，未改任何源文件）**：monkeypatch `GitFlows.poll` 前置
`self._mounted()` 守卫后，同构造探针 3 次构造泄漏计数 **0**（对照组 3+）。
既有的 `_refresh_and_apply` 尾部 mounted 检查
（`yate/flows/git_flows.py:L128-L129`）证明该 worker 在未挂载态下本就不产生
任何 repaint——构造期 spawn 是纯无效功，守卫不改变任何可观测行为
（现状下该 worker 从未成功运行过）。

## 三、备选方案与否决理由

| 方案 | 裁决 | 理由 |
|---|---|---|
| MINOR-1a：`_parse_status` 预建 `dir_kinds: dict[str, GitFileKind]` 索引，`kind_for` O(1) 查表 | **采纳** | frozen dataclass 构造期传入，零后置可变；索引构建 O(总路径深度) 摊到每次 refresh 一次 |
| MINOR-1b：`__post_init__` 里 `object.__setattr__` 造索引 | 否决 | 违反任务书硬约束「不得可变后置修改」；且每次直接构造都要重算 |
| MINOR-1c：trie / 分段嵌套 dict | 否决 | 过度设计：查询只有 exact 与整目录聚合两种，扁平 dict 已 O(1)；违反「不为假设性需求预造抽象」 |
| MINOR-1d：保留扫描但缓存上次结果（memoize） | 否决 | 快照换代即失效，收益不稳；引入缓存失效正确性风险 |
| MINOR-2a：涉事测试用例逐个显式收敛（停 timer / `wait_for_complete`） | 否决 | 泄漏源在构造期而非 teardown，收敛不解决问题；且波及 30 个测试文件，违背「测试文件最小改动」 |
| MINOR-2b：`GitFlows.close()` 取消在途 worker（poll 保存 Worker 句柄） | 否决 | close 在 unmount 才调用，构造期泄漏的 worker 句柄救不回未步进的 task：`Worker.cancel()` 对从未 start 的 task 仍不会 await `_work` 协程，告警依旧 |
| MINOR-2c：spawn 改传协程函数（惰性创建） | 否决 | 上游已实测：计数不变仅改名（§二 根因 4 决定 `Worker._run` 照漏）；不重复已排除路径 |
| MINOR-2d：`poll()` 前置 `self._mounted()` 守卫（未挂载不 spawn） | **采纳** | 一行守卫命中根因：未挂载时 run_worker 必然 RuntimeError、worker 必然零 repaint，spawn 本身就是无效功；守卫后 `_in_flight` 不置位，挂载后首个 timer tick / 事件即正常刷新 |
| MINOR-2e：判定「测试层不可根治」保留登记 | 否决 | 复现 C 证明可根治且修复在产品层一处，优先消除（任务书要求） |

## 四、分步实施

### 步骤 1：MINOR-1 —— git.py 目录聚合索引

- 输入：§二 2.1 取证；HEAD `13b326d2` 干净树。
- 改动文件：`yate/services/git.py`（独占）、`tests/test_git_service.py`（独占）。
- 具体修改：

  1. `yate/services/git.py:L124-L134` `RepoState` 末尾新增字段
     （必填，无默认——全仓唯一构造点同步改）：

     ```python
     # posix directory path -> heaviest kind among descendants; built at
     # parse time so kind_for never scans (MINOR-1, plan-f)
     dir_kinds: dict[str, GitFileKind]
     ```

  2. `yate/services/git.py:L136-L158` `kind_for` 尾段扫描循环（L150-L158）
     替换为一行查表：

     ```python
     exact = self.files.get(rel)
     if exact is not None:
         return exact
     return self.dir_kinds.get(rel)
     ```

     docstring 保留聚合语义描述，补一句「the aggregation is precomputed at
     parse time in ``dir_kinds``; the lookup never scans *files*」。

  3. `_parse_status` 前新增模块级私有函数（放 `_fold_kind` 与 `_parse_status` 之间，
     即现 L199/L202 附近）：

     ```python
     def _build_dir_index(files: dict[str, GitFileKind]) -> dict[str, GitFileKind]:
         """Pre-aggregate the heaviest child kind for every ancestor directory.

         Each file key contributes its kind to all directory prefixes (the
         segment before every ``/``); a folded untracked directory record
         ``dir/`` contributes to ``dir`` the same way the old prefix scan
         did.  ``_AGGREGATION_ORDER`` decides: heaviest wins.
         """
         index: dict[str, GitFileKind] = {}
         for key, kind in files.items():
             cut = key.find("/")
             while cut > 0:
                 parent = key[:cut]
                 current = index.get(parent)
                 if current is None or (
                     _AGGREGATION_ORDER[kind] > _AGGREGATION_ORDER[current]
                 ):
                     index[parent] = kind
                 cut = key.find("/", cut + 1)
         return index
     ```

  4. `yate/services/git.py:L247-L253` 构造点补传 `dir_kinds=_build_dir_index(files)`。
  5. 模块 docstring（L1-L30）porcelain 段末补一句目录索引说明（ASCII，守卫 #34）。

- 等价性论证（逐语义对照任务书硬约束）：
  - 权重表逐字复用 `_AGGREGATION_ORDER`（L82-L89），无新常量；
  - exact 命中优先：`files.get` 先于 `dir_kinds.get`（与 L147-L149 一致）；
  - root 外路径：`_relative_posix` 分支不动（L144-L146）；
  - rename 旧路径键：索引只读 `files` 键集，与扫描同源；
  - `? dir/` 折叠：`"dir/".find("/") == 3 > 0` → 父键 `"dir"` 得 UNTRACKED，
    与旧扫描 `key.startswith("dir/")` 命中一致；
  - frozen dataclass 值相等：同一输出两次解析 files 相等 → 索引必然相等，
    `refresh()` 的等值保缓存逻辑（L352-L354）与 `GitFlows._last_state` 值比较不受影响。
- 输出：kind_for 目录命中路径零 `files.items()` 迭代；git.py 预计 ~440 行（<800）。
- 验收命令：

  ```powershell
  .venv\Scripts\python.exe -m pytest tests/test_git_service.py tests/test_git_explorer.py tests/test_git_file_manager.py -q
  .venv\Scripts\python.exe -m pyright yate/services/git.py
  ```

  判定：既有 26 个 service 用例 + explorer 6 + file_manager 4 全部**零修改**通过，exit 0。

### 步骤 2：MINOR-2 —— git_flows.poll 挂载守卫

- 输入：§二 2.2 复现 A/B/C 与修复验证探针。
- 改动文件：`yate/flows/git_flows.py`（独占）、`tests/test_git_flows.py`（独占）。
- 具体修改：

  1. `yate/flows/git_flows.py:L92-L104` `poll()` 在 in-flight 守卫之后、root 守卫
     之前插入（顺序关键：必须在 `self._in_flight = True`（L98）之前，避免未挂载
     tick 永久卡死在途标志）：

     ```python
     if not self._mounted():
         # Pre-mount spawns can never run: App.run_worker needs a running
         # loop, and the worker body repaints nothing while unmounted.
         # The startup-target activation rides this path (plan-f MINOR-2).
         return
     ```

  2. 模块 docstring L14-L16「poll self-guards (enabled / rooted / not already
     in flight)」补 `mounted`；`poll` docstring 同步（ASCII）。
  3. `_refresh_and_apply` 的 mounted 二道防线（L128-L129）**保留不动**
     （覆盖「worker 在途时 unmount」竞态，语义不变）。

- 行为影响面核查：
  - `Editor.on_mount` 武装 timer（`yate/editor.py:L404-L409`）与
    `set_git_enabled`（`yate/editor.py:L829-L847`）均在挂载后调用 poll——守卫放行；
  - 挂载前 DOCUMENT_SAVED/ACTIVATED：现状 spawn 必失败且 worker 必零 repaint，
    守卫后直接跳过——外部可观测行为逐字相同。生产路径同构：`cli.py` 在
    `app.run()`（`yate/cli.py:L580`）之前构造 `YateApp`
    （`yate/cli.py:L541`/`L562`），循环尚未运行，构造期 spawn 在现网同样必然
    静默失败——守卫对生产行为零改变，启动后 chrome 首刷时点不变
    （首个 timer tick，≤ `git_poll_interval`）；
  - 单测 harness `mounted=lambda: True`（`tests/test_git_flows.py:L133`）
    ——既有用例零修改通过。
- 输出：构造期泄漏归零（复现 C 口径）；全量 warnings summary `never awaited` 计数 0。
- 验收命令：

  ```powershell
  .venv\Scripts\python.exe -m pytest tests/test_git_flows.py -q -n 1
  .venv\Scripts\python.exe -m pyright yate/flows/git_flows.py
  ```

### 步骤 3：全量门禁回归

- 输入：步骤 1、2 完成。
- 改动文件：无（纯验证）。
- 验收命令：§六 全量清单。

## 五、新增测试用例表

### 5.1 tests/test_git_service.py（MINOR-1）

| 用例名 | 前置/fixture | 步骤（arrange/act） | 断言（具体期望） |
|---|---|---|---|
| `test_kind_for_index_matches_linear_scan_on_diverse_records` | `make_service` 注入混合记录：`pkg/a.py`(1 D)、`pkg/sub/b.py`(1 M)、`? pkg/c.py`(UNTRACKED)、`both.py`(u UU)、rename `2` 记录旧路径 `old name/x.py`、`? dir name/中文.md`、折叠 `? folded/`、`r.py`(1 M 根文件) | refresh；对 `state.files` 全部键的各级祖先目录前缀 + 3 个不存在路径（`pkg/empty`、`nope`、`folded/x`）逐一 `service.kind_for(ROOT / rel)` | 每个查询值 == 测试内联参考线性扫描（逐字复刻旧 L150-L158 逻辑）对同一路径的结果；不存在路径为 `None`；逐键断言，禁止聚合式模糊断言 |
| `test_kind_for_directory_hit_uses_index_not_scan` | 直接构造 `RepoState(root=ROOT, branch="main", detached=False, dirty=True, files=_NoScanDict({"pkg/a.py": MODIFIED}), dir_kinds={"pkg": MODIFIED})`，`_NoScanDict(dict)` 仅覆写 `items()` 抛 `AssertionError` | `kind_for(ROOT / "pkg")` | 返回 `GitFileKind.MODIFIED`（查表命中，未触碰 `items()`；若实现回退扫描则 AssertionError 使测试失败） |
| `test_kind_for_untracked_folded_directory_hits_index` | `make_service(["? dir/"])` | refresh；`kind_for(ROOT/"dir")`；`kind_for(ROOT/"dir/sub")`；`kind_for(ROOT/"dir/x.py")` | 依次 `UNTRACKED`、`None`、`None`（与旧扫描对 `"dir/"` 键的行为逐点一致） |
| `test_parse_status_dir_index_aggregates_heaviest_per_ancestor` | `make_service` 注入 `pkg/a.py`(1 D)、`pkg/sub/b.py`(1 M)、`? pkg/c.py` | refresh 后直接读 `state.dir_kinds` | `== {"pkg": DELETED, "pkg/sub": MODIFIED}`（精确 dict 相等，UNTRACKED 不翻盘 DELETED） |
| `test_refresh_equal_snapshot_keeps_dir_index_equality` | 同一 records 两次 refresh | `s1 = refresh(); s2 = refresh()` | `s1 == s2` 为真（索引字段参与值相等，marks 缓存保留路径不被打破）；`service.state is s2` |

验证方案（5.1 全体）：目标=锁定「索引==扫描逐键一致 + 零扫描 + 折叠目录语义」；
命令=`.venv\Scripts\python.exe -m pytest tests/test_git_service.py -q`（含既有 26 用例
回归）；判定 exit 0、无 skipped。

### 5.2 tests/test_git_flows.py（MINOR-2）

| 用例名 | 前置/fixture | 步骤 | 断言 |
|---|---|---|---|
| `test_poll_skips_before_mount` | `make_flows` 变体 `mounted=lambda: False`（其余同默认 harness） | `flows.poll()` | `spawn.coros == []` 且 `flows._in_flight is False`（守卫先于置位，tick 不留痕） |
| `test_document_activated_before_mount_does_not_spawn` | 同上 harness（mounted False） | `events.emit(DOCUMENT_ACTIVATED, DocumentActivated(Document()))` | `spawn.coros == []`；`_in_flight is False` |
| `test_app_construction_with_file_target_leaks_no_coroutine` | `tmp_path` 写入 `a.py`；`warnings.catch_warnings(record=True)` + `simplefilter("always")` | 同步构造 `YateApp(target=tmp_path / "a.py")`（不 run_test）；`del app; gc.collect()` | 捕获列表中无任何 `"never awaited" in str(w.message)` 的 RuntimeWarning（空列表；现状必漏 1~2 个，修复后为 0——复现 C 实证口径） |

验证方案（5.2）：目标=根因路径行为锁定 + 端到端零泄漏；
命令=`.venv\Scripts\python.exe -m pytest tests/test_git_flows.py -q -n 1`；判定 exit 0。
既有用例（含 `test_editor_mount_starts_git_timer`）零修改通过。

### 5.3 架构守卫

无新增 R 条款触碰：git.py 仍 L0 UI-free（守卫 #8 面内、无新 import 方向）；
git_flows.py 仍不 import editor_components（R11 免登记不变）。回归
`tests/test_architecture.py` 49 passed 即可，不新增守卫用例（性能/告警类
断言属行为测试面，非结构面）。

## 六、验收命令（全量门禁，一条不能少）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/          # 零诊断
.venv\Scripts\python.exe -m pytest tests/ -q -n auto                   # exit 0
.venv\Scripts\python.exe -m pytest tests/ -q -n auto 2>&1 |
    Select-String -Pattern "was never awaited" | Measure-Object        # Count = 0
.venv\Scripts\python.exe -m pytest tests/ -q -n 0 2>&1 |
    Select-String -Pattern "was never awaited" | Measure-Object        # Count = 0
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q       # 49 passed
.venv\Scripts\python.exe -m pytest --cov=yate --cov-fail-under=75 -q -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4              # 全绿
```

MINOR-1 专项：`pytest tests/test_git_service.py tests/test_git_explorer.py tests/test_git_file_manager.py -q`
既有 26+6+4 用例零修改全绿。

## 七、与任务书描述不符的事实（上报）

1. **MINOR-2 不是 teardown 竞态**：任务书定位「teardown 时 in-flight worker 未及
   启动即被回收」；实测（复现 B/C）泄漏发生在 **`YateApp(target=<file>)` 构造期**
   （`activate_doc` 未挂载分支 emit DOCUMENT_ACTIVATED → poll → run_worker →
   `create_task` 无循环抛 RuntimeError 被 EventHub 吞），与测试退出时序无关，
   纯构造即 100% 复现。据此修复路径选 poll 挂载守卫（§三 MINOR-2d），测试层收敛
   方案（任务书候选 a）对确定性构造期泄漏无效，予以否决。
2. **告警归属用例名单失真**：warnings summary 里的 test_app_terminal/test_manual/
   test_mdlint 等只是 GC 回收点；真实源是全部以文件 target 同步构造 App 的用例
   （30 个文件 191 处 `YateApp(target` + helper 间接）。
3. MINOR-1 描述与实测一致（无出入）；补充一点：`line_marks` 内部对 `kind_for`
   的调用（git.py:393）同样受益于索引化，无需单独处理。

## 八、风险清单与回滚

| 风险 | 缓解 | 回滚 |
|---|---|---|
| 索引与扫描某边界不等价（尾斜杠/空格/深树） | 5.1 用例 1 属性化对照 + 既有用例零修改回归 | revert 步骤 1 commit（单文件单测试文件） |
| poll 挂载守卫误伤「挂载后事件即时刷新」 | `mounted` provider 即 `ed.mounted`（`yate/editor_compose.py:L158`），挂载后恒 True；5.2 用例锁定两路径 | revert 步骤 2 commit |
| 5.2 用例 3 依赖 catch_warnings 与 Textual 内部告警时序 | 构造期泄漏为确定性（复现 C），无竞态；若未来 Textual 改在 `__init__` 起循环，用例仍绿（无 spawn 即无告警） | 该用例可独立移除，不连累产品改动 |
| RepoState 新字段破坏相等性缓存 | 5.1 用例 5 锁定；构造点唯一 | 同步骤 1 |
| 全量告警计数受 xdist 浮动干扰 | 验收含 `-n 0` 口径复跑（§六 第 2/3/4 条），修复后两口径均应为 0 | — |

回滚路径：两步骤各自独立 commit（前缀 `fix(git-integration):`），任意 revert 即净
（无持久化状态、无 schema）。

## 九、无人值守裁决（开放点定案）

1. `dir_kinds` 必填无默认——构造点唯一，默认值会掩盖漏传（直接定案）。
2. poll 守卫插入位置：in-flight 之后、root 之前，且先于 `_in_flight = True`
   （置位前返回，见 §四 步骤 2 顺序关键注记；直接定案）。
3. MINOR-2 验收口径：全量 `-n auto` 与 `-n 0` 两口径 warnings summary
   `never awaited` 计数均为 0（不留「保留登记」退路——已证明可根治）。
4. 5.2 用例 3 放 `tests/test_git_flows.py`（App 构造类用例既有先例
   `test_editor_mount_starts_git_timer` 同文件），不新建测试文件（直接定案）。

## 十、Mermaid：MINOR-2 根因链与修复点

```mermaid
sequenceDiagram
    participant T as pytest (sync)
    participant A as YateApp.__init__
    participant D as DocumentFlows
    participant G as GitFlows
    participant W as Textual run_worker
    T->>A: YateApp(target=tmp/a.py)
    A->>A: _build_git_flows (subscribe ACTIVATED)
    A->>D: _open_startup_target -> open_target
    D->>D: set_root(parent); activate_doc (unmounted branch)
    D->>G: emit DOCUMENT_ACTIVATED -> _on_activated -> poll()
    Note over G: 守卫仅 enabled/in-flight/root -- 全过
    G->>G: self._refresh_and_apply() 协程对象已创建
    G->>W: run_worker(coro) -> Worker._start -> create_task
    W-->>G: RuntimeError no running event loop
    G-->>D: EventHub.emit 吞异常 (events.py:155)
    Note over G,W: _run 与 _refresh_and_apply 协程<br/>无人 await -> GC 时 RuntimeWarning
    Note over G: FIX: poll() 前置 _mounted() 守卫<br/>未挂载直接 return，链路在 spawn 前终止
```

## 十.5、执行与评审实录（2026-12-01）

- 执行：4 独占文件按计划落地（git.py 410->431、git_flows.py 164->169、
  test_git_service +5 用例、test_git_flows +3 用例，既有 42 git 用例零修改）；
  偏差 4 项见执行报告（覆盖率命令取任务书更严口径、补 -n 1 第三口径、
  pyright 首跑 2 条新增代码诊断已修、make_flows 加默认形参）。
- 评审（code-review-expert）：APPROVE，无 blocker/major；逐分支证明索引与旧
  扫描双射等价；确认守卫顺带修复 _in_flight 构造期卡死潜在缺陷；smoke 残留
  1 条 never-awaited 经基线 stash 对照确认为既有路径（登记 overview 待办 M1）。
- 门禁三方实测（执行者/评审者/主代理）：pyright 0、全量 pytest 两口径
  never-awaited 计数 0、架构 49 passed、覆盖率 92.79-92.87%、smoke 129/129。
