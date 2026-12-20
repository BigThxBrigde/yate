# arch-boundary-ledger（架构边界登记簿：取证流水与历史名单）

> 本文件是 [architecture-boundaries.md](../rules/architecture-boundaries.md) 的取证附件：
> 只读历史，不强制加载。规范条款一律以规则正文为准；本文中的数字 / 日期 / 行数均为
> 登记当时的快照，**不再回填维护**。
> 迁移来源：2026-12-18 arch-audit plan-d 规则瘦身（908 行 → <400 行）；
> 各节标题中的"原 :NN-NN"为迁移前规则文件的行号定位。
> 每节末尾为"何时可删"退出条款。

## 1. §一 逐波接入注记（原 :18-69）

L3 调度清单的逐波接入/补登注记（模块名单本身留在规则正文 §一）：

- `editor_compose.py`：2026-11-04 big-module-split-2 wave-1 自 editor.py 迁出，`_LAYER_RANKS` 按 L3 计；
- `editor_dispatch.py`：2026-11-04 big-module-split-2 wave-2 自 editor.py 迁出，`_LAYER_RANKS` 按 L3 计；
- `file_manager_flows.py`：2026-11-02 命名统一波以新名首次补登，修复漏登漂移；
- `macro_flows.py`：2026-11-12 宏录制与回放 wave-3 接线补登；
- `navigation_flows.py`：2026-11-16 marks-jumplist wave-2 接入；
- `lsp_navigation_flows.py`：2026-11-22 lsp-navigation wave-4 接入，import editor_components，已登记 UI_FROZEN_FILES；
- `quickfix_flows.py`：quickfix-nav wave-c 接入，import editor_components.quickfix_panel，pr-review 修复波补登 editor_components.find_replace 的 RevealFn 别名，已登记 UI_FROZEN_FILES；
- `session_flows.py`：session-persist wave-2 接入，import editor_components.panes，已登记 UI_FROZEN_FILES；
- `git_flows.py`：git-integration plan-d 接入：git 轮询 L3 调度，不 import editor_components，免登记 UI_FROZEN_FILES；
- `file_watch_flows.py`：file-watcher 任务接入：外部文件变更 stat 轮询与分流通知，不 import editor_components，免登记 UI_FROZEN_FILES；
- `diagnostics.py`：2026-11-20 full-repo sweep：改消费 L4 cli.py 注入的只读 `DiagnosticsInput` 快照，不再反向 import `yate.editor`；
- `services/extensions/`：子包：门面 __init__ + api / bridges / loader / lua 子模块；bridges 于 2026-11-20 再拆为 3 个域内模块的同名子包，见 R14。

L1 / L0 清单注记：

- `cmdline_completions.py`（IKTBXC：自 flows/ 归位的根级 L1 纯函数，直接消费 L1 registries/session 与 L0 services/workspace；层秩登记见 tests/test_architecture.py 的 `_LAYER_RANKS`）；
- `keymaps/`（2026-10-17 层秩切分：`keys.py` 属 **L0**（键位记法，零上层依赖）；`base.py` / `vim.py` / `vsc.py` / `registry.py` / `__init__.py` 属 **L1** —— `base.py` 持有 `ActionContext`（内含 `EditorSession`）与 `ActionFunc`，`registry.py` 持有 `KeymapSet`）；
- L0 行原文括注（原 :59-69，逐字）：

  > （2026-09-28 核对补入：`keyproto/` 键弦模型与 Windows 驱动、`editor_sprites/`
  > 屏保精灵数据/渲染，二者皆为纯 L0 叶包。
  > 2026-10-07 A2 定案：`keyproto/driver_windows.py` 经
  > `keyproto/textual_internals.py` 收口 Textual 私有 API（升级 Textual 先查该文件）；
  > `yate.logs` 为 R12 统一 tracing 的豁免依赖；
  > 2026-10-17 层秩切分（S-1）：键位记法下沉为 L0 单文件 `keymaps/keys.py`，
  > `keymaps/` 其余收敛为 L1 —— 切分后 **L0 无任何向上连线**（`keyproto/key_codec.py`
  > 作为 L0 消费者改从 `keymaps/keys.py` 取记法），故本行不再登记 L0 例外；
  > 补入 `dist_meta.py`（stdlib-only：运行期供 `diagnostics.py`、构建期供 `pack/_common.py`）；
  > 补入 `yaterc.py` / `yaterc_options.py`（同经 R4 的 `UI_FREE_FILES` 单文件守卫面
  > 收口，守卫 `_LAYER_RANKS` 未单列故默认落 L0，本行与之一致））

- 依赖连线图注记（原 :75-78 的日期部分）：2026-10-17 增补，2026-10-20 例外清零；L2→L3 的最后一条例外（statusbar 读取扩展门面）已于 2026-10-20 随 statusbar 解耦清除（见 R14 条目），`UPWARD_EDGES_FROZEN` 现为**空集**。

- **何时可删**：模块层秩名单由 `_LAYER_RANKS` / `UI_FROZEN_FILES` 守卫与 git 历史承载；
  本节的逐波注记在对应模块下一次结构性变更（拆分/迁移/出名单）后即可删该条。

## 2. R11 登记叙事（原 :153-196）

R11 条款正文（flows 枚举与禁线）留在规则；以下为逐波登记叙事（逐字搬运）：

- flows 枚举内的注记（原 :156-165）：
  - `file_manager_flows.py`（2026-11-02 命名统一波以新名首次补登，修复漏登漂移）；
  - `hover_flows.py`（其 `editor_components` 导入已在 `tests/test_architecture.py` 的 `UI_FROZEN_FILES` 登记）；
  - `macro_flows.py`（2026-11-12 宏录制与回放 wave-3 接线补登：**不** import `editor_components`，故不进 `UI_FROZEN_FILES`）；
  - `navigation_flows.py`（2026-11-16 marks-jumplist wave-2 接入：import `editor_components`（marks_palette / panes），键已登记 `UI_FROZEN_FILES`）；
  - `file_watch_flows.py`（2026-12-16 file-watcher wave-3 plan-d 接入：**不** import `editor_components`，故不进 `UI_FROZEN_FILES`）；
  - 2026-10-07 自根目录迁入，`completion.py`、`overlays.py` 同步更名为 `*_flows.py`。
- 存量核对括注（原 :166-170）：

  > **允许** import `editor_components`（存量耦合，冻结；其中 `extension_flows.py` 实测不
  > import `editor_components`，故不在 `UI_FROZEN_FILES` 白名单——2026-10-16 审计核对；
  > IKTBXC 已将 `cmdline_completions.py` 迁出 flows/、归位为根级 L1 纯函数模块
  > （直接消费 L1 `registries` / `session` 与 L0 `services/workspace.path_matches`），
  > 故不再列入 flows 枚举，`UI_FROZEN_FILES` 白名单一贯无此键）；

