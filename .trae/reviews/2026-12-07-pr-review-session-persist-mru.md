# PR 评审记录 — session-persist-mru（Gitee IL0UVG）

- 日期：2026-12-07；评审角色：code-review-expert（只读评审，未修改任何产品文件）
- 分支：`feature/enh-session-persist-mru`（base master @ `67ec1b13`，领先 7 笔提交，最新 `97a5cb19`）
- 评审范围：`git diff 67ec1b13...HEAD` **加上工作区未提交改动**（见 M1——wave-2 核心接线尚未提交，只评提交序列会漏掉一半实现）
- 规范来源：`.trae/rules/architecture-boundaries.md`、`.trae/rules/python-coding-style.md`、`.trae/documents/session-persist-mru-plans/`（overview + plan-a~e）

## 一、门禁实测表（worktree 工作区状态，全部本机复跑）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `python -m pytest tests/test_architecture.py -q -x` | 49 passed | 0 |
| `python -m pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings / 0 informations | 0 |
| `python -m pytest tests/ -q -n auto` | 全绿 | 0 |
| `python -m pytest tests/ --cov=yate --cov-branch --cov-report=term-missing --cov-fail-under=75 -q -n auto` | TOTAL 92.73%（session_snapshot.py 85%，未覆盖行为 decode 次级校验分支） | 0 |
| `python -m tools.smoke_test run --jobs 4` | 129/129 场景、1579/1579 检查（100%）、90.04s | 0 |
| 行数守卫口径 | editor.py=968、commands.py=858（`splitlines()` 实测，与 §三.7 表 / SIZE_EXEMPT_LINE_COUNTS / 规则表三方一致） | — |

说明：HEAD（不含工作区改动）自身必红，静态证据见 M1，未运行 stash 实测（只读约束）。

## 二、发现清单

### [blocker]

**B1. 显式启动 target 优先级完全缺失：`yate file.py` 被自动恢复覆盖（AC1/AC2/AC3 违约）**
- 证据：
  - `yate/editor.py:394` 在 `on_mount` 无条件调用 `self.session_flows.restore_last_session()`，无任何启动形态判断；
  - `yate/flows/session_flows.py:237-253` `restore_last_session` 仅有 `session_persist` / 读文件 / decode 三道闸，无 target/mode 闸；
  - 文档声称相反行为：`yate/resources/manual.en.md:951-953`、`yate/resources/manual.zh.md:871-873`（"文件路径参数、--hex、--diff、--file-manager 都会跳过自动恢复"）；overview.md:12-13（AC1/AC2/AC3）。
- 实证（pilot headless 实验，隔离 home + 临时工作区）：第一次会话打开 a.py 后退出，`sessions/default.json` 写入成功；第二次以**显式文件参数**启动（target=start_here.py），结果 `session.docs == [a.py]`、`target opened: False`——用户点名的文件未打开。
- 影响：常规使用（带文件参数启动）即触发；`--hex` / `--diff` / `--file-manager` 同样无闸（hex 场景恢复会在底层静默换树）。
- 修复建议：在 L4→L3 传递"本次启动是否允许自动恢复"（cli 已知 target/diff/hex/file-manager 形态；可在 `Editor` 构造期记录标志或注入 `restore_allowed` 回调），`editor.py:394` 处按标志跳过；**修复时必须同时在跳过路径补 `load_recent()`**——否则带参启动退出时 `persist_recent` 会用仅含本次打开文件的单条列表覆写 `recent.json`，把既有 MRU 历史清掉（当前 buggy 行为反而"意外"加载了 MRU，修复不能引入新数据丢失）。另补 AC1 专项用例（文件参数 + 既有 default.json → 断言 target 打开、恢复被跳过）。

### [major]

**M1. wave-2 核心接线未提交，HEAD 提交序列自破（提交即红）**
- 证据（全部静态核验）：
  - `git status`：10 个文件未提交——`yate/editor.py`、`yate/editor_compose.py`、`yate/editor_components/palette.py`、`yate/editor_components/panes.py`、`yate/flows/document_flows.py`、`yate/flows/overlay_flows.py`、`yate/session_snapshot.py`、`tests/test_recent_files.py`、`tests/test_editor_compose.py`、plan-b 文档；
  - HEAD 的 `commands.py:511` `_recent` 调 `editor.overlays.open_recent()`，而 HEAD 的 `overlay_flows.py` 无该方法（`git show` 核验：仅 open_file_palette / open_command_palette / open_diff / open_hex_view / open_project_replace）→ HEAD 上 `:recent` 必 AttributeError；
  - HEAD 的 `editor.py`（935 行）没有 `session_flows` 属性与 on_mount/on_unmount 挂点，但 HEAD 的 `commands.py` 五个会话命令全部调 `editor.session_flows.*` → HEAD 上全部 AttributeError；
  - HEAD 的守卫 `SIZE_EXEMPT_LINE_COUNTS["editor.py"] = 968`（commit 8872223c 已登记）而 HEAD `editor.py` 实际 935 行 → `test_size_exemption_line_counts_match_rule` 在 HEAD 必红；
  - HEAD 的 `tests/test_editor_compose.py` 期望集合无 `_build_session_flows`，而工作区已补——同族自相矛盾。
- 影响：bisect / 只看提交的审查 / 任何按提交合并的动作都会踩到红提交；wave-3（commands）先于 wave-2（接线）落库违反了 overview.md §六"波次间串行、验收 exit 0 才进下一波"的波次纪律。
- 建议：把工作区改动按 plan-b / plan-c 边界分批提交（先 wave-2 接线 + 测试，再确认 wave-3 引用闭合），提交后独立复跑五项门禁。

**M2. `:loadsession` 失败路径"先拆后建"，破坏"失败保持当前会话"承诺并留下不一致状态**
- 证据：
  - `yate/flows/session_flows.py:289` `self._teardown_current_session()` 在 `_restore_snapshot` 之前执行；teardown（:447-461）关闭全部文档（DOCUMENT_CLOSED + LSP didClose）、清 chunked/marks、`session.docs = []`；
  - `yate/flows/session_flows.py:400-445` `_restore_snapshot_inner` 打开快照文件全失败 → `return False`；`:loadsession` 只报 warn——此时当前会话已被销毁，且 `panes.root` 仍指向持有旧文档的窗格树，`session.docs` 与窗格模型不一致；
  - 承诺来源：overview.md:157（R6 缓解"失败时提示并保持当前会话不变（AC8 语义）"）与 `session_flows.py:275-279` docstring；
  - 测试缺口：`test_loadsession_missing_name_keeps_current_session` 只覆盖"槽文件缺失"（teardown 未执行）分支，"槽存在但其中文件全部失效"无用例；
  - 附带：`open_for_restore`（`yate/flows/document_flows.py:232-251`）只捕 `OSError`，`session.open`（`yate/session.py:380-402`）对通过二进制启发式但解码失败的文件可抛 `UnicodeDecodeError` → 中途异常被 `_restore_snapshot` 宽捕后整体降级，已打开的部分文档残留在 `session.docs` 而树未换（启动路径状态错位；loadsession 路径叠加 M2 已拆会话）。
- 建议：把 open pass 提前——先收集 `opened`，仅当 ≥1 个打开成功才执行 teardown + 换树；失败路径保证 docs/panes/LSP 状态不动。补两条用例："槽存在但文件全删" 与 "快照含解码失败文件"。

### [minor]

**m1. `mru_size = 0` 与已持久化 recent.json 不闭环**
- `yate/flows/session_flows.py:324-335` `load_recent` 无 `mru_size` 门，`yate/session.py:232-235` `replace_all` 不按 cap 裁剪；`yate/flows/session_flows.py:312-322` `persist_recent` 在 cap=0 时跳过写入（旧文件永不清除）。结果：曾有 MRU 的用户把 `mru_size` 设 0 后，下次启动 recent.json 仍被整表载入，Ctrl+P 仍显示 Recent files 分组——与 `yate/docs/yaterc.en.md` / `zh.md` / config 注释"0 禁用 Ctrl+P 最近分组"不符。建议 `load_recent` 加 `mru_size > 0` 门（或在 replace_all 后按 cap 裁剪）。

**m2. `RecentFiles.record` / `rank_of` 对已解析路径重复 resolve**
- `yate/session.py:203-211`、`217-223`：表内路径在写入时已 `resolve()`（`record` / `replace_all` 均如此），每次激活仍对全表逐项再 `resolve()`——cap=500 时每次 DOCUMENT_ACTIVATED 在 UI 线程做最多 500 次 realpath 系统调用。表内元素可保证已解析，直接与 `resolved` 相等比较即可。

**m3. `:recent` / recent 模式仍跑全量工作区遍历**
- `yate/editor_components/palette.py:309-345` `_refresh_entries` 对 files/recent 两种模式都 `await asyncio.to_thread(self._collect_file_entries)`；大工作区下 `:recent` 的首屏延迟与 Ctrl+P 相同（recent 快照本身极小，遍历纯属浪费）。代码注释已自认该权衡（:592-598 附近），但 plan-c 未登记此偏离；建议 recent 模式跳过 walk 或后续计划收敛。

**m4. 空查询分组视图的 Files 段排序与遗留行为不一致**
- `yate/editor_components/palette.py:367-371` 分组视图直接按 `_entries` 顺序（工作区 walk 序）展示；MRU 为空的空查询走原评分路径按 display 字典序（:391-395 旧排序键遗留）。同一模式两种空态顺序不同；现有用例只锁了单工作区文件场景（`test_empty_query_shows_recent_group_first_then_workspace` 仅一个 c.py），无法暴露。建议分组视图对 Files 段沿用 `_entries_lower` 字典序，或补多文件用例锁定 walk 序。

**m5. `decode_snapshot` 不捕 `RecursionError`，深嵌套损坏文件可穿透到 on_mount**
- `yate/session_snapshot.py:180-184` 捕获 `(json.JSONDecodeError, KeyError, TypeError, ValueError)`；`json.loads` 与 `_decode_tree`（:239-290）对深嵌套输入抛 `RecursionError`，会从 `restore_last_session` 一路抛进 `Editor.on_mount`——与模块声明"损坏文件绝不阻塞启动"（:12-18、:169-178）不符。触发需手工构造万级嵌套 JSON，威胁低但修复廉价（except 元组加 `RecursionError`）。

**m6. `SessionFlows.__init__` 注入的 `mounted: StateQuery` 从未使用**
- `yate/flows/session_flows.py:147/159`：`self._mounted` 赋值后无任何读取（全文件 grep 核验）。死参数，建议移除（或留注释说明保留原因）。

**m7. `test_editor_compose_exports_six_factories` 名称与断言漂移**
- 工作区该用例期望集合已是 7 项（含 `_build_session_flows`），函数名仍叫 six——纯命名漂移，建议随 M1 提交波顺手改名。

## 三、强制自我批判表

| # | 候选发现 | 反证过程 | 结论 |
|---|---|---|---|
| 1 | B1 target 优先级缺失 | 重新核对 editor.py:394 与 restore_last_session 全文：确无闸门；pilot 实验输出 `target opened: False` 复证；manual 双语与 overview AC 均声称相反行为，无任何"计划豁免"记录（plan-b §7 偏离 9 项不含此项） | 确认保留 blocker |
| 2 | M1 提交序列自破 | `git show HEAD` 逐项核验：HEAD commands 引用未提交的 open_recent / session_flows 属性；HEAD editor.py 935 ≠ HEAD 守卫 968；"评审只看工作区"不成立——分支终将按提交合并，波次纪律（overview §六）被违反 | 确认保留 major |
| 3 | M2 loadsession 先拆后建 | 复读 session_flows.py:274-295/447-461：teardown 确在 restore 前；overview.md:157 与 docstring 承诺"保持当前会话"；无既有用例覆盖"槽存在但文件失效"分支 | 确认保留 major |
| 4 | "MRU 历史被带参启动覆写" 独立成条 | 当前 buggy 行为下 restore 照跑、load_recent 照加载，覆写不发生；仅在 B1 修复后才会出现——属 B1 修复伴生风险 | 并入 B1 修复建议，不独立立项 |
| 5 | "resolve_path 相对路径可逃出 workspace root"（安全问题） | 相对路径 `root / path` 确可 `..` 出逃，但绝对路径条目本就原样恢复——同一能力面，无权限提升；会话文件由 yate 自写、data_store 侧另有严格校验 | 删除（不构成安全问题） |
| 6 | "commands.py 使用 editor.app.run_worker 违反流程模块无 App 句柄" | 该约束（§四能力注入）针对 `flows/*` 流程模块；commands.py 是 R5 内置表，非流程模块；open_path_later 同形先例（group/exclusive 同参） | 删除（不违规） |
| 7 | "isolation.py 恢复时把 classmethod 还原成 bound method 是缺陷" | 实践无影响：`Path.home()` 调用形态与子类查找均正确；并行按进程隔离（ProcessPoolExecutor，harness.py:686）无跨场景竞争 | 删除（非缺陷） |
| 8 | m1~m7 | 逐条回读源码行号复核（m2 冗余 resolve、m3 双模式 walk、m4 排序分叉、m5 递归异常、m6 死参数、m7 命名漂移、m1 无 cap 门）均属实；严重级别均为非阻塞 | 确认保留 minor |
| 9 | 漏报自查：并发/性能/类型/测试四维 | 并发：MRU 订阅退订幂等、事件同线程同步派发、smoke 按进程隔离——无新风险；性能：m2/m3 已列；类型：pyright strict 0 诊断、无新增 Any/TYPE_CHECKING/Protocol/相对导入（grep 核验）；测试：新用例判死能力良好（断言内部状态 + 渲染文本 + 日志捕获），唯一空白是 AC1 专项（并入 B1）与 AC8 失效文件分支（并入 M2） | 无新增条目 |

## 四、重点核查项核验结论（按任务清单）

1. 架构边界：`session_snapshot.py` 为纯 L1（UI_FREE_FILES + `_LAYER_RANKS` 已登记，零 Textual/editor_components 依赖）；`SessionFlows` 无 App 句柄（守卫用例覆盖）；R11 `flows/session_flows.py` 键先登记后 import；全仓无新增 Protocol / TYPE_CHECKING / Any / type: ignore / 相对导入（grep 核验）；commands.py→flows.session_flows 为 L3 同层合法引用。
2. 800 行豁免：工作区三方一致（editor.py=968 / commands.py=858）；HEAD 侧不一致归入 M1。
3. 数据安全：decode 失败 → warning + None（除 m5 递归边界）；会话名 `[A-Za-z0-9_-]+` 拒绝 `..`/空白/扩展名；data_store 对 `..`、盘符、反斜杠、真实路径越界有三层防御；旧版本/损坏 recent.json → warning 忽略。
4. 正确性：:q/:q! 语义不变（专项用例锁定）；MRU 去重/cap/trim 正确；恢复不发 DOCUMENT_ACTIVATED、load_recent 收尾保序（D2 用例锁定）；pane prune 正确（`_prune_tree` 失效 leaf 剪除 + 重索引，不留空白 leaf）；on_unmount 保存宽捕不外泄；`close()` 幂等退订；`run_worker` exclusive 组与 open_path_later 先例同形。B1/M2 除外（见上）。
5. palette：预小写镜像优化保持（refilter 每 key 仍只 lower 一次 query，候选走 `_entries_lower`）；空查询分组 + `(score, recency, display)` 排序正确；recent 模式 placeholder/preview gate 与 files 同面；MAX_VISIBLE=12 与预览行为不变。m3/m4 为非阻塞观察。
6. 测试质量：新增 771 行（session_persistence）+ ~390 行（recent_files）判死能力强；AC1 无专项用例且行为违约（B1），AC8"失效文件"分支缺用例（M2），其余 AC2-AC13 覆盖到位。
7. 文档：双语同步一致（选项表/命令表/8.2 节/Ctrl+P 节/CHANGELOG/yaterc.example 全为注释行可加载）；文档无本机真实路径（仅通用示例如盘符根/PowerShell 路径，均系存量通用示例）。
8. smoke 隔离：`tools/smoke_test/isolation.py` + `harness._run_one` 按场景进程隔离（`--jobs` 走 ProcessPoolExecutor），Path.home/USERPROFILE/HOME 三件套有 try/finally 恢复，工作区外 scratch home，符合 conftest `isolated_home` 纪律。

## 五、Overall 结论

**REQUEST_CHANGES**

- 合并硬门槛（pyright 0 / pytest 全绿 / 覆盖率 92.73% / 架构守卫 49 条）在工作区状态全部通过，工程实现质量整体扎实（分层、数据安全、测试判死能力、文档同步均达标）；
- 但 B1（AC1/AC2/AC3 显式 target 优先级缺失，实证复现）属需求级违约，必须修复并补用例后方可合入；
- M1（wave-2 未提交、HEAD 序列自破）要求提交序列先闭合；
- M2（loadsession 失败破坏当前会话）按 overview R6 语义修复；
- minor 六项可随修复波顺手处理，不阻塞。

## 六、冒烟结果回填

- `python -m tools.smoke_test run --jobs 4`（前台复跑）：129/129 场景全部通过、1579/1579 检查（100%）、总耗时 90.04s、退出码 0——与 overview.md 十节 wave-2 记录口径一致。
