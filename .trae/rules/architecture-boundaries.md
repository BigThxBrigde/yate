---
alwaysApply: true
scene: architecture
---

# yate 架构边界规则

本规则固化「分层重构」后的目标架构。完整方案与执行记录见
[`.trae/documents/app-layering-refactoring-plans/`](../documents/app-layering-refactoring-plans/overview.md)
（总纲 `overview.md` + `plan_a`…`plan_g`）。
**所有新增/修改代码都必须遵守，不得因为新功能而破坏这些边界。**

## 一、依赖方向（硬性规则）

```
L4 外壳：app.py（YateApp） / cli.py（唯一入口） / __main__.py（`python -m yate`
         入口 shim，仅 import cli；守卫 `_LAYER_RANKS` 已按 L4 计）
L3 调度：editor.py（Editor）/ editor_compose.py（Editor 组装工厂，2026-11-04
         big-module-split-2 wave-1 自 editor.py 迁出，`_LAYER_RANKS` 按 L3 计）/
         editor_dispatch.py（按键/鼠标分派函数，2026-11-04 big-module-split-2
         wave-2 自 editor.py 迁出，`_LAYER_RANKS` 按 L3 计）/
         actions.py / commands.py / flows/ 子包
         （completion_flows.py / prompt_flows.py / document_flows.py / window_flows.py /
         extension_flows.py / shell_flows.py / overlay_flows.py / whichkey_flows.py /
         lsp_sync.py / mouse_flows.py / hover_flows.py / chunked_flows.py /
         file_manager_flows.py（2026-11-02 命名统一波以新名首次补登，修复漏登漂移）/
         macro_flows.py（2026-11-12 宏录制与回放 wave-3 接线补登）/
         navigation_flows.py（2026-11-16 marks-jumplist wave-2 接入）/
         lsp_navigation_flows.py（2026-11-22 lsp-navigation wave-4 接入，
         import editor_components，已登记 UI_FROZEN_FILES）/
         quickfix_flows.py（quickfix-nav wave-c 接入，import
         editor_components.quickfix_panel，pr-review 修复波补登
         editor_components.find_replace 的 RevealFn 别名，已登记
         UI_FROZEN_FILES）/
         session_flows.py（session-persist wave-2 接入，import
         editor_components.panes，已登记 UI_FROZEN_FILES）/
         git_flows.py（git-integration plan-d 接入：git 轮询 L3 调度，
         不 import editor_components，免登记 UI_FROZEN_FILES）/
         file_watch_flows.py（file-watcher 任务接入：外部文件变更 stat 轮询与
         分流通知，不 import editor_components，免登记 UI_FROZEN_FILES）)/
         diagnostics.py（2026-11-20 full-repo sweep：改消费 L4 cli.py 注入的只读
         `DiagnosticsInput` 快照，不再反向 import `yate.editor`）/
         services/extensions/（子包：门面 __init__ + api / bridges / loader / lua 子模块；
         bridges 于 2026-11-20 再拆为 3 个域内模块的同名子包，见 R14）
L2 组件：editor_components/*
L1 会话与模型：session.py（EditorSession + 窗格树模型：Leaf / Split / ViewState / 树操作）/
         registries.py（依赖 keymaps.base 的 ActionContext，层级位于 keymaps 之上、
         actions/commands/editor 之下）/
         cmdline_completions.py（IKTBXC：自 flows/ 归位的根级 L1 纯函数，
         直接消费 L1 registries/session 与 L0 services/workspace；层秩登记见
         tests/test_architecture.py 的 _LAYER_RANKS）/
         keymaps/（2026-10-17 层秩切分：`keys.py` 属 **L0**（键位记法，零上层依赖）；
         `base.py` / `vim.py` / `vsc.py` / `registry.py` / `__init__.py` 属 **L1** ——
         `base.py` 持有 `ActionContext`（内含 `EditorSession`）与 `ActionFunc`，
         `registry.py` 持有 `KeymapSet`）
L0 叶子：editor_core / editor_lsp / editor_syntax / editor_term / keyproto /
        editor_sprites / logs / paths / config / yaterc.py / yaterc_options.py /
        services/* / keymaps/keys.py
        （2026-09-28 核对补入：`keyproto/` 键弦模型与 Windows 驱动、`editor_sprites/`
        屏保精灵数据/渲染，二者皆为纯 L0 叶包。
        2026-10-07 A2 定案：`keyproto/driver_windows.py` 经
        `keyproto/textual_internals.py` 收口 Textual 私有 API（升级 Textual 先查该文件）；
        `yate.logs` 为 R12 统一 tracing 的豁免依赖；
        2026-10-17 层秩切分（S-1）：键位记法下沉为 L0 单文件 `keymaps/keys.py`，
        `keymaps/` 其余收敛为 L1 —— 切分后 **L0 无任何向上连线**（`keyproto/key_codec.py`
        作为 L0 消费者改从 `keymaps/keys.py` 取记法），故本行不再登记 L0 例外；
        补入 `dist_meta.py`（stdlib-only：运行期供 `diagnostics.py`、构建期供 `pack/_common.py`）；
        补入 `yaterc.py` / `yaterc_options.py`（同经 R4 的 `UI_FREE_FILES` 单文件守卫面
        收口，守卫 `_LAYER_RANKS` 未单列故默认落 L0，本行与之一致））
插件：extensions/*（由 L4 外壳经 L3 services/extensions/loader.py 装载；只依赖
         services/extensions 门面暴露的 ExtensionAPI / ExtensionContext 与 L0 叶子，
         禁止 import editor / editor_components / app）
```

- **硬性依赖连线图**（2026-10-17 增补，2026-10-20 例外清零）：**实线**箭头是**允许**的
  依赖方向。除 L4 内的入口同层边（`__main__.py --> cli.py --> app.py`）外，其余一律
  **严格向下**；L2→L3 的最后一条例外（statusbar 读取扩展门面）已于 2026-10-20 随
  statusbar 解耦清除（见 R14 条目），`UPWARD_EDGES_FROZEN` 现为**空集**；
  图中**未画出的连线一律禁止**（含反向箭头与跨层跳跃），R1 / R3 / R4 / R5 / R11 / R14
  的禁线条款与 §六 49 个架构守卫用例共同构成本图的执法面。新增任何 import 连线前，
  先对照本图与 §一 各 R 条款；需要新增合法连线时必须先修订本图并补守卫用例。

```mermaid
flowchart TD
    subgraph L4["L4 外壳"]
        MAIN["__main__.py —— python -m yate 入口 shim（仅 import cli）"]
        CLI["cli.py —— 唯一入口"]
        APP["app.py —— YateApp"]
    end
    subgraph L3["L3 调度"]
        ED["editor.py —— Editor（组合与跨协作者操作）"]
        TABLES["actions.py / commands.py —— 内置表"]
        FLOWS["flows/* —— 流程模块"]
        DIAG["diagnostics.py"]
        EXTF["services/extensions/ —— 门面 + api/bridges/loader/lua"]
    end
    subgraph L2["L2 组件"]
        EV["editor_components/* —— 渲染 / 行为 / 主题自持"]
    end
    subgraph L1["L1 会话与模型"]
        SES["session.py（EditorSession + 窗格树）/ registries.py /
        keymaps/（base · vim · vsc · registry · __init__；keys.py 为 L0，见下）"]
    end
    subgraph L0["L0 叶子"]
        LEAVES["editor_core / editor_lsp / editor_syntax / editor_term / keyproto /
        editor_sprites / keymaps.keys / services/* / config / yaterc* / logs / paths /
        dist_meta"]
    end

    CLI -->|"R1：仅 cli 可 import app"| APP
    MAIN -->|"入口 shim：python -m yate"| CLI
    CLI -->|"启动期 rc / 日志（L0）"| LEAVES
    APP -->|"R7：装载内置表"| TABLES
    APP --> ED
    APP -->|"主题注册桥（N30 回调注入）"| EV
    TABLES -->|"R5：表 → editor，反向禁止"| ED
    ED -->|"组合组件（R9 传 id）"| EV
    ED -->|"流程模块（§三.8 接入清单）"| FLOWS
    CLI -.->|"R3：L4 注入 DiagnosticsInput 快照；diagnostics 不 import editor"| DIAG
    ED -->|"扩展门面（R14，14 名冻结）"| EXTF
    ED --> SES
    FLOWS -->|"R11：editor_components 耦合冻结登记"| EV
    FLOWS -->|"具体协作者注入"| LEAVES
    EV -->|"R3/R8：协作者或回调注入"| SES
    EV --> LEAVES
    SES -->|"R4：模型层 UI-free"| LEAVES
```

- **R1 — `YateApp` 是顶层，不被下层引用**：`yate/` 内只有 `cli.py` 允许 `import yate.app`。
- **R2 — 禁止"全应用协议"**：不得新增 `Protocol`。例外（**存量冻结白名单，共 4 个类**）：
  `editor_components/view.py::PaneRegistry`（本轮唯一新增：打断 `PaneHost ↔ EditorView` 的构造环，见 Plan B）、
  `editor_syntax/engine.py::SyntaxBackend`、`editor_syntax/ts_backend/backend.py::_TsPoint` / `_TsNode`
  （后三者先于本轮重构存在，属叶包内部；后两个是可选依赖 py-tree-sitter 的私有结构化类型）。
  需要共享状态时传**具体对象**。
- **R3 — `editor_components/*` 不得 import `yate.editor` / `yate.app`**：组件只接受具体协作者
  （`EditorSession` / `Workspace` / `PromptBar` / `LspManager` / `KeymapSet` / `Textual App`）
  或 `Callable` 回调。
- **R4 — `keymaps/*`、`services/*`、`keyproto/*`、`editor_sprites/*`、`editor_core/*`、`session.py`、`registries.py`、`config.py`、`yaterc.py`、`yaterc_options.py`、`dist_meta.py` 不得 import `editor_components`**。
  （2026-09-28 核对补入 `keyproto/*`、`editor_sprites/*`：二者已是
  `tests/test_architecture.py` `UI_FREE_PACKAGES` 的守卫面，规则文本此前漏列。）
  （IKTBXC 登记：根级 `cmdline_completions.py` 虽无 Textual 依赖，但按 §一归 L1
  会话/模型侧纯函数、不属于上述 L0 叶包与 `UI_FREE_FILES` 名单；其依赖方向由
  `tests/test_architecture.py` 的 `_LAYER_RANKS` 与 `test_no_unregistered_upward_imports`
  覆盖，此处名单分歧为有意，不是漏登。）
  （`config.py` 于 N30 加入：yaterc 主题能力由 L4 `cli.py` 以回调注入
  `load_config(register_theme=..., load_theme_paths=...)`，L0 不再反向拉起 L2 组件包。
  `yaterc.py` 于 2026-10-07 加入：自 `config.py` 拆出的加载器，同为 L0 单文件守卫面
  `UI_FREE_FILES`。`yaterc_options.py` 于 2026-10-08 加入：自 `yaterc.py` 拆出的
  选项解析器（big-module-split f 波），同为 L0 单文件守卫面 `UI_FREE_FILES`。）
