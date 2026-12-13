# 2026-12-11 全仓多维度评审 · 确认项修复方案

> 来源评审：2026-12-11 全仓 13 维度只读评审（本轮评审记录落盘于
> `../reviews/2026-12-11-multi-dim-review.md`）。
> 工作树：`feature/fix-multi-dim-review`（基于 `master` `0754764c`，独立 worktree）。
> 子计划总纲：[`multi-dim-review-2026-12-11-fixes-plans/overview.md`](multi-dim-review-2026-12-11-fixes-plans/overview.md)。
> 命名说明：本计划采用日期前缀，避免与 2026-10-31 的
> `multi-dim-review-fixes-plan.md` 同名；该文件自始保持 HEAD 原样，未保留副本
> （被覆盖前内容已由 git 历史承载）。

## 一、目标 / 非目标

**目标**：修复主代理逐条回读后确认的 2 MAJOR + 6 MINOR（另有 2 条 MINOR 为
实测不成立，见 §八.3；1 条 MAJOR 经反证降级，见 §八.2），并补齐两条 MAJOR 的回归用例。

**非目标**：

- 不修改架构边界规则条款、不新增 import 边、不新增 `Protocol` / 回调协议；
- 不修改 `CHANGELOG*.md`（生成式文件，手改属既有实践且门禁为绿）；
- 不重开评审、不扩大到 Suspects / Suggestions（它们不影响 verdict，登记即可）；
- 不推送、不合入 `master`（闭环纪律：只提交、不推送）。

## 二、分诊结论（主代理逐条回读 + 机械取证）

| # | 严重度 | 位置 | 结论 | 处置 |
|---|---|---|---|---|
| 1 | MAJOR | `yate/commands.py:503-505` | `_loadsession` 把已构造协程交给 `run_worker`，违反仓库"只传协程函数"惯例；`filterwarnings=["error::RuntimeWarning"]` 下 worker 未启动时协程泄漏升级为错误 | 修复：传 `functools.partial`；新增回归 |
| 2 | MAJOR | `yate/flows/file_manager_flows.py:158-160`、`yate/editor_components/file_manager/screen.py:461` | `is_mounted` 卸载后不复位（screen.py:258-260 自证），pop 后 git 轮询命中 detached DOM | 修复：两处守卫改 `is_attached`；新增回归 |
| 3 | MINOR | `tests/test_session_persistence.py:1004` | `await asyncio.sleep(1.05)` 属真实睡眠断言（§4.7 / D11） | 修复：具名常量 + `wait_until` 轮询 |
| 4 | MINOR | `pack/_common.py:168` | `# noqa: Any` 缺 `- <reason>`，同文件 7 处兄弟行齐整 | 修复：补理由 |
| 5 | MINOR | `yate/diagnostics.py:58` | 模块常量 `_TERMINAL_ENV` 用普通 `#` 而非 `#:` | 修复：改标记 |
| 6 | MINOR | `tools/release/cli.py:50` | 模块常量 `_INIT_VERSION_RE` 用普通 `#` 而非 `#:` | 修复：改标记（两行 `#:`） |
| 9 | MINOR | `.trae/reviews/2026-12-08-file-manager-first-frame.md:5` | 暴露本机盘符路径，违反 `doc-conventions.md` §五 | 修复：可移植 worktree 措辞 |
| 10 | MINOR | `.trae/reviews/README.md:235,434,538` | #81 状态仍写"修复方案待用户批准"，与 `:343-344` 的销账登记矛盾 | 修复：三处同改，不编造 hash |
| 7/8 | 不成立 | `yate/services/fonts.py:194`、`tools/pack/wiki/sources.py:98` | 评审者报 104/103 字符；主代理用 `splitlines()` 实测**均为 100**，符合 ≤100 上限 | 不修（无违规） |

## 三、取证清单（每条带 `文件:行号`）

1. `yate/commands.py:503-505` — `editor.app.run_worker(editor.session_flows.load_named_session(name), ...)`；
   `yate/flows/session_flows.py:293` 为 `async def`；`yate/flows/window_flows.py:178-182` 明写
   "coroutine *functions* (partial), never built coroutines"；`yate/flows/git_flows.py:105-112`
   以显式 `close()` 处理唯一 eager 例外；`pyproject.toml:133` `filterwarnings = ["error::RuntimeWarning"]`。
