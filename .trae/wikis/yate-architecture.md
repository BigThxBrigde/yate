# yate 架构总览

> 基于当前代码梳理（`yate/` 包，Textual 终端编辑器）。
> 相关文档：`textual-framework-hooks.md`（框架钩子细节）。

## 1. 分层结构与持有关系

依赖方向严格单向：**cli → app → editor → 各子模块**，UI 无关的内核
（editor_core、editor_lsp、editor_syntax、editor_term、keyproto、
editor_sprites、session、registries、services）位于依赖链末端。

### 1.1 分层依赖图

```mermaid
flowchart LR
    subgraph L4["L4 · 外壳"]
        CLI["cli.py<br/>(唯一入口)"]
        APP["app.py::YateApp"]
    end
    subgraph L3["L3 · 调度"]
        ED["editor.py::Editor"]
        ACT["actions.py / commands.py<br/>内置表"]
        FLOWS["flows/* —— 20 个流程模块<br/>(completion/document/window/prompt/shell/overlay/<br/>extension/hover/mouse/lsp_sync/lsp_navigation/<br/>file_manager/chunked/macro/navigation/quickfix/<br/>git/file_watch/session/whichkey)"]
    end
    subgraph L2["L2 · 组件 (editor_components/)"]
        EV["EditorView / panes.py<br/>chrome / statusbar / commandline<br/>explorer / palette / modals<br/>diff/screen / diff/pane / manual<br/>terminal / completion / screensaver<br/>highlighting / welcome / scrollbars<br/>theme/(hub+facade) / theme/themes / theme/files / cells<br/>icons"]
    end
    subgraph L1["L1 · 会话与模型"]
        SES["session.py<br/>(EditorSession + 窗格树<br/>Leaf/Split/ViewState)"]
        REG["registries.py<br/>(ActionRegistry/<br/>CommandRegistry)"]
        KMREG["keymaps/registry.py<br/>(KeymapSet)"]
    end
    subgraph L0["L0 · 叶子 (无 UI)"]
        CORE["editor_core/"]
        LSP["editor_lsp/"]
        SYN["editor_syntax/"]
        TERM["editor_term/"]
        KP["keyproto/"]
        SPR["editor_sprites/"]
        SRV["services/*"]
        MISC["logs / paths / config<br/>yaterc / yaterc_options<br/>keymaps/base|vim|vsc"]
    end
    CLI --> APP
    APP --> ED
    APP --> ACT
    ED --> FLOWS
    ED --> L2
    ED --> SES
    ED --> REG
    ED --> KMREG
    FLOWS --> L2
    SES --> CORE
    ED --> LSP
    ED --> SYN
    ED --> TERM
    ED --> KP
    ED --> SPR
    ED --> SRV
    ED --> MISC
    classDef l4 fill:#ffe0b2,color:#e65100
    classDef l3 fill:#bbdefb,color:#0d47a1
    classDef l2 fill:#c8e6c9,color:#1a5e20
    classDef l1 fill:#fff9c4,color:#f57f17
    classDef l0 fill:#f5f5f5,color:#424242
    class CLI,APP l4
    class ED,ACT,FLOWS l3
    class EV l2
    class SES,REG,KMREG l1
    class CORE,LSP,SYN,TERM,KP,SPR,SRV,MISC l0
```

### 1.2 资源与入口

- **入口** `yate/__main__.py` → `yate/cli.py::main()`：解析参数、安装 crash/trace
  日志、加载 `yaterc` 与主题目录，惰性导入 TUI 后构造 `YateApp.run()`；
  `--diag` 走无头诊断路径（`yate/diagnostics.py`）。
- **外壳 CSS**：不再内联于 `app.py`，而是打包资源 `yate/resources/app.tcss`
  （`YateApp.CSS = paths.load_tcss("app.tcss")`；文件头注释声明
  "selector ids are frozen by R9"），改 id 必须同步该 `.tcss`。
- **L4 资源**：`yate/resources/`（`app.tcss` 外壳 CSS、字体、manual/changelog 文档、
  主题示例）。

### 1.3 Editor 持有关系

`yate/editor.py::Editor` 是 L3 枢纽，持有以下对象。装配由
`yate/editor_compose.py` 完成：组装顺序即数据（`editor_compose.py::ASSEMBLY_STEPS`，
守卫钉死），按域拆分的 `_build_*` 工厂一族按表逐步构造并注入协作者：