- 逐波登记六段（原 :174-196，逐字）：

  > `document_flows.py` 于 editor-split wave-3 登记为 panes/explorer/commandline；
  > `overlay_flows.py` 于 hex-view 波（IKQ2D5）追加 `yate.editor_components.hexview`
  > （二进制文件回退 hex view 打开，DocumentFlows 经回调移交，自身不新增 editor_components 导入）；
  > `window_flows.py` 于 wave-4 以同组面登记）。
  > `whichkey_flows.py` 于 which-key 任务
  > （[which-key-docs-plan-f](../documents/which-key-plans/which-key-docs-plan-f.md)）
  > 登记 `editor_components` / `editor_components.whichkey`，键见 `UI_FROZEN_FILES`。
  > `navigation_flows.py` 于 marks-jumplist wave-2（issue IKUOCI，2026-11-16）以
  > 同组面登记 `editor_components` / `editor_components.marks_palette` /
  > `editor_components.panes`（R11 先登记后 import）；
  > `lsp_navigation_flows.py` 于 lsp-navigation wave-4 补登记
  > `editor_components.commandline` / `hover_popup` / `lsp_chooser` / `panes`
  > （R11 先 import 后登记的历史动作已发生，wave-4 补登记并在计划中记录）；
  > `quickfix_flows.py` 于 quickfix-nav wave-c 先登记后 import：
  > `tests/test_architecture.py` 的 `UI_FROZEN_FILES` 新键
  > `flows/quickfix_flows.py`（`editor_components` /
  > `editor_components.quickfix_panel`）先落盘，flow 才引入面板 import；
  > pr-review 修复波为复用 `RevealFn` 新增
  > `editor_components.find_replace` 导入，同批补登到该白名单。
  > `session_flows.py` 于 session-persist wave-2（issue IL0UVG）先登记后
  > import：`UI_FROZEN_FILES` 新键 `flows/session_flows.py`
  > （`editor_components` / `editor_components.panes`——pane 树 snapshot /
  > restore 耦合）先落盘，flow 才引入 `PaneManager` import。

- 已解耦（2026-12-18，arch-audit plan-h）：`session_flows.py` /
  `document_flows.py` / `lsp_navigation_flows.py` 三模块的 `editor_components`
  耦合以动词注入偿还（pane 树五动词入 frozen `PaneVerbs` 记录；explorer 两动词入
  frozen `ExplorerUi` 记录；prompt / popup / chooser / views 以 `Callable` 动词
  注入，L2 构造与几何转换全部收口在 `editor_compose.py` 工厂闭包），
  `UI_FROZEN_FILES` 与 `UI_FROZEN_REPAYMENT` 同批删去三键（15 → 12），
  兑现 plan-d 限期偿还退出条款；上方三段登记叙事按退出条款保留至下一个
  年度归档窗口。
- plan-h 波次偿还 3/9 目标键（上段三模块），其余 6 键（window_flows /
  completion_flows / hover_flows / lsp_sync / navigation_flows / prompt_flows）
  的偿还载体转入后续波次；`tests/test_architecture.py` 的
  `UI_FROZEN_REPAYMENT` 六值文案已同步改指 follow-up wave（2026-12-18
  评审迭代波）。
- 2026-12-20 pr-review 修复波：`flows/completion_flows.py` 允许集合里的
  `yate.editor_components.theme` 为上界白名单遗留（该模块已不 import theme），
  按名单最小面原则收缩（成员级出名单，文件键保留），偿还文案同步注明；
  12 键↔12 导入模块的镜像口径恢复严格一致。

- **何时可删**：对应 flows 模块解耦出 `UI_FROZEN_FILES` 后，其登记段落保留至
  下一个年度归档窗口即可删（解耦事实已由守卫与 git 历史承载）。

## 3. §三.7 豁免复测流水与行数史（原 :359-543）

### 3a. 名单内嵌复测流水（原 :359-461，逐字）

- `keymaps/vim.py`：

  > （2026-10-16 审计复测 1184 行；which-key 波 2026-10-20
  > 复测 1361 行；global-review-fixes 波 2026-10-22 复测 1480 行，新增
  > VISUAL 前缀与整行操作符；pr-review 修复波 2026-10-23 复测 1528 行，
  > 新增 VISUAL count 累积与重复查找，
  > motion/operator/text-object 单一键映射域；2026-11-05 multi-dim-review r2
  > 复测 1531 行；2026-11-12 multi-dim-review r3 复测 1534 行；2026-11-18
  > soft-wrap IKVRXT 合入 !140 后复测 1595 行；2026-11-20 full-repo sweep
  > 复测 1678 行；lsp-navigation wave-4（vim 模式接入 gd / gr / K
  > 导航分支与帮助行）复测 1704 行；quickfix-nav wave-c 复测 1729 行
  > （quickfix 三键接入），维持豁免）

- `editor_components/file_manager/screen.py`：

  > （LF 风格文件管理器三栏屏单一职责（FileManagerScreen 一个类及其私有辅助：布局/_reload 管线/预览接线/
  > 键位/prompt/盘符状态机均围绕同一屏状态，无互不引用职责块），
  > 2026-10-31 file-manager 任务（issue IKRZ41）评审修复波 F1 登记
  > 888 行（splitlines 守卫口径）：B1 启动竞态接线（call_after_refresh +
  > is_attached 守卫重试）+ M1 盘符虚拟层状态机 + M4 会话同步回调注入越线；
  > 2026-11-02 filemgr-wrapup plan-a 包迁移（issue IKS4CT，见
  > [`filemgr-wrapup-plans`](../documents/filemgr-wrapup-plans/overview.md)）：
  > 平铺三件套收进 `editor_components/file_manager/` 子包（screen/model/keys），
  > 迁移时复测 882 行；2026-11-02 plan-b 增量刷新波复测 954 行
  > （目录级列表缓存 + m11 预览记忆化越线）；同日 review-fixes 波
  > docstring 增补后复测 963 行；2026-11-06 filemgr-theme-beautify 波
  > （栏头 / 边框 / 整行高亮 / 主题图标调色板 / 三段状态栏接线）
  > 复测 1044 行；同日用户视觉修订波（去外框 / 去路径标题 / 页头页脚
  > 背景改 $surface）复测 1041 行；2026-11-07 用户反馈第四波（删除页眉整行
  > 与 `_refresh_headers`）复测 1018 行；2026-11-12 multi-dim-review r3
  > 复测 1017 行，维持豁免；     2026-11-30 git-integration plan-c
  > re-measure 1030 lines（注入 git_kind 端点与 _rebuild_rows 着色）；
  > 2026-12-02 plan-h re-measure 1043 lines（新增 refresh_git_colors
  > 轻量重绘入口）；2026-12-03 pr-review re-measure 1047 lines（新增
  > _restore_index 卸载态守卫）；同日 perf-render-hotpath flake-fix 波
  > 复测 1049 lines（守卫由 is_mounted 收紧为 is_attached，pop 后的
  > deferred 回调不再命中 detached DOM）；2026-12-07 deferred-restore fix
  > re-measure 1051 lines（守卫追加列表 pane 先于屏幕剪枝时的目标 widget
  > 附着检查））

- `editor_core/buffer.py`：

  > （文本模型/撤销/多点原语单一职责，2026-10-10
  > 评审后由口径注记上提正式名单；2026-10-16 审计复测 1069 行，维持豁免；
  > chunked-loading-text-plan-b 波 2026-10-25 复测 1192 行，新增 locked
  > 写锁卫语句与 chunked 填充原语（fill_lines / rows_loaded /
  > extend_placeholders），维持豁免；hex-review-fixes 波 2026-10-26
  > 复测 1224 行（filled_rows 水位线改为 bisect 区间表），维持豁免；
  > perf-audit-fixes 波 2026-10-26 复测 1565 行（撤销改行区间 delta、
  > 结构性增删行标脏覆盖到末行、take_dirty_range/dirty_range 契约），
  > 维持豁免）