2. `yate/flows/file_manager_flows.py:159` `screen.is_mounted`；`yate/editor_components/file_manager/screen.py:461`
   `self.is_mounted`；`screen.py:258-260` 自证 `is_mounted` 卸载不复位；`screen.py:593` 已用 `is_attached`。
3. `tests/test_session_persistence.py:1004` `await asyncio.sleep(1.05)`；`yate/editor_components/view.py:799`
   节流字面量 `>= 1.0`；`tests/conftest.py:333-345` 提供 `wait_until`。
4. `pack/_common.py:168` 裸 `# noqa: Any`；对照 `:114-117` / `:146-147` / `:184` 的
   `# noqa: Any - PyInstaller has no type stubs`。
5. `yate/diagnostics.py:58` `# Terminal environment variables worth surfacing...`；
   同文件 `:82/86/88/94/103` 用 `#:`。
6. `tools/release/cli.py:50-51` 两行普通 `#`；同文件 `:37/41` 用 `#:`。
9. `.trae/reviews/2026-12-08-file-manager-first-frame.md:5` 本机盘符路径。
10. `.trae/reviews/README.md:235/434/538` 状态漂移；`:343-344` 为权威销账措辞。
7/8. `yate/services/fonts.py:194` / `tools/pack/wiki/sources.py:98` 实测 100 字符（`splitlines()`）。

## 四、备选方案与否决理由

- **finding 1**：保留 eager coroutine → 否决（`error::RuntimeWarning` 会把泄漏升级为测试失败）；
  自建 `asyncio.create_task` → 否决（绕过 Textual worker 的 group/exclusive/卸载取消链）；
  lambda 包裹 → 否决（partial 是仓库既定惯例，签名更自解释）。
- **finding 2**：pop 时置 `_screen = None` → 否决（需新增 L2→L3 回调边，触发 R11 登记）；
  `try/except NoMatches` → 否决（掩盖真实 DOM 错误，违反"errors should never pass silently"）；
  双守卫 → 否决（`is_mounted` 恒 True，等于单守卫）。
- **finding 3**：只换 `wait_until` 不引入常量 → 否决（1 Hz 节流到时前渲染仍读旧快照，轮询必超时）；
  monkeypatch `monotonic` → 否决（全局时间源污染面过大）。
- **finding 7/8**：因实测合规而不改 → 采纳（不为无违规项制造 diff）。

## 三·补 架构边界核对

- finding 1：`Editor.app.run_worker` 是既有 L3 注入的外壳能力；仅改变入参形态，无新增 import 边。
- finding 2：仍是已登记的 L3→L2 冻结边（R11 `UI_FROZEN_FILES` 含 `flows/file_manager_flows.py`），
  只改属性读取，不新增 import、不新增 App 句柄。
- finding 3：`_WELCOME_SNAPSHOT_INTERVAL` 留在 `view.py` 模块内，包根保持惰性（§三.5）。
- 体量守卫：`commands.py` 869→870、`view.py` 968→971，须同步
  `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS` 与规则 §三.7 表（两处由主代理独占）。

## 五、分步实施计划与波次

子计划见 `multi-dim-review-2026-12-11-fixes-plans/`，波次表以 `overview.md` §三为唯一调度依据：

| 波次 | 子计划 | finding | 执行文件（产品/测试） | 定点验收 |
|---|---|---|---|---|
| wave-1 | plan-a | 1,4,5,6 | `yate/commands.py`、`pack/_common.py`、`yate/diagnostics.py`、`tools/release/cli.py`、`tests/test_session_commands.py`（新增） | 见 plan-a §6 |
| wave-2 | plan-b | 2 | `yate/flows/file_manager_flows.py`、`yate/editor_components/file_manager/screen.py`、`tests/test_git_file_manager.py`、`tests/test_app_file_manager.py` | 见 plan-b §6 |
| wave-3 | plan-c | 3 | `yate/editor_components/view.py`、`tests/test_session_persistence.py` | 见 plan-c §6 |
| wave-4 | plan-d | 9,10 | 两份 `.trae/reviews/` 文档 | 见 plan-d §5（纯文档豁免） |

wave-1 / wave-2 / wave-3 文件互不重叠，可并行下发（每批 2~3 个，硬上限 6）；但主代理独占
`tests/test_architecture.py` 与 `.trae/rules/architecture-boundaries.md` 的行数同步，
各执行者不得触碰。全部波次结束后由主代理亲自跑最终全量门禁。

