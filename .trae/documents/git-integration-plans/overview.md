# git-integration 总纲（issue IKZ3YP：状态栏分支/脏状态、gutter 变更标记、资源树着色）

- 需求唯一规范来源：[issue-IKZ3YP.md](issue-IKZ3YP.md)（Gitee issue IKZ3YP 逐字整理）
- 基线：worktree `yate-git-integration`，分支 `feature/enh-git-integration`，起点 master@75602523
- 本任务按 `plan-before-execute.md` §一 判据为**大任务**（跨 L0/L1/L2/L3/L4、≥3 文件、底层多处修改），
  按 `doc-conventions.md` §一 拆分为 5 个子计划 + 本总纲。

## 一、目标与非目标

### 目标（P0，issue §二）

1. 新增 L0 叶子服务 `yate/services/git.py`：解析 `git status --porcelain=v2`（含 `?`/`1`/`2`/`u`
   四类记录与 `--branch` 头）与 `git diff HEAD --unified=0` 的 hunk 信息；runner 与工作区路径
   构造器注入；模块级零 I/O；UI-free。
2. 状态栏 git 段：`BRANCH 分支名` + clean/dirty 点（非仓库 / 关闭时不显示）。
3. 当前 buffer gutter 行级变更标记（新增/修改/删除），与 LSP 诊断同格时**诊断优先、不叠格**。
4. explorer 与 file manager 资源树按 git 状态着色（增/改/删/未跟踪/冲突），主题切换后随
   `theme.subscribe` 重绘仍正确。
5. 轮询生命周期由 L3 驱动（`GitFlows` + `Editor.on_mount` 的 `set_interval`，参照
   `IdleTracker` 在 app.py:214 的接线模式），频率有上限、在途去重、卸载即停。
6. yaterc 选项 `git_enable` / `git_poll_interval`（OPTION_SPECS 单一来源 + 双语同步）。
7. 优雅降级：非 git 目录 / git 缺失 / detached HEAD / 空格与非 ASCII 路径不崩溃不误报。
8. 文档：`yate/docs/git.{en,zh}.md`（新增）、`yate/resources/manual.{en,zh}.md`（更新）。

### 非目标（issue §四/§五）

- 不做 git 写操作（add/commit/checkout/stash）、不改 buffer、不自动提交；
- P1 `:git` 命令浮层、P2 lazygit 悬浮终端、P3 blame 均不在本期；
- 不改动 `workspace_ignores.py` 的 `.git` 隐藏策略与 LSP 根标记逻辑；
- 不保证 submodules / worktrees / bare repo / 超大仓库的全量精确性（以降级为主）；
- 不新增 `Protocol` / `TYPE_CHECKING` / `Any` / `# type: ignore`；不新增主题 token
  （复用 green/yellow/red/orange/accent2/fg_dim）。

## 二、调研事实清单（文件:行号，master@75602523 实测）