- **R5 — 内置表单向**：`actions.py` / `commands.py` 可以 import `yate.editor`；反向禁止
  （`editor.py` 不得 import 它们，否则成环）。
- **R6 — 禁止 `TYPE_CHECKING`**：全仓库 **0 处**（已达成，架构测试拦截回归）。
- **R11 — 冻结 UI 耦合**：L3 流程模块（`flows/` 子包：`completion_flows.py` / `prompt_flows.py` /
  `document_flows.py` / `window_flows.py` / `extension_flows.py` / `shell_flows.py` /
  `overlay_flows.py` / `lsp_sync.py` / `mouse_flows.py` /
  `whichkey_flows.py` / `chunked_flows.py` / `file_manager_flows.py`（2026-11-02
  命名统一波以新名首次补登，修复漏登漂移）/
  `hover_flows.py`（其 `editor_components` 导入已在 `tests/test_architecture.py`
  的 `UI_FROZEN_FILES` 登记）/ `macro_flows.py`（2026-11-12 宏录制与回放 wave-3
  接线补登：**不** import `editor_components`，故不进 `UI_FROZEN_FILES`）/
  `navigation_flows.py`（2026-11-16 marks-jumplist wave-2 接入：import
  `editor_components`（marks_palette / panes），键已登记 `UI_FROZEN_FILES`）/
  `file_watch_flows.py`（2026-12-16 file-watcher wave-3 plan-d 接入：**不** import
  `editor_components`，故不进 `UI_FROZEN_FILES`）；
  2026-10-07 自根目录迁入，`completion.py`、`overlays.py` 同步更名为 `*_flows.py`）
  **允许** import `editor_components`（存量耦合，冻结；其中 `extension_flows.py` 实测不
  import `editor_components`，故不在 `UI_FROZEN_FILES` 白名单——2026-10-16 审计核对；
  IKTBXC 已将 `cmdline_completions.py` 迁出 flows/、归位为根级 L1 纯函数模块
  （直接消费 L1 `registries` / `session` 与 L0 `services/workspace.path_matches`），
  故不再列入 flows 枚举，`UI_FROZEN_FILES` 白名单一贯无此键）；
  禁止向上 import `yate.editor` / `yate.app`，且**新增** `editor_components` 导入必须先在
  `tests/test_architecture.py` 的 `UI_FROZEN_FILES` 白名单中登记（键为 `yate/` 下
  相对路径，flows/ 迁移后带 `flows/` 前缀；
  `document_flows.py` 于 editor-split wave-3 登记为 panes/explorer/commandline；
  `overlay_flows.py` 于 hex-view 波（IKQ2D5）追加 `yate.editor_components.hexview`
  （二进制文件回退 hex view 打开，DocumentFlows 经回调移交，自身不新增 editor_components 导入）；
  `window_flows.py` 于 wave-4 以同组面登记）。
  `whichkey_flows.py` 于 which-key 任务
  （[which-key-docs-plan-f](../documents/which-key-plans/which-key-docs-plan-f.md)）
  登记 `editor_components` / `editor_components.whichkey`，键见 `UI_FROZEN_FILES`。
  `navigation_flows.py` 于 marks-jumplist wave-2（issue IKUOCI，2026-11-16）以
  同组面登记 `editor_components` / `editor_components.marks_palette` /
  `editor_components.panes`（R11 先登记后 import）；
  `lsp_navigation_flows.py` 于 lsp-navigation wave-4 补登记
  `editor_components.commandline` / `hover_popup` / `lsp_chooser` / `panes`
  （R11 先 import 后登记的历史动作已发生，wave-4 补登记并在计划中记录）；
  `quickfix_flows.py` 于 quickfix-nav wave-c 先登记后 import：
  `tests/test_architecture.py` 的 `UI_FROZEN_FILES` 新键
  `flows/quickfix_flows.py`（`editor_components` /
  `editor_components.quickfix_panel`）先落盘，flow 才引入面板 import；
  pr-review 修复波为复用 `RevealFn` 新增
  `editor_components.find_replace` 导入，同批补登到该白名单。
  `session_flows.py` 于 session-persist wave-2（issue IL0UVG）先登记后
  import：`UI_FROZEN_FILES` 新键 `flows/session_flows.py`
  （`editor_components` / `editor_components.panes`——pane 树 snapshot /
  restore 耦合）先落盘，flow 才引入 `PaneManager` import。
- **R7 — 外壳装载内置表**：`YateApp.__init__` 调 `populate(editor.actions, editor)` 与
  `register_commands(editor.commands, editor)`。
- **R8 — 共享模型用具体对象**：跨层传递 `EditorSession` / `KeymapSet` / `ActionRegistry` /
  `CommandRegistry` 本身，不再为每个消费者定义窄协议。
- **R9 — 组件 id 归调度层**：`Editor` 构造 widget 时必须带上 id
  （`#sidebar` `#sidebar-head` `#explorer` `#editor-col` `#tabbar` `#breadcrumbs` `#terminal-dock` `#statusbar` `#which-key` `#hover-docs` `#quickfix-panel`），
  `compose()` 里再带上容器 id（`#body` `#bottom-dock` `#bottom`）。
  其中 `#statusbar`、`#which-key` 与 `#hover-docs` 只是 widget id，样式由组件自持、
  不被外壳 CSS 引用：`#statusbar` 对应 `yate/resources/status-bar.tcss`
  （组件 `DEFAULT_CSS` 均为打包 tcss 资源、经 `yate.paths.load_tcss` 装载，
  issue IKJHPH；类选择器 `StatusBar` 不变），`#which-key` 对应
  `yate/resources/which-key.tcss`（同 `#statusbar` 先例）；`#hover-docs` 由
  `yate/editor_compose.py` 传入，对应 `yate/resources/hover-popup.tcss`（同
  `#which-key` 先例）；
  其余 id 均被外壳 CSS 直接引用——该 CSS
  已不再内联于 `app.py`，而是打包资源 `yate/resources/app.tcss`
  （`YateApp.CSS = paths.load_tcss("app.tcss")`；公共加载器 `yate/paths.py` 的
  `load_tcss()` 供 L2 组件同源装载自有 tcss，如 `screensaver.tcss`；文件头注释即声明
  "selector ids are frozen by R9"）：改 id 必须同步改该 `.tcss` 文件。
  `FileManagerScreen` 的 `#file-manager*` 组 id（2026-11-07 起不再包含
  `#file-manager-head` 与三个 `*-head` 栏头：按用户反馈整行删除）由组件自持、
  清单见 `yate/resources/file-manager-screen.tcss` 头注释，不被外壳 CSS 引用，
  属于上述组件自持先例；新增或改名同样须同步该 `.tcss`。
- **R10 — 一次按键只派发一次**：`EditorView.on_key` 处理后 `event.stop()` / `prevent_default()`，
  未被消费的键不得冒泡到外壳二次派发。
- **R12 — 日志统一 tracing（2026-09-27）**：yate 内全部运行时日志一律走模块级
  `log = tracing.get_logger(__name__)`（含无 App 上下文的驱动线程 / worker / 回调）；
  **登记例外（2026-11-04，big-module-split-2）**：子包化模块可显式冻结门面级
  logger 名（如 `services/yxp/` 三子模块均用 `tracing.get_logger("yate.services.yxp")`），
  以保持子包化前后日志命名空间不变（caplog 断言依赖该名）；该形态须经
  结构守卫锁定（`tests/test_yxp_subpackage.py`），不得作为新建模块的默认写法；
  **禁止**为访问 Textual devtools 日志（`app.log` / widget `self.log`）而
  `import textual.app` 或为 `app` 属性补类型注解，业务代码不得直连 devtools 通道。
  devtools 可视化由 L4 `YateApp` 统一桥接：`textual.logging.TextualHandler`
  挂到 tracing 根 logger（回调模式；devtools 未连接或 tracing 未开启时零输出），
  L0 不因日志在 import 时引入 textual 依赖（闸门 handler 定义在 `yate/logs.py`
  的 `create_devtools_bridge()` 工厂里，`textual.logging` 由工厂内懒加载，
  `import yate.logs` 保持 stdlib-only 导入面）。

  **devtools 桥接方案**（Textual 8.2.8 实证）：

  ```mermaid
  flowchart LR
      A["业务模块 (L0-L3)<br/>log = tracing.get_logger(__name__)"] --> B["tracing 根 logger<br/>(stdlib logging, 'yate')"]
      B -->|YATE_TRACE=1| C[trace 文件<br/>~/.yate/data/logs/]
      B -->|"create_devtools_bridge (logs.py 工厂, tracing 闸门)"| D[devtools 控制台]
      D -.->|devtools 未连接| E[静默丢弃]
      C -.->|tracing 未设| E
      style A fill:#bbdefb,color:#0d47a1
      style B fill:#c8e6c9,color:#1a5e20
      style D fill:#fff3e0,color:#e65100
  ```

  - **机制依据**：Textual 的 `App._logger = Logger(self._log, app=self)`——callable 写死为
    devtools 写入器，**无回调/注入 API**；官方反向桥是 `textual.logging.TextualHandler`
    （stdlib `logging.Handler`，`emit` 经 `active_app` 转发 devtools）。tracing 即 stdlib
    logging，挂载即通；
  - **挂载点唯一**：`YateApp.on_mount`（L4 生命周期）以 `create_devtools_bridge()`
    构造桥并挂到 `yate` 根
    logger，`on_unmount` **按身份**摘除本实例所挂的 handler（多 App 实例互不误摘；
    重挂载前先摘旧实例防泄漏），handler 跟随 App 实例生命周期，不进程级残留，
    `stderr=False, stdout=False`（无 devtools 时绝不污染 TTY）；
  - **闸门语义（YATE_TRACE 单开关，2026-09-27 评审后收紧）**：挂到根 logger 的桥是
    `yate/logs.py` 工厂内的 `_TracingGatedTextualHandler`——`emit` 先查
    `tracing.is_enabled()`，**tracing 禁用
    时 devtools 一并禁用**（未配置的 `yate` logger 有效级别继承 root 的 WARNING，
    WARNING+ record 会到达每个 handler，闸门在 handler 层把它们全部挡下，devtools
    通道零输出）；devtools 断连时 `TextualHandler.emit` 自查 `active_app` 后静默；
  - **例外登记**：无。扫描实证全仓唯一历史违规（`driver_windows.py` 经 `self.app.log`）
    已随 R12 落地清除（commit `003263e`）；
  - **守卫**：§六「R12」条目（2026-09-28 核对修正：共 **4 个用例**——
    `test_logging_never_touches_devtools_channel` / `test_ui_free_layers_do_not_import_textual_app`
    两条 AST 静态取证，加 `test_devtools_bridge_follows_app_lifecycle` /
    `test_devtools_bridge_forwards_only_while_tracing_enabled` 两条运行时用例；负向演练通过）。
