# yaterc 配置指南

[English](yaterc.en.md) · **中文**

yate 使用 Python 语法的配置文件 **yaterc**（类似 vim 的 `vimrc` / neovim 的 `init.vim`）：
选项就是普通的模块级变量，配置文件里可以写任意 Python 代码。

一份最小配置：

```python
keymap = "vim"
theme = "latte"
tab_width = 2
use_spaces = False
```

可直接参考包内随附的 [yaterc.example](../yaterc.example)（复制为 `~/.yate/yaterc`
或项目内的 `yaterc` 即可生效）。

## 配置文件位置与加载顺序

启动时 yate 按以下顺序加载配置，**后加载的文件覆盖先加载的同名选项**（与
vim 的 `~/.vimrc` → `./.vimrc` 规则一致）：

| 顺序 | 来源 | 路径 | 说明 |
|---|---|---|---|
| 1 | 用户级 | `~/.yate/yaterc` | 全局个人配置，不存在则跳过 |
| 2 | 项目级 | 从当前目录（或启动时打开的文件所在目录）**逐级向上**查找名为 `yaterc` 的文件 | 最近一级生效；适合随项目提交到版本库；**仅当该文件所在目录受信任时才会加载**（否则启动时提示 `yaterc: skipped untrusted ...`——在该工作区内执行 `:trust` 即可加载） |
| 3 | 命令行指定 | `yate -u <文件>` | **替换**上面两个来源，只加载该文件 |

特例：`yate -u NONE` 完全跳过配置加载（vim 同款语义）。

加载行为的几个细节（实现见 [yate/config.py](../config.py)）：

- 多个文件在**同一个命名空间**内依次执行，因此项目级配置能看到（并覆盖）
  用户级配置里已设置的变量。
- 配置文件里被识别的选项只有下表所列的那些；**未识别的变量会被静默忽略**，
  但你可以在里面定义任意辅助变量/函数供后续使用。
- 任何文件读取失败、语法错误、运行时异常都**不会导致编辑器崩溃**：
  出错的文件被跳过，问题以 `yaterc: ...` 前缀显示在启动时的消息栏，
  其余文件继续加载。

### 一键初始化与清理

不想手动建目录、复制模板，可用两个"执行后退出"的命令：

- `yate --setup-defaults`：创建 `~/.yate/`，把随包 `yaterc.example`
  安装为 `~/.yate/yaterc`（已存在则跳过；`--force` 覆盖并把旧文件备份为
  `yaterc.yate-bak`，已有备份保留最早版本），同时把官方主题/扩展示例以
  `.example` 后缀放到 `~/.yate/themes/`、`~/.yate/extensions/`（改名 `.py`
  后才会被扫描加载）。
- `yate --cleanup-defaults`：删除 `yaterc`、`themes/`、`extensions/`，
  交互终端下会要求确认（非交互需 `--force`）；`data/` 崩溃日志默认保留，
  加 `--include-data` 才删除；非 yate 创建的文件保持不动；目录清空后
  `~/.yate` 本身一并移除。

## 选项参考