```mermaid
flowchart TB
    ED["Editor"]
    subgraph MODELS["模型 / 服务 (L1/L0)"]
        SES["session: EditorSession"]
        WS["workspace: Workspace"]
        LSP["lsp: LspManager"]
        KM["keymaps: KeymapSet"]
        AR["actions: ActionRegistry"]
        CR["commands: CommandRegistry"]
        EVH["events: EventHub"]
    end
    subgraph FLOWS["流程编排 (L3 flows/)"]
        COM["completion: CompletionFlows"]
        DOC["document_flows: DocumentFlows"]
        WIN["window_flows: WindowFlows"]
        PRM["prompt_flows: PromptFlows"]
        SHL["shell: ShellFlows"]
        OVL["overlays: OverlayFlows"]
        EXT["extension_flows: ExtensionFlows"]
        MS["mouse_flows: MouseFlows"]
        LS["lsp_sync: LspSync"]
        FMR["file_manager_flows: FileManagerFlows"]
        HV["hover: HoverFlows"]
        LSN["lsp_navigation: LspNavigationFlows"]
        CHK["chunked_flows: ChunkedFlows"]
        MAC["macro_flows: MacroFlows"]
        NAV["navigation_flows: NavigationFlows"]
        QF["quickfix_flows: QuickFixFlows"]
        GIT["git_flows: GitFlows"]
        FW["file_watch_flows: FileWatchFlows"]
        SESF["session_flows: SessionFlows"]
        WK["whichkey: WhichKeyFlows"]
    end
    subgraph WIDGETS["UI 组件 (L2 editor_components/)"]
        PB["prompt_bar: PromptBar"]
        TB["tabbar: TabBar"]
        CRB["breadcrumbs: Breadcrumbs"]
        CP["completion_popup: CompletionPopup"]
        TP["terminal_panel: TerminalPanel"]
        ET["explorer_tree: ExplorerTree"]
        SB["status_bar: StatusBar"]
        PM["panes: PaneManager"]
    end
    ED --> MODELS
    ED --> FLOWS
    ED --> WIDGETS
    classDef ed fill:#bbdefb,color:#0d47a1
    class ED ed
```

- **外壳** `yate/app.py::YateApp`（Textual `App` 子类）：刻意单薄，只负责主题桥、
  CSS（装载 `app.tcss`）、生命周期（compose/on_mount/on_unmount）、驱动选择
  （`get_driver_class`：Windows 上换用 `keyproto` 的键弦驱动）、空闲探测
  （`on_event` 打点 `IdleTracker`，`poll_idle` 触发屏保）与按键兜底转发。
  构造时创建 `Editor` 并执行 `populate(self.editor.actions, self.editor)` /
  `register_commands(self.editor.commands, self.editor)` 灌入内置表
  （R7 规则：表模块导入 editor，editor 不得反向导入它们）。
- **架构守护**：`tests/architecture/` 在测试层强制约束上述分层
  （R1–R15 + 命名/T1/T2 + 回调别名/绝对导入/文件体量等守卫；守卫清单以
  `docs/architecture/boundaries.md` §六 为准，用例数以
  `python -m pytest tests/architecture/ -q` 实测为准。
  R14 守护扩展机件只居
  `services/extensions/` 子包、插件只从门面导入）。

## 2. 顶层模块职责