- **R13 — 组件自持主题与滚动条注入（2026-09-27，theme-ownership T1/T2 治理）**：
  主题着色的所有权归 L2 组件——组件在挂载或收到主题广播时自行读 `theme.active()`
  上色；L3 `Editor` 只触发 `theme.set_theme(name)`（内部经 `theme.subscribe()` 回调
  列表 1:N 广播），**禁止**直改 widget 样式（`.styles.background` /
  `.styles.scrollbar_*`）或定义 `apply_theme` / `update_sidebar_head` 类转发方法；
  Textual 主题注册（`app.register_theme` / `get_theme_variable_defaults`）仍归 L4 外壳。
  滚动条渲染器只允许 per-widget 实例注入
  （`editor_components.scrollbars.apply_slim_scrollbars(widget)`），**禁止**类级
  `ScrollBar.renderer = ...` 进程级 monkey-patch（ClassVar 赋值会泄漏到同进程
  全部 Textual App，含测试嵌套）。
  **守卫**：§六「T1 / T2」条目（theme-ownership Plan D 新增两条用例）。
- **R14 — 扩展系统机件子包化（2026-10-13，Gitee IKK4K6 note_51571449）**：
  扩展系统机件仅居于 `yate/services/extensions/` 子包（门面 `__init__.py` + `api.py` /
  `bridges.py` / `loader.py` / `lua/`）；门面导入路径 `yate.services.extensions` 不变
  （14 个公共名再导出**冻结**，插件与手册按名导入零破坏），内部子模块为非公共 API——
  yate 内代码（extensions 包自身除外）只可 `from yate.services.extensions import <公共名>`，
  直引 `api` / `bridges` / `loader` / `lua` 子模块视为违规（2026-10-20 statusbar 解耦后
  **零例外**，原 `EXTENSION_SUBMODULE_FROZEN` 白名单已删除）；`tests/**` 直测内部机件，
  不在拦截面。`yate/services/events.py`（editor 直用的通用事件枢纽）与 `user_setup.py`
  非扩展机件，不随迁。
  **L2→L3 例外清零**（2026-10-20）：原例外（`editor_components/statusbar.py` 取门面公共名
  `ExtensionLoader` 与 `UiExtensionBridge` 渲染扩展状态段）已随 statusbar 解耦移除——
  状态栏改注入两个回调（各 bar 半区的 `(id, provider)` 段快照 + 已装载扩展计数），
  边界上只传纯数据与可调用，L2 不再 import 任何 L3 名字；§六 的层秩守卫
  `UPWARD_EDGES_FROZEN` 同步置为**空集**，L2 新增到 L3 的连线必须先在本条登记。
  `yate/services/yxp/`（`.yxp` 包装卸逻辑子包，2026-11-04 big-module-split-2
  子包化，门面路径不变）**不随迁**本扩展子包：它不含扩展运行时耦合，
  归属仍为 `services/`（与 `events.py` / `user_setup.py` 同理）。
  **守卫**：§六「R14」条目（两条用例：直引拦截（零例外）+ 门面 14 名冻结）。
- **R15 — 滚动条与弹窗主题一致（2026-10-24，hex-enh wave-1，issue IKINF3）**：
  所有可滚动组件（`ScrollView` / `VerticalScroll` / `HorizontalScroll` /
  `ScrollableContainer` / `Tree` / `RichLog` / `ListView` 子类，含弹窗 `Screen`
  内的滚动容器）必须在挂载时调 `apply_slim_scrollbars`、在主题绘制路径调
  `apply_scrollbar_theme`（均出自 `editor_components/scrollbars.py`），与 explorer
  滚动条（IKINF3 细滑块 + 主题调色板）保持视觉一致。
  **守卫**：§六 #37 `test_scrollable_widgets_apply_theme_scrollbar_pair`
  （AST 动态扫描 `yate/editor_components/**/*.py`（含子包；2026-11-02 filemgr 子包迁移波
  由非递归 glob 收紧为 rglob——非递归扫描会漏掉迁入子包的模块）：定义了基类命中
  `SCROLLABLE_BASES`
  的类的模块必须同时出现两调用；豁免集 `SCROLLBAR_EXEMPT` 初始为空）。

## 二、分层职责

| 层 | 可以做什么 | 不可以做什么 |
|---|---|---|
| `YateApp`（L4） | Textual 生命周期、`CSS`（装载 `yate/resources/app.tcss`）、主题桥（`get_theme_variable_defaults` / `theme.*` 注册）、驱动选择（`get_driver_class`）、事件转发与空闲探测（`on_event`）、装载内置表 | 不持有业务状态、不实现业务操作（屏保只由外壳"轮询 + 触发 action"，画面与精灵渲染分别归 `editor_components/screensaver.py` 与 `editor_sprites/*`） |
| `Editor`（L3） | 组合模型/服务/组件，实现横跨多个协作者的"操作" | 不做渲染、不做文本算法、不直接持有 widget 内部状态 |
| 表与流程模块（L3） | 把内置能力登记进注册表（`populate` / `register_commands`）；把单一流程独立成模块（`flows/completion_flows.py`、根级 L1 `cmdline_completions.py`、`diagnostics.py`） | 不被 `editor.py` 反向导入 |
| `editor_components/*`（L2） | 自己的渲染、行为与主题着色（自持，R13），自持滚动条主题（R15），构造注入具体协作者或回调 | 不 import `yate.editor` / `yate.app`；不直连 LSP 状态 |
| `EditorSession` / `KeymapSet` / 注册表（L1） | 文档、标签、搜索、键映射集合（`keymaps/` 除 L0 记法 `keys.py` 外整体在本层）、动作与命令容器、**窗格状态模型**（`Leaf` / `Split` / `ViewState` + 树纯操作，无 UI） | 不 import `editor_components`、不碰 Textual |
| 叶子（L0） | 纯逻辑（编辑器内核、LSP 客户端、语法、终端模拟、键弦模型与 Windows 驱动 `keyproto/*`、屏保精灵数据与纯渲染 `editor_sprites/*`、配置、日志、路径、shell、workspace、字体、空闲跟踪 `services/idle_tracker.py`、dist 元数据 `dist_meta.py`、键位记法 `keymaps/keys.py`） | 不 import 上层（2026-10-17 切分后：零例外） |

## 三、接口与代码形态设计

1. 不建中央接口文件、不建"公共类型层"（`app_features/*`、`interfaces.py`、`*Protocol` 命名均已废止）。
2. 需要"能力"时：优先传**具体对象**；确实是 1:1 回调时用 `Callable` 类型别名或 `*Ui` 记录
   （如 `KeyUi`、`PromptCompleter`），不引入协议类。
3. 禁止用 `Any` / `# type: ignore` 掩盖类型不匹配（pyright strict 必须真正成立）。
4. 读写分离：读状态用只读属性 / 查询方法；只有真正的命令才用操作方法。
5. 包 `__init__.py` 分层约定（2026-10 评审 A1 定案，三层表述）：
   ① 包根**默认惰性**：不 re-export 子模块符号，避免 `import yate.X` 连带加载整层；
   ② UI / 服务包（`editor_components` / `services`）**禁止** re-export（现状惯例成文化，
   `editor_components/__init__.py` 与 `services/__init__.py` 的"deliberately not re-exported"
   声明为范本）；**唯一例外**：`editor_components/theme/__init__.py` 作为主题广播枢纽与门面再导出
  （big-module-split d 波产物，2026-10-17 审计登记，模块 docstring 已自述），
  `services/extensions/__init__.py` 门面（R14 冻结 14 名插件导入路径，
  2026-10-29 arch-sec-audit 审计登记，docstring 已自述例外），以及
  `services/yxp/__init__.py` 门面（big-module-split-2 子包化，冻结
  `yate.services.yxp` 导入路径与测试缝再导出，docstring 已自述例外，
  2026-11-12 multi-dim-review r3 补登）同为登记例外，
  不视为本款禁止项；
   ③ 纯 L0 叶包（`editor_core` / `editor_lsp` / `editor_syntax` / `editor_term`）
   允许**有限** re-export 作为插件公共 API 面（插件手册明文示例
   `from yate.editor_syntax import LangSpec`），且**重量级实现模块**（如
   `editor_lsp.manager`）不得进包根；例外须在各包 `__init__.py` docstring 注明
   （守卫：`test_leaf_package_reexports_carry_exception_note`、
   `test_editor_lsp_package_root_is_light`）。`keymaps` 自 2026-10-17 起整体属 **L1**
   （`keys.py` 除外），其包根 re-export 仍按本款登记并受同一守卫检查。
6. **能用函数实现的就不造类**：内置表（`populate` / `register_commands` / `load_startup_extensions`）、
   纯计算（`cmdline_completions` / `format_report` / `mode_chip` / `fuzzy_match`）、数据操作
   （`session.py` 的 `find_leaf` / `replace_node` …）一律用函数。