**修正说明**（相对规划者初稿）：plan-a §3.5 / §3.6 原按评审者误报写入 `fonts.py` / `wiki/sources.py`
折行；主代理实测两行恰为 100 字符、已合规，故从 plan-a 的**独占文件清单与验收命令中移除**
这两文件，波次产物仍仅保留 finding 1/4/5/6。plan-a §3.5 关于 `diagnostics.py:58` 的引用文案
（"Terminals probed for capability flags"）与实际文件不符，以 §三取证（"Terminal environment
variables worth surfacing"）为准，只改首个 `#` → `#:`，不改写措辞。

## 六、门禁命令（主代理收尾亲跑）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

基线实测：pyright 0 / pytest 0（4382 passed·10 skipped）/ 架构 49 /
覆盖率 92.69% / 冒烟 129/129·1579 checks / changelog 0。

## 七、风险与回滚

- **worker 载荷形态回归**：新回归用例 `asyncio.run(work())` 正向证明 + `window_flows.only_pane` 同形态已上线。
- **体量守卫转红**：主代理在各波收口同步两处行数后跑 `test_size_exemption_line_counts_match_rule`。
- **stub 触发注册期 AttributeError**：按 `test_marks_commands.py` 的 `cast(Editor, stub)` 模式补齐最小面。
- **pop 时序导致假绿**：真实 app 用例先断言 `is_attached is False`，再断言 no-op。
- **回滚**：各子计划 §7 给出逐波 `git checkout --` 命令；协调文件数字回退到 869 / 968；
  回滚后主代理重跑六门禁确认恢复基线。

## 八、分诊台账

### 8.1 登记项现状复核（无新证据，维持登记）

- #4 Gitee Go 3.12 镜像：外部基础设施，⏸ 维持；
- #10 PB5 三终端真机矩阵：人工项，⏸ 维持；
- #11 textobject 无界扫描：明确不修（与已批准偏离绑定），⏸ 维持；
- #14 logs 桥 handler 工厂内定义：textual 懒加载硬约束，⏸ 维持；
- #33 进程树终止 O-1/O-2：另案选型级，⏸ 维持；
- #81 2026-11-26 全仓 review：5 MAJOR 经后续修复轮落地（finding 10 同步索引状态）。
- #77 LSP `diagnostic_at` 全表扫描：`manager.py:1139` 已按 per-row 索引修复；
- #49 yxp casefold 去重：`manifest.py:279-289` 防御在位。

### 8.2 Demoted finding（反证记录）

- **[原 MAJOR → 不成立] `CHANGELOG.md:10` / `CHANGELOG.zh.md:10` 手改生成文件**：
  反证一，`tools/changelog/cli.py:10-12` 明写 "`[Unreleased]` may lag freely"；
  反证二，`git log -- CHANGELOG.md` 显示 `:1fa21773` / `:302ccf78` 等多次同类手改，属既有实践；
  反证三，`python -m tools.changelog generate --check` 与 `python -m tools.changelog check`
  均 exit 0（仅报 unreleased lag 195 commits，不发红）。
  结论：非缺陷，不做修复。

### 8.3 实测差异登记

- 评审者 D 报 `fonts.py:194` 104 字符、`wiki/sources.py:98` 103 字符；主代理
  `splitlines()` 实测均为 **100**（恰好等于上限），`pack/_common.py:168` 为 74 字符。
  两条行宽 finding 撤回，不进入修复波次。

### 8.4 Suspects / Suggestions（不影响 verdict，登记不修）

- [SUSPECT] `yate/editor.py:592` `_refresh_chrome` 每击键全量重绘（constant-factor，需 profiler）；
- [SUSPECT] `yate/editor_lsp/manager.py:641` 补全请求两次全文 `list()` 拷贝（worker + 防抖；
  需 profiler）；
- [SUSPECT] `yate/editor_components/diff/screen.py:356` `_nearest_region` O(R) 扫描 + 每次分配
  （非热路径，被全量 diff 主导）；
- [SUSPECT] `yate/editor_compose.py:174` worker 线程读 `ed.session.doc.path`（纯读，无 UI mutation）；
- [SUSPECT] `yate/flows/git_flows.py:178-183` 四个跨层 repaint 回调失败无 yate tracing（Textual
  worker `exit_on_error=False` 有 devtools 记录；与 finding 2 叠加时静默，留作后续加固）；