| 模块 | 职责 | 关键类/函数 |
| --- | --- | --- |
| `editor_core/` | UI 无关编辑内核 | `buffer.py::TextBuffer`、`document.py::Document`、`search.py::SearchEngine`、`diff.py`（行/字符 diff 与三方合并，纯 `difflib`）、`indentation.py`（语言缩进与括号对规则）、`textobjects.py`（vim 动作与文本对象的无状态扫描）、`words.py`（词移动原语，vim `w`/`b`/`e` 的无状态列计算） |
| `session.py` | 文档会话模型（tabs/活动文档/搜索）+ **窗格树模型** `Leaf` / `Split` / `ViewState` 与纯树操作，不依赖 UI | `EditorSession`、`find_leaf` / `replace_node` / `remove_node` / `leaves` / `find_axis_split` |
| `registries.py` | 叶子模块，两个纯容器注册表 | `ActionRegistry`、`CommandRegistry` |
| `actions.py` | 内置动作表 | `populate()`（闭包绑定具体 Editor 实例） |
| `commands.py` | 内置 ex 命令表 | `register_commands()` |
| `config.py` | yaterc（Python 脚本式配置）加载 | `YateConfig`，支持 `register_theme` 注入、`language_servers` 声明 |
| `flows/completion_flows.py` | 补全控制器 | `completion_flows.py::CompletionFlows`（即 `Editor.completion` 类型） |
| `cmdline_completions.py`（根级 L1） | prompt 补全候选（纯函数） | `cmdline_completions()` |
| `keymaps/` | 可插拔键位方案 | `base.py::Keymap/ActionContext`、`registry.py::KeymapSet`、`vsc.py`、`vim.py` |
| `editor_term/` | 内置终端：VT100/xterm 模拟器 + 跨平台 PTY | `emulator.py`（2026-10-08 拆出 `palette.py` 调色板与 `keys.py` 按键映射）、`pty_proc.py`、`shells.py` |
| `editor_lsp/` | UI 无关 LSP 客户端与管理器 | `client.py::LspClient`、`manager.py::LspManager`（didOpen/didChange/didSave/didClose、补全、诊断）、`parsing.py`（wire 格式解析）、`protocol.py` |
| `editor_syntax/` | 语法高亮，按文件类型路由 | `engine.py` → tree-sitter 后端（`ts_backend/`）或正则后端（`regex_backend.py`），语言注册表归包顶层 `langdefs.py`，`.scm` 查询文件 |
| `keyproto/` | 键弦模型与 Windows 键输入驱动（L0 叶包，2026-09-28 新增核对） | `chords.py::KeyChord` + VK/修饰位常量、`aliases.py`（弦→Textual 键名 / →C0 字节）、`key_codec.py::event_to_raw` / `textual_key_to_raw`、`frames.py`（Windows Terminal `win32-input-mode` 键帧解码）、`driver_windows.py::YateWindowsDriver` |
| `editor_sprites/` | 屏保精灵子系统（L0 叶包：纯数据 + 纯渲染，无 Textual/rich/IO，2026-09-28 新增核对） | `characters.py`（27 个角色的帧/调色板注册表，`character_names` / `get_character` / `shuffle_order`）、`render.py::render_rows` / `walk_x`、`chars/`（24 个角色位图模块 + 共享 `_shared.py`） |
| `services/` | 平台服务 | `extensions/` 子包（扩展系统机件：R14 门面 `__init__` 再导出冻结插件导入路径 + `api.py`（`ExtensionAPI`/`ExtensionContext` 与 A13 回滚作用域）+ `bridges/` 子包（十座 `api.*` 桥 + `StatusSegment`）+ `loader.py`（发现/装载/回滚驱动/teardown）+ `lua/` 子包（lupa Lua 桥））、`events.py`（`EditorEvent` / `EventHub` 扩展事件枢纽，由 Editor 构造注入）、`workspace.py`、`fonts.py`、`user_setup.py`、`trust.py`（工作区信任门控）、`shell.py`、`clipboard.py`（pyperclip 降级安全包装）、`idle_tracker.py::IdleTracker`（屏保空闲打点，无定时器/线程） |
| `flows/*`（20 个流程模块，由 `Editor` 构造，一律不反向导入 UI 层） | 从 `editor.py` 抽出的流程模块（`yate/flows/` 子包） | `completion_flows.py::CompletionFlows`（补全）、`document_flows.py::DocumentFlows`、`window_flows.py::WindowFlows`、`prompt_flows.py::PromptFlows`、`shell_flows.py::ShellFlows`、`extension_flows.py::ExtensionFlows`（扩展加载 + `:trust` 信任确认 + yaterc `language_servers` 注册）、`overlay_flows.py::OverlayFlows`（palette / help / manual / diff 推屏）、`mouse_flows.py::MouseFlows`、`lsp_sync.py::LspSync`、`hover_flows.py::HoverFlows`、`lsp_navigation_flows.py::LspNavigationFlows`、`file_manager_flows.py::FileManagerFlows`、`chunked_flows.py::ChunkedFlows`、`macro_flows.py::MacroFlows`、`navigation_flows.py::NavigationFlows`、`quickfix_flows.py::QuickFixFlows`、`git_flows.py::GitFlows`、`file_watch_flows.py::FileWatchFlows`、`session_flows.py::SessionFlows`、`whichkey_flows.py::WhichKeyFlows` |
| `extensions/`（顶层，区别于 `services/extensions/` 机件子包） | 内置扩展示例 | `python_lsp.py`（内置 Python LSP 扩展）+ 7 个 `*.py.example` 示例（batch / diff / example_ext / fsharp / git / ini / yatesh 语法）+ `lua.example` 与 Lua API 库 `_yate.lua`（`require("yate")`）及 IDE lint 定义 `_yate.d.lua`；C# 等语言高亮属**内置**语法层（`editor_syntax/ts_backend/queries/csharp.scm` 等），不在本目录 |
| 其他 | `logs.py`（crash/tracing）、`paths.py::load_tcss`（打包资源读取）、`diagnostics.py`、`dist_meta.py`（解析自身 Requires-Dist，供 `--diag` 与 PyInstaller spec 共用）、`resources/`（**`app.tcss` 外壳 CSS**、字体、manual/changelog 文档、主题示例） | |

