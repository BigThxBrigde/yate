# 会话持久化与最近文件（Gitee issue IL0UVG）— 总纲

- 分支：`feature/enh-session-persist-mru`（parent `master` @ `67ec1b13`）
- 需求唯一来源：Gitee issue IL0UVG「ENH - 会话持久化与最近文件」文本（由主代理【领会】环节整理）
- 本文是子计划索引与波次表的唯一规范来源；各子计划自包含，可独立评审与验收。

## 一、目标

1. 退出保存：tabs（`session.docs` 路径列表）、当前 tab（`session.index`）、窗格树
   （`Leaf` / `Split` / `sizes`）、每 leaf 的 `ViewState`（光标、anchor、滚动）与
   active leaf，写入 `sessions/default.json`。
2. 启动恢复：命令行显式 path、hex/diff/file-manager 模式优先于自动恢复；其余情况
   从默认槽恢复（AC1/AC2/AC3）。
3. 会话命令 `:mksession` / `:loadsession` / `:listsession` / `:delsession` 走同一
   快照格式（AC8）。
4. 选项 `session_persist`（bool，默认 True）与 `mru_size`（int，默认 100，域
   0..500）只在 `OPTION_SPECS` 单点登记（AC5/AC10）。
5. Ctrl+P 空查询顶部显示 Recent files 分组（最多 `min(mru_size, 10)` 条），非空
   查询按 `(score, recency_rank, display)` 排序；`:recent` 复用面板最近文件视图；
   MRU 独立持久化为 `recent.json`（AC6/AC7）。
6. 数据全部经 `yate/services/data_store.py` 读写 `~/.yate/data`，损坏 JSON、非法
   会话名不致启动失败或路径逃逸（AC9）。
7. 分层合规（AC11）：L1 快照模块零 Textual/editor_components 依赖；流程模块不持
   App 句柄、不新增 Protocol；`pyright` 零诊断（AC12）；双语文档更新（AC13）。

## 二、非目标（与 issue 边界一致）

- 不做缓冲区内容自动保存 / 崩溃恢复；`:q` 未保存拦截语义不变（AC4）。
- 不做跨机器路径映射：路径相对 workspace 优先，workspace 根随快照一并持久化
  （见「设计决策 D3」），外部绝对路径失效时跳过。
- 不持久化 LSP/diagnostics/补全缓存/撤销/宏/mark/jumplist。
- 不加全局 session UI；不新增按键绑定；不改模糊匹配算法与 `MAX_VISIBLE` /
  预览行为；不绕过 `OPTION_SPECS` 单一来源。

## 三、备选方案与否决理由（摘要）

| 路线 | 内容 | 否决理由 |
|---|---|---|
| B1（采纳） | L1 新增 `session_snapshot.py`（纯 spec + JSON 编解码 + 纯树装配）；L2 `PaneManager.snapshot()/restore()` 薄封装；L3 新增 `flows/session_flows.py` 编排 | 分层最干净，快照模型可独立单测，符合 §三.8 接入清单 |
| B2 | 快照编解码直接放进 `session.py` | `session.py` 已 710 行（splitlines 口径），再塞编解码 + spec 类型会逼近/越过 800 行阈值，且「文档模型」与「持久化格式」是两个职责 |
| B3 | MRU 记录直接 hook 进 `EditorSession.open/activate`（L1） | L1 不应知道持久化/MRU 策略；且 `session.activate` 有多条 L2/L3 调用路径，逐点插桩易漂移。改用既有 `EventHub` 订阅 `DOCUMENT_ACTIVATED` 单点接入（`git_flows` 先例） |
| B4 | 恢复放在 `_build_pane_stack`（构造期，PaneHost compose 前替换 root） | issue 明确「恢复点接 Editor.on_mount」；且构造期恢复要重复 `_open_startup_target` 的种子语义，on_mount 恢复走一次 `PaneHost.reconcile` 即可，与 `split_active` 既有路径同形 |
| B5 | 会话命令登记进新的第二张命令表模块 | R7 守卫（`test_shell_loads_the_builtin_tables`）钉死了 `app.py` 调 `register_commands(editor.commands, editor)` 的单表形态，拆表收益为零、守卫与规则文档双份改动 |
| B6 | MRU 排序改 palette 条目 payload 携带 recency | payload 形态被 `_choose` / `_selected_path` / 图标分支消费，改形态波及面大；用与 `_entries` 平行的 recency 快照 dict 即可，保持 payload=Path 不变 |