- [SUGGESTION] `yate/editor_components/theme/__init__.py:13` 门面 re-export 的 docstring 可补规则编号。

## 九、回填区（执行结果 + 偏离登记）

### 9.1 波次执行结果

- wave-1（finding 1/4/5/6）→ 提交 `de8fea42` 前半：`commands.py` 改为 `partial` 载荷并新增
  `tests/test_session_commands.py` 两条回归（可调用载荷 / 空参默认槽）；`noqa` 理由与
  `#:` 标记补齐。scoped 回归（新测试 + marks/set/session）最终 80 passed exit 0。
- wave-2（finding 2）→ 同提交后半：两处 `is_attached` 守卫 + 注释；3 条 stub 用例更新 +
  `tests/test_app_file_manager.py` 新增真实 app pop 回归。scoped 28 passed exit 0。
- wave-3（finding 3）→ 提交 `bcc58fb5` 前半：`view.py` 具名常量 `_WELCOME_SNAPSHOT_INTERVAL=1.0`
  取代 1 Hz 字面量；用例 monkeypatch 为 0 并改 `wait_until`。scoped 48+14 passed exit 0。
- wave-4（finding 9/10）→ 同提交后半：评审记录本机路径脱敏；README 三处 #81 状态对齐。
- 体量协调由主代理独占：`commands.py` 869→870、`view.py` 968→971，规则表与守卫数字同步。

### 9.2 六门禁真实数字与退出码（主代理在最终树亲跑）

| 命令 | 结果 | 退出码 |
|---|---|---|
| pyright `yate/ tests/ tools/ pack/` | 0 errors / 0 warnings / 0 informations | 0 |
| pytest `tests/ -q -n auto` | 全绿（10 skipped） | 0 |
| pytest `tests/test_architecture.py -q` | 49 passed | 0 |
| pytest `tests/ --cov=yate --cov-branch -n auto` | 4385 passed·10 skipped·**92.70%**（≥75） | 0 |
| smoke `run --jobs 4` | 129/129 scenarios·1579/1579 checks | 0 |
| changelog `check` | released 段 up-to-date | 0 |

对比基线评审时：4382→4385 passed（+3 回归），92.69%→92.70%，余项不变。

### 9.3 偏离计划记录

1. finding 7（`fonts.py:194`）/ 8（`wiki/sources.py:98`）主代理 `splitlines()` 实测均 100 字符
   （评审者误报 104/103），合规不修，plan-a 文件清单相应收缩。
2. 历史 `multi-dim-review-fixes-plan.md`（2026-10-31 #50）被规划者同名覆盖，已从 HEAD
   还原原件；本轮计划改用带日期文件名。曾暂存的日期前缀副本经合并前 pr-review 评定为
   冗余（内容与原件逐字一致、无外部引用，git 历史已承载被覆盖前内容），已删除，
   不在仓库保留第二份。
3. plan-a §5 的 `work.func` / `work.args` 直接断言在 pyright strict 下报 10 条 `Unknown` 诊断，
   执行者按 `python-coding-style.md` §4.4 用 `cast(partial[Coroutine[object, object, None]], work)`
   显式窄化（未用 `# type: ignore`），复跑 pyright 0。
4. plan-b §5.4 的真实 app pop 用例：单次 `pilot.pause()` 后 `is_attached` 仍为 True，改
   `await app.pop_screen()` 后断言成立；DOM 探针延后到 detach 硬断言之后（pop 自身 DOM 查询合法）。
5. plan-d §5.2 第 4 条验收值少算 README:344 既有的 closure 措辞：基线 1 命中（非 0），
   改后 4 命中（非 3）；三处目标行均已对齐，未动 :344。
6. 预评审 `code-review-expert` 报 2 MINOR：`pack/_common.py:168` 补 noqa 理由后行宽 106>100
   （已折行修正，理由保留在 `list[Any]` 行）；本回填区补齐。
7. `test_mksession_loadsession_listsession_delsession_roundtrip` 偶发 `pane leaf 2 not found`：
   在**未改动的 master 基线** 3 跑中 1 红，本分支 3 跑全绿，证实为既有负载敏感抖动，非本轮回归；
   登记为 SUSPECT，留另案处置。