## 3. editor_components/ 组成（Textual UI 层）

| 文件 | 职责 |
| --- | --- |
| `view.py::EditorView` | 主编辑面：Rich 渲染、语法高亮、选择/搜索叠层（高亮与欢迎页拆至 `highlighting.py` / `welcome.py`） |
| `panes.py::PaneManager/PaneHost` | 编辑区窗格管理 |
| `chrome.py` | TabBar / Breadcrumbs |
| `statusbar.py::StatusBar` | 状态栏（含扩展状态段拉取渲染，见 §6） |
| `commandline.py::PromptBar` | 底部命令行 / 提示条 |
| `explorer.py::ExplorerTree` | 侧边文件浏览器 |
| `palette.py::PaletteScreen` | quick-open / 命令面板 |
| `modals.py` | Help / Output 覆盖层 |
| `diff/screen.py::DiffScreen` / `diff/pane.py::DiffPane` | 两路 / 三路 diff 视图（screen 侧在 `diff/screen.py`、每侧窗格在 `diff/pane.py`；`DEFAULT_CSS = load_tcss("diff-view.tcss")`，由 `overlay_flows.py::OverlayFlows.open_diff` 推入） |
| `manual.py::MarkdownDocScreen` | 帮助手册 / changelog 查看器（引用 `$doc-hit-*` CSS 变量） |
| `terminal.py::TerminalPanel` | 内置终端面板 |
| `completion.py::CompletionPopup` | 补全弹出层 |
| `screensaver.py::ScreensaverScreen` | 全屏屏保（`ModalScreen`，精灵队列调度与自我消解；不含精灵数据本身） |
| `scrollbars.py` | 细滚动条按 widget 实例注入（`apply_slim_scrollbars(widget)`） |
| `theme/__init__.py` | 主题广播枢纽 + 门面再导出（主题数据/校验/Textual 桥在 `theme/themes.py`、字符几何在 `cells.py`、自定义主题文件加载在 `theme/files.py`；历史导入面不变） |
| `icons.py` | Nerd Font 字形 |

> 注：`editor_components/keys.py` 已不存在——Textual 键名 → raw 字节翻译于
> 2026-09-28 核对确认已迁至 L0 叶包 `yate/keyproto/key_codec.py`
> （`event_to_raw` / `textual_key_to_raw`）。

## 4. 事件流：按键 → 动作 → 命令

```mermaid
sequenceDiagram
    participant W as 焦点 widget
    participant A as YateApp.on_key
    participant E as Editor.handle_key
    participant KP as keyproto/key_codec<br/>event_to_raw
    participant KM as keymaps.active<br/>handle_key
    participant AR as ActionRegistry
    participant CR as CommandRegistry

    W->>A: 未消费的键
    A->>E: event (Key)
    Note over E: 按序短路检查：<br/>1. 模态框<br/>2. hover 收起（不消费）<br/>3. 手动补全 ctrl+space<br/>4. terminal 切换<br/>5. 补全弹窗按键<br/>6. vim ctrl+w 前缀<br/>7. alt+shift+p 命令面板<br/>8. prompt_bar 激活 → return False<br/>9. ctrl+/ 键位切换<br/>10. alt+shift+s 屏保 / alt+shift+f 文件管理器<br/>11. 全局 chord (ctrl+shift+e / ctrl+1 / ctrl+p)<br/>12. explorer_focused → return False
    alt 被分支消费
        E-->>A: True (R10: 不再冒泡)
    else 落到键位方案
        E->>KP: event_to_raw(key, char)
        KP-->>E: raw 字节
        E->>KM: handle_key(ActionContext, raw)
        alt 键位绑定到动作名
            KM->>AR: Editor.execute_action(name)
            AR-->>E: True/False
        else 未绑定 / 退格等
            KM-->>E: False
        end
        E-->>A: handled
    end
    Note over CR: ":命令" 路径不走按键分派：<br/>prompt_bar 提交 → Editor.run_command(text) → CommandRegistry
```