| 事实 | 位置 |
|---|---|
| L0 纯数据服务注入范例（clock 注入、无 I/O） | yate/services/idle_tracker.py:16-40 |
| L0 回调别名用 PEP 695 `type` 语句范例 | yate/services/events.py:35-39 |
| subprocess 执行先例（timeout、tree kill、ShellResult） | yate/services/shell.py:68-164 |
| services 包"不 re-export"声明 | yate/services/__init__.py:17-22 |
| Workspace.root 为 resolve() 后路径；set_root/open_target 换根 | yate/services/workspace.py:115-152 |
| `.git` 在 IGNORED_NAMES（树中无 .git 行，着色不受影响） | yate/services/workspace_ignores.py:35-48 |
| IdleTracker 轮询接线：`set_interval(1.0, poll_idle)` + 守卫式 poll | yate/app.py:155, 214, 274-301 |
| Editor 类属性注解区 / 组装顺序 / make_view / on_mount / on_unmount | yate/editor.py:112-155, 199-204, 305-317, 357-397, 399-418 |
| Editor 是唯一 L3 App 句柄持有者（refresh_ui / set_interval 可用） | yate/editor.py:463-488；architecture-boundaries.md R 能力注入条目 |
| StatusBar 注入式动态段先例（extension_segments / recording_label / 指纹短路） | yate/editor_components/statusbar.py:88-92, 105-107, 184-205, 210-211 |
| StatusBar 主题自持（attach/detach） | yate/editor_components/statusbar.py:117-124 |
| gutter 宽度 = 数字列 + 3（空格/数字/空格/mark 单格） | yate/editor_components/view.py:493-495, 663-666 |
| gutter 诊断标记块（✖ error / ▲ warning / 空） | yate/editor_components/view.py:640-666 |
| EditorView 构造注入回调先例（ensure_row / wrap_enabled 均 `Callable`，缺省 None 兼容独立构造） | yate/editor_components/view.py:91-128 |
| ExplorerTree `_label` 为 staticmethod，主题色内嵌；`_retheme` 逐节点重贴标签 | yate/editor_components/explorer.py:218-226, 272-296 |
| ExplorerTree 构造注入 open_path/focus_editor 回调 | yate/editor_components/explorer.py:66-84 |
| file manager 行文本 `build_row_text`（accent/icon_palette 入参，纯函数） | yate/editor_components/file_manager/model.py:177-218 |
| `FileManagerScreen._rebuild_rows` 调 `build_row_text` | yate/editor_components/file_manager/screen.py:409-431 |
| FileManagerScreen 由 FileManagerFlows `_build_screen` 构造（注入协作者） | yate/flows/file_manager_flows.py:124-143 |
| Theme 冻结 dataclass 含 green/yellow/red/orange/accent2/fg_dim 等 token | yate/editor_components/theme/themes.py:66-121 |
| theme.subscribe/attach/detach 广播机制 | yate/editor_components/theme/__init__.py:137-193 |
| icons.py 已有 BRANCH 字形（U+E0A0）与 orange 调色 | yate/editor_components/icons.py:83, 111, 164 |
| OPTION_SPECS 单一来源（config.py），KNOWN_OPTIONS/SET_OPTION_SPECS 派生 | yate/config.py:357-564 |
| 保存路径发 DOCUMENT_SAVED 并 refresh_tree | yate/flows/document_flows.py:402-436 |
| 同步阻塞函数进 worker 的先例：async worker + `asyncio.to_thread` | yate/flows/chunked_flows.py:149-158 |
| 层秩表（services/* 默认 L0；flows/ L3；editor_components/ L2） | tests/test_architecture.py:142-162 |
| UI_FREE_PACKAGES 含 `services`（git.py 自动受 R4 守卫） | tests/test_architecture.py:178-184 |
| SIZE_EXEMPT_FILES（7 项）/ SIZE_EXEMPT_LINE_COUNTS（view.py 891、editor.py 881、file_manager/screen.py 1017） | tests/test_architecture.py:397-419 |
| UPWARD_EDGES_FROZEN 为空集（不得新增向上边） | tests/test_architecture.py:169 |
| 架构守卫现 49 条；#42 选项单一来源、#46 行数三方一致 | architecture-boundaries.md §六 |

### 与 issue 描述不符的事实（上报）

1. **"删除"状态在树中无行可着色**：porcelain v2 的 `D` 记录对应文件已不在工作区，
   explorer/file manager 列目录时根本不会出现该行。设计改为：删除状态聚合着色到其**父目录行**
   （red + strike 语义由目录聚合承载），文件行着色覆盖 `A/M/R/?/U` 五类。issue §二 P0 的
   "删除条目着色"按此解释落地，不视为缩水。
2. issue §七 称 `view.py:493-495,640-666` 为 gutter 宽度与诊断标记——实测吻合；
   但 mark 单元格只有 1 格（view.py:666 单 Segment），git 标记必须复用该格，印证"不叠格"约束的必要性。
3. issue §二 约束 2 要求"不在 L0 内直接创建 Textual worker"——实测 `run_worker` 对同步函数要求
   `thread=True`（chunked_flows.py:153 注释），故 L3 采用 async worker + `asyncio.to_thread`
   既有先例，L0 只暴露阻塞纯函数。

## 三、总体设计

### 3.1 分层与数据流

```mermaid
flowchart TD
    subgraph L4["L4 外壳（不改动）"]
        APP["app.py"]
    end
    subgraph L3["L3 调度"]
        ED["editor.py（新增 git_flows 属性 + set_interval 接线）"]
        GF["flows/git_flows.py（新增 GitFlows：轮询 tick / 在途去重 / 事件即时刷新）"]
        FMF["flows/file_manager_flows.py（_build_screen 注入 git_kind 回调）"]
        COMPOSE["editor_compose.py（_build_git_flows 工厂 + StatusBar/ExplorerTree 回调接线）"]
    end
    subgraph L2["L2 组件"]
        SB["statusbar.py（git_segment 注入回调 + 主题自持着色）"]
        VIEW["view.py（git_marks 注入回调，gutter 单格诊断优先）"]
        EXP["explorer.py（status_of 注入回调 + refresh_git_colors）"]
        FMS["file_manager/screen.py + model.py（git_style 行着色）"]
    end
    subgraph L0["L0 叶子"]
        GIT["services/git.py（新增：porcelain v2 / diff hunk 解析 + 缓存）"]
        CFG["config.py（OPTION_SPECS 增 git_enable / git_poll_interval）"]
        WS["services/workspace.py（只读复用 root）"]
    end
    ED --> COMPOSE --> SB & EXP & FMS
    ED --> GF
    COMPOSE --> GF
    GF --> GIT
    GF --> CFG
    GIT --> WS
    SB --> GIT
    VIEW --> GIT
    EXP --> GIT
    FMS --> GIT
    FMF --> FMS
```

依赖边全部向下（L2→L0、L3→L0/L2 冻结面、L3→L3 flows 域内），`UPWARD_EDGES_FROZEN` 保持空集；
`services/git.py` 落在 `UI_FREE_PACKAGES=("services",...)` 既有守卫面内（守卫 #8），
不触发新向上连线。git.py 的类型被 L2 组件 import 属 L2→L0 合法边（先例：explorer.py:23
import services.workspace）。

### 3.2 轮询与刷新时序

```mermaid
sequenceDiagram
    participant T as set_interval(editor.py on_mount)
    participant F as GitFlows(L3)
    participant W as async worker(to_thread)
    participant S as GitService(L0)
    participant G as git 子进程
    participant U as StatusBar/EditorView/Explorer/FileManager
    T->>F: poll()
    F->>F: 守卫：git_enable / root 非空 / 无在途
    F->>W: spawn(_refresh_and_apply)
    W->>S: refresh()（线程内，阻塞 subprocess 有 timeout）
    S->>G: git status --porcelain=v2 --branch -z
    G-->>S: 输出（非仓库/失败 → None 降级）
    S-->>W: RepoState | None
    W->>U: 回事件循环：status_bar.refresh_status / view.content_changed / explorer.refresh_git_colors
    Note over F,U: DOCUMENT_SAVED / DOCUMENT_ACTIVATED 事件 → 同一 poll 入口即时刷新
```

### 3.3 关键设计决定

1. **GitService 无状态调度**：只暴露阻塞纯函数（`refresh()` / `line_marks(path)` /
   `kind_for(path)` / `segment()`），内部缓存 RepoState 与 hunk 解析结果；不建线程、不建 timer、
   不 import textual。
2. **runner 注入**：`type GitRunner = Callable[[list[str], Path], tuple[int, str]]`
   （argv + cwd → returncode + stdout）。缺省实现 `run_git` 用 `subprocess.run`
   （capture、utf-8 errors=replace、timeout=5.0，OSError/FileNotFoundError → `(-1, "")`）。
   测试注入 fake runner，全仓单测不依赖真实 git。
3. **porcelain v2 用 `-z`**：NUL 分隔天然兼容空格与非 ASCII 路径；`2`（rename/copy）记录
   的紧随 token 为旧路径，键记旧路径。
4. **行级标记取数**：`git diff HEAD --unified=0 --no-color -- <relpath>`（工作区+索引相对 HEAD，
   与 VS Code gutter 口径一致）。仅对"已跟踪且有状态"的文件计算；未跟踪文件不做行标记
   （树着色已覆盖）。hunk 分类：纯增（y==0）→ added 行集；纯删（b==0）→ deleted 标记在
   相邻行（裁决 1）；两侧均有 → modified 行集。
5. **gutter 单格优先级**：诊断（✖/▲）> git（`┃` 色条：added=green、modified=yellow、
   deleted=orange）；同格绝不叠两个 mark（裁决 2：诊断优先固定，不做可配置）。
6. **状态栏 git 段**：沿用 recording_label 的注入回调先例，`git_segment:
   Callable[[], GitSegment | None] | None`；GitSegment 为 services/git.py 的 frozen dataclass
   （label + dirty），非仓库/禁用/未刷新 → None 整段隐藏；纳入指纹短路元组。
7. **树着色映射**（复用既有 token，零新增）：added=`green`、modified=`yellow`、
   renamed=`yellow`、untracked=`orange`、unmerged=`bold red`、deleted（目录聚合）=`red strike`；
   目录取子项"最重"状态。主题切换经 `_retheme`/`_rebuild_rows` 既有重绘路径自动跟随（R13）。
8. **选项**（裁决 3）：`git_enable`（bool，默认 True——非 git 目录轮询即失败降级，零感知）
   与 `git_poll_interval`（int，默认 3 秒，domain (1, 300)，上限即频率上限）。
9. **着色范围**（裁决 4）：explorer 与 file manager 的**文件行与目录行**（目录聚合）；
   file manager 的盘符行/工作区外路径不着色（`kind_for` 返回 None 自然不命中）。

## 三.5、批准记录

- 2026-11-30：用户以「无人值守，所有问题无须过问」下达本任务（见会话指令），
  `plan-before-execute.md` §二.3 与 `task-orchestration.md` §二.3 所需的用户批准
  由该显式预授权覆盖；issue §六 4 个待确认点的裁决见 §五，无人值守下由方案直接定案。
  批准状态：**已批准（预授权）**，进入【执行】。

## 四、子计划索引与执行波次

| 子计划 | 主题 | wave | 独占文件（源码/测试/文档） |
|---|---|---|---|
| [git-integration-service-plan-a.md](git-integration-service-plan-a.md) | L0 `services/git.py` 服务与解析 | wave-1 | yate/services/git.py（新）、yate/services/__init__.py（docstring）、tests/test_git_service.py（新） |
| [git-integration-config-plan-b.md](git-integration-config-plan-b.md) | yaterc 选项（单一来源 + 双语） | wave-1 | yate/config.py、yate/yaterc.example、yate/docs/yaterc.en.md、yate/docs/yaterc.zh.md、tests/test_git_config.py（新） |
| [git-integration-components-plan-c.md](git-integration-components-plan-c.md) | L2 四组件着色/标记（回调注入端点） | wave-2 | yate/editor_components/statusbar.py、view.py、explorer.py、file_manager/model.py、file_manager/screen.py、tests/test_git_statusbar.py（新）、tests/test_git_gutter.py（新）、tests/test_git_explorer.py（新）、tests/test_git_file_manager.py（新）、tests/test_architecture.py（view.py/screen.py 行数）、.trae/rules/architecture-boundaries.md（§三.7 表 view/screen 两行） |
| [git-integration-wiring-plan-d.md](git-integration-wiring-plan-d.md) | L3 GitFlows + 组装接线 + editor.py 体量表同步 | wave-3 | yate/flows/git_flows.py（新）、yate/editor.py、yate/editor_compose.py、yate/flows/file_manager_flows.py、tests/test_git_flows.py（新）、tests/test_architecture.py（editor.py 行数）、.trae/rules/architecture-boundaries.md（§三.7 表 editor.py 行） |
| [git-integration-docs-plan-e.md](git-integration-docs-plan-e.md) | 用户文档双语（git 手册 + manual） | wave-3 | yate/docs/git.en.md（新）、yate/docs/git.zh.md（新）、yate/resources/manual.en.md、yate/resources/manual.zh.md |

**波次表（task-coordinator 调度唯一依据）**：

- wave-1：plan-a ∥ plan-b（文件互不重叠，可并行）
- wave-2：plan-c（依赖 plan-a 的类型与 plan-b 的 config 字段读取方在 plan-d，plan-c 本身只依赖 plan-a）
- wave-3：plan-d ∥ plan-e（plan-e 纯文档，与 plan-d 文件互不重叠）
- 波间串行：上一波全部子计划验收命令退出码 0 才进入下一波。

体量豁免同步责任（守卫 #46 `test_size_exemption_line_counts_match_rule` 三方一致）：
**谁改豁免文件，谁同波回填两处表**——plan-c 改 view.py（891→实测 N1）与
file_manager/screen.py（1017→实测 N2），由其回填 architecture-boundaries.md §三.7 表与
tests/test_architecture.py `SIZE_EXEMPT_LINE_COUNTS` 对应两行；plan-d 改 editor.py
（881→实测 N3），回填同一两处表的 editor.py 行。波次串行（wave-2 → wave-3），两波对
同一文件的先后修改不构成并行冲突。

## 七.5、评审迭代波（2026-12-01，code-review-expert 实测 BLOCKED：1B+3M+7m）

评审报告结论与证据见评审记录；本轮修复以本节为唯一规范来源。涉及文件：
`tests/test_git_gutter.py`、`yate/services/git.py`、`yate/flows/git_flows.py`、
`yate/editor.py`、`yate/commands.py`、`yate/editor_components/statusbar.py`、
`yate/editor_components/view.py`、`tests/test_git_service.py`、`tests/test_git_flows.py`、
本 overview（m6 文案）。执行前先读真实代码定位，不得凭行号盲改。

- **B1（blocker）** `tests/test_git_gutter.py::test_gutter_git_marks_none_keeps_blank_mark`
  断言 `view._git_marks is None`，被 plan-d editor.py:329 注入推翻（-n 1 复现，确定性）。
  改造用例保留语义：(a) 已接线视图：让 provider（`view._git_marks`）返回 None 时
  gutter mark 保持空格——对 `view._git_marks` monkeypatch 或注入返回 None 的函数；
  (b) "未接线零开销"前提改由不传 `git_marks` 构造的对象承载（若全仓无独立构造先例，
  可改为经构造注入 None 的显式断言 + docstring 说明），不再断言 editor 接线后的属性为 None。
- **M1（major）渲染线程同步 spawn git diff**，三改组合：
  1. `git.py line_marks`：`rel not in state.files`（clean）短路返回空 LineMarks（零 subprocess）；
  2. `git.py refresh()`：新解析 state 与旧 state 值相等时**保留 marks 缓存**（不等才清）；
  3. `git_flows.py`：构造新增 `active_path: Callable[[], Path | None]` 注入；
     `_refresh_and_apply` worker 线程内在 refresh 后对 `active_path()` 非 None 的路径
     调 `line_marks` 预热（diff 在 worker 内完成，渲染路径纯缓存读）；compose 接线
     `lambda: ed.session.active_document.path if ... else None`（按 session 真实 API 取当前 doc path，
     None 安全）。新增用例：clean 文件不触发 diff（fake runner argv 断言，与 UNTRACKED 用例对称）。
- **M2（major）`1`/`u` 记录含空格路径截断**：定长字段 maxsplit 切分——`1` 记录
  `token.split(" ", 8)`（path=`parts[8]`，`len(parts)==9` 守卫），`u` 记录
  `token.split(" ", 10)`（path=`parts[10]`，`len(parts)==11`）；`2` 记录维持 NUL 旧路径键。
  补用例：`1` 与 `u` 各一条含空格路径，断言完整键入 files。
- **M3（major）`:set git_enable on` 不武装 timer 且提示语误导**：Editor 新增
  `set_git_enabled(enabled: bool)` 公共方法（置 config + 武装/停 `_git_timer` +
  立即 `git_flows.poll()` 一次 + refresh_ui + explorer refresh_git_colors + message）；
  `commands.py::_apply_git_enable` 收缩为委托该方法（commands.py 当前 799 行，
  收缩后须 ≤800，避免触发 A11）。editor.py 行数变化后**同步两处体量表并复测 #46**。
- **m1** statusbar `git_cells = cell_len(git_plain) + 4` → `+ 3`（渲染 L+3 实算）。
- **m2** branch 头 `token.split(" ", 2)` 取全量分支名（含空格 ref）。
- **m4** view.py gutter：进入行循环前一次性 `clamped = {min(r, last) ...}`（按真实代码结构落位），
  行内 O(1)。
- **m6** overview §3.3 条 3 文案改为"紧随 token 为旧路径，键记旧路径"（本节即修）。
- **m7** test_git_flows.py `test_document_saved_event_triggers_poll` 补
  `harness.spawn.close_all()`（消 RuntimeWarning）。
- **m3 部分**：树着色清理并入 M3 的 `set_git_enabled`（explorer 侧）；file manager
  即时重绘登记为后续小项（issue 未硬性要求）。
- **m5** rename 新路径不着色：登记为已知可视化空白（已批准偏差伴生），后续单独任务。
  **[2026-12-02 已由 plan-h 修复]** 新旧路径同时键入 `state.files`。
- 流程注记：后续任何 plan 的验收命令必须包含全量 `pytest tests/ -q -n auto`。

验收（本轮）：pyright 零诊断；`pytest tests/ -q -n auto` 全绿（含 B1 修复）；
`pytest tests/test_architecture.py -q` 49 passed（含 #46 新行数）；覆盖率 ≥75；
`tools.smoke_test run --jobs 4` 全绿；评审 M1 三项行为各有用例锁定。

### 执行实录（2026-12-01，主代理复核）

全部 9 项修复落地（B1/M1.1/M1.2/M1.3/M2/M3/m1/m2/m4/m6；m7 经核实 plan-d 已含
close_all，条目按现状满足）。实测：editor.py 907→935、view.py 911→916（两处表
同波回填，#46 绿）；commands.py 799→795（A11 不触发）。主代理独立复跑五门禁：
pyright 0 诊断、`pytest -n auto` EXIT=0、架构 49 passed、覆盖率 92.82%、
冒烟 exit 0。

登记待办（非阻塞 minor）：

- App 级测试 teardown 竞态下 in-flight worker 未及启动即被回收，产生非失败级
  RuntimeWarning（`-n auto` 下 11~30 条浮动，pytest 退出码不受影响）；曾尝试
  延迟协程创建（传协程函数而非协程对象）实测泄漏数不变（对象名改为 Textual
  内部 Worker._run），改动无收益已回退为 plan-d 已评审形态。根治需 Textual
  worker 生命周期配合，超出本期范围。
  **[2026-12-01 已由 plan-f 修复，本条作废]** 实测根因是构造期而非 teardown：
  `YateApp(target=<file>)` 同步 emit DOCUMENT_ACTIVATED → poll 在无运行循环时
  spawn → 协程确定性泄漏（191 处构造点）。修复为 `GitFlows.poll()` 前置
  `_mounted()` 守卫（先于 `_in_flight` 置位，顺带修复构造期 spawn 抛错导致的
  `_in_flight` 永久卡死潜在缺陷）。全量 pytest `-n auto`/`-n 1` 两口径
  never-awaited 计数 0。
- m5（rename 新路径不着色，已批准偏差伴生）与 file manager 开启时的 git 色
  即时重绘：后续单独小任务。**[2026-12-02 已由 plan-h 修复]** 两项均已闭合。
- plan-f 评审新增登记（M1，信息级）：smoke 场景存在 1 条已挂载 worker 在 app
  退出前未步进的 never-awaited 告警（基线 stash 对照同为 1 条同对象名，
  非 plan-f 引入、非门禁失败）；彻底清零需 close/unmount 链对已登记 worker
  cancel + await 收尾，与 m5 同列后续小任务。
  **[2026-12-02 已由 plan-g 修复，本条清零]** 实测根因收敛为唯一肇事场景
  `quit_guard_wq` 且必现（`:wq` 同消息批内 spawn→exit，Textual
  `workers.cancel_all()` 在 worker 首步前 cancel，协程永停 CORO_CREATED
  无人 close）。修复：`poll()` 登记 Worker/协程句柄，`GitFlows.close()`
  对未终结 worker `cancel()` + 对 `CORO_CREATED` 协程显式 `close()`
  （实测无需 await）。smoke 全量 never-awaited 1→0（两轮稳定），
  pytest 两口径 0 不回退。详见 git-integration-smoke-plan-g.md。

## 七.7、plan-g 执行实录（2026-12-02，smoke 告警清零波）

- 计划：`git-integration-smoke-plan-g.md`（提交 845c4e01，含复现取证、
  备选否决表与预授权登记；评审后修正 §四 close 幂等表述为 Textual 实测行为）。
- 改动：git_flows.py 169→196（句柄登记 + close 收尾，生产语义零改变）、
  test_git_flows.py 389→537（T1-T5 回归锁 + 加性 harness 扩展，既有 19 用例
  零修改）。
- 评审：APPROVE（无 blocker/major；负向演练独立复现证实判别力；(worker,coro)
  状态组合穷举无误 close 风险）。
- 门禁三方实测：pyright 0、pytest 两口径全绿 never-awaited=0、架构 49、
  覆盖率 92.83-92.88%、smoke 129/129 never-awaited=0×2。
- 本任务当时遗留待办仅剩：m5（rename 新路径不着色）与 file manager 开启时的
  git 色即时重绘；**[2026-12-02 已由 plan-h 修复并闭合]**，详见 §七.8。

## 七.6、plan-f 执行实录（2026-12-01，PR 评审两项 MINOR 闭环修复）

- 计划：`git-integration-minor-fixes-plan-f.md`（提交 e3637535，含实测复现证据、
  备选否决表与无人值守裁决）。
- MINOR-1：`RepoState` 新增 frozen 字段 `dir_kinds`（`_parse_status` 唯一构造点
  经 `_build_dir_index` 传入），`kind_for` 目录查询 O(n)→O(1)；评审逐分支证明
  与旧扫描双射等价（exact 优先、`? dir/` 折叠、段边界防 `dirx` 误配）。
- MINOR-2：`poll()` 前置 `_mounted()` 守卫（见上条作废注记）。
- 测试：test_git_service +5（含 _NoScanDict 反扫描锁定、索引==扫描逐键对照）、
  test_git_flows +3（含 App 构造零泄漏回归锁，monkeypatch 旧 poll 证明非假阳性）；
  既有 42 个 git 用例零修改。
- 门禁（执行者 + 评审者 + 主代理三方实测一致）：pyright 0 诊断、全量 pytest
  两口径 never-awaited 计数 0、架构 49 passed、覆盖率 92.8%、smoke 129/129。
- 评审结论 APPROVE（无 blocker/major）；行数 git.py 410→431、git_flows.py
  164→169，均 <800 不触豁免表。

## 五、issue §六 待确认点裁决（无人值守）

| # | 问题 | 裁决 | 理由 | 对应用例 |
|---|---|---|---|---|
| 1 | 删除行标记位置 | 标在 hunk **相邻行**：删除点后的第一行（`@@ +a,0` → 0-based 行 a，越界钳到末行；文件头删除标第 0 行） | 删除行已不在 buffer，唯一稳定锚点是其后继行；钳位避免空 buffer 崩溃 | test_git_service：`test_line_marks_pure_deletion_hunk_marks_adjacent_row`、`test_line_marks_deletion_at_eof_clamps_to_last_row`；test_git_gutter：`test_gutter_deleted_mark_on_adjacent_row` |
| 2 | git/诊断优先级与字形可配置性 | 诊断优先**固定**，字形**不可配置**（P0） | 单格双 mark 无共存空间，诊断信息量更高；可配置属假设性需求，违反"不为假设预造抽象"（architecture-boundaries §三） | test_git_gutter：`test_gutter_diagnostic_wins_over_git_mark`、`test_gutter_no_double_mark` |
| 3 | yaterc 选项 | 暴露 `git_enable`（bool，默认 True）与 `git_poll_interval`（int，默认 3，1..300），入 OPTION_SPECS 单一来源 | 默认开启对非 git 用户零感知（轮询静默降级）；间隔上限即"频率有上限"硬约束；命名沿用 snake_case 既有风格 | test_git_config 全部用例 + 守卫 #42 回归 |
| 4 | 树着色范围 | 文件行 + 目录行（聚合），盘符行不着色 | 删除/重命名发生在目录内时父目录行是唯一可见载体（见"不符事实"1）；盘符无仓库语义 | test_git_explorer：`test_explorer_dir_row_aggregates_child_status`；test_git_file_manager：`test_file_manager_drive_rows_never_colored` |

## 六、风险清单（全局）与回滚

| 风险 | 缓解 | 回滚 |
|---|---|---|
| 大仓库 `git status` 慢，worker 在途堆积 | 在途去重（poll 直接跳过）+ subprocess timeout 5s + 间隔下限 1s | `git_enable=false` 即时停用（行为回滚） |
| porcelain v2 字段随 git 版本漂移 | 解析全按"未知记录跳过"降级；测试锁定 1/2/u/? 四类 | 同上 |
| view.py 渲染热路径引入开销 | git mark 仅在诊断 mark 为空且回调非 None 时查 dict（O(1)）；缺省 None 零开销 | 注入端点缺省 None，未接线即原行为 |
| 豁免行数表三方不一致阻塞合并 | plan-d 统一实测回填两处 + 守卫 #46 验证 | 数值改动可独立 revert |
| 双语手册/选项文档漏同步 | plan-b/plan-e 各自验收含 test_mdlint / test_manual 回归 | 文档改动独立 revert |
| 主题 token 误新增破坏冻结 dataclass | 设计零新 token（§3.3 条 7）；plan-c 验收含 test_theme_palettes 回归 | revert plan-c |

全局回滚路径：各子计划独立 commit（前缀 `enh(git-integration)`），按 plan-d → plan-c → plan-a/b →
plan-e 逆序 revert；无 schema/持久化状态，revert 即净。

## 七、门禁口径（所有子计划共用）

解释器一律 `.venv\Scripts\python.exe`（worktree 内）：

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/   # 零诊断
.venv\Scripts\python.exe -m pytest tests/ -q -n auto            # 全绿
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q  # 49 passed（本任务不新增守卫，见 plan-d §测试）
.venv\Scripts\python.exe -m pytest --cov=yate --cov-fail-under=75 -q -n auto
.venv\Scripts\python.exe -m tools.smoke_test                    # 冒烟全绿
```

## 七.8、plan-h 执行实录（2026-12-02，独立复查修复波）

> **勘误（2026-12-03 pr-review）**：本节关于 `u` 记录「4 hash / `fields[11]`」的
> MAJOR 结论与相应修复是**错误的**：真实 git 输出为 4 mode + 3 hash，路径在
> `parts[10]`（`maxsplit=10`）。错误源于当时探针用 `split(" ")` 统计含空格路径
> `a b.txt` 得到 12 段，误把路径的两个空格分词当成额外 hash 字段。正确回退见
> §七.9；rename 双路径与 file manager 重绘两项修复不受影响。

- 计划：`git-integration-review-fix-plan-h.md`。评审子代理零产出（工具 `code=10003`），
  按 task-orchestration §三由主代理兜底复查；用户明确「进入无人值守，继续执行」，按
  显式预授权推进，无逐项等待。
- 发现（当时记录，`u` 项已被上方勘误推翻）：1 major / 2 minor。MAJOR：曾误判
  `u` 记录含 4 个 hash、路径在 `fields[11]`；MINOR：rename 只键旧路径（m5）、
  git 快照变化未重绘已打开的 file manager。
- 修复（`u` 部分已由 §七.9 回退，其余保留）：`services/git.py` 曾改 `u` 解析为
  `maxsplit=11`/`parts[11]`；并让 rename 新旧路径同时入表；`FileManagerScreen.refresh_git_colors()` + `FileManagerFlows` 委托 +
  `GitFlows` 新增可选 `refresh_file_manager` 回调，`editor_compose.py` 接线；
  测试夹具与用例、issue 文案口径核对（仓库文件无需修改）、豁免行数表两处同步。
- 提交序列：`24f29554`（方案）→ `ec4e891c`（h1 解析）→ `d848490f`（h2 重绘接线）→
  `0dc716c1`（评审 minor 闭合）→ 本文件所在提交（结果回填）。临时取证探针
  `_probe_v2_format.py` 未跟踪，已清理。
- 评审：APPROVE，0 blocker / 0 major / 3 minor。minor 为 `RepoState.files` 字段注释
  未同步 rename 双路径、本实录口径不一致、file manager 重绘测试判别力不足；三项均已
  在 `0dc716c1` 闭合（测试改为可变 kind 验证颜色变化并保持 filter/cache/光标参数）。
  评审 skill 运行时不可用，按角色剧本回退。
- 门禁实测（主代理亲自执行）：pyright `0 errors, 0 warnings, 0 informations`；
  `pytest tests/ -q -n auto` exit 0、`never awaited=0`；架构 49 passed；覆盖率
  TOTAL 22639 语句 / 1257 miss / 706 分支 miss、**92.88%**（4259 passed, 10 skipped，
  147.46s）；冒烟 129/129 场景、1579/1579 checks、83.57s、`never awaited=0`；
  `tools.changelog check` exit 0（Unreleased 滞后属允许）。

## 七.9、pr-review 修复波（2026-12-03）

- 评审：`.trae/reviews/2026-12-03-pr-review-enh-git-integration.md`，结论
  REQUEST_CHANGES（0 blocker / 2 major）；方案
  `.trae/documents/git-integration-pr-review-fixes-plan.md` 经用户同日批准后执行。
- 修复：wave-1 `fe38d393` 回退 `u` 记录为真实 git 的 4 mode + 3 hash /
  `parts[10]`（`maxsplit=10`）；wave-2 `fa5718e1` 新增
  `GitService.invalidate()` 与 `GitFlows._force_repaint`，保存/切换 buffer 时失效
  marks 并强制重绘一次；wave-3 `ba28191a` 归档评审记录并给 §七.8 / plan-h 加勘误。
- 复审：对 `a66db98f..HEAD` 再按评审剧本复查，结论 **APPROVE**，0 blocker /
  0 major / 1 minor（本节补齐后闭合）。两处 major 的真实 git 探针复验结果：
  冲突路径入 `files` 且 kind=UNMERGED；同 state + 变化 diff 下二次
  `line_marks` 返回 `{0,1,2}` 而非旧 `{0}`。
- 复审 minor（§七.9 悬空引用）已由本节补齐闭合。
- 覆盖率门禁额外暴露并修复一个延迟回调缺陷：`FileManagerScreen._restore_index`
  在屏幕卸载后仍 `query_one("#file-manager-list")` 抛 `NoMatches`，提交 `9188d54c`
  加 `is_mounted` 守卫并补回归用例；因文件行数变化，规则表与
  `SIZE_EXEMPT_LINE_COUNTS` 同步为 1047。该缺陷由此前新增的 git 重绘回调
  增加延迟恢复触发面而暴露，属真实问题，非偶发。
- 门禁实测（主代理亲自执行，修复后）：pyright `0 errors, 0 warnings,
  0 informations`；`pytest tests/ -q -n auto`（独立 basetemp）exit 0，
  `never awaited=0`；架构 49 passed；覆盖率 TOTAL 22659 语句 / 1272 miss /
  708 分支 miss，**92.81%**（4263 passed, 10 skipped, 169.03s）；冒烟
  129/129 场景、1579/1579 checks、87.32s、`never awaited=0`；
  `tools.changelog check` exit 0（Unreleased 滞后属允许）。