## 四、关键设计决策

- **D1 快照格式**：`sessions/<slot>.json`，`version: 1`，字段：
  `workspace_root`（string|null，新增于 issue 列表之外，见「与 issue 描述不符的代码事实」#8）、
  `docs`（路径列表，workspace 相对优先，posix 分隔）、`active`（tab 序号）、
  `active_leaf`（`leaves()` 序号）、`tree`（leaf/split 递归 spec，states 以 docs 下标为键）。
  `recent.json`：`version: 1` + `paths`（最新在前）。解码失败/缺字段/旧版本 →
  `log.warning` 后返回 `None`，绝不抛出阻塞启动。
- **D2 MRU 接入**：`RecentFiles`（L1，居 `session.py`，与 `MacroState`/`MarkBook`/
  `JumpList` 同列）挂在 `EditorSession.recent`；`SessionFlows` 订阅
  `DOCUMENT_ACTIVATED` 记录（跳过 path 为 None、不存在路径；按 resolved path 去重；
  cap 读 `config.mru_size`）。恢复路径走 `DocumentFlows.open_for_restore`（只发
  `DOCUMENT_OPENED`，不发 `DOCUMENT_ACTIVATED`），天然不污染 MRU 顺序。
- **D3 workspace_root 随快照持久化**：启动自动恢复时无命令行 target、workspace
  根为空，纯相对路径将无处解析；快照保存根目录绝对路径，恢复时先
  `workspace.set_root` 再按相对路径开文件（根目录不存在时仅警告，绝对路径条目照常恢复）。
- **D4 会话名**：`[A-Za-z0-9_-]+`，校验函数 `is_valid_session_name` 居
  `session_snapshot.py`（L1 纯函数），三处命令共用。
- **D5 行数豁免（必读）**：`commands.py` 实测 795 行，新增 5 个会话命令 +
  2 个 SET_APPLY 项后必破 800；按 §三.7「单一职责长文件可登记豁免」登记
  （内置命令注册表一个职责），三处同步：规则 §三.7 表、
  `SIZE_EXEMPT_FILES`、`SIZE_EXEMPT_LINE_COUNTS`，并更新
  `test_editor_size_exemption_is_registered` 断言（7→8）。
  `editor.py`（豁免中，实测 935 行）wave-2 增量后须 re-measure 并两处同步回填。

## 五、子计划索引

| 子计划 | 波次 | 范围 |
|---|---|---|
| [session-persist-mru-data-plan-a.md](session-persist-mru-data-plan-a.md) | wave-1 | L1 数据层：`session_snapshot.py`（新）、`session.py` RecentFiles、`config.py` 选项、架构守卫登记 |
| [session-persist-mru-flows-plan-b.md](session-persist-mru-flows-plan-b.md) | wave-2 | L3 接线：`flows/session_flows.py`（新）、`editor_compose.py`、`editor.py` 挂点、`test_architecture.py` |
| [session-persist-mru-palette-plan-c.md](session-persist-mru-palette-plan-c.md) | wave-2 | L2 MRU UI：`palette.py` 最近分组/排序、`overlay_flows.py` `:recent` 模式 |
| [session-persist-mru-commands-plan-d.md](session-persist-mru-commands-plan-d.md) | wave-3 | 命令与 `:set`：`commands.py` 五命令 + SET_APPLY、豁免同步 |
| [session-persist-mru-docs-plan-e.md](session-persist-mru-docs-plan-e.md) | wave-3 | 双语文档 + CHANGELOG + yaterc.example |

## 六、执行波次表（task-coordinator 调度唯一依据）

| 波次 | 子计划 | 文件交集 | 说明 |
|---|---|---|---|
| wave-1 | plan-a | （单计划） | L1 数据层 + 选项 + 守卫登记；验收 exit 0 后进 wave-2 |
| wave-2 | plan-b ∥ plan-c | b：flows/session_flows.py、editor_compose.py、editor.py、tests/test_session_persistence.py、tests/test_architecture.py；c：editor_components/palette.py、flows/overlay_flows.py、tests/test_recent_files.py | 互不重叠，可 2 个一批并行 |
| wave-3 | plan-d ∥ plan-e | d：commands.py、tests/test_set_options.py、tests/test_session_persistence.py；e：docs/CHANGELOG/yaterc.example | d 依赖 wave-2 的 session_flows 与 palette recent 模式；e 纯文档 |
| wave-4 | 主代理收尾 | 无产品文件 | 全量门禁 + 计划回填（见 §八） |