7. **文件体量阈值处置（2026-10-07，评审 A11）**：单文件超过 **800 行**触发处置评审。
   守卫面自 2026-10-09 起覆盖 `yate/` 与 `tools/`（`tests/` 不设限）。
   - 拆分判定：多职责混合型**必拆**（判据：模块 docstring 无法用一句话概括，或文件含
     ≥2 个互不引用的职责块）；单一职责长文件可登记豁免。
   - 豁免名单（登记即合规；修改文件时须同步更新行数。名单与
     `tests/test_architecture.py` 的 `SIZE_EXEMPT_FILES` 守卫集合**两处同步维护**，
     big-module-split 各波拆分完成后同步收缩）：
     `keymaps/vim.py`（2026-10-16 审计复测 1184 行；which-key 波 2026-10-20
     复测 1361 行；global-review-fixes 波 2026-10-22 复测 1480 行，新增
     VISUAL 前缀与整行操作符；pr-review 修复波 2026-10-23 复测 1528 行，
     新增 VISUAL count 累积与重复查找，
     motion/operator/text-object 单一键映射域；2026-11-05 multi-dim-review r2
     复测 1531 行；2026-11-12 multi-dim-review r3 复测 1534 行；2026-11-18
     soft-wrap IKVRXT 合入 !140 后复测 1595 行；2026-11-20 full-repo sweep
     复测 1678 行；lsp-navigation wave-4（vim 模式接入 gd / gr / K
     导航分支与帮助行）复测 1704 行；quickfix-nav wave-c 复测 1729 行
     （quickfix 三键接入），维持豁免）、
     `editor_components/file_manager/screen.py`（LF 风格文件管理器三栏屏单一职责
     （FileManagerScreen 一个类及其私有辅助：布局/_reload 管线/预览接线/
     键位/prompt/盘符状态机均围绕同一屏状态，无互不引用职责块），
     2026-10-31 file-manager 任务（issue IKRZ41）评审修复波 F1 登记
     888 行（splitlines 守卫口径）：B1 启动竞态接线（call_after_refresh +
     is_attached 守卫重试）+ M1 盘符虚拟层状态机 + M4 会话同步回调注入越线；
     2026-11-02 filemgr-wrapup plan-a 包迁移（issue IKS4CT，见
     [`filemgr-wrapup-plans`](../documents/filemgr-wrapup-plans/overview.md)）：
     平铺三件套收进 `editor_components/file_manager/` 子包（screen/model/keys），
     迁移时复测 882 行；2026-11-02 plan-b 增量刷新波复测 954 行
     （目录级列表缓存 + m11 预览记忆化越线）；同日 review-fixes 波
     docstring 增补后复测 963 行；2026-11-06 filemgr-theme-beautify 波
     （栏头 / 边框 / 整行高亮 / 主题图标调色板 / 三段状态栏接线）
     复测 1044 行；同日用户视觉修订波（去外框 / 去路径标题 / 页头页脚
     背景改 $surface）复测 1041 行；2026-11-07 用户反馈第四波（删除页眉整行
     与 `_refresh_headers`）复测 1018 行；2026-11-12 multi-dim-review r3
     复测 1017 行，维持豁免；     2026-11-30 git-integration plan-c
     re-measure 1030 lines（注入 git_kind 端点与 _rebuild_rows 着色）；
     2026-12-02 plan-h re-measure 1043 lines（新增 refresh_git_colors
     轻量重绘入口）；2026-12-03 pr-review re-measure 1047 lines（新增
     _restore_index 卸载态守卫）；同日 perf-render-hotpath flake-fix 波
     复测 1049 lines（守卫由 is_mounted 收紧为 is_attached，pop 后的
     deferred 回调不再命中 detached DOM）；2026-12-07 deferred-restore fix
     re-measure 1051 lines（守卫追加列表 pane 先于屏幕剪枝时的目标 widget
     附着检查））、
     `editor_core/buffer.py`（文本模型/撤销/多点原语单一职责，2026-10-10
     评审后由口径注记上提正式名单；2026-10-16 审计复测 1069 行，维持豁免；
     chunked-loading-text-plan-b 波 2026-10-25 复测 1192 行，新增 locked
     写锁卫语句与 chunked 填充原语（fill_lines / rows_loaded /
     extend_placeholders），维持豁免；hex-review-fixes 波 2026-10-26
     复测 1224 行（filled_rows 水位线改为 bisect 区间表），维持豁免；
     perf-audit-fixes 波 2026-10-26 复测 1565 行（撤销改行区间 delta、
     结构性增删行标脏覆盖到末行、take_dirty_range/dirty_range 契约），
     维持豁免）、
     `editor_syntax/langdefs.py`（2026-10-12 登记 813 行，multi-dim-review 波
     2026-10-31 复测 841 行，语言注册表声明式数据
     单一职责；full-review-fixes 新增两个测试缝存取器后越线，拆分会触碰
     big-module-split plan-a 钉死的原地 patch 语义，零行为收益）、
     `editor_lsp/manager.py`（2026-11-09 lsp-hover-docs wave-2 登记 875 行
     （`splitlines()` 守卫口径；基线 797 行）：server 生命周期 / 文档同步 /
     补全 / 诊断 / hover 请求编排同属 LSP 请求编排单一职责，plan-d 新增
     78 行后越线；迁出新模块会破坏 manager 对 `_clients` / `_open` 的封装，
     故按本节「单一职责长文件可登记豁免」登记，并与
     `tests/test_architecture.py` 的 `SIZE_EXEMPT_FILES` 两处同步。该模块曾于