- `editor_syntax/langdefs.py`：

  > （2026-10-12 登记 813 行，multi-dim-review 波
  > 2026-10-31 复测 841 行，语言注册表声明式数据
  > 单一职责；full-review-fixes 新增两个测试缝存取器后越线，拆分会触碰
  > big-module-split plan-a 钉死的原地 patch 语义，零行为收益）

- `editor_lsp/manager.py`：

  > （2026-11-09 lsp-hover-docs wave-2 登记 875 行
  > （`splitlines()` 守卫口径；基线 797 行）：server 生命周期 / 文档同步 /
  > 补全 / 诊断 / hover 请求编排同属 LSP 请求编排单一职责，plan-d 新增
  > 78 行后越线；迁出新模块会破坏 manager 对 `_clients` / `_open` 的封装，
  > 故按本节「单一职责长文件可登记豁免」登记，并与
  > `tests/test_architecture.py` 的 `SIZE_EXEMPT_FILES` 两处同步。该模块曾于
  > 2026-10-08 big-module-split f 波拆分后出名单，见下方「已出名单」；
  > 2026-11-12 multi-dim-review r3 复测 879 行（本轮 m5 didOpen 日志修复后
  > 883 行）；2026-11-20 full-repo sweep 复测 893 行（诊断热路径改用 per-row
  > 索引）；lsp-navigation wave-4（navigation / chooser 请求编排并入）
  > 复测 1168 行，维持豁免；2026-12-03 perf-render-hotpath plan-e re-measure
  > 1258 lines（`notify_edit` 的 double-insurance 全文比对改为廉价门：
  > pending 脏区间直接布防去抖、跳过 O(全文) 行快照，区间被渲染消费后才
  > 回退精确比对），维持豁免；2026-12-16 any-elimination pr-review M1 把
  > `_unwrap_completion` 悬挂式签名改为规范多行，复测 1259 行，维持豁免；
  > 2026-12-16 fix-smoke-worker-teardown 在 `ensure_client` /
  > `on_document_shown` / `notify_edit` 增加 `_shutting_down` 早退门控
  > （拆解后拒绝新客户端裸任务与去抖句柄），复测 1275 行，维持豁免；
  > 2026-12-18 arch-audit plan-i（IL3XKW M4）把 textDocument 请求编排
  > 逐字迁出为 `editor_lsp/requests.py`（同 `document_sync.py` 先例；状态
  > 门控与 `_unwrap_completion` 测试缝留在 manager），复测 1008 行，
  > 维持豁免，增量预算条款生效）

- `editor.py`：

  > （2026-11-12 宏录制与回放 wave-3 接线登记：新增
  > `MacroFlows` 类属性注解 / `_build_macro_flows` 工厂接线 / StatusBar
  > `recording_label` 回调 / 组装顺序注释后，`splitlines()` 实测 807 行
  > （基线 800 行），越过 800 行阈值；2026-11-16 soft-wrap 波（issue IKVRXT）
  > 新增 `wrap_enabled` 注入 / `set_soft_wrap` / `toggle_soft_wrap` /
  > `move_display_line`（含 visual 选区 `select` 转发）后复测 840 行；2026-11-18 marks-jumplist 合流后复测 844 行，维持豁免；`Editor` 是 L3 单一职责薄委托
  > （组装 + 跨协作者操作），拆分无行为收益，故按本节「单一职责长文件可
  > 登记豁免」登记，并与 `tests/test_architecture.py` 的
  > `SIZE_EXEMPT_FILES` 两处同步；行数由 wave-3 执行阶段实测回填；
  > 2026-11-16 marks-jumplist wave-2 增量（NavigationFlows 类属性注解 /
  > import / 组装顺序注释，+4 行）后实测 811 行；2026-11-18 两波合流后复测
  > 844 行（soft-wrap 840 + marks +4）；lsp-navigation wave-4 复测 848 行；
  > quickfix-nav wave-c（QuickFixFlows / QuickFixPanel / QuickFixList 类属性
  > 注解 + show/hide_quickfix + compose/on_mount 接线 + 组装顺序注释）复测
  > 868 行，维持豁免）