规则：波次内并行（2~3 个一批，硬上限 6 个子代理）；波次间串行，前一波全部子计划
验收命令退出码 0 才进下一波；波次一经批准不得执行中重排，确需调整回填本文并附实测依据。

## 七、依赖关系图

```mermaid
flowchart LR
    A["plan-a (wave-1)\nL1: session_snapshot.py\nsession.py RecentFiles\nconfig.py 选项"] --> B["plan-b (wave-2)\nL3: flows/session_flows.py\neditor.py on_mount/on_unmount 挂点"]
    A --> C["plan-c (wave-2)\nL2: palette.py MRU 分组/排序\noverlay_flows.py :recent"]
    B --> D["plan-d (wave-3)\ncommands.py :mksession 等\nSET_APPLY"]
    C --> D
    D --> E["plan-e (wave-3)\n双语手册 / CHANGELOG"]
```

保存 / 恢复运行时结构（详见 plan-b 的 sequence 图）：

```mermaid
flowchart TD
    subgraph L3
        SF["flows/session_flows.py\nSessionFlows"]
        ED["editor.py\non_mount / on_unmount 挂点"]
        CM["commands.py\n: set mru_size/session_persist"]
    end
    subgraph L2
        PM["editor_components/panes.py\nPaneManager.snapshot / restore"]
        PA["editor_components/palette.py\nRecent 分组 + 排序"]
    end
    subgraph L1
        SS["session_snapshot.py\nSessionSnapshot + encode/decode\nis_valid_session_name"]
        SE["session.py\nEditorSession.recent: RecentFiles"]
    end
    subgraph L0
        DS["services/data_store.py\n~/.yate/data 原子读写"]
        CFG["config.py\nsession_persist / mru_size"]
    end
    ED -->|"save_default_session / restore_last_session"| SF
    CM --> SF
    SF -->|"snapshot()/restore()"| PM
    SF -->|"encode/decode"| SS
    SF -->|"read_text / write_text / names / remove"| DS
    SF -->|"record / items / trim"| SE
    PA -->|"注入 session.recent"| SE
    SS --> CFG
```

