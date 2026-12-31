---
alwaysApply: true
scene: architecture
---

# yate 架构边界规则

本规则固化「分层重构」后的目标架构。完整方案与执行记录见
[`.trae/documents/app-layering-refactoring-plans/`](../../.trae/documents/app-layering-refactoring-plans/overview.md)
（总纲 `overview.md` + `plan_a`…`plan_g`）。
**所有新增/修改代码都必须遵守，不得因为新功能而破坏这些边界。**

本文件只携带规范条款、当前名单与守卫索引；取证记录（逐波登记叙事、复测流水、
历史行数表、用例计数史）已迁往
[`.trae/documents/arch-boundary-ledger.md`](../../.trae/documents/arch-boundary-ledger.md)（只读历史，不强制加载）。
一切数字型事实（豁免行数、登记键数、用例数）以 `tests/architecture/_support.py` 的登记表为**唯一事实源**，本文件不复制数字。

## 一、依赖方向（硬性规则）

```
L4 外壳：app.py（YateApp）/ cli.py（唯一入口）/ __main__.py（`python -m yate`
         入口 shim，仅 import cli；守卫 `LAYER_RANKS` 已按 L4 计）
L3 调度：editor.py（Editor）/ editor_compose.py（Editor 组装工厂）/
         editor_dispatch.py（按键/鼠标分派函数）/ actions.py / commands.py /
         flows/ 子包
         （completion_flows.py / prompt_flows.py / document_flows.py / window_flows.py /
         extension_flows.py / shell_flows.py / overlay_flows.py / whichkey_flows.py /
         lsp_sync.py / mouse_flows.py / hover_flows.py / chunked_flows.py /
         file_manager_flows.py / macro_flows.py / navigation_flows.py /
         lsp_navigation_flows.py / quickfix_flows.py / session_flows.py /
         git_flows.py / file_watch_flows.py）/
         diagnostics.py（消费 L4 cli.py 注入的只读 `DiagnosticsInput` 快照，
         不反向 import `yate.editor`）/
         services/extensions/（子包：门面 __init__ + api / bridges / loader / lua 子模块）
L2 组件：editor_components/*
L1 会话与模型：session.py（EditorSession + 窗格树模型：Leaf / Split / ViewState / 树操作）/
         registries.py（依赖 keymaps.base 的 ActionContext，层级位于 keymaps 之上、
         actions/commands/editor 之下）/
         cmdline_completions.py（根级 L1 纯函数，直接消费 L1 registries/session 与
         L0 services/workspace；层秩登记见 tests/architecture/_support.py 的 `LAYER_RANKS`）/
         session_snapshot.py（L1 会话持久化模型，session-persist 波次产物；
         直接消费 yate.session 同层；UI-free 单文件面见 R4 的 `UI_FREE_FILES`；
         本条为 2026-12-20 arch-review P1-2 补登，修复"守卫登记、规则正文 0 提及"的漏登漂移）/
         keymaps/（`keys.py` 属 **L0**（键位记法，零上层依赖）；`base.py` / `vim.py` /
         `vsc.py` / `registry.py` / `__init__.py` 属 **L1**）
L0 叶子：editor_core / editor_lsp / editor_syntax / editor_term / keyproto /
        editor_sprites / logs / paths / config / yaterc.py / yaterc_options.py /
        services/* / keymaps/keys.py / dist_meta.py / editorconfig.py
        （`keyproto/driver_windows.py` 经 `keyproto/textual_internals.py` 收口 Textual
         私有 API（升级 Textual 先查该文件）；`yate.logs` 为 R12 统一 tracing 的
         豁免依赖；`dist_meta.py` stdlib-only：运行期供 `diagnostics.py`、
         构建期供 `pack/_common.py`；`editorconfig.py` 为 UI-free 纯数据
         `.editorconfig` 解析与 glob 匹配，零上层依赖）
插件：extensions/*（由 L4 外壳经 L3 services/extensions/loader.py 装载；只依赖
         services/extensions 门面暴露的 ExtensionAPI / ExtensionContext 与 L0 叶子，
         禁止 import editor / editor_components / app）
```

- **硬性依赖连线图**：**实线**箭头是**允许**的依赖方向。除 L4 内的入口同层边
  （`__main__.py --> cli.py --> app.py`）外，其余一律**严格向下**；
  `UPWARD_EDGES_FROZEN` 现为**空集**（最后一条 L2→L3 例外已随 statusbar 解耦清除，
  见 R14）；图中**未画出的连线一律禁止**（含反向箭头与跨层跳跃）。R1 / R3 / R4 /
  R5 / R11 / R14 的禁线条款与 §六 守卫用例（计数以 `tests/architecture/_support.py`
  为准）共同构成本图的执法面。新增任何 import 连线前，先对照本图与 §一 各 R 条款；
  需要新增合法连线时必须先修订本图并补守卫用例。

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
        dist_meta / editorconfig.py"]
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
    FLOWS -->|"R11：editor_components 耦合冻结登记 + 限期偿还"| EV
    FLOWS -->|"具体协作者注入"| LEAVES
    EV -->|"R3/R8：协作者或回调注入"| SES
    EV --> LEAVES
    SES -->|"R4：模型层 UI-free"| LEAVES