- `editor_components/view.py`：

  > （2026-11-16 soft-wrap 波（issue IKVRXT）接线
  > WrapLayout 后 `splitlines()` 实测 816 行（基线 668 行）；2026-11-18 marks-jumplist
  > 合流后复测 824 行；2026-11-20 full-repo sweep 复测 878 行：`EditorView` 单一职责渲染器（render_line span-window /
  > 虚拟尺寸 / 鼠标映射 / 光标曝光 / gj-gk 显示行移动均围绕同一视图渲染状态），
  > wrap 渲染属其渲染职责，拆出 mixin 会与 render_line / mouse / cursor 深度耦合
  > 且违反 issue「不重构分层与高亮缓存架构」约束，故按本节「单一职责长文件可
  > 登记豁免」登记，并与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_FILES` 两处
  > 同步（守卫集合扩至 7 项，`test_editor_size_exemption_is_registered` 断言同步为 7）；
  > 2026-11-30 git-integration plan-c re-measure 911 lines（注入 git_marks 端点与
  > gutter 单格 git mark）；2026-12-01 评审迭代波 re-measure 916 lines（gutter
  > 删除行钳位改为每渲染行一次性预计算 `clamped` 集合，成员查询 O(1)）；
  > 2026-12-03 perf-render-hotpath plan-d re-measure 932 lines（每渲染行的 clamp
  > 集合构建上移为 `_clamped_deleted` 方法，按 `LineMarks` 身份 + `line_count`
  > memo 化，渲染行只做集合成员查询））

- `commands.py`：

  > （2026-12-07 session-persist wave-3 plan-d 登记：新增五个
  > 会话命令（`:mksession` / `:loadsession` / `:listsession` / `:delsession` /
  > `:recent`）与两个 `:set` applier 后 `splitlines()` 实测 854 行（基线
  > 795 行）；主代理迭代波补 issue 4.4 的 `[NAME]` 可选语义（空参
  > `:mksession` / `:loadsession` 直走默认槽）后 re-measure 858 行；内置
  > `:` 命令注册表单一职责——闭包 + `reg` 声明式数据，拆表会
  > 破坏 R7 钉死的单表形态，故按本节「单一职责长文件可登记豁免」登记，并与
  > `tests/test_architecture.py` 的 `SIZE_EXEMPT_FILES` 两处同步）

### 3b. 历史快照：measured line counts 表与 re-measure 注记（原 :463-543，逐字；表头与 manager.py 行于 2026-12-18 评审迭代降级为过去时/快照原值）

> **Measured line counts as of the 2026-11-30 snapshot (`splitlines()` guard 口径)**:
> 本表为迁移当时的历史快照，只读、不再回填维护；现势行数的唯一事实源是
> `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS`（守卫
> `test_size_exemption_line_counts_match_source` 只比对守卫表与源码实测，不读本表）。

| Exempt file | Lines |
|---|---|
| `keymaps/vim.py` | 1771 |
| `editor_components/file_manager/screen.py` | 1051 |
| `editor_components/view.py` | 977 |
| `editor_core/buffer.py` | 1565 |
| `editor_syntax/langdefs.py` | 841 |
| `editor_lsp/manager.py` | 1275 |
| `editor.py` | 1060 |
| `commands.py` | 897 |

> 注：`editor_lsp/manager.py` 1275 为快照原值；2026-12-18 plan-i 迁出请求编排后的
> 现势行数见 `SIZE_EXEMPT_LINE_COUNTS`（下方 2026-12-18 re-measure 注记即该次记录）。

> - 2026-12-18 arch-audit plan-i re-measure 1008 splitlines
>   (`editor_lsp/manager.py`: the textDocument request orchestration --
>   completion / hover / navigation round-trips and payload
>   post-processing -- moved verbatim to `editor_lsp/requests.py`
>   (IL3XKW M4, same precedent as `document_sync.py`); the state gates
>   (`ensure_client` / `_ready_client_for` / pending-didChange flush /
>   `_shutting_down` / per-uri locks) stay in the manager and the
>   test-pinned `_unwrap_completion` seam is injected through the
>   delegation; 与 `tests/test_architecture.py` 的
>   `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-18 arch-audit wave-1 plan-b re-measure 897 lines
>   (`commands.py`: `_FILETYPE_KEYS` removed, `_set_value_source` table
>   lookup added, `:set` completer dynamic branches now dispatch through
>   the spec-declared `value_source`; 与 `tests/test_architecture.py` 的
>   `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-16 file-watcher wave-3 plan-d re-measure 1055 lines
>   (`editor.py`: `file_watch_flows` 类属性注解 / `_build_file_watch_flows`
>   工厂 / 组装顺序注释 / `on_mount` timer 武装 / `on_unmount` teardown /
>   `set_file_watch_enabled` 开关单一路径；同批 `commands.py` re-measure
>   889 lines：`file_watch` / `file_watch_interval` 两个 `:set` applier +
>   `:reload` 命令登记；与 `tests/test_architecture.py` 的
>   `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-16 fix-smoke-worker-teardown re-measure 1275 / 1013 splitlines
>   (`editor_lsp/manager.py`: `_shutting_down` early-return gates in
>   `ensure_client` / `on_document_shown` / `notify_edit`;
>   `editor.py`: `on_unmount` flips `_mounted` first so every flow-side
>   gate is live during teardown; 与 `tests/test_architecture.py` 的
>   `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-16 master merge re-measure after both features landed:
>   `editor.py` 1060 lines (file-watcher 1055 plus 5 lines from the
>   `_mounted` flip in `on_unmount`), `editor_lsp/manager.py` 1275 lines,
>   `commands.py` 889 lines; `SIZE_EXEMPT_LINE_COUNTS` synced to these
>   measured values.
> - 2026-12-11 multi-dim-review wave-3 re-measure 971 splitlines
>   (`view.py`: `_WELCOME_SNAPSHOT_INTERVAL` named constant replacing the
>   1 Hz literal, so the real-sleep test can monkeypatch it to 0;
>   与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-11 multi-dim-review wave-1 re-measure 870 splitlines
>   (`commands.py`: `from functools import partial` import for
>   `_loadsession` coroutine-function payload;
>   与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-10 session-optin-restore re-measure 869 lines
>   (`commands.py`: `_apply_session_restore` applier + SET_APPLY entry;
>   与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-10 session-bugfix re-measure 1008 lines
>   (`editor.py`: `refresh_explorer_chrome` / `set_explorer_visible`
>   restore-time explorer-chrome seams; 与 `tests/test_architecture.py`
>   的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-09 welcome-recents plan-a re-measure 968 lines
>   (`view.py`: `welcome_data` provider 注入端点、1Hz 节流的
>   `_welcome_snapshot`、`render_line` / `_welcome_lines` 双调用点传数、
>   `_welcome_cache` 键型扩为三元组；与 `tests/test_architecture.py`
>   的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-09 welcome-recents plan-a re-measure 993 lines
>   (`editor.py`: `make_view` 传 `welcome_data`、`_welcome_data` 快照
>   方法与 `WelcomeData` import；与 `tests/test_architecture.py`
>   的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-07 session-persist wave-3 plan-d re-measure 854 lines
>   (`commands.py`: 五个会话命令闭包与 reg 登记 + `session_persist` /
>   `mru_size` 两个 `:set` applier 与 SET_APPLY 追加；与
>   `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)；
>   同日主代理迭代波（issue 4.4 `[NAME]` 可选语义）re-measure 858 lines。
> - 2026-12-07 session-persist wave-2 plan-b re-measure 979 lines
>   (`editor.py`: `SessionFlows` 类属性注解 / import / 组装顺序注释 /
>   `on_mount` 恢复挂点与 `_reconcile_restored_session` 异步薄方法 /
>   `on_unmount` 保存挂点与 MRU 钩子退订；与 `tests/test_architecture.py`
>   的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
> - 2026-12-01 git-integration 评审迭代波 re-measure 935 lines（`editor.py`：
>   新增 `set_git_enabled` 公共方法承接 `:set git_enable` 的置位 / 武装 /
>   即时 poll / 重绘 / 提示单一路径，`commands.py::_apply_git_enable` 收缩
>   为委托；与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS`
>   同步回填）。
> - 2026-11-30 git-integration plan-d re-measure 907 lines（`editor.py`：
>   `git_flows` 类属性注解 / `_build_git_flows` 组装序列 / `make_view`
>   `git_marks` 注入 / `on_mount` `set_interval` / `on_unmount` teardown；
>   与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填）。

### 3c. 复核口径修正（原 :544-548，逐字）

> - 2026-10-09 复核口径修正：`Measure-Object -Line` 不计空行，
>   实际行数以 `splitlines()`（守卫口径）为准——`buffer.py` 据此复测
>   820 行维持豁免（2026-10-10 多光标 wave-3 复测 994 行、评审修复后
>   1051 行，同日上提至上方正式名单；同日第四轮 AI 评审复测 1061 行，
>   O7 docstring 折行增一行后定稿 1062 行）。

- **何时可删**：文件出豁免名单（拆分完成）即删其流水段。

## 4. §三.7 已出名单（原 :549-583，逐字）

> - 已出名单：`editor_syntax/regex_backend.py`（2026-10-08 big-module-split
>   a 波：语言定义迁入 `regex_langdefs.py`——2026-10-09 上提为包顶层
>   `langdefs.py`，见 §六 #28；拆分后两文件均低于阈值）；
>   `editor_components/diffview.py` + `diff_pane.py`（2026-10-08 big-module-split b 波
>   拆分；2026-11-03 进一步子包化为 `diff/screen.py` + `diff/pane.py`，两文件均低于阈值）；
>   `editor_components/view.py`（2026-10-08 big-module-split c 波：高亮与
>   欢迎页迁入 `highlighting.py` / `welcome.py`，拆分后三文件均低于阈值）；
>   `editor_components/theme.py`（2026-10-08 big-module-split d 波：主题数据/校验/
>   Textual 桥迁入 `themes.py`、字符几何迁入 `cells.py`、自定义主题文件
>   加载迁入 `theme_files.py`，原文件保留广播枢纽并作门面再导出，
>   拆分后四文件均低于阈值；2026-11-03 进一步子包化为 `theme/`：
>   `__init__.py` + `theme/themes.py` + `theme/files.py`，`cells.py` 留根，
>   门面导入路径不变）；
>   `editor_term/emulator.py`（2026-10-08 big-module-split e 波：调色板与
>   按键映射迁入 `palette.py` / `keys.py`，拆分后三文件均低于阈值）；
>   `editor_lsp/manager.py`（2026-10-08 big-module-split f 波：线格式解析
>   迁入 `parsing.py`，状态编排留在原文件，两文件均低于阈值；
>   2026-11-09 lsp-hover-docs wave-2 因新增 hover 请求封装复测 875 行，
>   按单一职责重新登记豁免，见上方正式名单）；
>   `yaterc.py`（2026-10-08 big-module-split f 波：选项提取/校验迁入
>   `yaterc_options.py`，rc 发现与 exec 循环留在原文件，两文件均低于阈值）；
>   `services/extensions.py`（2026-10-11 extensions-split：798 行临阈值
>   预防性拆分，原文件保留门面再导出冻结插件导入路径，四文件均低于阈值）；
>   `config.py` 拆分后 310 行（2026-10-07 A9，加载器迁入 `yaterc.py`），
>   不再需要豁免；
>   `yate/editor.py`（2026-11-04 big-module-split-2，issue IKSFMQ：组装工厂
>   迁出 `editor_compose.py`、按键/鼠标分派迁出 `editor_dispatch.py`，
>   `Editor` 留薄委托，拆分后 800 行，摘除豁免并登记 `_LAYER_RANKS` L3）；
>   `tools/pack/wiki.py`（2026-11-04 big-module-split-2，issue IKSFMQ：
>   子包化 `tools/pack/wiki/`（lint/sources/publish/translate/report/run +
>   门面 `__init__`），门面路径与 `python -m tools.pack wiki` 语义不变，
>   七文件均低于阈值）；
>   `services/yxp.py`（2026-11-04 big-module-split-2，issue IKSFMQ：子包化
>   `services/yxp/`（manifest/install/records + 门面 `__init__` 再导出），
>   `yate.services.yxp` 导入路径不变，消费者零改动，四文件均低于阈值）。

- **何时可删**：永久保留（防"拆了又长回"无据可查）。

## 5. §三.8 逐波接入记录（原 :596-634，逐字）

> （2026-11-12 宏录制与回放 wave-3 已按上述 6 条接入 `macro_flows.py`：
> `Editor.macro_flows` 类属性注解 + `_build_macro_flows` 工厂注入 `session`
> / `dispatch_raw` / `notify` + 组装顺序注释 + 不 import `editor_components`
> 故免登记 `UI_FROZEN_FILES` + §一 L3 清单已同步；`editor.py` wave-3 实测
> 807 行，2026-11-16 soft-wrap 波（IKVRXT）复测 840 行，按 §三.7 登记豁免，
> 守卫集合 `SIZE_EXEMPT_FILES` 两处同步。）
> （2026-11-16 marks-jumplist wave-2 已按上述 6 条接入 `navigation_flows.py`：
> `Editor.navigation_flows` 类属性注解 + `_build_pane_stack` 工厂注入 `session`
> / `panes` / `activate_doc` / `push_overlay` / `message` / `refresh` +
> 组装顺序注释 + 先登记 `UI_FROZEN_FILES` 新键再加 import + §一 L3 清单与本
> 清单已同步；`editor.py` 增量后实测 811 行，§三.7 豁免维持；2026-11-18
> 两波合流后复测 844 行，豁免继续维持。）
> （2026-11-30 git-integration plan-d 已按上述 6 条接入 `git_flows.py`：
> `Editor.git_flows` 类属性注解 + `_build_git_flows` 工厂（`_build_models`
> 之后注入 L0 `GitService` 与 `spawn=app.run_worker` / `mounted` /
> workspace_root provider / 三个 repaint 回调——lambda 惰性解引用，widgets
> 未构造时安全）+ 组装顺序注释 + `Editor.on_mount` 按 IdleTracker 形状
> `set_interval`（poll 自守卫：`git_enable` / root 非空 / 在途去重）+
> `on_unmount` 链首先停 timer 再退订事件钩子 + 不 import `editor_components`
> 故免登记 `UI_FROZEN_FILES` + §一 L3 清单与本清单已同步；`editor.py`
> 增量后实测 907 行，§三.7 表与 `SIZE_EXEMPT_LINE_COUNTS` 同步回填。）
> （2026-12-07 session-persist wave-2 plan-b 已按上述 6 条接入
> `session_flows.py`：`Editor.session_flows` 类属性注解 + `_build_pane_stack`
> 内 `attach_pane_stack` 之后调用的 `_build_session_flows` 工厂（注入
> config / session / workspace / events / `document_flows.open_for_restore`
> / panes / `pane_host.reconcile` / `documents_closed` /
> `explorer_tree.refresh_tree` / message / mounted，工厂尾部直接订阅
> `DOCUMENT_ACTIVATED` 的 MRU 钩子）+ 组装顺序注释 + 先登记
> `UI_FROZEN_FILES` 新键再加 import + §一 L3 清单与本清单已同步；
> `editor.py` 增量后实测 979 行，§三.7 表与 `SIZE_EXEMPT_LINE_COUNTS`
> 同步回填；评审迭代波（B1 target 优先级闸门 + M2 loadsession
> open-pass 前移）后 re-measure 979 行，两处再同步。）
> （2026-12-16 file-watcher wave-3 plan-d 已按上述 6 条接入
> `file_watch_flows.py`：`Editor.file_watch_flows` 类属性注解 +
> `_build_file_watch_flows` 工厂（注入 config / session / events /
> `spawn=app.run_worker` / `mounted` / message / refresh_ui）+ 组装
> 顺序注释 + 不 import `editor_components` 故免登记
> `UI_FROZEN_FILES` + §一 L3 清单与本清单已同步；`editor.py` 增量后
> 实测 1055 行，§三.7 表与 `SIZE_EXEMPT_LINE_COUNTS` 同步回填。）

- **何时可删**：对应 flow 模块下一次重构/拆分时删其段落（接入结果已由 §三.8
  清单、`_build_*` 工厂代码与 git 历史承载）。

## 6. §六 守卫复测流水（原 :684-726、:728-838、:840-842）

> 勘误注记（2026-12-18 plan-d）：`ANY_REGISTRY` 现势键数以守卫表
> （`tests/test_architecture.py`）为准，2026-12-18 实测 **7 键**；下文"初始为
> N1/N2/N3 三类共 10 个符号键"等为登记当时快照，非现势。
> 行数唯一事实源现为 `SIZE_EXEMPT_LINE_COUNTS`（守卫
> `test_size_exemption_line_counts_match_source`），本节出现的
> `test_size_exemption_line_counts_match_rule` 为改名前历史名。

### 6a. 前言复测流水（原 :684-726，逐字）

> `tests/test_architecture.py` 已落地 **51 个用例**（2026-12-14 any-elimination
> 新增 2 条守卫（Wave 0 的报告用例同时移除，净 +1）：`test_any_annotations_are_registered`
> AST 扫 `yate/**/*.py` 注解位（参数 / 返回 / 变量注解 / PEP 695 `type` 别名值，
> 含字符串前向引用展开）的 `Any`，每个命中必须落在 `ANY_REGISTRY`
> （键 `相对路径#符号/字段名`，值非空英文理由，初始为 N1/N2/N3 三类共 10 个符号键）；
> `test_any_registry_has_no_dead_entries` 反向断言每个登记键仍有活注解，防"改完代码
> 忘删登记"的注释失真回归；两条守卫均已负向演练判红后还原。quickfix-nav wave-b
> 新增 1 条守卫 `test_quickfix_keys_are_shared_and_identical`：AST 断言
> vsc / vim 的 `build_bindings` 各自引用共享常量 `QUICKFIX_NEXT_KEY` /
> `QUICKFIX_PREV_KEY` / `QUICKFIX_PANEL_KEY` 且不写 `"<alt-j>"` /
> `"<alt-k>"` / `"<alt-q>"` 字面量，运行时断言各键解析到
> `quickfix_next` / `quickfix_prev` / `quickfix_open`；quickfix-nav
> wave-c 同步 §三.7 行数表为实测（vim 1729 / editor 868）；
> 此前 lsp-navigation wave-4
> 新增 1 条守卫 `test_lsp_navigation_keys_are_shared_and_identical`：AST 断言
> vsc / vim 的 `build_bindings` 各自引用共享常量（vim：`GOTO_DEF_KEY` /
> `FIND_REFS_KEY` / `HOVER_POPUP_KEY`；vsc：`GOTO_DEF_VSC_KEY` /
> `FIND_REFS_VSC_KEY` / `HOVER_POPUP_KEY`）且不写 `"gd"` / `"gr"` /
> `"<alt-g>"` / `"<alt-r>"` / `"<shift-k>"` 字面量，运行时断言各键解析到
> `goto_definition` / `find_references` / `show_hover_docs`；同波补登记
> `UI_FROZEN_FILES` 键 `flows/lsp_navigation_flows.py` 并把 §三.7 行数表
> 同步为实测（vim 1704 / editor 848 / manager 1168）；此前 2026-11-20
> full-repo sweep
> 新增 `test_size_exemption_line_counts_match_rule`：7 个豁免文件的实测行数与
> §三.7 表、可执行映射三方一致；此前 2026-11-19 toggle-comment IKWNOG
> 实测 `45 passed`；新增 `test_toggle_comment_keys_are_shared_and_identical`：
> vsc / vim 的 `build_bindings` 都引用 `TOGGLE_COMMENT_KEY` / `TOGGLE_KEYMAP_KEY`
> 且不写字面量，两套表同一 raw 键解析到 `toggle_comment`、同一 chord 名解析到
> `toggle_keymap`；已做单侧字面量负向演练确认失败后还原）。此前 2026-11-18 pr-review
> 实测复核为 `44 passed`；soft-wrap IKVRXT
> 新增 `test_soft_wrap_key_is_shared_and_identical`、!140 marks/jumplist 新增
> `test_jumplist_keys_are_shared_and_identical`；2026-11-16 option-spec-unify
> wave-3 新增 1 条守卫 `test_option_definitions_have_single_source`）；
> 此前 2026-11-12 为 41（宏录制与回放
> wave-2 plan-d 新增 3 条守卫：`test_macro_keys_are_shared_and_identical` /
> `test_editor_size_exemption_is_registered` /
> `test_macro_take_pending_count_is_defined_on_both_keymaps_and_vsc_is_one`；
> 此前 2026-11-09 为 38（IKTPC2 新增统一 hover 键位漂移守卫
> `test_hover_key_is_shared_and_identical` 一条）；
> 2026-10-24 为 37（新增 R15 可滚动组件滚动条接线守卫一条）；
> 2026-10-21 为 36，2026-10-18 为 35：
> 新增非 ASCII 注释 / `print()` 调试 / 本机家目录路径守卫三条，此前 2026-10-17 为 32；
> 用例清单见文末对照）：

### 6b. 守卫描述散文条目（原 :728-838，逐字）

> - **R1** 仅 `cli.py` 可 `import yate.app`（`app.py` 自身豁免）；
> - **R2** 全仓（yate + tests + tools）无 `AppProtocol`；`yate/interfaces.py` 不存在；
>   除 4 个冻结白名单外无任何 `Protocol` 类；
> - **R3** `editor_components/*` 不 import `yate.editor` / `yate.app`（子模块前缀匹配，不误伤 `editor_core` /
>   `editor_lsp` / `editor_syntax` / `editor_term`）；`yate/app_features/` **目录**不存在（只删 `__init__.py`
>   不够：残留目录会被当作空命名空间包导入，掩盖删除）；
> - **R4** `keymaps/*`、`services/*`、`keyproto/*`、`editor_sprites/*`、`editor_core/*`、`dist_meta.py`、`session.py`、
>   `registries.py`、`config.py`、`yaterc.py`、`yaterc_options.py` 不 import `editor_components`
>   （严格 0 违规；`config.py` 为 N30 新增守卫面，`yaterc.py` 为 2026-10-07 A9 拆分加入，
>   `yaterc_options.py` 于 2026-10-08 big-module-split f 波加入，`keyproto/*`、`editor_sprites/*` 于
>   2026-09-28 核对补入，守卫面见 `tests/test_architecture.py` 的
>   `UI_FREE_PACKAGES` / `UI_FREE_FILES`；负向验证过拦截有效）；
>   （R4 是 **UI 耦合**约束，与层秩无关：`keymaps/*` 同时是 UI-free 面与该包按文件切分的
>   L0/L1 混合面，见 §一。）
> - **窗格模型归 L1**（`test_pane_model_lives_in_l1_session`）：`Leaf` / `Split` / `ViewState` 与
>   `find_leaf` 等树操作由 `session.py` 拥有；`editor_components/` 只 import、不再重导出
>   （`editor_components/pane_types.py` 已删除，`panes.py` 无 backward-compatibility 重导出段）；
> - **R11** `flows/completion_flows.py` / `flows/mouse_flows.py` /
>   `flows/chunked_flows.py` / `flows/file_manager_flows.py`
>   不向上依赖，`editor_components` 导入必须落在冻结集合内；
> - **support_mouse 闸门**（issue IKJRFK，2026-10-08 新增）：
>   `test_support_mouse_gate_lives_in_app_on_event` 文本断言闸门（`support_mouse` 判定）
>   必须位于 `YateApp.on_event` 中 `await super().on_event(event)` 之前——禁用态在
>   Textual 转发（含内建 widget 与 Click 合成）前丢弃一切 MouseEvent；
> - **R5** `editor.py` 不 import `yate.actions` / `yate.commands`；
> - **R7** 只有 `app.py` 导入内置表，且 `YateApp.__init__` 调用
>   `populate(self.editor.actions, self.editor)` / `register_commands(self.editor.commands, self.editor)`；
> - **R6** 全仓无 `TYPE_CHECKING`；
> - **日志惰性格式**（`test_log_calls_use_lazy_percent_formatting`）：`log.*` 调用禁止 f-string
>   消息（AST 拦截，python-coding-style 4.6）；
> - **R12** yate 全仓无 `self.log` / `self.app.log` devtools 通道访问（AST 取证，docstring
>   提及不误报）；  UI-free L0（`keymaps/*` `services/*` `keyproto/*` `editor_sprites/*`
>   `editor_core/*` `dist_meta.py` `session.py` `registries.py` `config.py` `yaterc.py` `yaterc_options.py`
>   `logs.py`，见
>   `tests/test_architecture.py` 的 `UI_FREE_PACKAGES` / `UI_FREE_FILES`）不 import `textual.app`；
>   另有两条运行时用例：`test_devtools_bridge_follows_app_lifecycle`（挂载期恰好 1 个
>   handler、`on_unmount` 按身份摘除）与
>   `test_devtools_bridge_forwards_only_while_tracing_enabled`（tracing 关闭时闸门阻断、
>   开启时转发 1 条）；
> - **T1**（`test_no_class_level_scrollbar_renderer_patch`）全仓禁止类级
>   `ScrollBar.renderer = ...` 进程级 patch（正则锚定行首，`widget.vertical_scrollbar.renderer`
>   等带接收者的实例赋值不误伤）；注入统一走 `editor_components.scrollbars.apply_slim_scrollbars(widget)`；
> - **T2**（`test_editor_does_not_paint_widget_styles`）`editor.py` 无 `def apply_theme` /
>   `def update_sidebar_head` / `.styles.background =` / `.styles.scrollbar_`（文本断言；
>   Editor 自有的布局职责如 terminal dock 高度不误伤）；
> - **注册表归属**（langdefs 上提，2026-10-09 新增）：`editor_syntax` 的语言注册表归包顶层
>   `langdefs.py` 所有，`regex_backend` 与 `ts_backend` 平行依赖它；
>   `ts_backend/*` 禁止 import `regex_backend`（守卫：§六 #28）；
> - **能力注入**（issue IKJB0Q，2026-09-30 新增两条）：`test_app_annotations_are_precise`
>   AST 扫 `yate/**` 禁 `App[Any]` / `App[object]` 下标（`App[None]` 是唯一精确形态）；
>   `test_flow_modules_hold_no_app_handle` AST 扫 `yate/*.py` 顶层与 `yate/flows/*.py`
>   （排除 `editor.py`）
>   禁 `self.app` 属性链——动词与查询都是注入能力，Editor 是 L3 唯一 App 句柄持有者。
>   两条均经负向演练（临时回填违规确认拦截后还原）；
> - **命名守卫** yate 下标识符不得为 `*Feature` / `*Host` / `*Ops` / `*Delegate` /
>   `*Controller` / `AppProtocol`
>   （白名单：`PaneHost`；`*Manager` 允许。流程模块按职责命名：UI 流程编排一律
>   `*Flows`，同步适配器按动词命名如 `LspSync`，禁新增 `*Controller`）。
> - **回调别名**（issue IKJUWP，2026-10-07 新增一条）：
>   `test_callable_aliases_use_type_statements` AST 扫 `yate/**` 的**模块级与类级**
>   赋值——`X = Callable[...]`、`X: Callable[...] = ...`、`typing.Callable[...]`、
>   字符串前引号写法，以及藏在模块级 `if` / `while` / `try` 里的同类绑定——一律判违规，
>   必须写成 PEP 695 `type X = ...`（`ast.TypeAlias` 节点）；同时禁
>   `typing.TypeAlias` / `TypeAliasType` 导入（3.12 上二者都多余）。
>   **不在拦截范围**：函数体内的实例属性（`self._hook: Callable[...] = None`）与
>   "元素是回调的数据表"（`dict[str, Callable[...]]`）——它们不是别名定义，
>   按 §三.6 与 R-C 保持内联。负向演练过：6 类违规全部拦截，3 类放行形态零误伤。
> - **R14**（扩展机件子包化，2026-10-13 新增两条）：`test_extension_machinery_hides_behind_facade`
>   AST 扫 `yate/**`（排除 `services/extensions/` 包自身；`tests/` 不在扫描面）禁直引
>   `yate.services.extensions.{api,bridges,loader,lua}`——2026-10-20 statusbar 解耦后
>   **零例外**（原 `EXTENSION_SUBMODULE_FROZEN` 白名单已删除），并断言三个旧机件模块
>   与 `services/lua/` 目录不复存在；
>   `test_extension_facade_exports_the_frozen_plugin_names` 运行时断言门面 `__all__`
>   恒为 14 名白名单（`EXTENSION_FACADE_NAMES`）且逐名可解析。
> - **代码注释与 docstring 的 ASCII 纪律**（`misc-rules.md` §四，2026-10-18 新增）：
>   `test_comments_and_docstrings_stay_ascii` 扫描 `yate/` + `tools/` + `tests/`
>   的 `COMMENT` token 与模块/类/函数 docstring，拒绝 CJK 统一表意文字、CJK 与全角
>   标点及 `§`（U+00A7）/ `°`（U+00B0）排版符号；被测数据里的非ASCII 字符串字面量
>   不拦截（它们是断言输入，不是注释），ASCII 与其它拉丁/希腊字母放行。存量 5 处
>   引述型命中（引规则编号 / 引产物标记 / 引实测证据）逐条登记在
>   `NON_ASCII_COMMENT_EXEMPT`，**新增命中不得登记，须改写文本**；
> - **库模块禁 `print()`**（`python-coding-style.md` §4.6，2026-10-18 新增）：
>   `test_no_debug_prints_in_library_modules` 对 `yate/` 做 AST 扫描，每个
>   `print()` 调用的宿主函数名须落在 `PRINT_EXEMPT_SITES` 内——仅豁免
>   `cli.py::main` / `cli.py::_manage_extensions`（CLI 面向用户的 stdout 输出）与
>   `diagnostics.py::print_report` / `logs.py::warn` 两个自述职责的报告函数，
>   按「模块 + 宿主函数名」双重登记，同一文件内新增函数打 `print` 仍会失败；
>   `tools/` 全部 CLI 包不在扫描面（它们的 `print` 就是产品输出）。
>   **新增 CLI 助手若需输出，须先登记 `PRINT_EXEMPT_SITES`**——把维护成本显式化。
> - **源码禁本机家目录路径**（`doc-conventions.md` §五，2026-10-18 新增）：
>   `test_no_machine_local_home_paths_in_sources` 对 `yate/` + `tools/` + `tests/`
>   的 `.py` 逐行匹配 `HOME_PATH_PATTERN`，只拦 POSIX 家目录（`/home/<name>/`）、
>   macOS 家目录（`/Users/<name>/`）与 Windows 用户目录（`<Drive>:\Users\<name>\`）
>   三类**必然泄露作者机器布局**的绝对路径；`C:\Windows` 这类系统默认值、
>   `C:\tools\...` 这类示例、以及一切 URL 都不在拦截面（它们不指向任何人的家目录）。
>   匹配按**原始源码文本**做，因此注释、docstring、字符串字面量一视同仁；
>   豁免集合 `HOME_PATH_EXEMPT` 按「`(文件, 行号)`」登记且实测为空集
>   （唯一存量命中是 `tests/test_app_explorer.py` 里描述 CI runner 短路径 TEMP 的
>   注释，已改写）。**文档面（`.md`）刻意不设守卫**：`doc-conventions.md` §五 末条
>   规定存量文档不专项清扫，Markdown 中的历史真实路径按「随下次修改逐步迁移」处理
>   （2026-10-18 实测存量 42 处 / 21 个文件，登记为待办）。
>
> > **未落地项（2026-10-18 实测上报）**：计划中的第三条守卫「文档真实路径脱敏」
> > （`doc-conventions.md` §五 第 2 段）**在文档面未落地**。落地前的只读预演实测存量命中
> > **42 处 / 21 个文件**（`.trae/documents/` 15 个计划文档、`.trae/reviews/` 4 条评审
> > 记录、`yate/docs/lsp.{en,zh}.md` 各 1 处），与计划「存量命中为 0」的前提冲突。
> > 这些存量是历史文档的真实 worktree 路径与占位符形态混排，而
> > `doc-conventions.md` §五 末条明文规定「存量文档随下次修改逐步迁移，**不做专项
> > 清扫**」，故主代理裁定：**文档面不设守卫、存量不批量改**，只在源码面落地
> > `test_no_machine_local_home_paths_in_sources`（见上一条目）。Markdown 中的真实
> > 路径按「随下次修改逐步迁移」处理，登记为待办而非门禁。

### 6c. "N passed" 计数史（原 :840-842，逐字）

> **49 个用例逐条对照**（2026-11-30 post-merge 复测实测 `49 passed`；quickfix-nav wave-c 实测 `48 passed`；lsp-navigation wave-4 实测 `47 passed`；2026-11-20 为 `46 passed`；2026-11-19 为 `45 passed`；2026-11-18 为 `44 passed`，2026-11-16 为 `42 passed`，2026-11-12 为 `41 passed`，
> 2026-11-09 为 `38 passed`，2026-10-24 为 `37 passed`，2026-10-21 为 `36 passed`，
> 2026-10-18 为 `35 passed`，2026-10-17 为 `32 passed`）：

### 6d. §六 对照表被压缩的日期/流水括注（plan-d 压缩时迁出，逐字）

> - 行 22（#22）：`Screen[None]` 是唯一精确形态；2026-10-21 补登，此前漏在本表。
> - 行 38（#38）：2026-11-09 IKTPC2；负向演练：2026-11-12 multi-dim-review r3 单侧改 `parse_key("<f7>")` 字面量 → 守卫失败（AssertionError: vim.py）→ 还原通过，仓库惯例补登。
> - 行 39（#39）：2026-11-12 宏录制与回放 wave-2 plan-d。
> - 行 40（#40）：2026-11-12 宏录制与回放 wave-2 plan-d 断言集合长度为 6；2026-11-16 soft-wrap 波 IKVRXT 为 `editor_components/view.py` 登记豁免后扩至 7，断言 `editor.py` / `view.py` 均在 `SIZE_EXEMPT_FILES` 且与规则 §三.7 名单一致。
> - 行 42（#42）：2026-11-16 option-spec-unify wave-3；负向演练两处回归均令守卫失败后还原。
> - 行 43（#43）：2026-11-16 soft-wrap IKVRXT。
> - 行 44（#44）：!140 marks/jumplist。
> - 行 45（#45）：IKWNOG。
> - 行 46（#46）：2026-11-20 full-repo sweep 新增；lsp-navigation wave-4 复测 vim 1704 / editor 848 / manager 1168 三项同步；旧版三方比对为"§三.7 行数表 × `SIZE_EXEMPT_LINE_COUNTS` × `splitlines()` 实测"。
> - 行 47（#47）：lsp-navigation wave-4。
> - 行 48（#48）：quickfix-nav wave-b。
> - 行 49（#49）：2026-11-28 PR 评审修复波；旧子串断言在该场景恒绿。
> - 行 50（#50）：any-elimination Wave 6；初始 N1/N2/N3 共 10 个符号键。
> - 行 51（#51）：Wave 0 的只报告用例已移除，49 + 2 − 1 = 51。

### 6e. R12 devtools 桥接设计取证（原 :236-270，逐字）

> **devtools 桥接方案**（Textual 8.2.8 实证）：
>
> ```mermaid
> flowchart LR
>     A["业务模块 (L0-L3)<br/>log = tracing.get_logger(__name__)"] --> B["tracing 根 logger<br/>(stdlib logging, 'yate')"]
>     B -->|YATE_TRACE=1| C[trace 文件<br/>~/.yate/data/logs/]
>     B -->|"create_devtools_bridge (logs.py 工厂, tracing 闸门)"| D[devtools 控制台]
>     D -.->|devtools 未连接| E[静默丢弃]
>     C -.->|tracing 未设| E
>     style A fill:#bbdefb,color:#0d47a1
>     style B fill:#c8e6c9,color:#1a5e20
>     style D fill:#fff3e0,color:#e65100
> ```
>
> - **机制依据**：Textual 的 `App._logger = Logger(self._log, app=self)`——callable 写死为
>   devtools 写入器，**无回调/注入 API**；官方反向桥是 `textual.logging.TextualHandler`
>   （stdlib `logging.Handler`，`emit` 经 `active_app` 转发 devtools）。tracing 即 stdlib
>   logging，挂载即通；
> - **挂载点唯一**：`YateApp.on_mount`（L4 生命周期）以 `create_devtools_bridge()`
>   构造桥并挂到 `yate` 根
>   logger，`on_unmount` **按身份**摘除本实例所挂的 handler（多 App 实例互不误摘；
>   重挂载前先摘旧实例防泄漏），handler 跟随 App 实例生命周期，不进程级残留，
>   `stderr=False, stdout=False`（无 devtools 时绝不污染 TTY）；
> - **闸门语义（YATE_TRACE 单开关，2026-09-27 评审后收紧）**：挂到根 logger 的桥是
>   `yate/logs.py` 工厂内的 `_TracingGatedTextualHandler`——`emit` 先查
>   `tracing.is_enabled()`，**tracing 禁用
>   时 devtools 一并禁用**（未配置的 `yate` logger 有效级别继承 root 的 WARNING，
>   WARNING+ record 会到达每个 handler，闸门在 handler 层把它们全部挡下，devtools
>   通道零输出）；devtools 断连时 `TextualHandler.emit` 自查 `active_app` 后静默；
> - **例外登记**：无。扫描实证全仓唯一历史违规（`driver_windows.py` 经 `self.app.log`）
>   已随 R12 落地清除（commit `003263e`）；
> - **守卫**：§六「R12」条目（2026-09-28 核对修正：共 **4 个用例**——
>   `test_logging_never_touches_devtools_channel` / `test_ui_free_layers_do_not_import_textual_app`
>   两条 AST 静态取证，加 `test_devtools_bridge_follows_app_lifecycle` /
>   `test_devtools_bridge_forwards_only_while_tracing_enabled` 两条运行时用例；负向演练通过）。

- **何时可删**：仅保留最近 3 次复测计数，更早的删。