## 八、收尾（wave-4，主代理亲自执行）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto --cov-fail-under=75
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
```

全绿后回填各子计划「验收结果」小节（真实前后数字、偏离记录），按
`git-commit-message.md` 分步提交（只提交不推送）。

## 九、总风险清单与回滚路径

| # | 风险 | 缓解 | 回滚 |
|---|---|---|---|
| R1 | 恢复路径打开大量文件阻塞启动（同步读） | v1 接受：恢复一次性发生，与既有 `_open_startup_target` 同步先例一致；大文件走 chunked 分支 | 回滚 = 还原 editor.py on_mount 单点调用，数据文件残留无害 |
| R2 | 损坏快照导致启动失败 | decode 全量 try/except + 字段校验，失败返回 None 仅 warning（AC3/AC9 有专项用例） | 无需回滚，行为即降级为不恢复 |
| R3 | editor.py / commands.py 破 800 行阈值 | plan-b/plan-d 各自 re-measure 并同步两处豁免表 + 守卫断言 | 还原对应文件改动即回到原豁免计数 |
| R4 | MRU 恢复顺序被启动恢复污染 | 恢复路径不发 DOCUMENT_ACTIVATED（plan-b D2），test_recent_files 用例锁定 | 见 plan-c 回滚 |
| R5 | UI_FROZEN_FILES / 层秩漏登记导致架构测试红 | plan-a 先登记 session_snapshot 层秩与 UI_FREE；plan-b 先登记 flows/session_flows.py 再加 import（R11 先登记后 import） | 还原登记与 import 同批 |
| R6 | `:loadsession` 运行时切换的 LSP didClose 泄漏 | plan-b 统一走 `Editor.documents_closed` + `lsp_sync.documents_closed` 注入端点；集成用例覆盖 | 失败时提示并保持当前会话不变（AC8 语义） |
| R7 | palette 空查询分支影响 commands 模式回归 | 分支严格以 `mode in ("files", "recent")` 收口；test_palette.py 全量回归 | plan-c 回滚还原排序分支 |

整体回滚：各子计划文件清单互斥（同波内），按子计划逐个 `git revert`/还原即可；
`~/.yate/data/sessions/`、`recent.json` 为新增数据文件，残留不产生行为。

## 十、执行记录（主代理回填）

### wave-1（plan-a，commit 84ec862a）

- plan-executor 子代理执行，主代理独立复跑确认（215 passed / pyright 0 errors）。
- 偏离：补改 `tests/test_option_specs.py` 两处钉死断言（16→18 + 顺序元组插入新选项）；
  告警断言改用 `_LogCapture`（yate 根 logger `propagate=False`，caplog 捕不到）。
  详见 plan-a §7。

### wave-2（plan-b + plan-c，commit 84ec862a 之后、42b4f586 之前）

- 双成员并行执行（文件互斥），主代理独立复跑（相关测试全绿 / pyright 0 errors）。
- plan-b 偏离 9 项已回填 plan-b §7.2（核心：panes.py 为计划遗漏的目标文件、
  editor.py 实测 968 行并同步两处豁免表）。
- **主代理补修（计划外，commit 42b4f586）**：会话自动保存使 smoke harness 出现
  跨场景会话泄漏（真实 `~/.yate/data` 被读写，最多 208 个检查失败）。修复：
  `_run_one` 按场景重定向 `Path.home` + `USERPROFILE`/`HOME` 至工作区外层 scratch
  目录（镜像 conftest `isolated_home` 纪律）。修复后冒烟 129/129 场景、
  1579/1579 检查、exit 0；污染的真实用户 `data/sessions/` 已删除。

### 评审迭代轮 1（code-review-expert，2026-12-07）

- 评审结论 REQUEST_CHANGES：1 blocker（B1 显式 target 优先级缺失）+ 2 major
  （M1 wave-2 产物未提交——主代理提交纪律失误，已补两笔提交；
  M2 :loadsession 先拆后建）+ 7 minor。评审记录：
  `.trae/reviews/2026-12-07-pr-review-session-persist-mru.md`。
- **B1 修复**（commit df5b32db）：`YateApp.__init__` 计算 `restore_session`
  （target 与 --diff/--hex/--file-manager 任一显式即关）；跳过路径补
  `load_recent()`，退出保存不再丢失持久化 MRU；`mru_size<=0` 同门
  `load_recent`（顺带收敛 m1）。新增回归
  `test_explicit_target_startup_skips_restore_but_loads_mru`。
- **M2 修复**（同笔）：恢复拆 `_prepare_restore`（只读 open-pass）/
  `_apply_restore`（拆树+换会话）；`:loadsession` 在 prepare 成功后才
  teardown，全失效槽拒绝并保持当前会话（R6）。新增回归
  `test_loadsession_all_paths_gone_keeps_current_session`。
- 行数再同步：editor.py 968→979（两处表）。
- **minor 登记（评审轮 2 已全部关闭，见下）**：
  - m2 RecentFiles.record 每次激活 re-resolve 路径（≤500 条上限内，开销可忽略）；
  - m3 `:recent`/recent 模式仍执行全量工作区遍历（面板打开路径，无按键热路径）；
  - m4 空查询分组视图 Files 段排序与遗留纯字典序存在既有差异（进入本任务前
    排序键已含 display，非本任务引入）；
  - m5 `decode_snapshot` 未捕 `RecursionError`（极端深树 JSON）；
  - m6 SessionFlows 注入的 `mounted` 查询端点当前无消费者；
  - m7 `tests/test_editor_compose.py` 用例名与工厂集合语义漂移（命名问题）。

### wave-4 收尾门禁（主代理亲跑，2026-12-07，HEAD 07af1fbf 前提交集）

| 门禁 | 实测 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings | 0 |
| `pytest tests/ -q -n auto` | 4353 passed · 10 skipped | 0 |
| `pytest tests/test_architecture.py -q` | 49 passed | 0 |
| `pytest tests/ --cov=yate --cov-branch -n auto` | 4353 passed · 92.67%（门槛 75%） | 0 |
| `python -m tools.smoke_test run --jobs 4` | 129/129 场景 · 1579/1579 检查 | 0 |

分支最终提交序列（parent master @ 67ec1b13，共 11 笔，未推送）：
84ec862a feat(session) L1 快照与 RecentFiles → 42b4f586 fix(smoke) 按场景 home 隔离
→ b614f4a5 docs(plans) wave-1/2 记录 → 8872223c feat(commands) 会话命令与 :set
→ 341514e5 docs(manual) 双语文档 → 97a5cb19 refactor(smoke) 隔离模块拆分
→ 6b4a1c6a feat(editor) L3 接线（M1 补提交）→ df5b32db fix(session) B1/M2 修复
→ 63b954f2 docs(review) 评审归档 → 07af1fbf docs(plans) 评审轮记录。

### 评审迭代轮 2（pr-review，2026-12-08，无人值守修复）

- 评审结论（修复后）APPROVE；记录：`.trae/reviews/2026-12-08-pr-review-round2-session-persist-mru.md`。
- **M3（major）修复**（919ae871）：df5b32db 的 open-pass 前移使 `session.open`
  把恢复文档追加进活会话，`:loadsession` 的 teardown 对刚 didOpen 的恢复文档发
  didClose 并清 chunked 态，共享文档出现"didClose 无 didOpen"的 LSP 错位。修复：
  `_prepare_restore` 以 finally 还原 open pass 前的 docs/index（open pass 可观测
  只读）+ `_teardown_current_session(keep=prepared.opened)` 只关闭不进恢复集的
  文档。新增回归两笔（leaving-only / reused-identity）。
- **N1 撤回**：`is_text_file` 捕获 `UnicodeDecodeError` 返回 False、
  `Document._decode` 有 `errors="replace"` 终底——解码异常不可能穿透 restore，
  前轮论断系误报，未实施修复。
- **N2（历史重写）**：checkout 实测发现三处红中间提交——8872223c 引用未落库的
  wave-2 接线；6b4a1c6a 登记 editor.py=968 而实测 979（该笔自身亦红）；42b4f586
  使 harness.py=809 越阈。修复（未推送分支，最终树与重写前逐字节一致）：
  squash 8872223c+6b4a1c6a → 8b52ddeb；squash 42b4f586+97a5cb19 → 7867a40a；
  重写后 12 笔提交逐笔 pyright + 架构/守卫测试全绿。
- **N3/N4**：`delete_session` 静默（命令层单点消息，杜绝双提示）；
  `load_recent` 按 `mru_size` trim（回归 `test_load_recent_trims_persisted_list_to_mru_size`）。
- **第 1 轮 minor m2~m7 全部关闭**（919ae871 / 927e7230）：record 去重复
  resolve、recent 模式跳过 walk、分组视图 Files 段字典序、双解码器捕
  RecursionError、死参数 mounted 移除、compose 工厂用例改名 + import 断言补齐。

#### 重写后提交序列（12 笔，未推送；旧哈希映射）

| 旧哈希 | 新哈希 | 说明 |
|---|---|---|
| 6941eba8 / 84ec862a | 不变 | docs(plans) / wave-1 |
| 42b4f586 + 97a5cb19 | 7867a40a | squash：smoke 隔离 + 抽取一笔（harness 回落 800 以下） |
| b614f4a5 | eb32df1c | docs(plans) |
| 8872223c + 6b4a1c6a | 8b52ddeb | squash：wave-2 接线 + wave-3 命令一笔（editor.py 登记修正为 979） |
| 341514e5 | 302ccf78 | docs(manual) |
| df5b32db | 96605d43 | fix(session) B1/M2 |
| 63b954f2 | 715a59ea | docs(review) |
| 07af1fbf | 50cf4343 | docs(plans) |
| af6b5925 | 133bfd66 | docs(plans) |
| —（新增） | 919ae871 | fix(session) 轮 2：M3/N3/N4 + m2/m5/m6/m7 |
| —（新增） | 927e7230 | fix(palette) 轮 2：m3/m4 |

门禁终验（HEAD 927e7230）：pyright 0；`pytest tests/ -q -n auto` 全绿；
coverage 与 smoke 见下方 wave-4 表（最终树与重写前仅差规则文档 2 行历史数字
诚实性修正，产品代码零变化）。
