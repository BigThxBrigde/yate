# yate

[English](README.md) · **中文**

**yate** — *yet another terminal editor*，基于 [Textual](https://www.textualize.io/)
构建的现代终端文本编辑器。分层架构：`editor_core` 为纯编辑逻辑（与 UI 解耦，
可无头测试），`editor_components` 为 Textual 界面。`YateApp` 只是瘦外壳，`editor.py`
持有运行中的编辑器（`Editor`：会话 + 服务 + 组件树 + 操作），`session.py`
持有无 UI 的文档会话（`EditorSession`）；`editor_components/*` 负责渲染，
`editor_core` 保持纯编辑逻辑。

## 📖 用户手册 / Manual

完整使用说明（中英双语），会话内也可按 `F8` 或输入 `:manual` 打开：

| 语言      | 文件                                                         |
| ------- | ---------------------------------------------------------- |
| 中文      | [yate/resources/manual.zh.md](yate/resources/manual.zh.md) |
| English | [yate/resources/manual.en.md](yate/resources/manual.en.md) |

## Changelog / 变更日志

版本历史由 git 历史自动生成：[CHANGELOG.zh.md](CHANGELOG.zh.md) · [English](CHANGELOG.md)。运行时可通过 `yate --changelog [en|zh]` 直接打印，或在编辑器内用 `:changelog [en|zh]` 命令浏览。

## 截图 / Screenshots

每个功能都有随包工具生成的运行截图与场景说明，集中在
[screenshots 画廊](screenshots/README.md)——`python -m tools.screenshots`
可经 Textual pilot 无头再生全部截图。

![yate — 布局：文件树、标签栏与语法高亮](screenshots/layout-explorer.svg)

## 特性

> 完整特性与功能清单（18 个维度）：[FEATURES.zh.md](FEATURES.zh.md) · English: [FEATURES.md](FEATURES.md)

- **VS Code 风格布局**：活动标签栏、EXPLORER 文件树侧栏、面包屑路径栏、扁平化状态栏
- **两套内置键位**：`vsc`（VS Code 风格、无模式，默认）与 `vim`（NORMAL/INSERT/VISUAL/VISUAL-LINE
  模式 + `:` ex 命令行），运行中可用 `Ctrl+/` 一键切换
- **软换行**：`Alt+Z`（两套键位通用）或 `:set wrap=on|off` 切换纯显示折行——
  不改 buffer 文本、撤销历史与文件字节；vim 独有 `gj`/`gk` 按显示行移动、可停在续行
- **语法高亮**：内置高亮引擎，按文件类型着色关键字/字符串/数字/注释/函数等，
  可用 `:set filetype=` 手动指定语法类型；regex 后端开箱覆盖 30 种内置语言
  （C#、Rust、Go、HTML、CSS、YAML、SQL、Lua、Perl、PHP、Ruby、PowerShell、
  Zig 等），安装可选 tree-sitter 后端（`pip install -e ".[ts]"`）后，其中 25 种
  （除 JSONC、INI、Perl、SCSS、LESS 外）改由真实语法树解析驱动；
  扩展也可注册自定义语法（`api.syntax`）
- **八套内置主题**：四套 Catppuccin（`mocha` 默认深色、`macchiato`、`frappe`、
  `latte` 浅色）外加 One Dark/Light 与 Gruvbox dark/light；Dracula 与 Ayu
  以随包模板形式提供，拷贝即可启用；另支持 yaterc 注册自定义主题，也可用
  `theme_dirs` / `--theme-dir` 从主题目录批量加载客制化主题
- **Nerd Font 图标**：文件树与文件类型图标（`yate --install-font` 安装随包字体，
  并在可能时自动配置 Windows Terminal）
- **模糊查找**：`Ctrl+P` 快速打开文件（fzf 式子序列匹配、命中字符高亮），
  结果列表旁附带实时文件预览窗格（默认占 palette 宽度 60%，经 yaterc 的
  `file_preview` 字典配置），`Alt+Shift+P` 命令面板（全部 `:` 命令与命名动作）
- **多 buffer 标签页**：按路径打开（`Ctrl+O` / `:e`）、新建空 buffer（`Ctrl+N` / `:enew`）、
  关闭标签（`Ctrl+W` / `:bd`）、切换标签（`Ctrl+PageUp/Down`、`:bn` / `:bp`）
- **窗格分割（vim 风格）**：`:split` / `:vsplit`（别名 `:sp` / `:vs`，可带路径）、
  `:only`；vim 键位下 `Ctrl+W` 和弦（`s`/`v`/`q`/`o`/`hjkl`/`+`/`-`/`<`/`>`/`=`/`Ctrl+W`）；
  每个窗格的光标、选区和滚动相互独立
- **欢迎页**：空 buffer 启动时显示版本、键位提示
- **查找与替换**：`Ctrl+F` 实时查找并显示 `[序号/总数]`，`F3` / `Enter` 跳下一个匹配，
  `F4` 两步式全部替换（计入单条撤销记录，一次撤销即可还原）
- **Shell 命令**：`F2` 或 `:!命令`（如 `:!git status`）在后台工作线程执行，
  stdout/stderr 输出到可滚动浮层并标注退出码
- **集成终端**：`` Ctrl+` `` 切换底部终端面板（VS Code 风格布局），经 PTY 运行真实
  Shell（Windows ConPTY / POSIX pty）；`:term` / `:termclose`、Shell 可在 yaterc
  的 `shell` 选项配置，面板高度用 `terminal_height`（默认 12 行）
- **yaterc 配置**：Python 语法配置文件（vimrc 风格），支持用户级/项目级/`-u` 三级加载
- **Python 扩展**：任意 `.py` 脚本通过 `setup(api)` 注册命令、按键绑定和动作；
  `yate/extensions/` 中的随包 Python LSP 扩展启动时自动加载，
  可用 yaterc 的 `disabled_extensions` 按名禁用
- **LSP 支持**：内置零依赖 LSP 客户端（`editor_lsp`），提供自动补全弹窗与诊断
  （下划线/装订槽标记/状态栏计数/`:diagnostics`）；没有语言服务器运行时，
  补全自动回退为已打开 buffer 的单词；语言服务器可在 yaterc 中用
  `language_servers` 声明式注册，也可通过扩展注册，随包 Python 服务器扩展
  会自动发现 pyright / python-lsp-server
- **屏保模式**：全终端空闲屏保——离开时像素小人走过整个屏幕；
  `Alt+Shift+S` 随时手动开关，无输入达到 `screen_saver.interval` 秒自动进入
  （任意按键或移动鼠标退出）；阵容为 27 只致敬风格原创像素角色（经典街机 /
  红白机形象，外加《神奇数字马戏团》五人组），经 yaterc 的 `screen_saver`
  字典配置；`python -m tools.pack rosters` 可生成阵容预览

灵感来自 Joel Yliluoma 的 ["that_editor"](https://github.com/bisqwit/that_editor)
状态栏吉祥物。所有屏保像素画均为 yate 原创致敬近似绘制——不使用、不分发
任何游戏素材。

## 环境要求

- Python ≥ 3.12
- 依赖：[textual](https://pypi.org/project/textual/) ≥ 8.0 与
  [pyperclip](https://pypi.org/project/pyperclip/) ≥ 1.8.2（系统剪贴板，
  供 yank / put 使用）
- 供应链说明（已知限制，另案跟踪）：运行时依赖只声明下界，仓库不提交
  lockfile，CI 也未接入 `pip-audit` / `osv-scanner`。需要可复现 / 可审计的
  安装时，请自行生成带哈希的锁文件，并在发布前本地执行 SCA。

## 安装

```powershell
git clone <this repo>
cd yate
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux
pip install -e .
```

安装后提供两个等价入口：

```powershell
yate                  # 控制台脚本
python -m yate        # 模块方式
```

## 使用

```powershell
yate                        # 打开空 buffer（显示欢迎页）
yate README.md              # 编辑文件
yate ./src                  # 打开目录，文件树浏览
yate --keymap vim .         # 以 vim 键位启动
yate -u ~/.yate/yaterc      # 使用指定配置文件
yate -u NONE                # 不加载任何 yaterc
yate --ext mytool.py        # 加载扩展脚本（可重复）
yate --ext-dir ./exts       # 加载目录下所有扩展（可重复）
yate --theme-dir ./themes   # 加载客制化主题目录（也接受单个 .py，可重复）
yate --theme my-mocha       # 以指定主题启动（覆盖 yaterc）
yate --diff old.py new.py   # 直接打开 diff 视图而非编辑器
yate --diff f1 f2 f3        # 三个文件 = 三路对比（base local remote）
yate --2way                 # 配合 --diff：强制两路对比（默认）
yate --3way                 # 配合 --diff：强制三路对比
yate --readonly notes.txt   # 以只读方式打开文件（拒绝编辑与保存）
yate --install-font         # 安装随包 Nerd Font 后退出
yate --setup-defaults       # 创建 ~/.yate 并写入默认 yaterc 与 *.example 模板后退出
yate --cleanup-defaults     # 删除上述配置后退出（data/ 保留，加 --include-data 一并删除）
yate --changelog zh         # 打印中文变更日志后退出
yate --diag                 # 打印环境与配置诊断报告后退出
yate --version              # 打印 yate / Python / 平台版本信息后退出
```

同一对比在会话内也可用 `:diff [--3way] 文件1 文件2 [文件3]`
（含空格的路径需加引号）。

### 常用键位（vsc 键位）

| 按键                              | 功能                                                   |
| ------------------------------- | ---------------------------------------------------- |
| `Ctrl+P`                        | 模糊快速打开文件                                             |
| `Alt+Shift+P`                   | 命令面板（检索并执行全部 `:` 命令与命名动作；vsc 模式下 `:` 是普通字符）          |
| `F5`                            | 打开命令行（ex 命令，`Esc` 退出）                                |
| `Ctrl+Q`                        | 退出（有未保存修改时拦截）                                        |
| `Ctrl+S`                        | 保存                                                   |
| `Ctrl+O` / `Ctrl+N` / `Ctrl+W`  | 按路径打开文件 / 新建空 buffer / 关闭当前标签                        |
| `Ctrl+PageUp` / `Ctrl+PageDown` | 上一个 / 下一个标签                                          |
| `Ctrl+F` / `F3` / `F4`          | 文件内查找 / 下一个匹配 / 两步式查找并全部替换                           |
| `F2`                            | 运行 Shell 命令（同 `:!命令`，输出显示在浮层）                        |
| `Ctrl+G`                        | 跳转到行（命令行直接输 `:42` 等效，`:+5` 相对跳转）                     |
| `Ctrl+B`                        | 显示/隐藏文件树（命令面板 `explorer` 同效）                         |
| `` Ctrl+` ``                    | 显示/隐藏底部集成终端（命令面板 `term` / `termclose`）               |
| `Ctrl+E` / `Ctrl+Shift+E`       | 聚焦文件树（后者同 VS Code）                                   |
| `Ctrl+1`                        | 聚焦编辑器（同 VS Code；Windows 上经和弦驱动在全部终端可用——其它平台仅 kitty/CSI-u 终端） |
| `Ctrl+/`                        | 在 vsc / vim 两套键位间切换（也可用 `:set keymap=…`）             |
| `Alt+Z`                         | 切换软换行（也可用 `:set wrap=on|off`）                           |
| `Ctrl+Space`                    | 触发补全（有语言服务器走 LSP，否则取已打开 buffer 的单词；`Tab`/`Enter` 接受） |
| `F1` / `F8`                     | 帮助 / 全部键位 · 打开中英双语用户手册                               |

文件树内（聚焦后）：`j`/`k` 移动，`l`/`h` 展开/折叠，`Enter` 打开文件，
`a` 新建文件，`A` 新建文件夹，`r` 重命名，`d`/`Del` 删除（输入 `y` 确认），
`Esc` 回编辑器。改名/删除会同步已打开的标签页。

vim 键位下：`i` 进入插入、`Esc` 回 NORMAL，`:` 打开命令行；
`:split`/`:vsplit` 分割窗格（简写 `:sp`/`:vs`，`:only` 只留本窗格）；
`Ctrl+W` 后接 `s`/`v` 分割、`q`/`o` 关闭或最大化窗格、`h`/`j`/`k`/`l`
在窗格与文件树间移动、`+`/`-`/`<`/`>` 调整大小、`=` 等分、`Ctrl+W` 循环焦点；
`gj`/`gk` 按显示行移动（跟随软换行），`Alt+Z` 切换软换行；
完整绑定见 F1 帮助。

## 配置（yaterc）

配置文件是普通 Python：选项即模块级变量。启动时依次加载
`~/.yate/yaterc`（用户级）和当前目录逐级向上的 `yaterc`（项目级，后者覆盖同名选项）。

```python
keymap = "vim"            # "vsc"（默认）/ "vim"
theme = "mocha"           # mocha | macchiato | frappe | latte | 自定义主题
tab_width = 4
use_spaces = True
shell = "pwsh -NoLogo"    # 集成终端 Shell（默认 pwsh/PowerShell/cmd 或 $SHELL/bash）
terminal_height = 12      # 终端面板高度，3–40 行
wrap = False              # 软换行显示（默认关闭）；用 Alt+Z 或 :set wrap=on|off 切换
theme_dirs = ["~/.yate/themes"]  # 客制化主题目录（默认也扫描 ./themes）
extensions = [            # 额外扩展路径（目录或 .py 文件，跨 yaterc 累加去重）
    "~/.yate/extensions",
    "./tools/my_ext.py",
]
disabled_extensions = []  # 禁用随包默认扩展，如 ["python_lsp"]
language_servers = [      # 声明式 LSP：打开匹配语言文件时自动激活，无需写扩展
    {"name": "rust-analyzer", "command": "rust-analyzer",
     "filetypes": ["rs"], "language_ids": {"rs": "rust"},
     "root_markers": ["Cargo.toml", ".git"]},
]
```

完整说明（含自定义主题、路径解析规则、错误行为）见
[yate/docs/yaterc.zh.md](yate/docs/yaterc.zh.md)（[English](yate/docs/yaterc.en.md)）；
可直接复制 [yaterc.example](yate/yaterc.example) 作为起点。`yaterc.example`
随测试保证可加载。

## 扩展

扩展是任何暴露 `setup(api)` 的 `.py` 文件：

```python
def setup(api):
    @api.command("hello", "greet from an extension")
    def hello(args):
        api.message("hello!")

    api.bind_key("<alt-h>", lambda ctx: hello(""), keymap="both")
```

加载方式（可组合）：

- **随包扩展**：`yate/extensions/` 中的 `*.py` 与 `*.lua` 启动时自动加载（任何
  工作目录下）；yaterc 中 `disabled_extensions = ["python_lsp"]` 可按文件名主干禁用
- 放入 `./extensions/` 或 `~/.yate/extensions/`（启动自动加载）；项目内的
  `./extensions/` 只在**受信任工作区**中自动加载——先在该目录执行一次
  `:trust`，否则启动会跳过它并提示
  `extensions: skipped untrusted <路径> (run :trust to load them)`
- yaterc 中 `extensions = [...]` 声明路径
- 命令行 `--ext 文件.py` / `--ext-dir 目录`

`api` 可注册命令（`command` / `register_command`）、按键绑定（`bind_key`，
支持 `vsc` / `vim` / `both`）、命名动作（`register_action`），并可访问
`api.buffer` / `api.doc` / `api.workspace`、`api.shell()` / `api.open_path()` /
`api.save()` / `api.message()`。完整模板见
[yate/extensions/example\_ext.py.example](yate/extensions/example_ext.py.example)
（去掉 `.example` 后缀后使用；提供 `:upper` / `:lower` / `:words` / `:sh`
命令 + `Alt+U` 绑定）。

### LSP 语言服务器

语言服务器按扩展名匹配、首次打开匹配文件时惰性启动，提供自动补全 + 诊断。
配置方式两种：

- **yaterc 声明式（推荐）**：`language_servers = [...]` 字典列表，配置后
  打开匹配文件自动激活，无需写扩展（见上方示例与 [yate/docs/lsp.zh.md](yate/docs/lsp.zh.md)）。
- **扩展**：`api.lsp.register_server(...)` 编程式注册。

随包扩展 [yate/extensions/python\_lsp.py](yate/extensions/python_lsp.py)，
打开 `.py` 文件时自动连接 Python 语言服务器，需自行安装其一：

```powershell
pip install python-lsp-server     # pylsp
npm install -g pyright            # 或 pyright-langserver
```

也可用环境变量 `YATE_PYTHON_LSP` 指定命令行（设为 `off` 可禁用）。
详细 API 与行为见用户手册第 16 节
（[中](yate/resources/manual.zh.md) / [En](yate/resources/manual.en.md)，
会话内 `:manual` 或 `F8`）。

## 项目结构

```
yate/
  editor_core/    # 纯编辑逻辑：buffer、文档模型、搜索引擎（无 Textual 依赖）
  editor_term/    # PTY 后端（ConPTY/POSIX pty）、VT100 仿真、Shell 解析
  editor_lsp/     # UI 无关的 LSP 客户端：JSON-RPC、进程管理、补全/诊断状态
  editor_syntax/ # 与 UI 无关的语法层：token 契约、正则 tokenizer 后端、
                 #   可选 tree-sitter 后端、按文件类型选择后端
  editor_components/   # Textual 界面：编辑器、文件树、状态栏、命令面板、终端、主题
  editor_sprites/ # 屏保精灵包：像素帧、角色名册、半块渲染
  flows/          # Editor 驱动的分领域操作流：补全、prompt、文档、窗口、扩展、shell、
                  #   覆盖层、which-key、LSP 同步/导航、鼠标、hover、分块、文件管理器、
                  #   宏、会话、git、文件监视
  keymaps/        # vsc / vim 键位定义与动作分发
  keyproto/       # 底层按键和弦模型与字节编解码（Windows 输入通道）
  services/       # workspace 遍历、shell、扩展加载、字体安装
  extensions/     # 随包扩展：python_lsp.py（内置 LSP）+ Lua 游戏包（games.lua、
                  #   nethack/pacman/snake/tetris、lib/ 引擎、_yate API 声明）
                  #   + *.py.example 模板（example_ext、yatesh/lua、batch/ini/fsharp/
                  #   git/diff 语法）；.example 后缀不会自动加载
  docs/           # 中英双语文档（*.zh.md / *.en.md）：yaterc、扩展、主题、LSP、
                  #   游戏、which-key、editorconfig、文件管理器、git
  resources/      # manual.zh.md / manual.en.md 双语用户手册、构建期生成的
                  #   changelog.en.md / changelog.zh.md、*.tcss 样式表、
                  #   fonts/、theme_examples/（拷贝即用的主题模板）
  __init__.py     # 包元数据（__version__）
  __main__.py     # `python -m yate` 模块入口
  actions.py      # 内置动作表（注册表本体在 `registries.py`）
  config.py       # yaterc 配置系统
  app.py          # YateApp：瘦外壳（CSS、主题桥、生命周期、按键转发）
  editor.py       # Editor：运行中的编辑器（会话/服务、控件树、各项操作）
  editor_compose.py   # Editor 控件树的组装工厂（入口 `compose_editor`）
  editor_dispatch.py  # 按键与鼠标分派路由（Editor 上的薄委托）
  session.py      # EditorSession：打开的文档、当前文档/缓冲区、搜索状态
  session_snapshot.py # 会话持久化快照的纯数据模型 + JSON 编解码
  registries.py   # 与 UI 无关的 ActionRegistry / CommandRegistry 叶子模块
  editorconfig.py # 与 UI 无关的 `.editorconfig` 解析：INI 子集、root 链、glob
  cli.py          # 命令行入口
  commands.py     # 内置 `:` 命令表
  cmdline_completions.py  # 底部命令行的 Tab 补全候选（纯函数）
  diagnostics.py  # `yate --diag` 环境与配置诊断报告
  dist_meta.py    # Requires-Dist 解析（运行期诊断与构建脚本共用）
  logs.py         # 崩溃报告 + 可选的运行时 trace 单例
  paths.py        # 统一资源定位（源码 / wheel / PyInstaller frozen 三种布局）
  yaterc.py       # yaterc 加载：Python 形式的配置文件（vimrc 风格）
  yaterc_options.py   # yaterc 选项提取与校验（纯校验函数）
  yaterc.example  # 配置模板
docs/             # 仓库级架构契约：docs/architecture/boundaries.md
tests/            # 单元测试 + Textual pilot 端到端测试
tools/            # 维护工具：changelog、docs、mdlint、pack、release、screenshots、
                  #   smoke_test、translate、yxp
screenshots/      # 生成的功能截图与画廊：`python -m tools.screenshots`
pack/             # PyInstaller spec（yate*.spec）与打包脚本：pack.ps1 / pack.bat（Windows）、pack.sh（Linux）
                  #   + yate.ico：可执行程序图标，由 `python -m tools.pack icon` 生成
```

站外指南同样存放在 `yate/docs/`：[editorconfig](yate/docs/editorconfig.zh.md)、
[文件管理器](yate/docs/file-manager.zh.md)、[git](yate/docs/git.zh.md)、
[games](yate/docs/games.zh.md) 与 [which-key](yate/docs/which-key.zh.md)
（各配一份 `.en.md`）。

## 打包

两种分发方式互不冲突：

```powershell
# 1) Wheel（库式安装，pip install yate-*.whl；yate 入口脚本自动生成）
python -m pip install build
python -m build --wheel          # 产物在 dist/

# 2) PyInstaller 独立可执行程序（目标机无需安装 Python）
#    Windows（PowerShell）：
.\pack\pack.ps1                  # 单目录：dist\yate\yate.exe + runtime\ 运行时文件
.\pack\pack.ps1 -OneFile         # 单一自解压文件：dist\yate.exe（约 20 MB）
#    Windows（cmd.exe，参数同上，全部转发给 pack.ps1）：
pack\pack.bat --onefile
#    Linux（必须在 Linux 上运行；产物 dist/yate/yate，加 --onefile 则为 dist/yate）：
./pack/pack.sh
./pack/pack.sh --onefile
#    归集产物到版本目录（相对仓库根）：
.\pack\pack.ps1 -Dist release           # 归集并默认生成 release/<stage>.zip
.\pack\pack.ps1 -NoZip -Dist release    # 只归集，不生成 zip 压缩包
pack\pack.bat --no-zip --dist release   # 经 cmd 包装脚本传同一开关
./pack/pack.sh --dist release           # Linux：默认生成 zip
./pack/pack.sh --no-zip --dist release  # Linux：跳过 zip
#    注意：PowerShell 直接调用 pack.ps1 时用 -Dist；--dist / --no-zip
#    写法由 pack.bat / pack.sh 包装脚本提供。
```

带 `--dist` 归集成功后默认生成同名 zip（zip 内顶层保留 stage 目录），并在
`<dist>/SHA256SUMS.txt` 中追加该 zip 的 SHA256 条目；归集出的 stage 目录
保留。加 `--no-zip` 则跳过压缩这一步，其余步骤不变。

[pack/](pack/) 下的打包脚本会优先使用 `.venv` 中的解释器、缺少 PyInstaller
时自动安装 `build,ts,lua` 可选依赖（PyInstaller、tree-sitter 与 24 个
语法包、以及 lupa Lua 桥），并仅根据 onefile 开关选择 spec。也可以直接调用
PyInstaller：`pyinstaller pack/yate.spec`（单目录）/
`pyinstaller pack/yate-onefile.spec`（单文件）。独立可执行程序内置 tree-sitter
后端与 lupa Lua 桥；若想构建仅含正则高亮或不含 Lua 桥的版本，在构建环境中卸载
`[ts]` / `[lua]` 各包即可（spec 会
自动跳过）。

**PyInstaller 不支持交叉编译**：Windows 的 `.exe` 必须在 Windows 上构建，
Linux 二进制必须在 Linux 上构建——在对应平台运行对应脚本即可（spec 本身与
平台无关）。[pack/](pack/) 中的 `yate.spec` / `yate-onefile.spec` 与打包配置在 [pyproject.toml](pyproject.toml)
中声明：资源（字体、双语文档与手册、`yaterc.example`、随包扩展）在包内保持
`yate/...` 目录结构，并通过 [yate/paths.py](yate/paths.py) 统一解析，源码运行、
wheel 安装与 frozen 可执行程序三种布局下行为一致。单文件版每次启动时解压到临时
目录 `sys._MEIPASS`、退出时清理——资源在 exe **内部**而非 exe 旁边；更在意启动
速度时请选单目录版。

Windows 与 POSIX 的单目录产物是**同一套布局**：入口可执行程序 + 同级的一个运行时
目录。

```
dist/yate/
├── yate.exe        # Windows 入口
├── yate            # Linux/macOS 入口（POSIX 无 .exe 后缀）
└── runtime/        # 运行时目录，两平台同名
    ├── yate/       # yate 包数据（resources / docs / extensions / yaterc.example）
    └── base_library.zip、Python 运行时、扩展模块、tree-sitter 二进制…
```

`pack/yate.spec` 把 PyInstaller 默认的 `_internal` 内容目录换名为 `runtime`，
因此产物形状在所有平台上完全一致。这里刻意**不做平铺**（入口与运行时文件同级）：
POSIX 上入口就是 `dist/yate/yate`，恰好与内置 `yate/` 包数据需要占用的目录撞名，
会让构建中断；跨平台一致比“仅 Windows 可平铺”更值得。分发时把整个 `dist/yate`
目录一起拷贝——入口与 `runtime/` 必须保持同级。

两个 spec 还会剔除被顺带拖进打包依赖图、但运行时从不使用的模块：
`pygments.formatters.img` 为 yate 从不调用的图片格式化器把 Pillow（及其可选
numpy 后端）拖了进来，而 yate 唯一用到 Pillow 的地方，是用
`python -m tools.pack icon` 重新生成已入库的 `pack/yate.ico`——那是冻结入口
之外的动态 import。因此两个 spec 都通过 [pack/_common.py](pack/_common.py) 中
共享的 `EXCLUDES` 清单排除它们：单目录产物 68.4 MiB → 54.8 MiB（-19.8%），
单文件产物 26.6 MiB → 19.5 MiB（-26.7%）。

新增 `EXCLUDES` 条目前先取证，不要凭猜测添加：构建产物
`build/<name>/xref-<name>.html` 能看出模块是被哪条 import 链拖进来的，
`build/<name>/warn-<name>.txt` 则列出 PyInstaller 未能解析的部分。

### 可执行程序图标

Windows 可执行程序使用 yate 的 logo（`yate/yate.png`）作为图标。PyInstaller
只接受真正的图标文件，因此 logo 会被转换成已入库的 `pack/yate.ico`（单文件内含
16–256 px 各档尺寸），两个 spec 都引用它。更换 logo 后重新生成：

```powershell
python -m tools.pack icon                      # yate/yate.png -> pack/yate.ico
python -m tools.pack icon --source logo.png    # 也可指定其它图片
python -m tools.pack icon --size 256 --size 64 # 自定义尺寸（可重复）
```

转换需要 Pillow——它在 `build` 可选依赖中（`pip install -e ".[build]"`），也可单独
`pip install pillow`；生成的 `.ico` 已入库，因此构建可执行程序时不需要它。
Linux 构建不带图标（`icon=` 仅 Windows 生效）。

## 开发

```powershell
# 运行全部测试（含 Textual pilot 端到端测试）
python -m pytest tests

# 类型检查：pyright strict，要求 0 诊断
python -m pyright
```

### 冒烟测试

`tools/smoke_test` 是一套无界面的 Textual-pilot 测试框架，端到端驱动编辑器
并对其导出的状态做断言。相比完整的 `pytest` 套件，它更快、更稳定，适合捕捉
UI 回归；框架内置已提交的 JSON 基线，用于快照预期行为。

```powershell
# 运行全部场景（默认 80x24 终端；CI 机器上约 48 秒）
python -m tools.smoke_test run

# 按标签过滤（标签：edit、select、search、files、panes、explorer、
# command、view、integration、regression、stress）
python -m tools.smoke_test run --tag explorer
python -m tools.smoke_test run --tag files --tag search

# 跳过较慢的集成/压测（P2）场景
python -m tools.smoke_test run --skip-slow

# 打印命令/动作覆盖率面板（命令与动作同用 60% 阈值）
python -m tools.smoke_test run --coverage

# 可复现性：固定随机种子并重复 N 次，以暴露偶发（flaky）场景
python -m tools.smoke_test run --seed 1 --repeat 3
```

`--tag` 只接受上面列出的标签；遇到未知标签会直接报错退出并打印可用标签。
报告表格按每个场景的**主标签**分组——即它的第一个标签，未声明任何标签时
兜底为 `misc`，因此 `misc` 是展示用的归类桶、并非可选标签。`slow` 也不是
标签：它是 `--skip-slow` 对应的场景级布尔开关（P2 集成 / 压测场景）。

提供三个子命令：

- `run` — 运行各场景并打印 PASS/FAIL 报告（Rich 表格、带颜色）。任一失败即
  以非零退出码退出。
- `snapshot` — 将当前场景输出写入 `tools/smoke_test/smoke_baselines/` 下的
  JSON 基线（可用 `--outdir` 指定其他目录）。在有意修改行为后重新生成，并在
  提交前审查其 diff。
- `compare` — 重新运行场景并与已提交的基线做 diff；每个场景都必须 `MATCH`
  （退出码 0）。在 CI 中运行它可捕捉非预期的 UI 回归。

常用选项：`--no-color`（CI 日志）、`--quiet`（仅摘要）、`--fail-only`（仅失败
详情）、`--no-invariant`（跳过全局不变量检查）、`--json PATH`（机器可读的
JSON 报告）、`--report PATH`（把带颜色的报告导出为独立 HTML 文件）、
`--width N`（窄终端布局检查，如 79 列）。

### 发布与双语 Changelog 维护

仓库根目录的 `CHANGELOG.md`（英文）与 `CHANGELOG.zh.md`（中文）由
`tools/changelog` 模块依据 git 历史自动生成，**请勿手工编辑**；人工信息只写进
覆盖表 `tools/changelog/zh_overrides.json`。同样的内容还以
`yate/resources/changelog.en.md` / `changelog.zh.md` 随包发布（打包脚本在构建前
自动 `generate --bundle-only` 刷新），供运行时查看。版本号单一来源是
`yate/__init__.py` 的 `__version__`，`pyproject.toml` 经 hatchling 动态读取。
若构建中缺失 changelog 资源，各入口只显示“未包含变更日志”的占位提示，
不会报错。

发布由 `python -m tools.release` 一键完成：bump 两个版本文件、提交 bump、
重新生成 changelog、提交 changelog、跑 changelog 门禁与版本测试，最后打 tag
并推送：

```bash
python -m tools.release 0.3.0           # 完整发布（bump -> changelog -> tag -> push）
python -m tools.release 0.3.0 --dry-run # 只打印计划，不改文件/git
python -m tools.release 0.3.0 --no-push # 全部做完但不推送
```

目标版本号必须严格大于当前 `__version__`，且两个版本文件
（`yate/__init__.py`、`tests/widgets/test_theme_palettes.py`）不能有未提交改动。
中途失败会抛错并以非零码退出，不自动回滚——请查看 `git status` /
`git log` 手工恢复（跨两个 commit + tag 的自动回滚故意不做）。

如需提前补充 changelog 条目的中文翻译，可在发布前用
`python -m tools.changelog zh-commit <hash> "中文摘要"`；发布工具会自动
重新生成全部四份产物。

口径说明：版本段以 `vX.Y.Z` tag 为边界，无 tag 时回退解析
`yate/__init__.py` 中新增的 `__version__` 行；`chore(release)` 提交只作边界、
不生成条目；破坏性变更（`!:` 或 `BREAKING CHANGE:`）置顶单独分组；缺中文
翻译的条目回退英文并标注 `[缺中文]`，可随时用 `zh-commit` 渐进补齐；
`python -m tools.changelog check` 会在 CI 中校验已发布段未过期
（`[Unreleased]` 段允许滞后，发布时由 `generate` 统一刷新）。

### 双语项目 Wiki 生成

`python -m tools.pack wiki` 把 `.trae` 文档、`yate/docs` 双语指南与用户手册
发布为 `<repo>` 旁的 `<repo>.wiki` 仓库（gitee/github wiki 布局）：
中文页自源文档重建，英文页以 `<name>.en.md` 落盘充当翻译缓存
（`sha256` 记录在 `.translation-manifest.json`）。配合 `tools.translate`
模块（经本机 `codebuddy-code` CLI 调用免费模型）可自动补齐英文页：

```powershell
cd <checkout>   # 任意检出均可

.venv\Scripts\python -m tools.pack wiki `
  --translate-cmd ".venv\Scripts\python -m tools.translate" `
  --push
```

- `--translate-cmd`：shell 命令，stdin 进中文、stdout 出英文，两者均为 UTF-8。
  **警告**：该命令经系统 shell 执行，等价于任意命令执行——只传自己编写的
  命令，不要来自下载的配置、脚本或不可信输入；
- 缺省（增量）：**只翻译 missing（无英文页）与 stale（中文源已变更）** 的条目，
  fresh 页保持不动；
- `--translate-all`：全量重译——额外把 fresh 页也送翻并覆盖现有英文页（慎用）；
  未给 `--translate-cmd` 时本开关无效（会打印提示）；
- `--push`：翻译全部成功后自动 commit 并推送 `origin`（gitee）与 `github`；
  只要有失败页就跳过推送，不带脏状态上远端；
- 进度反馈：当 stderr 是终端时，翻译在 rich 进度条中进行——每批次一行 +
  一行整体进度，两者都**按页实时推进**（显示正在翻译的页名），文案里带已完成
  页数与排队批数；输出被重定向时不做实时刷新，但 rich 会在结束时（逐批行
  之后）打印一次最终进度条。`Ctrl+C` 干净退出（退出码 130，无调用堆栈）
  ——已翻译完成的页会在下次运行时被直接采纳。

```powershell
.venv\Scripts\python -m tools.pack wiki --check   # 门禁：仍有 missing/stale 时退出码 1
```

安全提示：翻译代理以无人值守方式运行且可读取任意路径，只对可信文档使用。

## 许可

MIT