`Editor.handle_key`（薄委托，分派体在 `editor_dispatch.py::_handle_key`；
本文按约定只引符号、不引行号）的实际分派顺序与短路点：

| # | 分支 | 命中时 |
| --- | --- | --- |
| 1 | 模态框（`has_modal_screen()`） | `return False`，输入归模态屏所有 |
| 2 | 悬停卡收起（`hover.dismiss()`） | 不消费，继续分派（R10） |
| 3 | 手动补全（`ctrl+space` / `ctrl+@`，命令行未激活） | `completion.request(manual=True)` |
| 4 | terminal 切换（`TOGGLE_KEYS`） | `terminal_panel.toggle()` |
| 5 | 补全弹窗（`tab`/`enter`/`up`/`down`/`escape`） | 接受候选 / 上下选择 / 关闭 |
| 6 | vim `ctrl+w` 窗口前缀 | `window_flows.try_window_prefix` |
| 7 | `alt+shift+p` | `overlays.open_command_palette()` |
| 8 | `prompt_bar.active_mode` | **提前 `return False`**：`:command` 输入中不劫键 |
| 9 | 键位方案切换（`ctrl+/` / `ctrl+shift+/`，`_KEYMAP_TOGGLE_NAMES`） | `toggle_keymap` action |
| 10 | `alt+shift+s` | `toggle_screensaver` action |
| 11 | `alt+shift+f` | `file_manager` action（文件管理器覆盖层） |
| 12 | `ctrl+shift+e` / `ctrl+1` / `ctrl+p` | `focus_explorer` / `focus_editor` / `overlays.open_file_palette` |
| 13 | `explorer_focused()` | `return False`：侧栏自己消费按键 |
| 14 | `event_to_raw()` → `handle_raw_key()` | 进入活动键位方案（见上方序列图） |

- 两个注册表在 `YateApp.__init__` 中由 `populate` / `register_commands`
  一次性灌入；扩展可通过 `ExtensionAPI` 追加。
- 键位方案可插拔：`keymaps/` 下 `base`/`vsc`/`vim`，`KeymapSet` 管理激活态；
  切换时经 `EventHub` 发出 `KEYMAP_CHANGED`（扩展 `api.events` 可订阅）。

## 5. 主题桥接机制

- `editor_components/theme/themes.py::Theme` 定义 chrome + 语法调色板（8 个内置主题）；
- `to_textual_theme()` 生成 Textual `Theme`（命名 `yate-<name>`）；
- `YateApp.__init__` 中把所有桥注册进 Textual，并把 `self.theme` 设为活动
  桥，使所有覆盖层（help/manual/palette…）零切换自动同主题；
- 自定义主题：`set_theme` 支持 yaterc / `--theme-dir` / `--theme`
  （`register_theme` + `validate_theme` 严格校验）；
- `$doc-hit-*` 等自定义 CSS 变量的兜底见 `app.py::get_theme_variable_defaults`
  （详见 `textual-framework-hooks.md`）；
- 主题着色归组件自持（R13）：组件订阅 `theme.subscribe(listener)` 自行上色，
  `Editor` 只调 `theme.set_theme(name)`；屏保画面的颜色也走 CSS 变量，
  外壳不直接给它上色；主题切换同样经 `EventHub` 发出 `THEME_CHANGED`。

## 6. 外部集成

- **LSP**：`LspManager` UI 无关；server 来自 yaterc `language_servers` 声明
  与扩展 `api.lsp.register`；editor 在文档生命周期点挂钩
  （启动挂钩调 `extension_flows.load_extensions()` 与
  `extension_flows.register_configured_servers()`；headless `--diag` 在
  `cli.py` 打印诊断报告前走同一对调用），诊断经 `on_event` 回调驱动
  UI 重绘，并经 `EventHub` 发出 `DIAGNOSTICS_UPDATED`。
- **内置终端**：`pty_proc.py` 起 PTY → `emulator.py` 把字节流驱动成单元格
  网格 → `TerminalPanel` 渲染。
- **扩展系统**：`services/extensions/` 子包（R14：插件只从门面
  `services/extensions/__init__.py` 导入，子模块为非公共 API）——
  `loader.py::ExtensionLoader` 发现/装载 `setup(api)` 脚本、驱动 A13 回滚
  作用域与 `teardown_all()`；`api.py::ExtensionAPI` 暴露 `buffer` /
  `message` / `save` / `bind_key` / `command` 与十座 `api.*` 桥
  （events / ui / lsp / highlight / syntax / sprites / theme / clipboard /
  docs / actions，`bridges/`）；受 `trust.py` 工作区信任门控：启动跳过
  未信任项目的 `./extensions`，`:trust` 确认后立即装载（路径去重，
  symlink cwd 拒绝）。