```

- **R1 — `YateApp` 是顶层，不被下层引用**：`yate/` 内只有 `cli.py` 允许 `import yate.app`。
- **R2 — 禁止"全应用协议"**：不得新增 `Protocol`。例外（**存量冻结白名单，共 4 个类**）：
  `editor_components/view.py::PaneRegistry`（打断 `PaneHost ↔ EditorView` 的构造环）、
  `editor_syntax/engine.py::SyntaxBackend`、`editor_syntax/ts_backend/backend.py::_TsPoint` /
  `_TsNode`（后两者是可选依赖 py-tree-sitter 的私有结构化类型，属叶包内部）。
  需要共享状态时传**具体对象**。
- **R3 — `editor_components/*` 不得 import `yate.editor` / `yate.app`**：组件只接受具体协作者
  （`EditorSession` / `Workspace` / `PromptBar` / `LspManager` / `KeymapSet` / `Textual App`）
  或 `Callable` 回调。
- **R4 — `keymaps/*`、`services/*`、`keyproto/*`、`editor_sprites/*`、`editor_core/*`、`session.py`、`registries.py`、`config.py`、`yaterc.py`、`yaterc_options.py`、`dist_meta.py` 不得 import `editor_components`**。
  守卫面见 `tests/architecture/_support.py` 的 `UI_FREE_PACKAGES` / `UI_FREE_FILES`
  （`config.py` / `yaterc.py` / `yaterc_options.py` 为 L0 单文件守卫面：yaterc 主题能力由
  L4 `cli.py` 以回调注入 `load_config(register_theme=..., load_theme_paths=...)`，
  L0 不反向拉起 L2 组件包）。根级 `cmdline_completions.py` 按 §一 归 L1，不在本名单
  （名单分歧为有意，其依赖方向由 `LAYER_RANKS` 与层秩守卫覆盖）。
  R4 是 **UI 耦合**约束，与层秩无关：`keymaps/*` 同时是 UI-free 面与该包按文件切分的
  L0/L1 混合面，见 §一。**裁定（2026-12-20 arch-review P2-2）**：`services/extensions/`
  按 `LAYER_RANKS` 是 L3（R14 扩展机件），不受本条 UI-free 约束——该目录的 widget 耦合
  由 R11 的登记制管辖；守卫 `test_keymaps_services_and_models_stay_ui_free` 已把
  `services/extensions/` 从 rglob 面排除。此前两条规则对同一目录给出相反裁决，靠
  "到时候改守卫"维持和平，现以本条收口。
- **R5 — 内置表单向**：`actions.py` / `commands.py` 可以 import `yate.editor`；反向禁止
  （`editor.py` 不得 import 它们，否则成环）。
- **R6 — 禁止 `TYPE_CHECKING`**：全仓库 **0 处**（已达成，架构测试拦截回归）。
  **已记录的取舍（arch-review B4）**：本条在消除前向引用/双份类型真相的同时，把另一类
  复杂度写进了架构——需要互引类型的模块（如 `editor.py` ⇄ `editor_compose.py`）只能
  运行时互相 import，形成模块级循环。这是**有意为之的后果**，不是意外；打断它需要
  先解冻 R6，不在常规波次权限内。
- **R11 — 冻结 UI 耦合 + 限期偿还**：L3/L4 协作者模块（`flows/` 子包 +
  `editor.py` / `editor_compose.py` / `editor_dispatch.py` / `diagnostics.py` /
  `app.py` / `cli.py`，名单见 §一）**允许** import `editor_components`（存量耦合，
  冻结）；除 L4 的 `app.py` / `cli.py` 外禁止向上 import `yate.editor` /
  `yate.app`；**新增** `editor_components` 导入必须先在
  `tests/architecture/_support.py` 的 `UI_FROZEN_FILES` 白名单登记（键为 `yate/` 下
  相对路径；**先登记后 import**）。守卫
  `test_collaborators_keep_widget_coupling_frozen` 扫描 `yate/` 全部模块
  （`editor_components/` 自身除外）——未登记的 widget import 本身即违规。
  **限期偿还（2026-12-18，IL3XKW M3）**：登记不是永久权利——`UI_FROZEN_FILES`
  每个键必须同批在 `UI_FROZEN_REPAYMENT` 写明偿还路径（守卫
  `test_ui_frozen_files_carry_repayment_paths` 双向镜像执法）；已解耦
  `editor_components` 的模块及时出名单（先例：`git_flows.py` / `file_watch_flows.py`
  不 import `editor_components`，故从未进名单）。逐波登记叙事见 ledger §2。
- **R7 — 外壳装载内置表**：`YateApp.__init__` 调 `populate(editor.actions, editor)` 与
  `register_commands(editor.commands, editor)`。
- **R8 — 共享模型用具体对象**：跨层传递 `EditorSession` / `KeymapSet` / `ActionRegistry` /
  `CommandRegistry` 本身，不再为每个消费者定义窄协议。**执法面（2026-12-20 arch-review P0-2 定案）**：
  本条由 R2 的 `test_no_new_protocols` / `test_no_app_protocol` 覆盖（"不为共享状态新增窄协议"即
  "不新增 Protocol 类"），不设独立用例，不补假守卫。
- **R9 — 组件 id 归调度层**：`Editor` 构造 widget 时必须带上 id
  （`#sidebar` `#sidebar-head` `#explorer` `#editor-col` `#tabbar` `#breadcrumbs` `#terminal-dock` `#statusbar` `#which-key` `#hover-docs` `#quickfix-panel`），
  `compose()` 里再带上容器 id（`#body` `#bottom-dock` `#bottom`）。
  其中 `#statusbar`、`#which-key`、`#hover-docs` 与 `#file-manager*` 组 id 属**组件自持**
  （样式在对应 `yate/resources/*.tcss`，经 `yate.paths.load_tcss` 装载，不被外壳 CSS 引用；
  新增或改名同样须同步该 `.tcss`）；其余 id 均被外壳 CSS 直接引用——外壳 CSS 为打包资源
  `yate/resources/app.tcss`（`YateApp.CSS = paths.load_tcss("app.tcss")`；文件头注释即声明
  "selector ids are frozen by R9"）：改 id 必须同步改该 `.tcss` 文件。
- **R10 — 一次按键只派发一次**：`EditorView.on_key` 处理后 `event.stop()` / `prevent_default()`，
  未被消费的键不得冒泡到外壳二次派发。
- **R12 — 日志统一 tracing**：yate 内全部运行时日志一律走模块级
  `log = tracing.get_logger(__name__)`（含无 App 上下文的驱动线程 / worker / 回调）。
  登记例外：子包化模块可显式冻结门面级 logger 名（如 `services/yxp/` 三子模块均用
  `tracing.get_logger("yate.services.yxp")`，保持子包化前后日志命名空间不变；须经
  结构守卫 `tests/services/test_yxp_subpackage.py` 锁定，不得作为新建模块的默认写法）。
  **禁止**为访问 Textual devtools 日志（`app.log` / widget `self.log`）而
  `import textual.app` 或为 `app` 属性补类型注解，业务代码不得直连 devtools 通道。
  devtools 可视化由 L4 `YateApp` 统一桥接：`textual.logging.TextualHandler` 经
  `yate/logs.py` 的 `create_devtools_bridge()` 工厂（`textual.logging` 懒加载，
  `import yate.logs` 保持 stdlib-only 导入面）在 `on_mount` 挂到 `yate` 根 logger
  （挂载点唯一），`on_unmount` **按身份**摘除（handler 跟随 App 实例生命周期，
  不进程级残留；`stderr=False, stdout=False`）；闸门语义：tracing 禁用时 devtools
  一并禁用（零输出），devtools 断连时静默丢弃。**例外登记**：无。
  **守卫**：§六 #15-#18（两条 AST 静态取证 + 两条运行时用例）。
  桥接方案的设计取证（mermaid 与机制依据）见 ledger §6e。
- **R13 — 组件自持主题与滚动条注入（theme-ownership T1/T2 治理）**：
  主题着色的所有权归 L2 组件——组件在挂载或收到主题广播时自行读 `theme.active()`
  上色；L3 `Editor` 只触发 `theme.set_theme(name)`（内部经 `theme.subscribe()` 回调
  列表 1:N 广播），**禁止**直改 widget 样式（`.styles.background` /
  `.styles.scrollbar_*`）或定义 `apply_theme` / `update_sidebar_head` 类转发方法；
  Textual 主题注册（`app.register_theme` / `get_theme_variable_defaults`）仍归 L4 外壳。
  滚动条渲染器只允许 per-widget 实例注入
  （`editor_components.scrollbars.apply_slim_scrollbars(widget)`），**禁止**类级
  `ScrollBar.renderer = ...` 进程级 monkey-patch（ClassVar 赋值会泄漏到同进程
  全部 Textual App，含测试嵌套）。
  **守卫**：§六 #19-#20。
- **R14 — 扩展系统机件子包化**：扩展系统机件仅居于 `yate/services/extensions/` 子包
  （门面 `__init__.py` + `api.py` / `bridges/` / `loader.py` / `lua/`）；门面导入路径
  `yate.services.extensions` 不变（14 个公共名再导出**冻结**，插件与手册按名导入零破坏），
  内部子模块为非公共 API——yate 内代码（extensions 包自身除外）只可
  `from yate.services.extensions import <公共名>`，直引子模块视为违规（**零例外**，
  原 `EXTENSION_SUBMODULE_FROZEN` 白名单已删除）；`tests/**` 直测内部机件，不在拦截面。
  `yate/services/events.py` 与 `user_setup.py` 非扩展机件，不随迁；
  `yate/services/yxp/`（`.yxp` 包装卸子包，门面路径不变）不含扩展运行时耦合，
  归属仍为 `services/`，不随迁。
  **L2→L3 例外清零**：状态栏改注入两个回调（段快照 + 已装载扩展计数），边界上只传
  纯数据与可调用；`UPWARD_EDGES_FROZEN` 为**空集**，L2 新增到 L3 的连线必须先在本条登记。
  **守卫**：§六 #31-#32（直引拦截（零例外）+ 门面 14 名冻结）。
- **R15 — 滚动条与弹窗主题一致（issue IKINF3）**：
  所有可滚动组件（`ScrollView` / `VerticalScroll` / `HorizontalScroll` /
  `ScrollableContainer` / `Tree` / `RichLog` / `ListView` 子类，含弹窗 `Screen`
  内的滚动容器）必须在挂载时调 `apply_slim_scrollbars`、在主题绘制路径调
  `apply_scrollbar_theme`（均出自 `editor_components/scrollbars.py`），与 explorer
  滚动条（细滑块 + 主题调色板）保持视觉一致。
  **守卫**：§六 #37（AST 递归扫描 `yate/editor_components/**/*.py`：基类命中
  `SCROLLABLE_BASES` 的类所在模块必须同时出现两调用；豁免集 `SCROLLBAR_EXEMPT` 初始为空）。

## 二、分层职责

| 层 | 可以做什么 | 不可以做什么 |
|---|---|---|
| `YateApp`（L4） | Textual 生命周期、`CSS`（装载 `yate/resources/app.tcss`）、主题桥（`get_theme_variable_defaults` / `theme.*` 注册）、驱动选择（`get_driver_class`）、事件转发与空闲探测（`on_event`）、装载内置表 | 不持有业务状态、不实现业务操作（屏保只由外壳"轮询 + 触发 action"，画面与精灵渲染分别归 `editor_components/screensaver.py` 与 `editor_sprites/*`） |
| `Editor`（L3） | 组合模型/服务/组件，实现横跨多个协作者的"操作" | 不做渲染、不做文本算法、不直接持有 widget 内部状态 |
| 表与流程模块（L3） | 把内置能力登记进注册表（`populate` / `register_commands`）；把单一流程独立成模块（`flows/completion_flows.py`、根级 L1 `cmdline_completions.py`、`diagnostics.py`） | 不被 `editor.py` 反向导入 |
| `editor_components/*`（L2） | 自己的渲染、行为与主题着色（自持，R13），自持滚动条主题（R15），构造注入具体协作者或回调 | 不 import `yate.editor` / `yate.app`；不直连 LSP 状态机内部（经注入的 `LspManager` 只读查询除外） |
| `EditorSession` / `KeymapSet` / 注册表（L1） | 文档、标签、搜索、键映射集合（`keymaps/` 除 L0 记法 `keys.py` 外整体在本层）、动作与命令容器、**窗格状态模型**（`Leaf` / `Split` / `ViewState` + 树纯操作，无 UI）。注（arch-review P2-1）：`keymaps/vim.py` 除映射表外持有 vim 模态状态机与操作符编排，是 L1 中唯一直接驱动 L0 buffer 的模块（import `editor_core.buffer` / `textobjects` / `words` / `services.clipboard`）——按表理解 `keymaps/` 时须知此偏差 | 不 import `editor_components`、不碰 Textual |
| 叶子（L0） | 纯逻辑（编辑器内核、LSP 客户端、语法、终端模拟、键弦模型与 Windows 驱动 `keyproto/*`、屏保精灵数据与纯渲染 `editor_sprites/*`、配置、日志、路径、shell、workspace、字体、空闲跟踪 `services/idle_tracker.py`、dist 元数据 `dist_meta.py`、键位记法 `keymaps/keys.py`） | 不 import 上层（零例外） |

## 三、接口与代码形态设计

1. 不建中央接口文件、不建"公共类型层"（`app_features/*`、`interfaces.py`、`*Protocol` 命名均已废止）。
2. 需要"能力"时：优先传**具体对象**；确实是 1:1 回调时用 `Callable` 类型别名或 `*Ui` 记录
   （如 `KeyUi`、`PromptCompleter`），不引入协议类。
3. 禁止用 `Any` / `# type: ignore` 掩盖类型不匹配（pyright strict 必须真正成立）。
   `Any` 落 `ANY_REGISTRY`（§六 #50/#51）；`# type: ignore` 同等对待，落
   `TYPE_IGNORE_REGISTRY`（§六 #60/#61，键 = `路径#错误码`，值 = 英文理由；
   存量 7 处全在 `editor_term/pty_proc.py`，成因是 CI 以 `--pythonplatform Windows` 分析）。
   未登记即红，登记失效（死键）也红。
4. 读写分离：读状态用只读属性 / 查询方法；只有真正的命令才用操作方法。
5. 包 `__init__.py` 分层约定（2026-10 评审 A1 定案，三层表述）：
   ① 包根**默认惰性**：不 re-export 子模块符号，避免 `import yate.X` 连带加载整层；
   ② UI / 服务包（`editor_components` / `services`）**禁止** re-export（现状惯例成文化，
   `editor_components/__init__.py` 与 `services/__init__.py` 的"deliberately not re-exported"
   声明为范本）；**唯一例外**：`editor_components/theme/__init__.py` 作为主题广播枢纽与门面再导出、
   `services/extensions/__init__.py` 门面（R14 冻结 14 名插件导入路径）、
   `services/yxp/__init__.py` 门面（冻结 `yate.services.yxp` 导入路径与测试缝再导出）——
   登记例外均须在 `__init__.py` docstring 自述，不视为本款禁止项；
   ③ 纯 L0 叶包（`editor_core` / `editor_lsp` / `editor_syntax` / `editor_term`）
   允许**有限** re-export 作为插件公共 API 面（插件手册明文示例
   `from yate.editor_syntax import LangSpec`），且**重量级实现模块**（如
   `editor_lsp.manager`）不得进包根；例外须在各包 `__init__.py` docstring 注明
   （守卫：`test_leaf_package_reexports_carry_exception_note`、
   `test_editor_lsp_package_root_is_light`）。`keymaps` 整体属 **L1**
   （`keys.py` 除外），其包根 re-export 仍按本款登记并受同一守卫检查。
6. **能用函数实现的就不造类**：内置表（`populate` / `register_commands` / `load_startup_extensions`）、
   纯计算（`cmdline_completions` / `format_report` / `mode_chip` / `fuzzy_match`）、数据操作
   （`session.py` 的 `find_leaf` / `replace_node` …）一律用函数。
7. **文件体量阈值处置（2026-10-07，评审 A11）**：单文件超过 **800 行**触发处置评审。
   守卫面覆盖 `yate/` 与 `tools/`（`tests/` 不设限）。
   - 函数级预算（2026-12-31 评审 P2-6）：模块级函数 / 类方法超过 **120 行**触发
     拆分评估（守卫 `test_functions_within_size_budget`）；确有单一职责长流程时
     登记 `tests/architecture/_support.py` 的 `FUNC_EXEMPT`（键 `路径::符号`，
     值 = 拆分评估结论：拆缝在哪、为何本次不拆），拆分或缩写后须删登记。
     2026-12-31 首轮已拆 `commands.py::register_commands`（536 行）与
     `actions.py::populate`（321 行）为按域注册器，R7 单表入口不变。
   - 拆分判定：多职责混合型**必拆**（判据：模块 docstring 无法用一句话概括，或文件含
     ≥2 个互不引用的职责块）；单一职责长文件可登记豁免。
   - 豁免名单（登记即合规；与守卫集合 `SIZE_EXEMPT_FILES`（登记表在
     tests/architecture/_support.py）双向互查，守卫 `test_editor_size_exemption_is_registered` 执法；
     big-module-split 各波拆分完成后同步收缩。各文件只写一句豁免理由，
     复测流水与历史行数见 ledger §3）：
     - `keymaps/vim.py` —— 模态按键分派状态机 + operator/motion/text-object 编排（arch-review
       P2-1 诚实化：它不是"键映射域"，是 L1 中唯一直接驱动 L0 buffer 的模块——实测 import
       `editor_core.buffer` / `textobjects` / `words` / `services.clipboard`；拆分候选切法为
       状态机（pending/count/register）与操作符执行分离，后者天然属 `editor_core`，本条仅登记
       供将来决策，非当前波次目标）；
     - `editor_components/file_manager/screen.py` —— 文件管理器三栏屏单一职责（布局/_reload 管线/预览接线/键位/prompt/盘符状态机均围绕同一屏状态，无互不引用职责块）；
     - `editor_core/buffer.py` —— 文本模型/撤销/多点原语单一职责；
     - `editor_syntax/langdefs.py` —— 语言注册表声明式数据单一职责（拆分会触碰 big-module-split plan-a 钉死的原地 patch 语义，零行为收益）；
     - `editor_lsp/manager.py` —— 请求编排已迁 editor_lsp/requests.py 模块（arch-audit plan-i），余为 server 生命周期与状态编排单一职责（`_clients` / `_open` 封装与 teardown 门控留在本文件，迁出即破坏封装）；
     - `editor.py` —— L3 单一职责薄委托（组装 + 跨协作者操作），拆分无行为收益；
     - `editor_components/view.py` —— 单一职责渲染器（render_line/虚拟尺寸/鼠标映射/光标曝光/显示行移动均围绕同一视图渲染状态）；
     - `commands.py` —— 内置 `:` 命令注册表单一职责（闭包 + `reg` 声明式数据，拆表会破坏 R7 钉死的单表形态）。
   - 负面清单：`logs.py` 明确不拆——crash/tracing/devtools 桥三服务内聚，
     模块 docstring 已论证共存理由。
   - 行数唯一事实源：实测行数只登记在 `tests/architecture/_support.py` 的
     `SIZE_EXEMPT_LINE_COUNTS`（守卫 `test_size_exemption_line_counts_match_source`
     逐项比对 `splitlines()`）；本节不再携带数字，改文件时只回填该表。
   - 增量预算（2026-12-18，IL3XKW M4；2026-12-31 评审 P2-5 改为可执行）：
     每个豁免文件在 `tests/architecture/_support.py` 的 `SIZE_EXEMPT_BUDGETS` 登记
     授权上限（初始 = 基线实测 + 50 行；`editor.py` 恒等冻结）；实测行数超过
     上限即红（守卫 `test_size_exemption_growth_within_budget`）。上限只在同批
     附「拆分评估结论（拆缝在哪、为何本次不拆）」时才得手工上调，评审可见；
     只缩不涨的改动无需改上限。
   - 观察信号（P2-5）：非豁免源文件 >720 行时，同一守卫以 warning 打印观察
     清单（不判红）——800 行是复杂度信号，不是合规目标。
   - `editor.py` 硬约束（IL3XKW M1.3）：其预算等于组装瘦身后的实测值
     （`SIZE_EXEMPT_BUDGETS`），任何增长直接判红，须先拆分（新工厂/新子模块），
     不得以续豁免吸收。
   - 观察注记（IL3XKW m9，plan-g 评估登记）：`session.py` 双职责（文档模型属主 +
     窗格树模型属主）**不拆**——拆 `DocSession`/`PaneTree` 触及全部 flows 与
     editor_components 的 `session` 注入面，风险收益失衡；plan-h 若需只读窗格树
     模型，用其内既有 `Leaf/Split/ViewState` 类型即可。触发再评估条件：该文件
     越过 800 行阈值，或出现第三个属主域。
   （已出名单史见 ledger §4。）
8. **新增 L3 流程模块接入清单（评审 A18，plan-g 瘦身）**：保持构造显式注入，**不建共享 context 类型**
   （§三.1 红线）：
   1. 模块命名 `*_flows.py`、类名 `*Flows`（同步适配器按动词命名如 `LspSync`，见 §五命名守卫）；
   2. 在 `editor.py` 声明类属性（纯类型注解，由 `_build_*` 工厂在首次使用前赋值；
      全仓实践不写 `None` 初值，评审 G2 措辞订正），并在 `editor_compose.py` 新增一个
      `_build_*` 工厂、在 `ASSEMBLY_STEPS` 登记一项（顺序即数据，守卫
      `test_assembly_order_matches_steps` 钉死；依赖约束写进工厂 docstring，
      不再维护 `Editor.__init__` 注释流水账——审计 IL3XKW m8）；
   3. 在工厂内构造，注入具体协作者与回调（不得持有 App 句柄，
      守卫 `test_flow_modules_hold_no_app_handle`；注入参数超预算时按主题打包为
      frozen `*Ui` 记录，守卫 `test_flow_constructors_within_param_budget`）；
   4. 如需 `editor_components` 导入，先登记 `tests/architecture/_support.py` 的
      `UI_FROZEN_FILES` 并在 `UI_FROZEN_REPAYMENT` 同批写明偿还路径（R11）；
      同步 §一 L3 清单与本清单。
   （逐波接入记录见 ledger §5。）

9. **何时建子包（2026-12-31 评审 P2-8，判据成文）**：满足任一即建子包，否则保持
   平铺模块——① 同一 UI 域有 ≥2 个模块共享私有基类、常量表或键位映射
   （如 `file_manager/` 的 keys / model / screen）；② 单模块已承载一整屏且持有
   ≥2 个非公开协作者，拆出后协作者有独立演进路径（如 `diff/` 的 pane / screen）；
   ③ 主题、资源或门面需要独立的再导出边界（如 `theme/`）；④ 目录内 ≥5 个
   文件且能以域名一词概括（如 `theme/`、`file_manager/`）。反例：`manual.py` /
   `palette.py` / `terminal.py` / `find_replace.py` 虽各是一整屏，但没有共享
   私有协作者，保持平铺；不得以"文件多"为由批量子包化。跨层目录
   （`keymaps/` 含 L0 `keys.py` 与 L1 其余；`services/extensions/` 为 L3）只在
   §一 登记说明，不因层级不同而拆包。

## 四、跨模块交互

| 场景 | 规定机制 |
|---|---|
| 1:1 操作 / 查询 | 直接调用具体协作者的方法（`session` / `workspace` / `lsp` / widget） |
| 1:N 低频广播 | 回调列表或构造注入的回调（如 `EditorSession(on_closed=...)`、`TabBar(on_activate=...)`、`theme.subscribe(listener)` 返回退订函数） |
| L0 需要 UI 能力 | 构造参数注入 `Callable`（N30 模式：`load_config(register_theme=..., load_theme_paths=...)`，由 L4 `cli.py` 传入 `editor_components.theme` 同名函数；缺省 `None` = headless） |
| L3 需要外壳能力 | 语义能力注入（issue IKJB0Q）：**动词**=绑定方法注入（`spawn=app.run_worker` / `push_screen=app.push_screen`），pyright 在接线处自动推导完整签名；**状态查询**=Editor 语义 `Callable`（`has_modal_screen` / `explorer_focused` / `current_screen`）。`editor.py` 是 L3 唯一 `App[None]` 持有者与能力分发点，流程模块不得持有 App 句柄（守卫：§六 #21-#23） |
| UI 事件 | Textual messages（`on_key` / `Input.Submitted` / `MouseDown` 等） |
| 异步任务 | Textual `App.run_worker(...)`；调度层提供 `*_later` 便捷入口（如 `open_path_later`）；防抖定时用 `asyncio.get_running_loop().call_later`。**app 级**起 worker 经注入的 `spawn=app.run_worker` 动词；**widget 级**（2026-12-22 偿还后）一律经构造注入的 `make_spawn`（`editor_components/worker_spawn.py` 的 `gated_widget_spawn`，gate 为 Editor 绑定的 shell 拆除查询 `ed.is_shutting_down`；拆解窗口内登记为 `start=False`，worker 所有权仍归 widget）。`.run_worker(` 调用点冻结于 `WORKER_SPAWN_LEGACY_SITES`（4 键：app.py 闸门自身、editor.py / commands.py app 级、worker_spawn.py 唯一 widget 级），只减不增，守卫 §六 #57 |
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
- [ ] 新增 `editor_components` 导入已先登记 `UI_FROZEN_FILES` 并同批写
      `UI_FROZEN_REPAYMENT` 偿还路径（R11）？
- [ ] `python -m pyright yate/ tests/ tools/ pack/` 零诊断、`python -m pytest tests/ -q -n auto` 全绿？

## 六、防回归

守卫用例以 `tests/architecture/` 包为准（下表为条款索引，计数不设快照；
前言复测流水、守卫描述叙事与计数史见 ledger §6）：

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
| 9 | `test_collaborators_keep_widget_coupling_frozen` | R11（全仓 widget 耦合冻结：`editor_components/` 包外任一未登记 import 即红，登记键双向镜像） |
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
| 22 | `test_screen_annotations_are_precise` | 能力注入（禁 `Screen[Any]` / `Screen[object]`，`Screen[None]` 是唯一精确形态） |
| 23 | `test_flow_modules_hold_no_app_handle` | 能力注入（流程模块禁 `self.app`） |
| 24 | `test_editor_lsp_package_root_is_light` | §三.5（A1：包根不连带加载 `editor_lsp.manager`） |
| 25 | `test_leaf_package_reexports_carry_exception_note` | §三.5（A1：叶包 re-export 须带例外注明） |
| 26 | `test_callable_aliases_use_type_statements` | 回调别名（IKJUWP：PEP 695 `type` 语句） |
| 27 | `test_support_mouse_gate_lives_in_app_on_event` | support_mouse 闸门（IKJRFK：App 层单点禁用鼠标） |
| 28 | `test_source_files_within_size_threshold` | 文件体量阈值（A11：>800 行须登记豁免，`SIZE_EXEMPT_FILES` 镜像 §三.7 名单） |
| 29 | `test_ts_backend_never_imports_regex_backend` | 注册表归属（langdefs 平行依赖：ts_backend 禁借 regex_backend） |
| 30 | `test_no_relative_imports` | 绝对导入（IKKS4C：全仓禁 `from .X`，包内引用写全路径） |
| 31 | `test_extension_machinery_hides_behind_facade` | R14（禁直引子模块 + 旧路径不复存在） |
| 32 | `test_extension_facade_exports_the_frozen_plugin_names` | R14（门面 14 名白名单冻结，逐名可解析） |
| 33 | `test_no_unregistered_upward_imports` | 层秩向上连线（`UPWARD_EDGES_FROZEN` 为**空集**：全仓零向上连线，`extensions/` 跳过） |
| 34 | `test_comments_and_docstrings_stay_ascii` | 代码注释 ASCII 纪律（misc-rules §四：拒 CJK / 全角 / 排版符号，字符串字面量放行；存量引述型命中登记 `NON_ASCII_COMMENT_EXEMPT`，**新增命中不得登记，须改写文本**） |
| 35 | `test_no_debug_prints_in_library_modules` | 库模块禁 `print()`（coding-style §4.6：`yate/` AST 扫描，按「模块 + 宿主函数名」豁免 CLI 与两个报告函数；`tools/` 不在扫描面；**新增 CLI 助手若需输出，须先登记 `PRINT_EXEMPT_SITES`**） |
| 36 | `test_no_machine_local_home_paths_in_sources` | 源码禁本机家目录路径（doc-conventions §五：仅拦 `/home/<name>/`、`/Users/<name>/`、`<Drive>:\Users\<name>\`；系统默认值与 URL 不在拦截面；文档面刻意不设守卫，存量按「随下次修改迁移」） |
| 37 | `test_scrollable_widgets_apply_theme_scrollbar_pair` | R15（可滚动组件滚动条接线：AST 递归扫 `yate/editor_components/**/*.py`，基类命中 `SCROLLABLE_BASES` 的类所在模块必须同时调 `apply_slim_scrollbars` + `apply_scrollbar_theme`；豁免集 `SCROLLBAR_EXEMPT` 初始为空） |
| 38 | `test_hover_key_is_shared_and_identical` | AC2 统一键位漂移守卫（AST 断言 vsc / vim 的 `build_bindings` 都引用 `HOVER_DOC_KEY` 且无 `<f7>` 字面量；运行时断言两套表同一 raw 键都解析到 `show_hover_docs`，防止只改一侧） |
| 39 | `test_macro_keys_are_shared_and_identical` | AC3 宏键位漂移守卫（AST 断言两套表都引用 3 个 `MACRO_*_KEY` 共享常量且无 `<f10>` / `<f11>` / `<f12>` / `<f7>` 字面量；运行时断言两套表同一 raw 键解析到同一宏动作名） |
| 40 | `test_editor_size_exemption_is_registered` | §三.7 豁免名单互查（显式断言 `editor.py` / `commands.py` 在 `SIZE_EXEMPT_FILES`，且该集合与规则 §三.7「豁免名单」段的反引号路径集合双向一致；不设长度快照） |
| 41 | `test_macro_take_pending_count_is_defined_on_both_keymaps_and_vsc_is_one` | L1 count 口径守卫（`Keymap` / `VimKeymap` 两侧均定义 `take_pending_count`、`VscKeymap` 继承缺省恒 1） |
| 42 | `test_option_definitions_have_single_source` | 选项定义单一来源（`config.py` 持有 `OPTION_SPECS` 与合法域声明；`yaterc_options.py` 遍历该表、不内联逐项校验；`commands.py` 补全器走共享候选函数、无字面量枚举） |
| 43 | `test_soft_wrap_key_is_shared_and_identical` | AC 统一键位漂移守卫（AST 断言两套表都引用 `SOFT_WRAP_KEY` 且无 `<alt-z>` 字面量；运行时断言两套表同一 raw 键解析到 `toggle_soft_wrap`） |
| 44 | `test_jumplist_keys_are_shared_and_identical` | AC 统一键位漂移守卫（AST 断言两套表都引用 `JUMPLIST_*_KEY` 共享常量；运行时断言两套表同一 raw 键解析到同一跳转动作名） |
| 45 | `test_toggle_comment_keys_are_shared_and_identical` | 注释/切键位漂移守卫（AST 断言两套表共引 `TOGGLE_COMMENT_KEY` / `TOGGLE_KEYMAP_KEY` 且不写 `\x1f` 等字面量；运行时断言 raw 键统一为 `toggle_comment`、chord 名统一为 `toggle_keymap`） |
| 46 | `test_size_exemption_line_counts_match_source` | §三.7 行数唯一事实源（`SIZE_EXEMPT_LINE_COUNTS` 键集等于 `SIZE_EXEMPT_FILES`，且每个值等于对应文件 `splitlines()` 实测；规则正文不再携带数字） |
| 47 | `test_lsp_navigation_keys_are_shared_and_identical` | LSP 导航键位漂移守卫（AST 断言两套表各自引用共享常量 `GOTO_DEF_KEY` / `FIND_REFS_KEY` / `GOTO_DEF_VSC_KEY` / `FIND_REFS_VSC_KEY` / `HOVER_POPUP_KEY` 且不写 `"gd"` / `"gr"` / `"<alt-g>"` / `"<alt-r>"` / `"<shift-k>"` 字面量；运行时断言对应键解析到 `goto_definition` / `find_references` / `show_hover_docs`） |
| 48 | `test_quickfix_keys_are_shared_and_identical` | quickfix 键位漂移守卫（AST 断言两套表都引用 `QUICKFIX_NEXT_KEY` / `QUICKFIX_PREV_KEY` / `QUICKFIX_PANEL_KEY` 且不写 `"<alt-j>"` / `"<alt-k>"` / `"<alt-q>"` 字面量；运行时断言对应键解析到 `quickfix_next` / `quickfix_prev` / `quickfix_open`） |
| 49 | `test_support_mouse_gate_after_forward_would_fail_the_guard` | support_mouse 闸门负向演练（对演练用的错误源码断言 AST 行号比较判红，证明 #27 守卫对「闸门排在转发之后」回归有判别力） |
| 50 | `test_any_annotations_are_registered` | any-elimination：AST 扫 `yate/**/*.py` 注解位（参数 / 返回 / 变量注解 / `type` 别名值，含字符串前向引用）的 `Any`，每个命中必须落在 `ANY_REGISTRY`（键 `相对路径#符号/字段名`，值非空英文理由；**当前键集以 `tests/architecture/_support.py` 的 `ANY_REGISTRY` 为准**），未登记即红 |
| 51 | `test_any_registry_has_no_dead_entries` | any-elimination 反向守卫：`ANY_REGISTRY` 每个键仍能在源码找到活注解位，防"改完代码忘了删登记"的注释失真回归 |
| 52 | `test_ui_frozen_files_carry_repayment_paths` | R11 限期偿还登记（`UI_FROZEN_REPAYMENT` 与 `UI_FROZEN_FILES` 键集双向镜像；每值非空、纯 ASCII、≥20 字符，防空串占位） |
| 53 | `test_keyguard_helper_discriminates_one_sided_drift` | 键位守卫共享骨架负向演练（arch-audit plan-a：stub 键表树对单侧字面量、缺共享常量、动作漂移三类回归逐条判红，合规 stub 放行） |
| 54 | `test_rule_size_exemption_carries_no_line_count_table` | §三.7 行数表防回潮（M5 红线自动化：豁免名单区段不得出现「反引号 `.py` 路径 + 纯数字」的表格计数行，行数只活在 `SIZE_EXEMPT_LINE_COUNTS`） |
| 55 | `test_flow_constructors_within_param_budget` | M1 构造参数预算（AST 扫 `yate/flows/*.py` 全部 `*Flows`/`LspSync` 的 `__init__`，除 self 参数 ≤ 14；越线须先按主题打包 frozen `*Ui` 记录或拆分注入面） |
| 56 | `test_assembly_order_matches_steps` | M1/m8 组装顺序即数据（AST 比对 `compose_editor` 体内调用序与 `ASSEMBLY_STEPS` 逐项一致并钉工厂身份，`name` 标签唯一） |
| 57 | `test_worker_spawns_go_through_the_gated_spawn` | worker 生命周期不变式（arch-review P0-1；**2026-12-22 偿还完成**：widget 级 spawn 收敛到 `editor_components/worker_spawn.py` 的 `gated_widget_spawn`，六组件构造注入 `make_spawn`、gate 为 Editor 绑定的 `ed.is_shutting_down`，生命周期测试见 `tests/architecture/test_worker_spawn_gate.py`。AST 逐文件计数 `.run_worker(` 调用须与 `WORKER_SPAWN_LEGACY_SITES`（4 键：app.py / commands.py / editor.py app 级走闸门 + worker_spawn.py 唯一 widget 级闸门路径，含 unwired 回落）双向一致；新 widget 级调用一律禁止，须注入 `make_spawn`，登记只减不增） |
| 58 | `test_r9_widget_ids_and_tcss_are_in_sync` | R9 id ↔ CSS 同步（arch-review P0-2：`app.tcss` 的 `#id` 选择器 ⊆ `editor.py` / `editor_compose.py` / `app.py` 传入的 id；其余组件 `.tcss` 的 `#id` 须在 `yate/` 某处有 `id="..."` 定义点，双向防漂移） |
| 59 | `test_key_dispatch_stops_after_handling` | R10 单次派发（arch-review P0-2：AST 取 `EditorView.on_key` 方法体，断言 `event.stop()` 与 `event.prevent_default()` 双调用在位，未消费键不得冒泡二次派发） |
| 60 | `test_type_ignores_are_registered` | P1-5 抑制登记（AST/tokenize 扫 `yate/**` 全部 `# type: ignore[...]`，`(路径#错误码)` 二元组须落 `TYPE_IGNORE_REGISTRY`，未登记即红） |
| 61 | `test_type_ignore_registry_has_no_dead_entries` | P1-5 反向守卫（`TYPE_IGNORE_REGISTRY` 每键仍能在源码找到活抑制位，防"改完代码忘删登记"） |
| 62 | `test_layer_ranks_keys_appear_in_rule_text` | P1-2 漏登漂移（`LAYER_RANKS` 每个键必须在本规则正文出现；终结"守卫登记、规则 0 提及"的单向漂移类，首个修复对象即 `session_snapshot.py` 补登） |
| 63 | `test_ts_and_dev_grammar_groups_match` | E5 依赖双份同步（解析 `pyproject.toml`，断言 `dev` 与 `ts` 两个 extras 的 tree-sitter 规格集合相等，替代 `keep in sync` 注释） |
| 64 | `test_rule_guard_table_covers_collected_cases` | P1-1 表格互查（AST 收集本文件全部 `test_*` 名与本表行名双向相等、编号从 1 无缺口；新增守卫不补表行即红，终结"手抄计数漂移"类） |
| 65 | `test_editorconfig_parser_is_l0_ui_free` | R4/R12（editorconfig.py 纯 L0 UI-free、零上层依赖） |
| 66 | `test_readme_structure_matches_the_tree` | P1-2 README 结构段 ↔ 真实树双向比对（列出的 `yate/*.py` / 顶层包必须存在，真实根模块与顶层包必须被列出；双语两份条目集一致；含"幽灵模块"负向演练） |
| 67 | `test_rule_docs_cite_symbols_not_line_numbers` | P2-12 规范正文禁裸行号锚点（`.trae/rules/*.md` 与 `docs/architecture/*.md` 不得出现 `path.py:NN`，一律改引 `path.py::Symbol`；防"手抄坐标"漂移类回潮） |
| 68 | `test_size_exemption_growth_within_budget` | P2-5 体量预算可执行化（`SIZE_EXEMPT_BUDGETS` 授权上限，超限即红；`editor.py` 恒等冻结；非豁免 >720 行以 warning 输出观察清单，不判红） |
| 69 | `test_no_new_internal_process_ids_in_comments` | P2-9 注释防过程编号（`yate/` + `tools/` 注释/docstring 不得新增评审/审计/波次/issue 标记；`INTERNAL_ID_BUDGET` 只减不增、清零须删键） |
| 70 | `test_functions_within_size_budget` | P2-6 函数级体量预算（模块级函数/方法 >120 行须拆分或登记 `FUNC_EXEMPT` 并附拆分结论；键双向镜像，拆分/缩写后须删登记） |
| 71 | `test_tool_test_path_literals_exist` | P2-7 工具内测试路径存在性（`tools/**/*.py` 字符串字面量中的 `tests/...test_*.py` 必须在盘上存在；防重排后发布门禁指向已迁文件） |

架构测试失败 = 阻塞合并，不得用豁免注释绕过。

## 七、与其它规则的关系

- 本规则是**架构边界**的权威来源。`python-coding-style.md` 中旧有的 `TYPE_CHECKING` 条款
  （§1.3 / §3.2 / §4.3）已按本规则修订，二者冲突时以本规则为准。
- 架构决策变更必须**同步更新**本规则与
  `.trae/documents/app-layering-refactoring-plans/`（总纲 + 对应 Plan）。
- 前序重构（拆分并移除 `AppProtocol`）的方案文档：
  [`.trae/documents/split-app-protocol-plan.md`](../../.trae/documents/split-app-protocol-plan.md)；其产物
  `app_features/` 已在本轮 Plan D 删除。