| 选项 | 类型 | 默认值 | 合法值 | 说明 |
|---|---|---|---|---|
| `keymap` | `str` | `"vsc"` | `"vsc"` / `"vim"` | 按键映射。非法值回退默认并报错 |
| `key_protocol` | `str` | `"auto"` | `"auto"` / `"legacy"` | Windows 键盘输入通道，启动时读取一次。`auto` 使用能还原和弦的驱动，使 ctrl+数字 / ctrl+` / ctrl+shift+字母 完整送达；`legacy` 恢复 Windows 原生驱动。非 Windows 平台忽略该项。非法值回退默认并报错 |
| `theme` | `str` | `"mocha"` | 内置主题名或自定义主题名 | 配色方案，见下文 |
| `tab_width` | `int` | `4` | `1`–`16` 的整数 | Tab 键插入的空格数，也是 Tab 的显示宽度与**缩进单位**（自动缩进、回车续缩进、增/减缩进都按它计算）；`True`/`False` 等非整数被拒绝 |
| `use_spaces` | `bool` | `True` | `True` / `False` | `True` 时 Tab 与缩进用空格；`False` 时插入真实制表符 |
| `extensions` | `str` 或 `list[str]` | 无 | 存在的文件/目录路径 | 额外扩展脚本路径，见[下文](#扩展路径extensions)；多个 rc 文件**累加**而非覆盖 |
| `disabled_extensions` | `str` 或 `list[str]` | 无 | 非空扩展名字符串 | 按文件名主干禁用随包默认扩展（如 `["python_lsp"]`），见[下文](#扩展路径extensions)；多个 rc 文件**累加**去重 |
| `theme_dirs` | `str` 或 `list[str]` | 无 | 存在的文件/目录路径 | 客制化主题目录（或单个 `*.py` 主题文件），见[下文](#客制化主题目录theme_dirs)；多个 rc 文件**累加**而非覆盖 |
| `shell` | `str` | 平台默认 | 非空字符串 | 集成终端（`` Ctrl+` `` 打开）启动的 Shell，可带参数（如 `"pwsh -NoLogo"`）；默认 Windows 为 `pwsh`→Windows PowerShell→`cmd.exe`，POSIX 为 `$SHELL`→`bash`→`/bin/sh` |
| `terminal_height` | `int` | `12` | `3`–`40` 的整数（布尔/浮点/字符串被拒绝） | 集成终端面板高度（行数） |
| `show_hidden` | `bool` | `False` | `True` / `False` | 文件树是否默认显示点文件（隐藏文件）；`False` 表示默认隐藏，需手动切换。非布尔值被拒绝 |
| `support_mouse` | `bool` | `True` | `True` / `False` | 鼠标交互总开关。`False` 忽略所有鼠标事件（文本区、标签栏、文件树、终端、滚动条、分隔条拖拽）；键盘输入不受影响。非布尔值被拒绝 |
| `which_key` | `bool` | `True` | `True` / `False` | which-key 面板的总开关。`False` 时面板彻底不显示（挂起弦候选、`ctrl+w` 窗格组合、F9 钉住式速查页皆关闭），F9 toggle 变为空操作。非布尔值被拒绝 |
| `which_key_auto` | `bool` | `True` | `True` / `False` | 仅控制自动触发：挂起弦候选与 `ctrl+w` 窗格组合的自动弹出。`False` 时自动弹出关闭，但 `<f9>` 钉住式速查页仍可用。`which_key=False` 优先且隐藏一切；非布尔值被拒绝 |
| `wrap` | `bool` | `False` | `True` / `False`（经 `:set` 时也接受 `on`/`off`、`1`/`0`、`yes`/`no`） | 软换行显示开关：长行按视口宽度以显示单元格折行（tab 展开、宽字符整字不拆）；续行行号槽留空；诊断仍按逻辑行显示。只影响显示——不改 buffer 文本、撤销历史与文件字节；横向滚动仅在 wrap off 时生效。会话内可用 `:set wrap=on|off` 或 `Alt+Z` 切换。非法取值被拒绝 |
| `git_enable` | `bool` | `True` | `True` / `False` | 被动 git 集成总开关：状态栏显示分支名与干净/脏标记，gutter 标注行级变更，文件树按 git 状态着色。非 git 目录下轮询静默降级，非 git 用户无感知。非法取值被拒绝 |
| `git_poll_interval` | `int` | `3` | `1`–`300` 的整数（布尔/浮点/字符串被拒绝） | 两次 git status 轮询的间隔秒数；上限即子进程产生频率上限。启动时读取——改动需重启生效 |
| `file_watch` | `bool` | `True` | `True` / `False`（`on`/`off`、`1`/`0`、`yes`/`no` 经 `:set` 接受） | 外部文件变更监视总开关：已打开文件每 `file_watch_interval` 秒轮询一次磁盘状态。无本地编辑的 buffer 自动重载（保留光标与只读状态）；有未保存编辑的 buffer 收到一次性冲突提示——`:reload` 丢弃本地修改，不作为即保留；chunked（大文件）文档仅提示（`:fullload` 或重开）；磁盘上被删除的文件只报一次。yate 自身的 `:w` / `:saveas` 不会产生误报。非法取值被拒绝 |
| `file_watch_interval` | `int` | `2` | `1`–`300` 的整数（布尔/浮点/字符串被拒绝） | 两次文件变更轮询的间隔秒数；上界与 `git_poll_interval` 一致。启动时读取——改动需重启生效 |
| `session_persist` | `bool` | `True` | `True` / `False` | 会话持久化总开关：控制退出时的自动保存（配合 `session_restore` 才有启动恢复）。`False` 关闭保存；显式 `:mksession` / `:loadsession` 仍可用。非布尔值被拒绝 |
| `session_restore` | `bool` | `False` | `True` / `False` | 无参数启动时自动恢复上次会话。默认关闭：普通启动显示干净的欢迎页；`:loadsession` 与目录/文件参数不受影响。非布尔值被拒绝 |
| `mru_size` | `int` | `100` | `0`–`500` 的整数（布尔/浮点/字符串被拒绝） | 最近文件（MRU）列表容量；`0` 禁用最近文件记录与 Ctrl+P 最近文件分组 |
| `language_servers` | `list[dict]` | 无 | 见[下文](#声明式语言服务器language_servers) | 声明式注册 LSP 语言服务器；打开匹配文件时自动激活，无需写扩展 |
| `screen_saver` | `dict` | 见[下文](#空闲屏保screen_saver) | 含 `enable` / `interval` / `switch` / `dist_*_bound` / `characters` 键的 dict | 空闲屏保设置，见[下文](#空闲屏保screen_saver) |
| `file_preview` | `dict` | 见[下文](#文件预览file_preview) | 含 `enable` / `position` / `size` / `max_lines` / `max_size` 键的 dict | Ctrl+P 快速打开的文件预览设置，见[下文](#文件预览file_preview) |
| `large_file` | `dict` | 见[下文](#大文件large_file) | 含 `threshold` 键的 dict | 超大文件分段（渐进）加载设置，见[下文](#大文件large_file) |
| `yate_trace` | `bool` | `False` | `True` / `False` | 运行日志开关（默认关闭）；开启后写入 `~/.yate/data/logs/`，见[下文](#运行日志yate_trace) |
| `yate_trace_level` | `str` | `"DEBUG"` | `DEBUG` / `INFO` / `WARNING` / `ERROR` / `CRITICAL`（大小写不敏感） | 运行日志等级，与 Python `logging` 内置等级一致 |

非法取值不会中断加载：对应选项保持默认，错误信息出现在启动消息栏。

选项的作用范围：

- `keymap` / `theme` 在启动时生效；`theme` 是进程级全局状态（同 vim 的
  colorscheme）。
- `tab_width` / `use_spaces` 会传播到**所有新建和打开的 buffer**
  （见 [yate/session.py](../session.py) 中 `make_buffer` / `apply_buffer_options`），
  同时决定缩进单位（见 3.5 节「输入辅助」）。
- `shell` 在启动终端 Shell 时读取（会话内 `:set shell=…` 后需重启 Shell 生效）；
  `terminal_height` 同时支持会话内 `:set terminal_height=<n>` 立即调整。
- `yate_trace` / `yate_trace_level` 在**启动时**读取（进程生命周期内不变），
  需要临时开关请用下节的环境变量。
- `which_key` 由 `WhichKeyFlows` 在每次 `refresh()`（以及每次 `toggle()`）
  时读取；`:set which_key=off|on` 会立即切换面板可见性。
- `which_key_auto` 同样由 `WhichKeyFlows.refresh()` 每次读取（不进入
  `toggle()`）；`:set which_key_auto=off|on` 即时生效。`which_key=False`
  优先：总开关关闭时，无论 `which_key_auto` 取何值，面板一律不显示。
- `file_watch` 在每次轮询 tick 时求值；`:set file_watch=off|on` 会立即停止/重新
  武装计时器（见下文会话内列表）；`file_watch_interval` 在启动时读取。

### 与 `.editorconfig` 的关系

`tab_width` / `use_spaces` 是全局回退值：命中的 `.editorconfig` 节按文件覆盖它们。
`fileencoding` / `fileformat` 作用于当前文档：已有文件的编码与换行探测结果优先于
`.editorconfig`；新建 buffer 则先取 `.editorconfig` 的 `charset` / `end_of_line`，
再回退内置默认。保存策略（`trim_trailing_whitespace`、`insert_final_newline`）
与参考列宽 `max_line_length` 同样按文件来自 `.editorconfig`。
详见 [EditorConfig 支持](editorconfig.zh.md)。

## 运行日志（`yate_trace`）

yate 默认**不写任何日志**。排查问题时打开开关，日志以追加方式写入
`~/.yate/data/logs/yate-YYYYMMDD-HHMMSS-<pid>.log`——与崩溃报告
`~/.yate/data/crash-*.err` 同级目录：前者覆盖"活着但不对"，后者覆盖"死得难看"。

```python
yate_trace = True              # 打开运行日志
yate_trace_level = "DEBUG"     # DEBUG | INFO | WARNING | ERROR | CRITICAL
```

等级就是 Python 标准库 `logging` 的内置等级（大小写不敏感）：

| 等级 | 数值 | 记录内容 |
|---|---|---|
| `DEBUG` | 10 | 扩展加载、配置解析、LSP 交互等细节 |
| `INFO` | 20 | 打开/关闭/保存文件、语言服务器启停 |
| `WARNING` | 30 | 可恢复的失败（保存失败、服务器启动失败） |
| `ERROR` | 40 | 错误（含未捕获异常，与崩溃报告互为备份） |
| `CRITICAL` | 50 | 严重错误 |

只在这一次会话打开，用环境变量（**优先级高于 yaterc**，无需改配置文件）：

```powershell
$env:YATE_TRACE = "1"; $env:YATE_TRACE_LEVEL = "INFO"; yate
```

```bash
YATE_TRACE=1 YATE_TRACE_LEVEL=INFO yate
```

`YATE_TRACE` 接受 `1` / `true` / `yes` / `on`（开启）与 `0` / `false` / `no` /
`off`（关闭，压过 yaterc 里的 `yate_trace = True`）；未设置时以 yaterc 为准，
两者都没有则默认关闭。

日志目录不可写时只在 stderr 打一条警告，编辑器照常启动；
`yate --cleanup-defaults --include-data` 会连同 `data/logs` 一并删除。

## 内置主题

八套内置主题（四套 Catppuccin 风味 + One / Gruvbox）：

| 名称 | 主题 | 明暗 |
|---|---|---|
| `mocha` | Catppuccin Mocha | 深色（默认） |
| `macchiato` | Catppuccin Macchiato | 深色 |
| `frappe` | Catppuccin Frappé | 深色 |
| `latte` | Catppuccin Latte | 浅色 |
| `onedark` | One Dark | 深色 |
| `onelight` | One Light | 浅色 |
| `gruvbox-dark` | Gruvbox Dark | 深色 |
| `gruvbox-light` | Gruvbox Light | 浅色 |

另有 Dracula 与 Ayu 官方主题模板随包附带，拷贝为 `*.py` 即可启用，
见[主题指南](themes.zh.md)。

## 自定义主题

yaterc 的命名空间中注入了 `register_theme()` 函数，用于注册自定义
`Theme`。最省事的做法是用 `dataclasses.replace` 复制一个内置主题再
覆盖少量颜色：

```python
from dataclasses import replace
from yate.editor_components.theme import THEMES, register_theme

register_theme(replace(
    THEMES["mocha"],
    name="my-mocha",        # 必须唯一，作为 theme 选项引用
    label="My Mocha",
    accent="#89b4fa",      # 主色：状态栏底色、活动 tab、选中项
    accent2="#cba6f7",     # 次色：mauve/紫
))

theme = "my-mocha"
```

`Theme` 的字段（定义见 [yate/editor_components/theme/themes.py](../editor_components/theme/themes.py)）按用途分组：

- **背景**：`bg`（编辑区）、`panel`（tab 栏/侧栏/状态栏）、`surface`
  （当前行/输入框）、`gutter_bg`（行号槽）、`border`（分隔线）
- **叠加层**：`selection_bg`（选区）、`match_bg` / `match_active_bg`
  （搜索匹配/当前匹配）、`on_accent`（绘制在 accent 色块上的文字色）
- **前景**：`fg`、`fg_dim`（注释/弱化）、`fg_muted`、`fg_bright`（强调）
- **强调色**：`accent`、`accent2`、`green`、`yellow`、`red`、`orange`
- **模式色块**：`mode_normal_bg`、`mode_insert_bg`、`mode_visual_bg`、
  `mode_command_bg`
- **语法色板**：`syn_keyword`、`syn_string`、`syn_number`、`syn_comment`、
  `syn_function`、`syn_type`、`syn_constant`、`syn_builtin`、`syn_decorator`、
  `syn_operator`、`syn_property`

注意：`name` 与内置主题重名会覆盖内置主题。

## 客制化主题目录（theme_dirs）

少量改色可以直接在 yaterc 中调用 `register_theme()`（见上节）；要维护
可复用的主题库时，用 `theme_dirs` 指定目录，yate 启动时加载其中所有
`*.py` 主题文件（下划线开头的跳过），也支持直接给单个 `*.py` 文件：

```python
theme_dirs = "~/.yate/themes"          # 单个目录，字符串即可
theme_dirs = [
    "~/.yate/themes",                  # ~ 自动展开
    "./team-themes",                   # 相对路径：相对本 yaterc 所在目录
    "./extras/solarized.py",           # 单个主题文件
]
theme = "my-mocha"                     # 选用这些文件注册的主题
```

主题文件是普通 Python，作用域内已注入 `Theme` 与 `register_theme()`，也可
正常 `import`。文件示例（`~/.yate/themes/my_mocha.py`）：

```python
from dataclasses import replace
from yate.editor_components.theme import THEMES

register_theme(replace(THEMES["mocha"], name="my-mocha", accent="#89b4fa"))
```

路径规则与加载行为：

- `~` 会展开为用户主目录；**相对路径相对声明它的 yaterc 文件所在目录**解析。
- 用户级和项目级 yaterc 中的 `theme_dirs` **累加**；同一路径重复声明去重。
- 路径不存在、类型错误会作为配置错误显示在启动消息栏；单个主题文件出错
  不影响其余文件加载。
- 同一文件即使被多个来源命中也只执行一次（按解析后的绝对路径去重）。

除 rc 声明外，`./themes/` 和 `~/.yate/themes/` 会被自动扫描，也可用命令行
`--theme-dir <目录或文件>`（可重复）追加；`~` 会展开（PowerShell/cmd 下也
生效）。同名主题的加载优先级（后者覆盖前者）：
内置主题 < 默认目录 < yaterc `theme_dirs`（先用户 rc、后项目 rc）
< 命令行 `--theme-dir`。注册成功后即可用 `:theme <名称>` 切换，也可在启动时
用 `--theme <名称>` 直接选用（覆盖 yaterc 中的 `theme`）。

## 扩展路径（extensions）

`extensions` 选项声明要加载的自定义扩展脚本（扩展 API 见
[yate/services/extensions/\_\_init\_\_.py](../services/extensions/__init__.py)）。每个
扩展就是一个暴露 `setup(api)` 函数的 `.py` 文件，通过 `api` 注册动作、
按键绑定和 `:` 命令：

```python
def setup(api):
    @api.command("hello", "greet from an extension")
    def hello(args):
        api.message("hello from my extension!")
```

`extensions` 接受一个路径字符串或路径列表，每一项可以是：

- **目录**：加载该目录下所有 `*.py`（下划线开头的文件跳过）；
- **`.py` 文件**：只加载该文件。

```python
extensions = "~/.yate/myext.py"          # 单个文件
extensions = [
    "~/.yate/extensions",                # 目录：加载其中所有 .py
    "./tools/yate_exts",                 # 相对路径：相对本 yaterc 所在目录
    "/opt/yate/extra.py",                # 绝对路径
]
```

路径规则与加载行为：

- `~` 会展开为用户主目录；**相对路径相对声明它的 yaterc 文件所在目录**
  解析（因此项目级 yaterc 里的相对路径随项目移动仍然有效）。
- 用户级和项目级 yaterc 中的 `extensions` **累加**（与标量选项的"后者
  覆盖"语义不同）；同一路径在多个文件中重复声明只加载一次。
- 路径不存在、类型错误（非字符串/非列表）会作为配置错误显示在启动消息栏，
  不影响其余选项。
- 同一脚本即使同时被 rc 路径、默认目录和命令行参数命中，也只会加载一次
  （按解析后的绝对路径去重），避免命令/绑定重复注册。

除 rc 声明外，yate 会先自动加载**包内随附扩展** `yate/extensions/`
（目前为 `python_lsp`，无论工作目录在哪都生效），
再扫描默认目录 `./extensions/`（仅限已用 `:trust` 信任的工作区——见
extensions.md）和 `~/.yate/extensions/`，也可用命令行
`--ext <文件>` / `--ext-dir <目录>` 追加。要跳过某个随包默认扩展，用
`disabled_extensions` 列出其文件名主干（不含 `.py`）：

```python
disabled_extensions = ["python_lsp"]
```

该选项接受字符串或字符串列表（空白自动去除），多个 rc 文件之间累加并
去重；它只影响随包扩展，用户/项目/命令行脚本不受影响。非法取值作为
配置错误显示在启动消息栏。完整的加载顺序与扩展 API 见
[extensions.zh.md](extensions.zh.md)。

## 声明式语言服务器（language_servers）

`language_servers` 用纯数据列表声明 LSP 语言服务器，免去编写扩展。
配置后打开扩展名匹配的文件时**自动激活**（首次匹配惰性启动，每个
服务器 × 项目根一个进程），字段与扩展 API
`api.lsp.register_server(...)` 一致：

```python
language_servers = [
    {
        "name": "rust-analyzer",                  # 必填：状态栏显示名
        "command": "rust-analyzer",               # 必填：可执行文件（非空）
        "args": [],                                # 可选：命令行参数，默认 []
        "filetypes": ["rs"],                      # 必填：不带点的扩展名（".rs" 亦可）
        "language_ids": {"rs": "rust"},           # 可选：filetype -> LSP languageId
        "root_markers": ["Cargo.toml", ".git"],   # 可选：缺省用内置根标记
        "env": {"RUST_LOG": "info"},              # 可选：额外环境变量
        "initialization_options": None,           # 可选：initializeOptions
        "settings": None,                         # 可选：服务器配置
    },
    {
        "name": "typescript",
        "command": "typescript-language-server",
        "args": ["--stdio"],
        "filetypes": ["ts", "tsx", "js", "jsx"],
        "language_ids": {"ts": "typescript", "tsx": "typescriptreact",
                         "js": "javascript", "jsx": "javascriptreact"},
        "root_markers": ["package.json", "tsconfig.json", ".git"],
    },
]
```

校验与加载语义：

- `name` / `command` / `filetypes` 必填；`command` 必须是非空字符串，
  `filetypes` 必须是非空字符串列表（`args` / `root_markers` 等同理）。
  列表字段也接受元组；`name` / `command` 两端空白自动去除；扩展名前导点
  自动剥离（`".rs"` → `"rs"`，但 `"."` / `".."` 这类值报错）；
  `language_ids` / `env` 必须是字符串到字符串的映射；未识别的多余键忽略。
  非法条目被跳过并在启动消息栏报错，同一列表中的其余条目仍然生效。
- 与标量选项一致，后加载的 yaterc **整体替换**该列表（不累加）。
- 选项在扩展加载**之后**注册：同名条目替换扩展注册（包括内置 Python
  服务器），可用 `"name": "python"` 自定义 Python 服务器命令。
- 仅配置不会启动进程；未命名 buffer 与不匹配的文件不受影响。

> 主流语言的安装命令与完整食谱见 [lsp.zh.md](lsp.zh.md)
> （[English](lsp.en.md)）。

## 空闲屏保（`screen_saver`）

yate 内置全终端空闲屏保：离开时像素小人会在屏幕上游行。`Alt+Shift+S`
随时手动开关；默认配置下，键盘与鼠标连续 120 秒无输入也会自动进入，
任意按键或移动鼠标即退出。

```python
screen_saver = {
    "enable": True,        # 总开关（False 同时禁用 Alt+Shift+S）
    "interval": 120,       # 无输入自动触发的秒数（0 = 仅手动）
    "switch": 0,           # 两次产生的最小间隔秒数（0 = 仅按 1/8-1/3 规则）
    "dist_lower_bound": 0.125,  # 可选路程窗口（float 或 "p/q" 分数）；
    "dist_upper_bound": "1/3",  # 两者同时设置时忽略 `switch`
    "characters": [],      # 名字白名单；[] = 全部阵容
}
```

| 键 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `enable` | `bool` | `True` | 总开关；`False` 同时禁用自动触发与 `Alt+Shift+S`。 |
| `interval` | `int` `0`–`3600` | `120` | 无输入多少秒后自动进入；`0` 表示仅手动。 |
| `switch` | `int` `0`–`3600` | `0` | 两次产生之间的最小间隔秒数；`0` 表示最新的角色走到全程 1/8–1/3（随机）时立即产生下一个。两个 `dist_*_bound` 同时设置时被忽略。 |
| `dist_lower_bound` / `dist_upper_bound` | `(0, 1)` 内的 `float` 或 `"p/q"` | 未设置 | 显式指定随机产生窗口占全程的比例（如 `0.25` 或 `"1/8"`），两种写法可混用；两键必须同时设置且 `lower < upper`，此时完全取代 `switch`。 |
| `characters` | `list[str]` | `[]` | 阵容名字白名单；空表示全部。未知名在启动时报告；若白名单没有任何有效名字，屏保拒绝启动，不回退为全部。 |

屏幕上的精灵组成一支小游行队：每只走过**当前**终端宽度后从右缘离场；
当最新的一只走到全程 1/8–1/3（随机）的某点时产生后继——后继必须是
当前不在跑的角色，其所在行带要么空闲、要么与它相交的每只走者都已
走远：走者尾部与产生列之间的间隙必须超过 `dist_upper_bound` × 全程
（未显式设置窗口时内置为 1/3）。所有精灵同速行走，产生时刻定的间距
终身不变，因此精灵之间绝不重叠。若没有满足规则的行，则暂不产生，
等有走者离场腾出行带再说。调大 `switch` 可让游行节奏变慢；
也可用 `dist_lower_bound` / `dist_upper_bound`（float 或 `"1/8"` 式分数字符串）
显式固定产生窗口，此时完全取代时间规则。
缺键保默认；类型错误的键单独报错并保默认，其余键仍然生效；后加载的
合法声明整体替换前值。阵容为 27 只致敬风格的原创像素角色（经典街机 /
红白机形象近似绘制，外加《神奇数字马戏团》五人组），运行
`python -m tools.pack rosters` 可生成带名字标签的 `roster.svg` 供查阅
完整名单。

## 文件预览（`file_preview`）

`Ctrl+P` 快速打开（见手册 3.8 节「命令面板」）可在搜索结果旁显示光标所指
文件的只读预览：预览跟随高亮项，按文件类型自动语法高亮（tree-sitter 优先、
regex 兜底），着色来自主题的 `syn_*` 语法色板——见[自定义主题](#自定义主题)。
二进制文件与超限文件降级为提示文案。`enable = False` 时 Ctrl+P 与旧行为
完全一致。

```python
file_preview = {
    "enable": True,        # 预览窗格总开关
    "position": "right",   # 预览窗格在结果列表的哪一侧（也可 "left"）
    "size": 60,            # 预览占 palette 宽度的百分比（10-80）
    "max_lines": 2000,     # 单次预览读取/高亮的行数上限
    "max_size": 1048576,   # 字节上限；超过则不读取文件
}
```

| 键 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `enable` | `bool` | `True` | 总开关；`False` 关闭预览窗格，`Ctrl+P` 与旧行为完全一致。 |
| `position` | `str` | `"right"` | 预览窗格位于结果列表哪一侧：`"right"` 或 `"left"`。 |
| `size` | `int` `10`–`80` | `60` | 预览窗格宽度占 palette 宽度的百分比。 |
| `max_lines` | `int` `1`–`100000` | `2000` | 单次预览读取与高亮的行数上限；超出截断并提示。 |
| `max_size` | `int` `1024`–`16777216` | `1048576` | 文件字节上限（1 MiB）；超限文件不读取，窗格只显示提示。 |

缺键保默认；类型错误的键单独报错并保默认，其余键仍然生效；后加载的
合法声明整体替换前值。

## 大文件（`large_file`）

超过 `threshold` 的文件以**分段（chunked）文档**打开：首屏只读首块即可
呈现，其余内容随滚动/跳转按需加载（后台扫描建立行索引，行号与滚动条
始终精确）。分段文档只读：输入、`:w`、`:saveas` 一律拒绝，占位行不会
触达写入器。`:fullload` 把当前文档升级为全量可编辑缓冲——整个文件读入
内存，以内存换编辑能力，由用户显式选择。无法按块对齐的文件（仅 `\r`
行尾）自动回退全量加载。编码探测只看文件头部：文件后段的编码若与前段
不同（如大部分 ASCII 的日志里混有少量旧编码行），后文可能显示替换字符，
`:fullload` 可按全文件重新解码。hex 视图共用同一分块加载层且不再有大小上限：
原先 100 MB 一次性整读上限已移除，任意大二进制均可打开（保存只把编辑
过的脏字节就地写回）。

```python
large_file = {
    "threshold": 8388608,  # 字节；0 禁用分段加载
}
```

| 键 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `threshold` | `int`，`0` 或 `1048576`–`1073741824` | `8388608` | 超过该字节数（8 MiB）的文件走分段打开。`0` 彻底禁用分段加载；其余合法值须在 1 MiB 与 1 GiB 之间。启动期生效（非 `:set` 选项）。 |

缺键保默认；类型错误或越界的值报错并保默认；后加载的合法声明整体替换
前值。

## 命令行交互

- `yate -u <文件>`：只加载指定配置文件。
- `yate -u NONE`：不加载任何配置。
- `yate --keymap vim`：命令行显式指定的 keymap **优先级高于 yaterc**
  （`--keymap normal` 是 `vsc` 的兼容别名）；不传 `--keymap` 时使用
  yaterc 的值。

## 会话内临时更改

以下 `:` 命令只影响当前会话，不会写回 yaterc 文件：

- `:set keymap=vsc|vim`、`:vim`、`:vsc`（`:normal` 为 `:vsc` 别名）
- `:theme <名称>` / `:colorscheme <名称>`（不带参数列出可用主题）
- `:set shell=<命令>`（下次启动终端 Shell 时生效）、`:set terminal_height=<3-40>`
  （立即调整终端面板高度）
- `:set file_watch=on|off`（立即停止/重新武装监视计时器）、
  `:set file_watch_interval=<1-300>`（下次启动生效）
- `:reload` — 从磁盘重读当前文件（丢弃本地编辑；监视器的冲突提示会点名该命令）

要永久生效，请把对应选项写进 yaterc。