- **扩展事件**：`services/events.py::EventHub` 由 `Editor` 构造并注入
  `api.events` 与各 emit 点（非全局总线）；事件身份是 `EditorEvent` 枚举
  （`DOCUMENT_SAVED` / `DOCUMENT_OPENED` / `DOCUMENT_CLOSED` /
  `DOCUMENT_ACTIVATED` / `DIAGNOSTICS_UPDATED` / `KEYMAP_CHANGED` /
  `THEME_CHANGED`），同步同线程按订阅序派发；单监听器异常被隔离
  （trace 日志 + 消息行上报），不影响其余监听器与触发操作；
  `subscribe` 返回退订函数（VS Code disposable 语义）。
- **状态段贡献点**：扩展经 `api.ui.add_status_segment` 注册 `StatusSegment`
  （`bridges/` 子包，门面再导出）；`StatusBar` 拉取模型——每次刷新拉取段文本、
  由状态栏自绘（R13），provider 异常降级为该段当次隐藏。
- **Lua 扩展**：`*.lua` 经 `services/extensions/lua/` 子包（`runtime.py`
  lupa 运行时、`library.py` 内置 API 库源）共享 Python 扩展同一管线，
  API 面与 Python 侧镜像（`require("yate")`，`api` 全局）；入口三形态按
  优先级：返回 module table（`mod.setup(api)` / `mod.teardown(api)`）→
  全局 `setup(api)` → 顶层即 setup（遗留）；返回 table 而无 `setup` 是
  显式报错。可选依赖 `pip install yate[lua]`；IDE lint 定义 `_yate.d.lua`
  随包分发。
- **Windows 键输入**：`YateApp.get_driver_class()` 在 `win32` 且
  yaterc `key_protocol != "legacy"` 时返回 `keyproto/driver_windows.py::YateWindowsDriver`
  ——原 Textual 驱动把按键记录退化成字符，ctrl+数字 / `ctrl+`` 会丢失；
  键弦驱动改从控制台记录的虚拟键码 + 修饰位合成规范键名。
- **屏保**：`services/idle_tracker.py::IdleTracker` 由 `YateApp.on_event`
  打点、`poll_idle`（每秒轮询）判满 `screen_saver.interval` 后执行
  `toggle_screensaver` action；画面由 `editor_components/screensaver.py::ScreensaverScreen`
  调度，精灵位图来自 `editor_sprites/`。

## 7. 测试与工具链

- **`tests/`**：pytest，按被测包分组到子目录
  （`app/` `architecture/` `core/` `flows/` `keys/` `lsp/` `services/`
  `syntax/` `term/` `tools/` `widgets/`，目录即包级地图、文件名即行为地图，
  见 `tests/README.md`）。架构守卫套件居 `tests/architecture/`
  （`_support.py` 登记表 + 按主题拆分的守卫文件：依赖方向 / 文档 / 键位 /
  体量 / 协议 / 组件六组，条款为 R1–R15 + 命名/T1/T2 + 回调别名 /
  绝对导入等约束，守卫清单以
  `docs/architecture/boundaries.md` §六 为准，用例数以
  `python -m pytest tests/architecture/ -q` 实测为准）；
  另有主题断言（如 `widgets/test_theme_palettes.py`）与扩展系统专项
  （事件枢纽、状态段、Lua 运行时、回滚作用域等）。
- **`tools/`**：独立 CLI 工具集——`changelog/`（git + Gitee 生成双语
  changelog）、`docs/`（计划文档总纲计数报告 `tools.docs.index`）、
  `mdlint/`（pymarkdownlnt 包装的 Markdown lint）、`pack/`（打包前生成 +
  `--dist` zip；含 wiki 发布管线 `tools/pack/wiki/`，收集 `.trae/` 与双语手册
  发布到 Gitee/GitHub wiki）、`release/`（一键发布自动化）、
  `screenshots/`（pilot 驱动的 README 截图画廊）、`smoke_test/`（分场景
  端到端冒烟测试，含扩展与自定义主题场景）、`translate/`（Markdown
  翻译 CLI）、`yxp/`（`.yxp` 扩展包脚手架/打包/校验）、
  `lint_lua.py`（内置 Lua 扩展的语法 + 风格检查）。