2026-10-08 big-module-split f 波拆分后出名单，见下方「已出名单」；
2026-11-12 multi-dim-review r3 复测 879 行（本轮 m5 didOpen 日志修复后
883 行）；2026-11-20 full-repo sweep 复测 893 行（诊断热路径改用 per-row
索引）；lsp-navigation wave-4（navigation / chooser 请求编排并入）
复测 1168 行，维持豁免；2026-12-03 perf-render-hotpath plan-e re-measure
1258 lines（`notify_edit` 的 double-insurance 全文比对改为廉价门：
pending 脏区间直接布防去抖、跳过 O(全文) 行快照，区间被渲染消费后才
回退精确比对），维持豁免；2026-12-16 any-elimination pr-review M1 把
`_unwrap_completion` 悬挂式签名改为规范多行，复测 1259 行，维持豁免；
2026-12-16 fix-smoke-worker-teardown 在 `ensure_client` /
`on_document_shown` / `notify_edit` 增加 `_shutting_down` 早退门控
（拆解后拒绝新客户端裸任务与去抖句柄），复测 1275 行，维持豁免）、
`editor.py`（2026-11-12 宏录制与回放 wave-3 接线登记：新增
`MacroFlows` 类属性注解 / `_build_macro_flows` 工厂接线 / StatusBar
`recording_label` 回调 / 组装顺序注释后，`splitlines()` 实测 807 行
（基线 800 行），越过 800 行阈值；2026-11-16 soft-wrap 波（issue IKVRXT）
新增 `wrap_enabled` 注入 / `set_soft_wrap` / `toggle_soft_wrap` /
`move_display_line`（含 visual 选区 `select` 转发）后复测 840 行；2026-11-18 marks-jumplist 合流后复测 844 行，维持豁免；`Editor` 是 L3 单一职责薄委托
（组装 + 跨协作者操作），拆分无行为收益，故按本节「单一职责长文件可
登记豁免」登记，并与 `tests/test_architecture.py` 的
`SIZE_EXEMPT_FILES` 两处同步；行数由 wave-3 执行阶段实测回填；
2026-11-16 marks-jumplist wave-2 增量（NavigationFlows 类属性注解 /
import / 组装顺序注释，+4 行）后实测 811 行；2026-11-18 两波合流后复测
844 行（soft-wrap 840 + marks +4）；lsp-navigation wave-4 复测 848 行；
quickfix-nav wave-c（QuickFixFlows / QuickFixPanel / QuickFixList 类属性
注解 + show/hide_quickfix + compose/on_mount 接线 + 组装顺序注释）复测
868 行，维持豁免），
`editor_components/view.py`（2026-11-16 soft-wrap 波（issue IKVRXT）接线
WrapLayout 后 `splitlines()` 实测 816 行（基线 668 行）；2026-11-18 marks-jumplist
合流后复测 824 行；2026-11-20 full-repo sweep 复测 878 行：`EditorView` 单一职责渲染器（render_line span-window /
虚拟尺寸 / 鼠标映射 / 光标曝光 / gj-gk 显示行移动均围绕同一视图渲染状态），
wrap 渲染属其渲染职责，拆出 mixin 会与 render_line / mouse / cursor 深度耦合
且违反 issue「不重构分层与高亮缓存架构」约束，故按本节「单一职责长文件可
登记豁免」登记，并与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_FILES` 两处
同步（守卫集合扩至 7 项，`test_editor_size_exemption_is_registered` 断言同步为 7）；
2026-11-30 git-integration plan-c re-measure 911 lines（注入 git_marks 端点与
gutter 单格 git mark）；2026-12-01 评审迭代波 re-measure 916 lines（gutter
删除行钳位改为每渲染行一次性预计算 `clamped` 集合，成员查询 O(1)）；
2026-12-03 perf-render-hotpath plan-d re-measure 932 lines（每渲染行的 clamp
集合构建上移为 `_clamped_deleted` 方法，按 `LineMarks` 身份 + `line_count`
memo 化，渲染行只做集合成员查询））、
`commands.py`（2026-12-07 session-persist wave-3 plan-d 登记：新增五个
会话命令（`:mksession` / `:loadsession` / `:listsession` / `:delsession` /
`:recent`）与两个 `:set` applier 后 `splitlines()` 实测 854 行（基线
795 行）；主代理迭代波补 issue 4.4 的 `[NAME]` 可选语义（空参
`:mksession` / `:loadsession` 直走默认槽）后 re-measure 858 行；内置
`:` 命令注册表单一职责——闭包 + `reg` 声明式数据，拆表会
破坏 R7 钉死的单表形态，故按本节「单一职责长文件可登记豁免」登记，并与
`tests/test_architecture.py` 的 `SIZE_EXEMPT_FILES` 两处同步））。

   **Current measured line counts (2026-11-30, `splitlines()` guard口径)**:
   此表由 `tests/test_architecture.py::test_size_exemption_line_counts_match_rule`
   逐项比对；任何豁免文件改动后必须同步本表与 `SIZE_EXEMPT_LINE_COUNTS`。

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

   - 2026-12-18 arch-audit wave-1 plan-b re-measure 897 lines
     (`commands.py`: `_FILETYPE_KEYS` removed, `_set_value_source` table
     lookup added, `:set` completer dynamic branches now dispatch through
     the spec-declared `value_source`; 与 `tests/test_architecture.py` 的
     `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-16 file-watcher wave-3 plan-d re-measure 1055 lines
     (`editor.py`: `file_watch_flows` 类属性注解 / `_build_file_watch_flows`
     工厂 / 组装顺序注释 / `on_mount` timer 武装 / `on_unmount` teardown /
     `set_file_watch_enabled` 开关单一路径；同批 `commands.py` re-measure
     889 lines：`file_watch` / `file_watch_interval` 两个 `:set` applier +
     `:reload` 命令登记；与 `tests/test_architecture.py` 的
     `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-16 fix-smoke-worker-teardown re-measure 1275 / 1013 splitlines
     (`editor_lsp/manager.py`: `_shutting_down` early-return gates in
     `ensure_client` / `on_document_shown` / `notify_edit`;
     `editor.py`: `on_unmount` flips `_mounted` first so every flow-side
     gate is live during teardown; 与 `tests/test_architecture.py` 的
     `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-16 master merge re-measure after both features landed:
     `editor.py` 1060 lines (file-watcher 1055 plus 5 lines from the
     `_mounted` flip in `on_unmount`), `editor_lsp/manager.py` 1275 lines,
     `commands.py` 889 lines; `SIZE_EXEMPT_LINE_COUNTS` synced to these
     measured values.
   - 2026-12-11 multi-dim-review wave-3 re-measure 971 splitlines
     (`view.py`: `_WELCOME_SNAPSHOT_INTERVAL` named constant replacing the
     1 Hz literal, so the real-sleep test can monkeypatch it to 0;
     与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-11 multi-dim-review wave-1 re-measure 870 splitlines
     (`commands.py`: `from functools import partial` import for
     `_loadsession` coroutine-function payload;
     与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-10 session-optin-restore re-measure 869 lines
     (`commands.py`: `_apply_session_restore` applier + SET_APPLY entry;
     与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-10 session-bugfix re-measure 1008 lines
     (`editor.py`: `refresh_explorer_chrome` / `set_explorer_visible`
     restore-time explorer-chrome seams; 与 `tests/test_architecture.py`
     的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-09 welcome-recents plan-a re-measure 968 lines
     (`view.py`: `welcome_data` provider 注入端点、1Hz 节流的
     `_welcome_snapshot`、`render_line` / `_welcome_lines` 双调用点传数、
     `_welcome_cache` 键型扩为三元组；与 `tests/test_architecture.py`
     的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-09 welcome-recents plan-a re-measure 993 lines
     (`editor.py`: `make_view` 传 `welcome_data`、`_welcome_data` 快照
     方法与 `WelcomeData` import；与 `tests/test_architecture.py`
     的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-07 session-persist wave-3 plan-d re-measure 854 lines
     (`commands.py`: 五个会话命令闭包与 reg 登记 + `session_persist` /
     `mru_size` 两个 `:set` applier 与 SET_APPLY 追加；与
     `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)；
     同日主代理迭代波（issue 4.4 `[NAME]` 可选语义）re-measure 858 lines。
   - 2026-12-07 session-persist wave-2 plan-b re-measure 979 lines
     (`editor.py`: `SessionFlows` 类属性注解 / import / 组装顺序注释 /
     `on_mount` 恢复挂点与 `_reconcile_restored_session` 异步薄方法 /
     `on_unmount` 保存挂点与 MRU 钩子退订；与 `tests/test_architecture.py`
     的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填)。
   - 2026-12-01 git-integration 评审迭代波 re-measure 935 lines（`editor.py`：
     新增 `set_git_enabled` 公共方法承接 `:set git_enable` 的置位 / 武装 /
     即时 poll / 重绘 / 提示单一路径，`commands.py::_apply_git_enable` 收缩
     为委托；与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS`
     同步回填）。
   - 2026-11-30 git-integration plan-d re-measure 907 lines（`editor.py`：
     `git_flows` 类属性注解 / `_build_git_flows` 组装序列 / `make_view`
     `git_marks` 注入 / `on_mount` `set_interval` / `on_unmount` teardown；
     与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同步回填）。
   - 2026-10-09 复核口径修正：`Measure-Object -Line` 不计空行，
     实际行数以 `splitlines()`（守卫口径）为准——`buffer.py` 据此复测
     820 行维持豁免（2026-10-10 多光标 wave-3 复测 994 行、评审修复后
     1051 行，同日上提至上方正式名单；同日第四轮 AI 评审复测 1061 行，
     O7 docstring 折行增一行后定稿 1062 行）。
   - 已出名单：`editor_syntax/regex_backend.py`（2026-10-08 big-module-split
     a 波：语言定义迁入 `regex_langdefs.py`——2026-10-09 上提为包顶层
     `langdefs.py`，见 §六 #28；拆分后两文件均低于阈值）；
     `editor_components/diffview.py` + `diff_pane.py`（2026-10-08 big-module-split b 波
     拆分；2026-11-03 进一步子包化为 `diff/screen.py` + `diff/pane.py`，两文件均低于阈值）；
     `editor_components/view.py`（2026-10-08 big-module-split c 波：高亮与
     欢迎页迁入 `highlighting.py` / `welcome.py`，拆分后三文件均低于阈值）；
     `editor_components/theme.py`（2026-10-08 big-module-split d 波：主题数据/校验/
     Textual 桥迁入 `themes.py`、字符几何迁入 `cells.py`、自定义主题文件
     加载迁入 `theme_files.py`，原文件保留广播枢纽并作门面再导出，
     拆分后四文件均低于阈值；2026-11-03 进一步子包化为 `theme/`：
     `__init__.py` + `theme/themes.py` + `theme/files.py`，`cells.py` 留根，
     门面导入路径不变）；
     `editor_term/emulator.py`（2026-10-08 big-module-split e 波：调色板与
     按键映射迁入 `palette.py` / `keys.py`，拆分后三文件均低于阈值）；
     `editor_lsp/manager.py`（2026-10-08 big-module-split f 波：线格式解析
     迁入 `parsing.py`，状态编排留在原文件，两文件均低于阈值；
     2026-11-09 lsp-hover-docs wave-2 因新增 hover 请求封装复测 875 行，
     按单一职责重新登记豁免，见上方正式名单）；
     `yaterc.py`（2026-10-08 big-module-split f 波：选项提取/校验迁入
     `yaterc_options.py`，rc 发现与 exec 循环留在原文件，两文件均低于阈值）；
     `services/extensions.py`（2026-10-11 extensions-split：798 行临阈值
     预防性拆分，原文件保留门面再导出冻结插件导入路径，四文件均低于阈值）；
     `config.py` 拆分后 310 行（2026-10-07 A9，加载器迁入 `yaterc.py`），
     不再需要豁免；
     `yate/editor.py`（2026-11-04 big-module-split-2，issue IKSFMQ：组装工厂
     迁出 `editor_compose.py`、按键/鼠标分派迁出 `editor_dispatch.py`，
     `Editor` 留薄委托，拆分后 800 行，摘除豁免并登记 `_LAYER_RANKS` L3）；
     `tools/pack/wiki.py`（2026-11-04 big-module-split-2，issue IKSFMQ：
     子包化 `tools/pack/wiki/`（lint/sources/publish/translate/report/run +
     门面 `__init__`），门面路径与 `python -m tools.pack wiki` 语义不变，
     七文件均低于阈值）；
     `services/yxp.py`（2026-11-04 big-module-split-2，issue IKSFMQ：子包化
     `services/yxp/`（manifest/install/records + 门面 `__init__` 再导出），
     `yate.services.yxp` 导入路径不变，消费者零改动，四文件均低于阈值）。
   - 负面清单：`logs.py`（2026-10-16 审计复测 690 行）明确不拆——crash/tracing/devtools 桥三服务内聚，
     模块 docstring 已论证共存理由。
8. **新增 L3 流程模块接入清单（评审 A18）**：保持构造显式注入，**不建共享 context 类型**
   （§三.1 红线）：
   1. 模块命名 `*_flows.py`、类名 `*Flows`（同步适配器按动词命名如 `LspSync`，见 §五命名守卫）；
   2. 在 `editor.py` 声明类属性（纯类型注解，由 `_build_*` 工厂在首次使用前赋值；
      全仓实践不写 `None` 初值，评审 G2 措辞订正）；
   3. 在对应 `_build_*` 工厂内构造，注入具体协作者与回调（不得持有 App 句柄，
      守卫 `test_flow_modules_hold_no_app_handle`）；
   4. 更新 `Editor.__init__` 组装顺序注释；
   5. 如需 `editor_components` 导入，先登记 `tests/test_architecture.py` 的 `UI_FROZEN_FILES`（R11）；
   6. 同步 §一 L3 清单与本清单。
   （2026-11-12 宏录制与回放 wave-3 已按上述 6 条接入 `macro_flows.py`：
   `Editor.macro_flows` 类属性注解 + `_build_macro_flows` 工厂注入 `session`
   / `dispatch_raw` / `notify` + 组装顺序注释 + 不 import `editor_components`
   故免登记 `UI_FROZEN_FILES` + §一 L3 清单已同步；`editor.py` wave-3 实测
   807 行，2026-11-16 soft-wrap 波（IKVRXT）复测 840 行，按 §三.7 登记豁免，
   守卫集合 `SIZE_EXEMPT_FILES` 两处同步。）
   （2026-11-16 marks-jumplist wave-2 已按上述 6 条接入 `navigation_flows.py`：
   `Editor.navigation_flows` 类属性注解 + `_build_pane_stack` 工厂注入 `session`
   / `panes` / `activate_doc` / `push_overlay` / `message` / `refresh` +
   组装顺序注释 + 先登记 `UI_FROZEN_FILES` 新键再加 import + §一 L3 清单与本
   清单已同步；`editor.py` 增量后实测 811 行，§三.7 豁免维持；2026-11-18
   两波合流后复测 844 行，豁免继续维持。）
   （2026-11-30 git-integration plan-d 已按上述 6 条接入 `git_flows.py`：
   `Editor.git_flows` 类属性注解 + `_build_git_flows` 工厂（`_build_models`
   之后注入 L0 `GitService` 与 `spawn=app.run_worker` / `mounted` /
   workspace_root provider / 三个 repaint 回调——lambda 惰性解引用，widgets
   未构造时安全）+ 组装顺序注释 + `Editor.on_mount` 按 IdleTracker 形状
   `set_interval`（poll 自守卫：`git_enable` / root 非空 / 在途去重）+
   `on_unmount` 链首先停 timer 再退订事件钩子 + 不 import `editor_components`
   故免登记 `UI_FROZEN_FILES` + §一 L3 清单与本清单已同步；`editor.py`
   增量后实测 907 行，§三.7 表与 `SIZE_EXEMPT_LINE_COUNTS` 同步回填。）
   （2026-12-07 session-persist wave-2 plan-b 已按上述 6 条接入
   `session_flows.py`：`Editor.session_flows` 类属性注解 + `_build_pane_stack`
   内 `attach_pane_stack` 之后调用的 `_build_session_flows` 工厂（注入
   config / session / workspace / events / `document_flows.open_for_restore`
   / panes / `pane_host.reconcile` / `documents_closed` /
   `explorer_tree.refresh_tree` / message / mounted，工厂尾部直接订阅
   `DOCUMENT_ACTIVATED` 的 MRU 钩子）+ 组装顺序注释 + 先登记
   `UI_FROZEN_FILES` 新键再加 import + §一 L3 清单与本清单已同步；
   `editor.py` 增量后实测 979 行，§三.7 表与 `SIZE_EXEMPT_LINE_COUNTS`
   同步回填；评审迭代波（B1 target 优先级闸门 + M2 loadsession
   open-pass 前移）后 re-measure 979 行，两处再同步。）
   （2026-12-16 file-watcher wave-3 plan-d 已按上述 6 条接入
   `file_watch_flows.py`：`Editor.file_watch_flows` 类属性注解 +
   `_build_file_watch_flows` 工厂（注入 config / session / events /
   `spawn=app.run_worker` / `mounted` / message / refresh_ui）+ 组装
   顺序注释 + 不 import `editor_components` 故免登记
   `UI_FROZEN_FILES` + §一 L3 清单与本清单已同步；`editor.py` 增量后
   实测 1055 行，§三.7 表与 `SIZE_EXEMPT_LINE_COUNTS` 同步回填。）

## 四、跨模块交互

| 场景 | 规定机制 |
|---|---|
| 1:1 操作 / 查询 | 直接调用具体协作者的方法（`session` / `workspace` / `lsp` / widget） |
| 1:N 低频广播 | 回调列表或构造注入的回调（如 `EditorSession(on_closed=...)`、`TabBar(on_activate=...)`、`theme.subscribe(listener)` 返回退订函数） |
| L0 需要 UI 能力 | 构造参数注入 `Callable`（N30 模式：`load_config(register_theme=..., load_theme_paths=...)`，由 L4 `cli.py` 传入 `editor_components.theme` 同名函数；缺省 `None` = headless） |
| L3 需要外壳能力 | 语义能力注入（issue IKJB0Q）：**动词**=绑定方法注入（`spawn=app.run_worker` / `push_screen=app.push_screen`），pyright 在接线处自动推导完整签名；**状态查询**=Editor 语义 `Callable`（`has_modal_screen` / `explorer_focused` / `current_screen`）。`editor.py` 是 L3 唯一 `App[None]` 持有者与能力分发点，流程模块不得持有 App 句柄（守卫：§六「能力注入」条目） |
| UI 事件 | Textual messages（`on_key` / `Input.Submitted` / `MouseDown` 等） |
| 异步任务 | Textual `App.run_worker(...)`；调度层提供 `*_later` 便捷入口（如 `open_path_later`）；防抖定时用 `asyncio.get_running_loop().call_later` |
| 日志（含无 App 上下文的线程/worker/回调） | 模块级 `log = tracing.get_logger(__name__)`（R12）；devtools 可见性由 L4 `TextualHandler` 桥提供，业务代码不直连 `app.log` / `self.log` |
| 插件注册 | `ActionRegistry` / `CommandRegistry` / `Keymap.add_binding`（经 `ExtensionContext` 暴露）；`setup` 失败由 loader 统一快照-恢复回滚（A13 定案：registries 的 `unregister` / Keymap 的 `remove_binding` + `ExtensionAPI` 作用域记录） |

- **禁止**：全局 EventBus、字符串事件名、下层直接读写高层私有状态（`app._xxx`）。
- 新增信号的门槛：出现 ≥3 处"通知方不知道谁在监听且订阅者动态增删"的场景后再评估，
  且保持同线程同步派发。

## 五、新增功能自检清单

提交前逐项确认：

- [ ] 依赖方向向下：没有 `import yate.app`、没有导入上层实现类？
- [ ] 状态放在正确的层：文档 / 标签 / 搜索 → `EditorSession`；键映射 → `KeymapSet`；
      动作与 `:` 命令 → `ActionRegistry` / `CommandRegistry`；窗格树模型（`Leaf` / `Split` /
      `ViewState` + 树纯操作）→ `session.py`（L1，不得挪回 `editor_components`，也不得新建类型层）？
- [ ] 组件行为写在组件内部（自持），而不是加回 `Editor` 或外壳？
- [ ] `Editor` 只新增"横跨多个协作者的操作"；单一流程已拆成独立模块（参照 `flows/completion_flows.py`，接入清单见 §三.8）？
- [ ] 没有新增 `Protocol`（除 `PaneRegistry`）、`TYPE_CHECKING`、`# type: ignore`？
      `Any` 默认禁写：注解位 `Any` 必须落在 `ANY_REGISTRY` 登记（§六 #50/#51 守卫执法）？
- [ ] 没有使用 `*Feature` / `*Host` / `*Ops` / `*Delegate` / `*Controller` 命名？
      （白名单：`PaneHost`、`PaneManager`、`LspManager`；流程模块按职责命名：
      UI 流程编排一律 `*Flows`，同步适配器按动词命名如 `LspSync`；
      存量流程模块已统一为 `ShellFlows` / `CompletionFlows` / `OverlayFlows`）
- [ ] 新 widget 需要外壳 CSS 时，id 已由 `Editor` 传入（R9），且已同步
      `yate/resources/app.tcss`（外壳 CSS 现为该打包资源，非 `app.py` 内联字符串）？
- [ ] 新按键路径不会造成二次派发（R10）？
- [ ] 按键分支只消费自己真正处理的键，未识别的键 fall-through 到后续分发，不无条件 `return True`
      （历史缺陷：补全弹窗曾吞掉全部按键，`Ctrl+S` / `Ctrl+Z` 失效）？
- [ ] 日志走 tracing（R12）：没有 `self.log` / `self.app.log` 调用，没有为日志而
      import `textual.app`？
- [ ] 主题与滚动条归组件自持（R13）：没有在 L3 直改 widget `.styles.*` 着色、
      没有类级 `ScrollBar.renderer` patch、新主题感知组件已订阅
      `theme.subscribe` 自行上色？
- [ ] 新可滚动组件已调 `apply_slim_scrollbars` + `apply_scrollbar_theme`（R15）？
- [ ] `python -m pyright yate/ tests/ tools/ pack/` 零诊断、`python -m pytest tests/ -q -n auto` 全绿？

## 六、防回归

`tests/test_architecture.py` 已落地 **51 个用例**（2026-12-14 any-elimination
新增 2 条守卫（Wave 0 的报告用例同时移除，净 +1）：`test_any_annotations_are_registered`
AST 扫 `yate/**/*.py` 注解位（参数 / 返回 / 变量注解 / PEP 695 `type` 别名值，
含字符串前向引用展开）的 `Any`，每个命中必须落在 `ANY_REGISTRY`
（键 `相对路径#符号/字段名`，值非空英文理由，初始为 N1/N2/N3 三类共 10 个符号键）；
`test_any_registry_has_no_dead_entries` 反向断言每个登记键仍有活注解，防"改完代码
忘删登记"的注释失真回归；两条守卫均已负向演练判红后还原。quickfix-nav wave-b
新增 1 条守卫 `test_quickfix_keys_are_shared_and_identical`：AST 断言
vsc / vim 的 `build_bindings` 各自引用共享常量 `QUICKFIX_NEXT_KEY` /
`QUICKFIX_PREV_KEY` / `QUICKFIX_PANEL_KEY` 且不写 `"<alt-j>"` /
`"<alt-k>"` / `"<alt-q>"` 字面量，运行时断言各键解析到
`quickfix_next` / `quickfix_prev` / `quickfix_open`；quickfix-nav
wave-c 同步 §三.7 行数表为实测（vim 1729 / editor 868）；
此前 lsp-navigation wave-4
新增 1 条守卫 `test_lsp_navigation_keys_are_shared_and_identical`：AST 断言
vsc / vim 的 `build_bindings` 各自引用共享常量（vim：`GOTO_DEF_KEY` /
`FIND_REFS_KEY` / `HOVER_POPUP_KEY`；vsc：`GOTO_DEF_VSC_KEY` /
`FIND_REFS_VSC_KEY` / `HOVER_POPUP_KEY`）且不写 `"gd"` / `"gr"` /
`"<alt-g>"` / `"<alt-r>"` / `"<shift-k>"` 字面量，运行时断言各键解析到
`goto_definition` / `find_references` / `show_hover_docs`；同波补登记
`UI_FROZEN_FILES` 键 `flows/lsp_navigation_flows.py` 并把 §三.7 行数表
同步为实测（vim 1704 / editor 848 / manager 1168）；此前 2026-11-20
full-repo sweep
新增 `test_size_exemption_line_counts_match_rule`：7 个豁免文件的实测行数与
§三.7 表、可执行映射三方一致；此前 2026-11-19 toggle-comment IKWNOG
实测 `45 passed`；新增 `test_toggle_comment_keys_are_shared_and_identical`：
vsc / vim 的 `build_bindings` 都引用 `TOGGLE_COMMENT_KEY` / `TOGGLE_KEYMAP_KEY`
且不写字面量，两套表同一 raw 键解析到 `toggle_comment`、同一 chord 名解析到
`toggle_keymap`；已做单侧字面量负向演练确认失败后还原）。此前 2026-11-18 pr-review
实测复核为 `44 passed`；soft-wrap IKVRXT
新增 `test_soft_wrap_key_is_shared_and_identical`、!140 marks/jumplist 新增
`test_jumplist_keys_are_shared_and_identical`；2026-11-16 option-spec-unify
wave-3 新增 1 条守卫 `test_option_definitions_have_single_source`）；
此前 2026-11-12 为 41（宏录制与回放
wave-2 plan-d 新增 3 条守卫：`test_macro_keys_are_shared_and_identical` /
`test_editor_size_exemption_is_registered` /
`test_macro_take_pending_count_is_defined_on_both_keymaps_and_vsc_is_one`；
此前 2026-11-09 为 38（IKTPC2 新增统一 hover 键位漂移守卫
`test_hover_key_is_shared_and_identical` 一条）；
2026-10-24 为 37（新增 R15 可滚动组件滚动条接线守卫一条）；
2026-10-21 为 36，2026-10-18 为 35：
新增非 ASCII 注释 / `print()` 调试 / 本机家目录路径守卫三条，此前 2026-10-17 为 32；
用例清单见文末对照）：

- **R1** 仅 `cli.py` 可 `import yate.app`（`app.py` 自身豁免）；
- **R2** 全仓（yate + tests + tools）无 `AppProtocol`；`yate/interfaces.py` 不存在；
  除 4 个冻结白名单外无任何 `Protocol` 类；
- **R3** `editor_components/*` 不 import `yate.editor` / `yate.app`（子模块前缀匹配，不误伤 `editor_core` /
  `editor_lsp` / `editor_syntax` / `editor_term`）；`yate/app_features/` **目录**不存在（只删 `__init__.py`
  不够：残留目录会被当作空命名空间包导入，掩盖删除）；
- **R4** `keymaps/*`、`services/*`、`keyproto/*`、`editor_sprites/*`、`editor_core/*`、`dist_meta.py`、`session.py`、
  `registries.py`、`config.py`、`yaterc.py`、`yaterc_options.py` 不 import `editor_components`
  （严格 0 违规；`config.py` 为 N30 新增守卫面，`yaterc.py` 为 2026-10-07 A9 拆分加入，
  `yaterc_options.py` 于 2026-10-08 big-module-split f 波加入，`keyproto/*`、`editor_sprites/*` 于
  2026-09-28 核对补入，守卫面见 `tests/test_architecture.py` 的
  `UI_FREE_PACKAGES` / `UI_FREE_FILES`；负向验证过拦截有效）；
  （R4 是 **UI 耦合**约束，与层秩无关：`keymaps/*` 同时是 UI-free 面与该包按文件切分的
  L0/L1 混合面，见 §一。）
- **窗格模型归 L1**（`test_pane_model_lives_in_l1_session`）：`Leaf` / `Split` / `ViewState` 与
  `find_leaf` 等树操作由 `session.py` 拥有；`editor_components/` 只 import、不再重导出
  （`editor_components/pane_types.py` 已删除，`panes.py` 无 backward-compatibility 重导出段）；
- **R11** `flows/completion_flows.py` / `flows/mouse_flows.py` /
  `flows/chunked_flows.py` / `flows/file_manager_flows.py`
  不向上依赖，`editor_components` 导入必须落在冻结集合内；
- **support_mouse 闸门**（issue IKJRFK，2026-10-08 新增）：
  `test_support_mouse_gate_lives_in_app_on_event` 文本断言闸门（`support_mouse` 判定）
  必须位于 `YateApp.on_event` 中 `await super().on_event(event)` 之前——禁用态在
  Textual 转发（含内建 widget 与 Click 合成）前丢弃一切 MouseEvent；
- **R5** `editor.py` 不 import `yate.actions` / `yate.commands`；
- **R7** 只有 `app.py` 导入内置表，且 `YateApp.__init__` 调用
  `populate(self.editor.actions, self.editor)` / `register_commands(self.editor.commands, self.editor)`；
- **R6** 全仓无 `TYPE_CHECKING`；
- **日志惰性格式**（`test_log_calls_use_lazy_percent_formatting`）：`log.*` 调用禁止 f-string
  消息（AST 拦截，python-coding-style 4.6）；
- **R12** yate 全仓无 `self.log` / `self.app.log` devtools 通道访问（AST 取证，docstring
  提及不误报）；  UI-free L0（`keymaps/*` `services/*` `keyproto/*` `editor_sprites/*`
  `editor_core/*` `dist_meta.py` `session.py` `registries.py` `config.py` `yaterc.py` `yaterc_options.py`
  `logs.py`，见
  `tests/test_architecture.py` 的 `UI_FREE_PACKAGES` / `UI_FREE_FILES`）不 import `textual.app`；
  另有两条运行时用例：`test_devtools_bridge_follows_app_lifecycle`（挂载期恰好 1 个
  handler、`on_unmount` 按身份摘除）与
  `test_devtools_bridge_forwards_only_while_tracing_enabled`（tracing 关闭时闸门阻断、
  开启时转发 1 条）；
- **T1**（`test_no_class_level_scrollbar_renderer_patch`）全仓禁止类级
  `ScrollBar.renderer = ...` 进程级 patch（正则锚定行首，`widget.vertical_scrollbar.renderer`
  等带接收者的实例赋值不误伤）；注入统一走 `editor_components.scrollbars.apply_slim_scrollbars(widget)`；
- **T2**（`test_editor_does_not_paint_widget_styles`）`editor.py` 无 `def apply_theme` /
  `def update_sidebar_head` / `.styles.background =` / `.styles.scrollbar_`（文本断言；
  Editor 自有的布局职责如 terminal dock 高度不误伤）；
- **注册表归属**（langdefs 上提，2026-10-09 新增）：`editor_syntax` 的语言注册表归包顶层
  `langdefs.py` 所有，`regex_backend` 与 `ts_backend` 平行依赖它；
  `ts_backend/*` 禁止 import `regex_backend`（守卫：§六 #28）；
- **能力注入**（issue IKJB0Q，2026-09-30 新增两条）：`test_app_annotations_are_precise`
  AST 扫 `yate/**` 禁 `App[Any]` / `App[object]` 下标（`App[None]` 是唯一精确形态）；
  `test_flow_modules_hold_no_app_handle` AST 扫 `yate/*.py` 顶层与 `yate/flows/*.py`
  （排除 `editor.py`）
  禁 `self.app` 属性链——动词与查询都是注入能力，Editor 是 L3 唯一 App 句柄持有者。
  两条均经负向演练（临时回填违规确认拦截后还原）；
- **命名守卫** yate 下标识符不得为 `*Feature` / `*Host` / `*Ops` / `*Delegate` /
  `*Controller` / `AppProtocol`
  （白名单：`PaneHost`；`*Manager` 允许。流程模块按职责命名：UI 流程编排一律
  `*Flows`，同步适配器按动词命名如 `LspSync`，禁新增 `*Controller`）。
- **回调别名**（issue IKJUWP，2026-10-07 新增一条）：
  `test_callable_aliases_use_type_statements` AST 扫 `yate/**` 的**模块级与类级**
  赋值——`X = Callable[...]`、`X: Callable[...] = ...`、`typing.Callable[...]`、
  字符串前引号写法，以及藏在模块级 `if` / `while` / `try` 里的同类绑定——一律判违规，
  必须写成 PEP 695 `type X = ...`（`ast.TypeAlias` 节点）；同时禁
  `typing.TypeAlias` / `TypeAliasType` 导入（3.12 上二者都多余）。
  **不在拦截范围**：函数体内的实例属性（`self._hook: Callable[...] = None`）与
  "元素是回调的数据表"（`dict[str, Callable[...]]`）——它们不是别名定义，
  按 §三.6 与 R-C 保持内联。负向演练过：6 类违规全部拦截，3 类放行形态零误伤。
- **R14**（扩展机件子包化，2026-10-13 新增两条）：`test_extension_machinery_hides_behind_facade`
  AST 扫 `yate/**`（排除 `services/extensions/` 包自身；`tests/` 不在扫描面）禁直引
  `yate.services.extensions.{api,bridges,loader,lua}`——2026-10-20 statusbar 解耦后
  **零例外**（原 `EXTENSION_SUBMODULE_FROZEN` 白名单已删除），并断言三个旧机件模块
  与 `services/lua/` 目录不复存在；
  `test_extension_facade_exports_the_frozen_plugin_names` 运行时断言门面 `__all__`
  恒为 14 名白名单（`EXTENSION_FACADE_NAMES`）且逐名可解析。
- **代码注释与 docstring 的 ASCII 纪律**（`misc-rules.md` §四，2026-10-18 新增）：
  `test_comments_and_docstrings_stay_ascii` 扫描 `yate/` + `tools/` + `tests/`
  的 `COMMENT` token 与模块/类/函数 docstring，拒绝 CJK 统一表意文字、CJK 与全角
  标点及 `§`（U+00A7）/ `°`（U+00B0）排版符号；被测数据里的非ASCII 字符串字面量
  不拦截（它们是断言输入，不是注释），ASCII 与其它拉丁/希腊字母放行。存量 5 处
  引述型命中（引规则编号 / 引产物标记 / 引实测证据）逐条登记在
  `NON_ASCII_COMMENT_EXEMPT`，**新增命中不得登记，须改写文本**；
- **库模块禁 `print()`**（`python-coding-style.md` §4.6，2026-10-18 新增）：
  `test_no_debug_prints_in_library_modules` 对 `yate/` 做 AST 扫描，每个
  `print()` 调用的宿主函数名须落在 `PRINT_EXEMPT_SITES` 内——仅豁免
  `cli.py::main` / `cli.py::_manage_extensions`（CLI 面向用户的 stdout 输出）与
  `diagnostics.py::print_report` / `logs.py::warn` 两个自述职责的报告函数，
  按「模块 + 宿主函数名」双重登记，同一文件内新增函数打 `print` 仍会失败；
  `tools/` 全部 CLI 包不在扫描面（它们的 `print` 就是产品输出）。
  **新增 CLI 助手若需输出，须先登记 `PRINT_EXEMPT_SITES`**——把维护成本显式化。
- **源码禁本机家目录路径**（`doc-conventions.md` §五，2026-10-18 新增）：
  `test_no_machine_local_home_paths_in_sources` 对 `yate/` + `tools/` + `tests/`
  的 `.py` 逐行匹配 `HOME_PATH_PATTERN`，只拦 POSIX 家目录（`/home/<name>/`）、
  macOS 家目录（`/Users/<name>/`）与 Windows 用户目录（`<Drive>:\Users\<name>\`）
  三类**必然泄露作者机器布局**的绝对路径；`C:\Windows` 这类系统默认值、
  `C:\tools\...` 这类示例、以及一切 URL 都不在拦截面（它们不指向任何人的家目录）。
  匹配按**原始源码文本**做，因此注释、docstring、字符串字面量一视同仁；
  豁免集合 `HOME_PATH_EXEMPT` 按「`(文件, 行号)`」登记且实测为空集
  （唯一存量命中是 `tests/test_app_explorer.py` 里描述 CI runner 短路径 TEMP 的
  注释，已改写）。**文档面（`.md`）刻意不设守卫**：`doc-conventions.md` §五 末条
  规定存量文档不专项清扫，Markdown 中的历史真实路径按「随下次修改逐步迁移」处理
  （2026-10-18 实测存量 42 处 / 21 个文件，登记为待办）。

> **未落地项（2026-10-18 实测上报）**：计划中的第三条守卫「文档真实路径脱敏」
> （`doc-conventions.md` §五 第 2 段）**在文档面未落地**。落地前的只读预演实测存量命中
> **42 处 / 21 个文件**（`.trae/documents/` 15 个计划文档、`.trae/reviews/` 4 条评审
> 记录、`yate/docs/lsp.{en,zh}.md` 各 1 处），与计划「存量命中为 0」的前提冲突。
> 这些存量是历史文档的真实 worktree 路径与占位符形态混排，而
> `doc-conventions.md` §五 末条明文规定「存量文档随下次修改逐步迁移，**不做专项
> 清扫**」，故主代理裁定：**文档面不设守卫、存量不批量改**，只在源码面落地
> `test_no_machine_local_home_paths_in_sources`（见上一条目）。Markdown 中的真实
> 路径按「随下次修改逐步迁移」处理，登记为待办而非门禁。

**49 个用例逐条对照**（2026-11-30 post-merge 复测实测 `49 passed`；quickfix-nav wave-c 实测 `48 passed`；lsp-navigation wave-4 实测 `47 passed`；2026-11-20 为 `46 passed`；2026-11-19 为 `45 passed`；2026-11-18 为 `44 passed`，2026-11-16 为 `42 passed`，2026-11-12 为 `41 passed`，
2026-11-09 为 `38 passed`，2026-10-24 为 `37 passed`，2026-10-21 为 `36 passed`，
2026-10-18 为 `35 passed`，2026-10-17 为 `32 passed`）：

| # | 用例 | 守卫项 |
|---|---|---|
| 1 | `test_no_app_protocol` | R2 |
| 2 | `test_interfaces_module_is_gone` | R2 |
| 3 | `test_no_new_protocols` | R2（4 类白名单） |
| 4 | `test_no_type_checking` | R6 |
| 5 | `test_only_cli_imports_app` | R1 |
| 6 | `test_editor_components_does_not_import_upward` | R3 |
| 7 | `test_app_features_package_is_gone` | R3 |
| 8 | `test_keymaps_services_and_models_stay_ui_free` | R4 |
| 9 | `test_collaborators_keep_widget_coupling_frozen` | R11 |
| 10 | `test_editor_does_not_import_action_tables` | R5 |
| 11 | `test_shell_loads_the_builtin_tables` | R7 |
| 12 | `test_no_banned_identifier_names` | 命名守卫 |
| 13 | `test_pane_model_lives_in_l1_session` | 窗格模型归 L1 |
| 14 | `test_log_calls_use_lazy_percent_formatting` | 日志惰性格式 |
| 15 | `test_logging_never_touches_devtools_channel` | R12 |
| 16 | `test_ui_free_layers_do_not_import_textual_app` | R12 |
| 17 | `test_devtools_bridge_follows_app_lifecycle` | R12 |
| 18 | `test_devtools_bridge_forwards_only_while_tracing_enabled` | R12 |
| 19 | `test_no_class_level_scrollbar_renderer_patch` | T1 |
| 20 | `test_editor_does_not_paint_widget_styles` | T2 |
| 21 | `test_app_annotations_are_precise` | 能力注入（禁 `App[Any]` / `App[object]`） |
| 22 | `test_screen_annotations_are_precise` | 能力注入（禁 `Screen[Any]` / `Screen[object]`，`Screen[None]` 是唯一精确形态；2026-10-21 补登，此前漏在本表） |
| 23 | `test_flow_modules_hold_no_app_handle` | 能力注入（流程模块禁 `self.app`） |
| 24 | `test_editor_lsp_package_root_is_light` | §三.5（A1：包根不连带加载 `editor_lsp.manager`） |
| 25 | `test_leaf_package_reexports_carry_exception_note` | §三.5（A1：叶包 re-export 须带例外注明） |
| 26 | `test_callable_aliases_use_type_statements` | 回调别名（IKJUWP：PEP 695 `type` 语句） |
| 27 | `test_support_mouse_gate_lives_in_app_on_event` | support_mouse 闸门（IKJRFK：App 层单点禁用鼠标） |
| 28 | `test_source_files_within_size_threshold` | 文件体量阈值（A11：>800 行须登记豁免，`SIZE_EXEMPT_FILES` 镜像 §三.7 名单） |
| 29 | `test_ts_backend_never_imports_regex_backend` | 注册表归属（langdefs 平行依赖：ts_backend 禁借 regex_backend） |
| 30 | `test_no_relative_imports` | 绝对导入（IKKS4C：全仓禁 `from .X`，包内引用写全路径；§六清单此前漏登，2026-10-13 补齐） |
| 31 | `test_extension_machinery_hides_behind_facade` | R14（扩展机件仅居 `services/extensions/`：禁直引子模块 + 旧路径不复存在） |
| 32 | `test_extension_facade_exports_the_frozen_plugin_names` | R14（门面 14 名白名单冻结，逐名可解析） |
| 33 | `test_no_unregistered_upward_imports` | 层秩向上连线（2026-10-20 statusbar 解耦后 `UPWARD_EDGES_FROZEN` 为**空集**：全仓零向上连线，`extensions/` 跳过） |
| 34 | `test_comments_and_docstrings_stay_ascii` | 代码注释 ASCII 纪律（misc-rules §四：拒 CJK / 全角 / 排版符号，字符串字面量放行；存量 5 处引述型命中登记 `NON_ASCII_COMMENT_EXEMPT`） |
| 35 | `test_no_debug_prints_in_library_modules` | 库模块禁 `print()`（coding-style §4.6：`yate/` AST 扫描，按「模块 + 宿主函数名」豁免 CLI 与两个报告函数；`tools/` 不在扫描面） |
| 36 | `test_no_machine_local_home_paths_in_sources` | 源码禁本机家目录路径（doc-conventions §五：`yate/`+`tools/`+`tests/` 逐行匹配，仅拦 `/home/<name>/`、`/Users/<name>/`、`<Drive>:\Users\<name>\`；系统默认值与 URL 不在拦截面；文档面刻意不设守卫，存量按「随下次修改迁移」） |
| 37 | `test_scrollable_widgets_apply_theme_scrollbar_pair` | R15（可滚动组件滚动条接线：AST 递归扫 `yate/editor_components/**/*.py`，定义了基类命中 `SCROLLABLE_BASES` 的类的模块必须同时调 `apply_slim_scrollbars` + `apply_scrollbar_theme`；豁免集 `SCROLLBAR_EXEMPT` 初始为空） |
| 38 | `test_hover_key_is_shared_and_identical` | AC2 统一键位漂移守卫（2026-11-09 IKTPC2：AST 断言 vsc / vim 的 `build_bindings` 都引用 `HOVER_DOC_KEY` 且无 `<f7>` 字面量；运行时断言两套表同一 raw 键都解析到 `show_hover_docs`，防止只改一侧；负向演练：2026-11-12 multi-dim-review r3 单侧改 `parse_key("<f7>")` 字面量 → 守卫失败（AssertionError: vim.py）→ 还原通过，仓库惯例补登） |
| 39 | `test_macro_keys_are_shared_and_identical` | AC3 宏键位漂移守卫（2026-11-12 宏录制与回放 wave-2 plan-d：AST 断言 vsc / vim 的 `build_bindings` 都引用 3 个 `MACRO_*_KEY` 共享常量且无 `<f10>` / `<f11>` / `<f12>` / `<f7>` 字面量；运行时断言两套表同一 raw 键解析到同一宏动作名） |
| 40 | `test_editor_size_exemption_is_registered` | §三.7 体量豁免两处同步（2026-11-12 宏录制与回放 wave-2 plan-d 断言集合长度为 6；2026-11-16 soft-wrap 波 IKVRXT 为 `editor_components/view.py` 登记豁免后扩至 7，断言 `editor.py` / `view.py` 均在 `SIZE_EXEMPT_FILES` 且与规则 §三.7 名单一致） |
| 41 | `test_macro_take_pending_count_is_defined_on_both_keymaps_and_vsc_is_one` | L1 count 口径守卫（2026-11-12 宏录制与回放 wave-2 plan-d：断言 `Keymap` / `VimKeymap` 两侧均定义 `take_pending_count`、`VscKeymap` 继承缺省恒 1） |
| 42 | `test_option_definitions_have_single_source` | 选项定义单一来源（2026-11-16 option-spec-unify wave-3：文本断言 `config.py` 持有 `OPTION_SPECS` 且 `terminal_height` 的 `(3, 40)` 只在此声明，`yaterc_options.py::_extract_options` 遍历该表且不再内联逐项校验，`commands.py::_make_set_completer` 走 `set_option_value_candidates` 且无 `("vsc", "vim")` 字面量；负向演练两处回归均令守卫失败后还原） |
| 43 | `test_soft_wrap_key_is_shared_and_identical` | AC 统一键位漂移守卫（2026-11-16 soft-wrap IKVRXT：AST 断言 vsc / vim 的 `build_bindings` 都引用 `SOFT_WRAP_KEY` 且无 `<alt-z>` 字面量；运行时断言两套表同一 raw 键解析到 `toggle_soft_wrap`） |
| 44 | `test_jumplist_keys_are_shared_and_identical` | AC 统一键位漂移守卫（!140 marks/jumplist：AST 断言 vsc / vim 的 `build_bindings` 都引用 `JUMPLIST_*_KEY` 共享常量；运行时断言两套表同一 raw 键解析到同一跳转动作名） |
| 45 | `test_toggle_comment_keys_are_shared_and_identical` | IKWNOG 注释/切键位漂移守卫（AST 断言两套表 `build_bindings` 共引 `TOGGLE_COMMENT_KEY` / `TOGGLE_KEYMAP_KEY` 且不写 `\x1f` 等字面量；运行时断言 raw 键统一为 `toggle_comment`、chord 名统一为 `toggle_keymap`） |
| 46 | `test_size_exemption_line_counts_match_rule` | 2026-11-20 full-repo sweep：§三.7 的 7 个豁免文件行数表、`SIZE_EXEMPT_LINE_COUNTS` 与 `splitlines()` 实测三方逐项一致；键集等于 `SIZE_EXEMPT_FILES`（lsp-navigation wave-4 复测 vim 1704 / editor 848 / manager 1168 三项同步） |
| 47 | `test_lsp_navigation_keys_are_shared_and_identical` | LSP 导航键位漂移守卫（lsp-navigation wave-4：AST 断言 vsc / vim 的 `build_bindings` 各自引用共享常量 `GOTO_DEF_KEY` / `FIND_REFS_KEY` / `GOTO_DEF_VSC_KEY` / `FIND_REFS_VSC_KEY` / `HOVER_POPUP_KEY` 且不写 `"gd"` / `"gr"` / `"<alt-g>"` / `"<alt-r>"` / `"<shift-k>"` 字面量；运行时断言两套表对应键解析到 `goto_definition` / `find_references` / `show_hover_docs`，vim 的 gd / gr 帮助行解析到同名动作） |
| 48 | `test_quickfix_keys_are_shared_and_identical` | quickfix 键位漂移守卫（quickfix-nav wave-b：AST 断言 vsc / vim 的 `build_bindings` 都引用 `QUICKFIX_NEXT_KEY` / `QUICKFIX_PREV_KEY` / `QUICKFIX_PANEL_KEY` 且不写 `"<alt-j>"` / `"<alt-k>"` / `"<alt-q>"` 字面量；运行时断言两套表对应键解析到 `quickfix_next` / `quickfix_prev` / `quickfix_open`） |
| 49 | `test_support_mouse_gate_after_forward_would_fail_the_guard` | support_mouse 闸门负向演练（2026-11-28 PR 评审修复波：对演练用的错误源码断言 AST 行号比较判红，证明 #27 守卫对「闸门排在转发之后」回归有判别力；旧子串断言在该场景恒绿） |
| 50 | `test_any_annotations_are_registered` | any-elimination Wave 6：AST 扫 `yate/**/*.py` 注解位（参数 / 返回 / 变量注解 / `type` 别名值，含字符串前向引用）的 `Any`，每个命中必须落在 `ANY_REGISTRY`（键 `相对路径#符号/字段名`、值非空英文理由；初始 N1/N2/N3 共 10 个符号键），未登记即红 |
| 51 | `test_any_registry_has_no_dead_entries` | any-elimination Wave 6 反向守卫：`ANY_REGISTRY` 每个键仍能在源码找到活注解位，防"改完代码忘了删登记"的注释失真回归（Wave 0 的只报告用例已移除，49 + 2 − 1 = 51） |

架构测试失败 = 阻塞合并，不得用豁免注释绕过。

## 七、与其它规则的关系

- 本规则是**架构边界**的权威来源。`python-coding-style.md` 中旧有的 `TYPE_CHECKING` 条款
  （§1.3 / §3.2 / §4.3）已按本规则修订，二者冲突时以本规则为准。
- 架构决策变更必须**同步更新**本规则与
  `.trae/documents/app-layering-refactoring-plans/`（总纲 + 对应 Plan）。
- 前序重构（拆分并移除 `AppProtocol`）的方案文档：
  [`.trae/documents/split-app-protocol-plan.md`](../documents/split-app-protocol-plan.md)；其产物
  `app_features/` 已在本轮 Plan D 删除。
