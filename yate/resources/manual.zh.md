# yate 用户手册

**yate** — *yet another terminal editor*，一个基于
[Textual](https://www.textualize.io/) 构建的现代终端文本编辑器。
版本 **0.1.0**（本手册随程序打包，按 `F8` 或输入 `:manual` 可随时打开）。

yate 采用分层架构：`editor_core` 是与界面完全解耦的纯编辑逻辑
（缓冲区、文档模型、搜索引擎），`editor_components` 是 Textual 界面，
`keymaps` 提供可插拔键位，`services` 负责工作区、Shell、扩展与字体。

---

## 目录

1. 系统要求与安装
2. 启动与命令行参数
3. 界面导览
4. 快速上手
5. 键位总览（vsc 键位 / vim 键位）
6. 文件浏览器（EXPLORER）
7. 搜索与替换
8. 命令行（ex 命令）
9. 命令面板与快速打开
10. 配置文件 yaterc
11. 主题
12. 字体与 Nerd Font 图标
13. 集成终端
14. Shell 集成
15. Python 扩展
16. 语言服务器（LSP）
17. 常见问题（FAQ）
18. 键位速查表

---

## 1. 系统要求与安装

| 项目 | 要求 |
|---|---|
| Python | ≥ 3.12 |
| 核心依赖 | textual ≥ 8.0 |
| 终端 | 任何支持 ANSI 转义序列的现代终端（推荐 Windows Terminal） |
| 字体 | 建议安装 Nerd Font 以显示文件图标（见第 12 节） |

从源码安装（Windows PowerShell 示例）：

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
python -m yate        # 模块方式运行
```

查看版本：`yate --version`。

## 2. 启动与命令行参数

```
yate [路径] [选项]
```

| 参数 | 说明 |
|---|---|
| `路径`（可选） | 要打开的文件或目录。目录会在文件树中浏览；不存在的路径按"尚未创建的新文件"处理 |
| `--keymap {vsc,vim,normal}` | 指定启动键位；`normal` 是 `vsc` 的兼容别名。**优先级高于 yaterc** |
| `--readonly` | 以只读模式启动：文件参数及会话内后续打开的文档（`:e`、分屏、资源管理器等）都拒绝编辑与保存，直到 `:set readonly=false` 解锁；参数为目录时忽略 |
| `-u FILE` / `--yaterc FILE` | 只加载指定配置文件（vim 风格 `-u`）；`-u NONE` 完全跳过配置加载 |
| `--ext FILE` | 加载一个 Python/Lua 扩展脚本（可重复） |
| `--ext-dir DIR` | 加载目录下所有 `*.py`/`*.lua` 扩展（可重复） |
| `--theme-dir DIR` | 从目录加载客制化 `*.py` 配色主题（可重复，也接受单个 `*.py` 文件；默认扫描 `./themes` 与 `~/.yate/themes`），见 10.3 节 |
| `--theme NAME` | 启动时选用的主题名（内置或已注册的客制化主题），覆盖 yaterc 中的 `theme` |
| `--install-font` | 为当前用户安装随包 Nerd Font（必要时配置 Windows Terminal），完成后退出，不进入界面 |
| `--setup-defaults` | 创建 `~/.yate/`：安装默认 `yaterc`，并把随包主题/扩展示例以 `.example` 后缀放进 `themes/`、`extensions/`（改名 `.py`/`.lua` 才激活），完成后退出，见 10 节 |
| `--cleanup-defaults` | 删除上述配置（终端下需确认，非交互环境加 `--force`；`data/` 崩溃日志默认保留），完成后退出 |
| `--force` | 配合 `--setup-defaults` 覆盖已有 `yaterc`（旧文件备份为 `yaterc.yate-bak`）；配合 `--cleanup-defaults` 跳过确认 |
| `--include-data` | 配合 `--cleanup-defaults` 一并删除 `~/.yate/data/` 崩溃日志 |
| `--version` | 显示版本号 |
| `--changelog [LANG]` | 打印变更日志（默认 `en`，可选 `zh`）后退出，不进入界面 |
| `--diag` | 打印完整的环境与配置诊断报告（terminal / extensions / LSP / fonts / ...）后退出 |
| `--help` | 显示帮助 |

启动示例：

```powershell
yate                        # 打开空 buffer（显示欢迎页）
yate README.md              # 编辑文件
yate ./src                  # 打开目录，文件树浏览
yate --keymap vim .         # 以 vim 键位启动
yate -u ~/.yate/yaterc      # 使用指定配置文件
yate -u NONE                # 不加载任何 yaterc
yate --ext mytool.py        # 加载扩展脚本（可重复）
yate --ext-dir ./exts       # 加载目录下所有扩展（可重复）
yate --theme-dir ./themes   # 从目录加载客制化配色主题
yate --theme my-mocha       # 直接选用（客制化）主题启动
yate --install-font         # 安装随包 Nerd Font 后退出
yate --changelog zh         # 打印中文变更日志后退出
yate --diag                 # 打印环境与配置诊断报告后退出
yate --setup-defaults       # 创建 ~/.yate（默认 yaterc + 随包模板）后退出
yate --cleanup-defaults     # 删除上述配置后退出（data/ 默认保留）
```

`--diag` 报告是为**本机诊断**设计的：包含绝对路径、`sys.executable` /
`sys.prefix` 与终端环境变量，字段值不做脱敏。贴到 issue 前请先复核。
报告抬头本身附有 privacy note；开启 tracing 时，本地 trace 文件还会额外
记录完整的 `sys.argv` 与工作目录。

## 3. 界面导览

yate 的布局模仿 VS Code，自上而下分为几个区域：

```
┌────────────┬──────────────────────────────────┐
│  EXPLORER  │  标签栏（tab bar）                │
│  文件树     │  面包屑路径栏（breadcrumbs）       │
│  侧栏       │  编辑区（editor）                 │
├────────────┴──────────────────────────────────┤
│  状态栏（status bar）                          │
│  命令行 / 消息栏（command line / message）      │
└───────────────────────────────────────────────┘
```

### 3.1 EXPLORER 文件树侧栏

- 顶部标题为 `EXPLORER`，宽度约 34 个字符列。
- 显示打开目录的树状结构；目录排在文件之前、各自按名称排序。
- 每个条目带 Nerd Font 图标（目录、按扩展名区分的文件类型图标）。
- 目录按需懒加载：首次展开时才读取子目录。
- 未打开任何目录时显示 `no folder open`，此时可用 `:e <路径>` 打开。
- 键盘操作详见第 6 节。

### 3.2 标签栏

- 每个打开的文档一个标签：` <图标> 文件名`；活动标签使用编辑区底色，
  非活动标签使用面板底色。
- 文件被修改后，标签上出现橙色 `●` 标记。
- 名称过长时按显示宽度截断。

### 3.3 面包屑路径栏

- 显示当前文档相对工作区根目录的完整路径：`图标 目录 › 子目录 › 文件名`。
- 文件名始终加粗显示；空间不足时从左侧截断并显示 `…`（文件名永远可见）。
- 未命名 buffer 不显示面包屑（标签栏已显示 `[no name]`）。

### 3.4 编辑区

- 左侧行号槽；当前行的行号加粗并使用主题强调色。
- 当前行整行高亮（surface 底色）。
- 方块光标；行尾时光标显示在行末补位上。
- 内置语法高亮引擎按文件类型着色（支持的语言清单见第 17 节 FAQ：
  Python、C/C++、Java、Rust、Go、JavaScript/TypeScript、Shell、JSON、
  Markdown、TOML、INI、YAML）。
- 选区、搜索匹配（当前匹配使用更醒目的颜色）均以主题色叠加渲染。
- 空的未命名 buffer 显示欢迎页：YATE 字符画、版本号与常用键位提示。
  键位提示之下列出最多 5 个命名会话（`:loadsession NAME` 载入）与最多
  5 个最近打开的文件（Ctrl+P 或 `:e PATH` 重新打开）；某组列表为空时
  整段隐藏。欢迎页只在启动时出现一次：开始输入、或用 `:enew`（及"新建空缓冲区"
  动作）新建 buffer 后即关闭，且不会再因切换标签而重新出现；如需再次查看，
  执行 `:welcome`——当前文档是文件时会先切到新的空未命名 buffer，
  因此该命令总能落在欢迎页上。

### 3.5 输入辅助

输入辅助由**按键**触发，不做词法状态判断：字符串、注释内同样生效。

**成对符号自动补全**：输入左符号时自动补上右符号，光标停在两个符号中间。

| 输入 | 补全结果 | 光标位置 |
|---|---|---|
| `(` | `()` | `(` 与 `)` 之间 |
| `[` | `[]` | `[` 与 `]` 之间 |
| `{` | `{}` | `{` 与 `}` 之间 |
| `'` | `''` | 两个 `'` 之间 |
| `"` | `""` | 两个 `"` 之间 |

- **智能跳过**：光标紧邻自动生成的右符号时，再按一次该右符号只把光标右移一
  格，不重复插入。跳过按**字符值**判定——紧邻手打的同字符也会被跳过
  （与 VS Code 同语义）。引号同理：在自动补全的 `''` / `""` 之间再按一次引号
  只会越过去，因此要在自动闭合的字符串里再输入一个独立引号时，先越过或删除
  闭合引号。
- **成对删除**：光标停在一对符号之间时按 `Backspace`，一次删掉两个；不满足
  条件时按普通单字符删除。
- **选区包裹**：有选区时输入左符号，选中内容被自动包裹，光标停在包裹内容
  末尾（右符号之前）。

**回车自动缩进**（按 `filetype` 判定，Python 指 `py` 与 `python`）：

- 行尾为 `:` 时回车 → 新行在原缩进上再多一级；
- 空行回车 → 保持当前行自己的缩进，不再增加；
- 行首为 `break` / `continue` / `elif` / `else` / `except` / `finally` /
  `pass` / `raise` / `return` 这 9 个关键字之一、且该行**不以 `:` 结尾**时回车
  → 保持当前缩进层级，不额外增加；
- 但 `else:` / `elif cond:` 这类**本身以 `:` 结尾**的行按第一条处理：回车仍会
  多一级缩进，本版不会先回退一级（见节末说明）；
- 非 Python 文件回车只复制当前行缩进，不做块级判断。

缩进单位由 yaterc 的 `tab_width` 与 `use_spaces` 决定（2 空格 / 4 空格 /
制表符），见第 10 节。

**缩进键**：

| 键位 | 按键 | 功能 |
|---|---|---|
| vsc | `Tab` | 增加一级缩进（多行选区逐行增加） |
| vsc | `Shift+Tab` | 减少一级缩进（多行选区逐行减少，最低为 0） |
| vim | `>` | NORMAL：增加一级缩进，计数按**行数**向下生效（`3>` = 光标行起 3 行） |
| vim | `<` | NORMAL：减少一级缩进，计数按**行数**向下生效（`3<` = 光标行起 3 行） |
| vim | `>` | VISUAL：增加一级缩进（按 vim 惯例忽略计数前缀） |
| vim | `<` | VISUAL：减少一级缩进（按 vim 惯例忽略计数前缀） |

NORMAL 模式下 `>` / `<` 按**整行**作用，结束后光标落在该行的**首个非空白列**
（与 vim 一致）；带计数时按**行数**向下生效——`3>` 让光标行及其下方共 3 行各增加
一级，行数不足则只作用到文件末尾；VISUAL 模式下同样按整行作用，但**保留选区**
（选区扩展为整行）、光标停在末行行尾，不跳到首个非空白列（与 vim 一致）；按 vim
惯例忽略计数前缀。
内置 `indent` / `outdent` action（vsc 的 `Ctrl+]` 即是它）在**无选区**时
按光标所在列补到下一个 tab 站位，是光标相对的既有语义。上表缩进键的
**反缩进最低为 0** 对以上几种情况同样成立。

用 `Tab` / `Shift+Tab` / `Ctrl+]` 在**有选区**时缩进，选区会扩展为整行（内置
`indent` action 的既有语义，多行选区一直如此），不会原样保留。

**例外与撤销**：

- 粘贴的内容不触发自动补全——粘贴走独立路径，不经按键处理。
- 只读缓冲区（`--readonly` 启动或会话内打开的文档、`:set readonly=true`）
  以及只读渲染的内置视图（如 `F8` 用户手册）下，全部自动补全与缩进逻辑
  禁用。
- 自动插入的一对符号是**一个撤销节点**：`Ctrl+Z`（vim `u`）按一次把整对
  符号一起撤销。

> 本版**不含**语法级回退缩进：`else:` / `elif cond:` / `except E:` /
> `finally:` 这类以 `:` 结尾的行另起新块时，缩进只会比语法期望值**多一级**
> （不会先自动回退），需要时用 `Shift+Tab`（vsc）或 `<`（vim）手动调回。

### 3.6 状态栏

左侧模式色块 + 文件信息，右侧位置与元信息：

- **模式色块**：vsc 键位显示 `VSC`；vim 键位显示 `NORMAL` / `INSERT` /
  `VISUAL` / `V-LINE`；命令行处于不同输入状态时显示 `COMMAND` / `SEARCH` /
  `SHELL`。
- 文件名（带铅笔图标），未保存时后跟 `●`。
- 右侧：`Ln 行, Col 列`、总行数、文件类型（扩展名）、编码；
  末尾是提示图标区：已加载扩展数、`:!`（Shell 命令）、`F1`（帮助）。
- 当命中的 `.editorconfig` 设置了 `max_line_length` 时，元信息区额外显示
  `· Col <n>`（参考列标尺，与 `Ln 行, Col 列` 中的光标列不同）；`off` 时不显示。
- 录制宏时，状态栏在模式色块旁显示 `rec @<reg>`（如 `rec @a`）；停止录制后
  该指示消失。

### 3.7 命令行 / 消息栏

最底部一行，平时显示消息（vsc 模式启动时为
`yate 0.1.0 — F1 help, Ctrl+P quick open, Alt+Shift+P command palette`；
vim 模式为 `-- NORMAL -- (F1 help, : commands)`），
激活输入时按模式显示不同前缀：

| 模式 | 前缀 | 触发方式 |
|---|---|---|
| 命令 | `:` | vim NORMAL 模式 `:`；vsc 模式 `F5`（或命令面板） |
| 向下查找 | 放大镜图标 | `Ctrl+F`（vsc）、`/`（vim） |
| 向上查找 | `?` | `?`（vim） |
| 替换（第一步） | `Replace:` | `F4` |
| 替换（第二步） | `With:` | 输入查找文本后自动进入 |
| Shell | 终端图标 | `F2`、`:!命令` |
| 打开文件 | `Open: ` | `Ctrl+O`、`:e`（无参数时） |
| 另存为 | `Save as: ` | 对未命名 buffer 执行保存 |
| 新建文件 | `New file: ` | 文件树内 `a` |
| 新建文件夹 | `New folder: ` | 文件树内 `A` |
| 重命名 | `Rename: ` | 文件树内 `r` |
| 删除确认 | `Delete? ` | 文件树内 `d` 或 `Del` |

输入行支持历史记录：`↑` / `↓` 翻阅历史，`Esc` 或 `Ctrl+C` 取消。
查找模式输入时即实时高亮全部匹配。

**反馈颜色约定**：每条命令的结果都会占据消息行——绿色表示成功
（`:w`、`:set …`、`:term` 等），黄色表示警告或操作被拦截
（有未保存修改时的 `:q`、未知命令、只有一个标签时的 `:bn`），红色表示错误。
打开整屏浮层的命令（`:manual`、`:help`、`:files`、`:palette`、
Shell 命令输出）会先把消息行重置为空闲提示，
浮层关闭后上一条命令的消息不会残留重现。`:diagnostics` 不打开浮层：
它把全部诊断发布到底部 quickfix 面板，可用 `<alt-j>` / `<alt-k>` 遍历。

### 3.8 命令面板

- `Alt+Shift+P` 打开**命令面板**：列出全部 `:` 命令（齿轮图标）与命名动作
  （键盘图标），可按全称模糊检索（命令的描述文本也参与匹配），回车执行。
- `Ctrl+P` 打开**快速打开**（文件面板）：模糊搜索工作区内文件，回车打开；
  结果旁的只读预览窗格跟随高亮文件，显示其内容并按文件类型语法高亮
  （可通过 `file_preview` 选项配置）。
- 两者共用同一组件，见第 9 节。

### 3.9 集成终端

- 底部面板（编辑区与状态栏之间）内嵌经伪终端连接的真实 Shell；
  `` Ctrl+` `` 切换面板并聚焦终端。
- 隐藏时 Shell 保持运行；Shell 退出后按任意键重启；可通过 `shell` /
  `terminal_height` 配置，见第 13 节。

## 4. 快速上手

1. **打开文件**：启动参数传入路径、`Ctrl+P` 模糊打开、`Ctrl+O` / `:e`
   按路径打开；打开目录则进入文件树浏览。
2. **编辑**：直接输入即可（vsc 键位无模式）。回车自动缩进；
   `Tab` 按 yaterc 配置插入空格或制表符。
3. **保存**：`Ctrl+S` 或 `:w`。未命名 buffer 会弹出 `Save as: ` 输入行；
   保存后工作区根目录随之切换到文件所在目录。
4. **切换标签**：`Ctrl+PageUp` / `Ctrl+PageDown`，或 `:bn` / `:bp`。
5. **退出**：`Ctrl+Q` 或 `:q`。有未保存修改时会提示
   `unsaved changes — :q! to quit anyway`；`Ctrl+S` 保存后再退出，
   或 `:q!` / `:wq` 强制处理。
6. **获取帮助**：`F1` 键位参考（按当前键位分组 + 全部 `:` 命令）；
   `F8` 或 `:manual` 打开本手册（`Esc` / `q` 关闭，`PgUp`/`PgDn` 或滚轮滚动；
   `/` 或 `Ctrl+F` 检索手册内容，`Enter` / `Shift+Enter` 在匹配项间跳转，
   关闭检索栏后 `n` / `N` 可继续上一项/下一项匹配）。
7. **终端**：按 `` Ctrl+` `` 打开底部集成 Shell（`:term` / `:termclose` 同效）；
   面板隐藏期间 Shell 持续运行。

> 注意：剪贴板操作（剪切/复制/粘贴）默认与**系统剪贴板**同步；
> 系统剪贴板不可用时退回 yate 内部寄存器（详见 5.1 / 5.2 节）。

## 5. 键位总览

yate 内置两套键位：

- **`vsc`**（默认）：VS Code 风格、无模式。
- **`vim`**：NORMAL / INSERT / VISUAL / VISUAL-LINE 模式 + `:` ex 命令行。

切换方式（任选其一）：

| 方式 | 操作 |
|---|---|
| 会话内切换 | `Ctrl+Shift+/` 在两套键位间切换（两套键位共用这一个 chord） |
| 命令 | `:set keymap=vsc` / `:set keymap=vim`；快捷别名 `:vsc`、`:vim`、`:normal`（`:normal` 是 `:vsc` 的别名） |

> **不兼容变更（IKWNOG）**：`Ctrl+/`（部分终端发送 `Ctrl+_`）现在在两套键位下
> 都是**切换行/块注释**，不再切换键位；`Ctrl+Shift+/` 是新的键位切换键。
> 无法区分 shift chord 的传统终端仍会把两者都发成 `Ctrl+/`；此类终端请用
> `:set keymap=vsc|vim`（或 `:vsc` / `:vim`）切换，`Ctrl+/` 始终只切换注释。
| 配置 | yaterc 中 `keymap = "vsc"` 或 `"vim"` |
| 命令行 | `yate --keymap vim`（优先级高于 yaterc） |

`F1` 帮助浮层始终显示**当前键位**的完整绑定，按类别分组，并列出全部 `:` 命令。

**宏回放次数。** vim 键位下，在宏回放键前输入数字前缀 `N` 即回放 N 次
（如 `3<f11>` 回放三次；无前缀时缺省 1 次）。vsc 键位没有 count 状态机
（`take_pending_count()` 恒 1），因此按 `F11` 回放 1 次、`F12` 沿用上次
回放的次数。`:macro-play <reg> [count]` 与 `:macro-replay-last [count]`
两条命令提供等价的双入口，可直接给出次数参数。vim 下显式 `1<f12>` 与
无前缀 `F12` 都并入「沿用上次次数」分支（捕获的 pending count 无法区分
二者）；`:macro-replay-last 1` 命令仍精确回放 1 次。

宏录制进行中时，回放请求（按键或 `:macro-*` 命令）都会被拒绝，并在消息行
给出 `stop macro recording before replay` 提示，因此回放的按键不会写入
打开的录制缓冲。

### 5.1 vsc 键位（默认，无模式）

**编辑（Editing）**

| 按键 | 功能 |
|---|---|
| `Enter` | 插入换行（自动缩进） |
| `Tab` | 缩进 / 插入制表符（受 `use_spaces` 影响） |
| `Backspace` | 删除光标前字符 |
| `Delete` | 删除光标后字符 |
| `Alt+Backspace` | 删除光标前一个词 |
| `Alt+D` | 删除光标后一个词 |
| `Ctrl+D` | 复制当前行 / 选区 |
| `Ctrl+Shift+K` | 删除当前行 |
| `Alt+↑` / `Alt+↓` | 上移 / 下移当前行 |
| `Ctrl+]` | 增加缩进（行 / 选区） |
| `Shift+Tab` | 减少缩进（行 / 选区，最低为 0） |
| `Ctrl+J` | 合并行 |

**导航（Navigation）**

| 按键 | 功能 |
|---|---|
| `←` `→` `↑` `↓` | 光标移动 |
| `Ctrl+←` / `Ctrl+→` | 按词移动 |
| `Home` | 行首（在列 0 与首个非空白字符之间切换） |
| `End` | 行尾 |
| `Ctrl+Home` / `Ctrl+End` | 文档开头 / 文档结尾 |
| `PageUp` / `PageDown` | 翻页 |
| `Ctrl+G` | 跳转到行：输入行号回车（也可在命令行直接输 `:42`，`:+5` 相对跳转） |
| `<alt-left>` | 在跳转历史中回退（`jump_back`） |
| `<alt-right>` | 在跳转历史中前进（`jump_forward`） |
| `<alt-m>` | 打开 marks 一览浮层（`marks_overlay`） |
| `<alt-j>` / `<alt-k>` | 下一个 / 上一个 quickfix 条目（`quickfix_next` / `quickfix_prev`） |
| `<alt-q>` | 打开 quickfix 结果面板（`quickfix_open`） |

**选择（Selection）**

| 按键 | 功能 |
|---|---|
| `Shift+←` `Shift+→` `Shift+↑` `Shift+↓` | 方向选择 |
| `Ctrl+Shift+←` / `Ctrl+Shift+→` | 按词选择 |
| `Shift+Home` / `Shift+End` | 选择到行首 / 行尾 |
| `Ctrl+A` | 全选 |
| `Esc` | 清除选区 |

**多光标（Multi-cursor）**

| 按键 | 功能 |
|---|---|
| `Alt+C` | 在下一行同列添加光标（可重复按） |
| `Alt+点击` | 在点击位置添加光标（可叠加） |
| 可打印字符 / `Backspace` / `Enter` | 在所有光标点同时编辑（`Enter` 只插入裸换行，不自动缩进） |
| `Esc` | 收拢回单光标 |
| 普通左键点击 | 收拢附加光标并移动主光标 |

存在附加光标时状态栏 chip 显示 `V-COLUMN`；整段多点编辑是**一步**
`Ctrl+Z` 撤销。方向键与其它移动键保持单光标语义（只动主光标）。
已知限制：多点 `Enter` 不自动缩进、无逐点选区、多点状态下无括号
自动补全。

**历史与剪贴板（History / Clipboard）**

| 按键 | 功能 |
|---|---|
| `Ctrl+Z` | 撤销（连续输入会合并为一步） |
| `Ctrl+Y` | 重做 |
| `Ctrl+X` | 剪切选区 / 当前行到系统剪贴板（内部寄存器同步镜像） |
| `Ctrl+C` | 复制选区 / 当前行到系统剪贴板（内部寄存器同步镜像） |
| `Ctrl+V` | 从系统剪贴板粘贴（不可用 / 为空时回落内部寄存器） |

> 剪贴板说明：复制/剪切同时写入系统剪贴板与编辑器内部寄存器；
> 粘贴优先读系统剪贴板，系统剪贴板不可用或为空时回落内部寄存器。

**文件（File）**

| 按键 | 功能 |
|---|---|
| `Ctrl+S` | 保存文件 |
| `Ctrl+O` | 按路径打开文件（`Open: ` 输入行） |
| `Ctrl+N` | 新建空 buffer |
| `Ctrl+W` | 关闭当前标签 |
| `Ctrl+Q` | 退出 yate（有未保存修改时会拦截） |

> vsc 模式下 **`:` 不是快捷键**——它和普通字符一样会输入到 buffer 中。
> vsc 模式要执行 ex 命令，可按 `F5` 打开命令行（输入 `:w` `:q` 等，无需先输
> 入冒号），或用 `Alt+Shift+P` 打开命令面板（见 3.8 节）。

**搜索（Search）**

| 按键 | 功能 |
|---|---|
| `Ctrl+F` | 文件内查找（实时高亮，`Enter` 跳转） |
| `F3` | 下一个匹配 |
| `F4` | 查找并替换（两步输入，逐个确认） |
| `Ctrl+H` | 项目内查找与替换 |

**视图与工具（View / Tools）**

| 按键 | 功能 |
|---|---|
| `Ctrl+P` | 快速打开文件（模糊匹配） |
| `Alt+Shift+P` | 命令面板（执行任意 `:` 命令） |
| `Alt+Shift+F` | 打开文件管理器（同 `:file-manager`） |
| `F5` | 命令行（ex 命令：`:w` `:q` `:e` 等，`Esc` 退出） |
| `Ctrl+/` | 切换当前行 / 选区的注释（传统终端为 `Ctrl+_`） |
| `Ctrl+Shift+/` | 切换 vsc / vim 键位 |
| `:toggle-comment` | 与 `Ctrl+/` 相同的注释切换入口 |
| `Ctrl+E` / `Ctrl+Shift+E` | 聚焦文件树（`Ctrl+Shift+E` 同 VS Code） |
| `Ctrl+1` | 聚焦编辑器（同 VS Code） |
| `Ctrl+B` | 显示 / 隐藏文件树（`:explorer` 同效） |
| `` Ctrl+` `` | 显示 / 隐藏集成终端（见第 13 节） |
| `F2` | 运行 Shell 命令 |
| `Alt+Z` | 切换软换行显示（长行按视口宽度折行） |

**标签（Tabs）**

| 按键 | 功能 |
|---|---|
| `Ctrl+PageUp` | 上一个标签 |
| `Ctrl+PageDown` | 下一个标签 |

### 终端兼容性

Windows 上 yate 默认启用和弦驱动（`key_protocol = "auto"`）：直接读取控制台
输入记录的虚拟键与修饰键状态，`Ctrl+1`–`Ctrl+9`、``Ctrl+` ``、`Ctrl+Shift+E`
与 `Alt+数字` 在 Windows Terminal、conhost 及 VS Code 终端均可完整到达——
``Ctrl+` `` 打开/关闭终端面板，`Ctrl+Space` 触发手动补全，两者不再共享同一个
NUL 字节。若在个别终端上遇到输入异常，可在 yaterc 设置
`key_protocol = "legacy"` 回退到传统字节通道（届时 `Ctrl+`+数字不可达，
``Ctrl+` `` 与 `Ctrl+Space` 共享 NUL 字节：编辑器聚焦时为补全，终端聚焦时
为关闭终端）。

非 Windows 平台或未启用和弦驱动时，`Ctrl+1` 只在支持 kitty 键盘协议
（CSI-u 序列）的终端（kitty、WezTerm 等）可达；其它终端请改用命令面板
（`Alt+Shift+P`）或 `:` 命令行。
`Ctrl+P`、`Ctrl+/`、`Ctrl+Q`、`Ctrl+W`、`Ctrl+Shift+E` 与各功能键在所有终端均可用。
`Ctrl+Shift+/` 需要驱动/终端能上报 shift 组合（`ctrl+shift+/` 或 `ctrl+shift+slash`）；
传统终端请改用 `:set keymap=vsc|vim` 切换键位。

跳转历史键位 `<alt-left>` / `<alt-right>` 对应 xterm 风格的 Alt+方向键序列
`\x1b[1;3D` / `\x1b[1;3C`：Windows 和弦驱动会把 Alt+左 / Alt+右 归一化为
这两个序列，发送 xterm Alt+方向键编码的终端也可直接到达。若序列不可达，
请改用 `:marks` / `:jumps` 命令（见第 8 节）。

**帮助（Help）**

| 按键 | 功能 |
|---|---|
| `F1` | 键位参考（帮助浮层） |
| `F8` | 打开用户手册（本手册，只读渲染；手册内 `/` 或 `Ctrl+F` 可检索） |
| `F7` | 显示光标处 API 文档（LSP hover） |
| `F10` | 切换宏录制 |
| `F11` | 回放已录制的宏 |
| `F12` | 重复上次宏回放 |

### 5.2 vim 键位（有模式）

状态栏左下角实时显示当前模式。数字键（`1`–`9`）作为计数前缀，
可叠加在多数移动与操作符之前，如 `3j`、`2dd`、`5w`。

**移动（Vim: motion）**

| 按键 | 功能 |
|---|---|
| `h` `l` `j` `k` | 左 / 右 / 下 / 上 |
| `w` / `b` / `e` | 下一词首 / 上一词首 / 词尾 |
| `0` | 行首（列 0） |
| `$` | 行尾 |
| `gg` | 文档开头；`gg` 前加数字跳转到指定行（如 `5gg`） |
| `G` | 文档结尾；前加数字同样跳转到指定行 |
| `Ctrl+G` | 打开行跳转输入行，输入行号回车（等价 `:42`） |
| `Ctrl+D` / `Ctrl+U` | 下移 / 上移半页 |
| `Ctrl+F` / `Ctrl+B` | 下翻 / 上翻一页 |
| `gj` / `gk` | 按显示行下移 / 上移（软换行开启时可停在续行；关闭时退化为逻辑行移动；计数按显示行生效） |
| `gcc` / `gc{motion}` | 切换当前行 / motion 覆盖行的注释（如 `gcj`、`2gck`）；VISUAL 模式 `gc` 切换选区；注释符取自文件类型 |
| `<alt-left>` | 在跳转历史中回退（`jump_back`） |
| `<alt-right>` | 在跳转历史中前进（`jump_forward`） |
| `<alt-m>` | 打开 marks 一览浮层（`marks_overlay`） |
| `<alt-j>` / `<alt-k>` | 下一个 / 上一个 quickfix 条目（`quickfix_next` / `quickfix_prev`） |
| `<alt-q>` | 打开 quickfix 结果面板（`quickfix_open`） |

**进入插入模式（Vim: insert）**

| 按键 | 功能 |
|---|---|
| `i` | 在光标前插入 |
| `a` | 在光标后插入 |
| `I` | 在行首插入 |
| `A` | 在行尾插入 |
| `o` | 在下方新建一行并插入 |
| `O` | 在上方新建一行并插入 |
| `Esc` | 回到 NORMAL 模式（光标左移一格，与 vim 一致） |

**编辑（Vim: edit）**

| 按键 | 功能 |
|---|---|
| `x` | 删除光标处字符（支持计数） |
| `dd` | 删除（剪切）当前行到 unnamed 寄存器并同步系统剪贴板 |
| `yy` | 复制当前行到 unnamed 寄存器并同步系统剪贴板 |
| `d{motion}` | 删除到 motion 处（如 `dw`、`d$`、`dj`） |
| `y{motion}` | 复制到 motion 处 |
| `"{a-z}` | 命名寄存器 a-z：yank/删除/粘贴到指定寄存器（纯内部，不读写系统剪贴板） |
| `p` / `P` | 粘贴到下方 / 上方（优先系统剪贴板，不可用 / 为空时回落 unnamed 寄存器） |
| `u` | 撤销 |
| `Ctrl+R` | 重做 |
| `J` | 合并下一行 |
| `>` / `<` | NORMAL：增加 / 减少缩进，计数按**行数**向下生效（`3>` / `3<` = 光标行起 3 行） |
| `>` / `<` | VISUAL：增加 / 减少缩进（选区扩展为整行；按 vim 惯例忽略计数前缀） |
| `v` | 字符可视模式（`-- VISUAL --`） |
| `V` | 行可视模式（`-- VISUAL LINE --`） |

**多光标（Multi-cursor）**

| 按键 | 功能 |
|---|---|
| `Alt+C`（NORMAL） | 在最低光标点的下一行同列添加光标（可重复按） |
| `i` `a` `I` `A` | 进入 INSERT；可打印字符、`Backspace`、`Enter` 在所有点同时编辑（`Enter` 只插入裸换行，不自动缩进） |
| `Esc` | 回 NORMAL 并收拢附加光标 |
| 移动键（`h` `j` `k` `l` 等） | 保持单光标语义：只动主光标 |

存在附加光标时模式 chip 显示 `V-COLUMN`；整段多点编辑是**一步** `u`
撤销。NORMAL 模式命令（`x` `dd` `yy` `p` `o` 等）先收拢附加光标，再按
单光标原语义执行。已知限制：多点 `Enter` 不自动缩进、无逐点选区、
多点状态下无括号自动补全。

**命令（Vim: command）**

| 按键 | 功能 |
|---|---|
| `/` | 向下查找 |
| `?` | 向上查找 |
| `n` / `N` | 下一个 / 上一个匹配 |
| `Ctrl+H` | 项目内查找与替换 |
| `:` | ex 命令行（`:w` `:q` `:e` `:!` 等） |
| `F7` | 显示光标处 API 文档（LSP hover） |
| `F10` | 切换宏录制 |
| `F11` | 回放已录制的宏 |
| `F12` | 重复上次宏回放 |
| `Alt+Z` | 切换软换行显示 |

**窗格与窗口（NORMAL 模式 `Ctrl+W` 前缀，详见 8.1 节）**

| 按键 | 功能 |
|---|---|
| `Ctrl+W` `s` / `v` | 水平分割 / 垂直分割窗格（无参数复制当前文档） |
| `Ctrl+W` `q` / `o` | 关闭活动窗格 / 只保留活动窗格（等同 `:only`） |
| `Ctrl+W` `h` `j` `k` `l` | 按方向移动到相邻窗格（`h` 可到左侧文件树） |
| `Ctrl+W` `Ctrl+W` | 在各编辑窗格与文件树之间循环 |
| `Ctrl+W` `+` / `-` | 增大 / 减小活动窗格高度 |
| `Ctrl+W` `<` / `>` | 减小 / 增大活动窗格宽度 |
| `Ctrl+W` `=` | 同组窗格等分 |
| `Ctrl+W` `h`（文件树聚焦时） | 留在文件树；`l` / `j` / `k` 返回编辑器 |

**INSERT 模式下**：`Esc` 回 NORMAL；`Ctrl+W` 删除前一个词；
`Ctrl+U` 删除到行首；`Backspace` / `Delete` / `Enter` / `Tab` 与方向键按常规定位。
**VISUAL 模式下**：`v` / `V` 切换或退出；`y` 复制选区；`d` / `x` 删除选区；
`:` `/` `?` 先退出可视模式再打开对应输入行；移动键延伸选区。
NORMAL 模式下未映射的按键会被吞掉，不会插入文本。

vim 键位下 `Ctrl+F` 是翻页而非查找；`Ctrl+P` 快速打开、`Alt+Shift+P`
命令面板、`` Ctrl+` `` 集成终端、`F1` 帮助、`F8` 手册仍然可用。

## 6. 文件浏览器（EXPLORER）

### 6.1 打开与聚焦

| 按键 | 功能 |
|---|---|
| `Ctrl+B` | 显示 / 隐藏文件树（显示时自动聚焦到树；未打开目录时侧栏自动隐藏） |
| `Ctrl+E` / `Ctrl+Shift+E` | 聚焦文件树（未打开目录时提示 `no folder is open — use :e <path>`，若已隐藏会先显示） |
| `Ctrl+1` | 聚焦编辑器 |
| `Esc`（在文件树内） | 焦点返回编辑器 |

用 `:e <目录>`、`Ctrl+O` 输入目录路径或启动参数传目录即可打开工作区。

启动参数决定侧栏初始状态：参数是**目录**时文件树默认显示（浏览模式）；
参数是**文件**（含尚不存在的新文件路径）时文件树默认隐藏，焦点直接进入
编辑（可用 `Ctrl+B` 或 `:explorer` 随时调出，工作区根为该文件所在目录）；
不带参数启动时同样隐藏。

### 6.2 树内键盘操作

聚焦文件树后：

| 按键 | 功能 |
|---|---|
| `j` / `k` | 光标下移 / 上移 |
| `l` / `Enter` | 展开 / 折叠目录；文件则在编辑器中打开并回到编辑器 |
| `h` | 折叠当前目录；已折叠或光标在文件上时跳到父节点 |
| `a` | 新建文件 |
| `A` | 新建文件夹 |
| `r` | 重命名 |
| `d` / `Delete` | 删除（输入 `y` 或 `yes` 确认，其他输入取消） |
| `H` | 切换隐藏文件（dotfile）的显示/隐藏 |
| `Esc` | 回编辑器 |

其他行为：

- **新建**：在光标所在目录（光标在文件上时为其同级目录）内创建。
  输入行占位符显示目标目录。新建**文件**会立即在编辑器中打开（VS Code 行为）；
  新建**文件夹**保持文件树焦点。文件名不允许为空、`.`、`..`，
  也不允许包含 `/` `\` `:`；重名会报错。
- **重命名**：输入行预填当前名称；已打开的对应标签会同步指向新路径。
- **删除**：删除目录会递归删除整棵子树；位于其下方的已打开标签会被关闭
  （提示关闭了多少个标签）。删除全部标签后回到空 buffer。
- 文件树内输入普通可打印字符会被吞掉，不会泄漏到编辑器。
- **文件过滤**：默认隐藏 dot 开头的文件（如 `.env`、`.eslintrc`），
  按 `H` 可切换。`.git`、`.hg`、`__pycache__`、`.venv`、`node_modules` 等
  目录始终隐藏。此外，yate 会读取工作区根目录和各子目录下的
  `.gitignore` / `.yateignore` 文件，按其中的 glob 模式过滤（支持 `!` 取反、
  结尾 `/` 仅匹配目录）。在 yaterc 中设置 `show_hidden = True` 可改变默认行为。
- 刷新树（如外部改动、主题切换、保存文件）时，各目录的展开状态会保留。

## 7. 搜索与替换

- **查找**：`Ctrl+F`（vsc）或 `/`（vim，向下）、`?`（vim，向上）。
  输入即实时高亮全部匹配；`Enter` 跳到当前方向的下一个匹配并显示
  `[序号/总数]`；`F3`（vsc）或 `n` / `N`（vim）继续跳转。
  匹配从光标位置就近开始，到文件末尾后回绕。
- **取消**：`Esc` 或 `Ctrl+C` 关闭查找输入行并清除高亮。
- **替换**：`F4` 分两步：先输入查找文本（`Replace:`），再输入替换文本
  （`With:`）。确认后进入**逐个确认循环**：输入行占位符显示
  `[i/N] replace 'x' with 'y'? (y)es (n)o (a)ll (q)uit`，每步由一个单键
  决定——`y` 替换当前匹配并前进，`n` 跳过，`a` 对整个 buffer 一次性全部
  替换（含循环中此前跳过的匹配），`q` / `Esc` 退出循环。循环结束后焦点
  回到编辑器，消息栏报告结果（替换次数或 `replace cancelled`）。
- 默认**不区分大小写**；查找为普通文本匹配（非正则）。
- 无匹配时消息栏提示 `no matches for '…'`；
  没有活动搜索时按 `F3` 提示先按 `/` 或 `Ctrl+F` 发起搜索。

### 7.1 项目内查找与替换

按 `Ctrl+H`（vsc 键位与 vim NORMAL 模式均可用；也可通过 `:project-replace`
命令或命令面板打开）进入项目内查找与替换视图：

- 查找输入随键入实时搜索整个工作区（0.3 秒防抖）。
- `Alt+C` / `Alt+W` / `Alt+R` 切换区分大小写 / 整词匹配 / 正则。
- 结果按文件分组；`Up` / `Down` 在结果之间移动光标。
- `Enter` 打开光标所在文件并跳到匹配处。
- `R` 替换光标所在文件的匹配；`A` 替换全部结果文件的匹配。已打开的
  文档在内存中替换（可撤销，保持未保存状态）；未打开的文件直接写盘
  （内容无变化的文件不写盘）。
- 二进制文件与超大文件（> 2 MB）自动跳过。
- `Escape` 关闭视图。

## 8. 命令行（ex 命令）

vim NORMAL 模式按 `:` 进入命令行。vsc 模式下 `:` 是可编辑的普通字符，
可按 `F5` 打开命令行（或用命令面板 `Alt+Shift+P`）执行同样的命令。命令后
可跟参数，以空格分隔。`Esc` / `Ctrl+C` 取消，`↑` / `↓` 翻阅历史。未知命令提示
`not an editor command: … (try :help)`。

**宏命令**（`:macro-*`）——等价按键见第 5 节：

| 命令 | 说明 |
|---|---|
| `:macro-record [reg]` | 开始录制（等同按 `F10`）；可选给出单字符寄存器，否则提示输入一个 |
| `:macro-stop` | 停止当前录制 |
| `:macro-play <reg> [count]` | 回放寄存器 `reg` 中的宏 `count` 次（缺省 1 次） |
| `:macro-replay-last [count]` | 重复上次回放，可选覆盖其次数 |

寄存器名为 `a-z0-9` 中的单个字符。按 `F10` / `F11` 后编辑器等待一个
寄存器字符；非法寄存器或语法错误会在消息栏给出警告提示。

**marks 与跳转列表**——等价按键 `<alt-m>` / `<alt-left>` / `<alt-right>`
见第 5 节：

| 命令 | 说明 |
|---|---|
| `:marks` | 打开 marks 一览浮层（同 `<alt-m>`）；`Enter` 跳到光标处的 mark，`d` 删除该 mark，`Esc` / `q` 关闭 |
| `:mark <name>` | mark *name*（`a-z`）已在任一打开 buffer 中设置时跳转过去（活动标签优先，可能切换标签）；没有任何打开 buffer 持有它时，在当前光标处设置该 mark |
| `:delmark <name>` | 删除 mark *name*；删除未设置的 mark 提示 `no such mark: <name>` |
| `:jumps` | 打开跳转列表一览（back 栈、当前位置、forward 栈）；`Enter` 跳到所选条目，同时清空 forward 分支 |

mark 名为单个字母 `a-z`；非法或缺失的名字会得到 usage 警告
（`usage: :mark <a-z> (jump if set, else set here)`）。跳转列表为双栈结构，
每个方向最多保留 100 条；越过任一端时提示 `no earlier jump` / `no later jump`
而不循环。文件内查找命中（`/`、`?`、`n`、`N`）不推入跳转条目。

**quickfix 列表**——等价按键 `<alt-j>` / `<alt-k>` / `<alt-q>` 见第 5 节：

| 命令 | 说明 |
|---|---|
| `:quickfix` | 打开 quickfix 结果面板（同 `<alt-q>`） |
| `:cnext` | 跳到下一个 quickfix 条目（同 `<alt-j>`） |
| `:cprev` | 跳到上一个 quickfix 条目（同 `<alt-k>`） |

结果集由各提供方填充（`:diagnostics`、项目搜索与 LSP 流程）；每次
quickfix 跳转记录一条跳转列表条目，`<alt-left>` / `<alt-right>` 可撤销 /
重做它。

**会话与最近文件**——持久化布局见 8.2 节：

| 命令 | 说明 |
|---|---|
| `:mksession [NAME]` | 带 NAME 时将当前会话（打开的标签、窗格布局、各窗格视图状态）保存为命名会话 `sessions/<NAME>.json`；不带 NAME 时刷新默认自动保存槽 `sessions/default.json`。名字仅接受字母、数字、`_`、`-` |
| `:loadsession [NAME]` | 将已保存的会话载入当前窗口；不带 NAME 时载入默认槽。会话缺失或损坏时给出提示，当前会话保持不变 |
| `:listsession` | 列出已保存的会话 |
| `:delsession NAME` | 删除已保存的会话 NAME；名字不存在时提示 `no such session: NAME` |
| `:recent` | 打开最近文件面板（即 Ctrl+P 最近分组所用的 MRU 列表） |

### 8.1 窗格分割（`:split` / `:vsplit`）

编辑区可以像 vim 一样分割成多个窗格。每个窗格显示一个文档，并拥有**独立的
光标、选区和滚动位置**——同一文档同时显示在多个窗格中时互不干扰。

| 命令 | 别名 | 说明 |
|---|---|---|
| `:split [路径]` | `:sp` | 水平分割（上下两个窗格）；无参数时在新窗格中打开当前文档 |
| `:vsplit [路径]` | `:vs` | 垂直分割（左右两个窗格）；无参数时在新窗格中打开当前文档 |
| `:only` | — | 只保留活动窗格，关闭其余窗格（文档仍保留为标签 / 隐藏 buffer） |
| `:close` | `:cl` | 关闭活动窗格（最后一个窗格时不动作并提示用 `:q` 退出；等同 `Ctrl+W q`） |

- 带路径时在新窗格打开该文件；相对路径先相对当前文档所在目录解析，其次相对
  工作目录；参数是目录时转交文件树打开。
- vim 键位下提供 `Ctrl+W` 前缀和弦（见 5.2 节窗口表）；vsc 键位没有和弦，
  用 `F5` 命令行执行上述命令即可。
- 关闭窗格用 `:close`（别名 `:cl`）或 vim 的 `Ctrl+W q`：只关窗格不关文档
  （文档仍保留为标签 / 隐藏 buffer），最后一个窗格时不动作；关窗格不拦截未
  保存修改。
- `:q` / `:quit` **始终退出整个 yate**，即使开着多个窗格也一样（有未保存
  修改时拦截，`:q!` 放弃修改强制退出，`:wq` 保存并退出）。

**行跳转。** 命令行中直接输入数字并回车即跳转到该行（`:42`，与 VS Code 的
`Ctrl+G` 等效；`Ctrl+G` 在两种键位下都可直接打开行跳转输入行）。行号超出
范围时跳到首行或末行；带正负号为相对跳转，`:+5` 向下 5 行、`:-2` 向上 2 行。

**Tab 补全。** 按 `Tab` 以 bash 风格补全已输入的文本：先补全命令名；
命令名后接空格时，`Tab` 补全参数——`:e`/`:edit` 补文件路径，
`:theme`/`:colorscheme` 补主题名，`:set` 补选项键与值，
`:filetype`/`:ft`/`:language` 与 `:set filetype=` 补语法类型名（含
`auto`），`:manual` 补 `en`/`zh`。第一次 `Tab` 展开为所有匹配项的最长
公共前缀（唯一匹配直接插入）；连续按 `Tab` 在所有匹配项间轮询。

**文件操作**

| 命令 | 别名 | 说明 |
|---|---|---|
| `:w` | `:write` | 保存当前文件 |
| `:saveas [路径]` | — | 将缓冲区另存为 *路径*（省略时提示输入）；对只读缓冲区这是写到别处的正规途径，另存后缓冲区解锁 |
| `:q` | — | 退出 yate（多窗格时也直接退出整个编辑器；有未保存修改时拦截，`:q!` 强制） |
| `:quit` | — | `:q` 的别名 |
| `:q!` | — | 丢弃修改并强制退出 |
| `:wq` | — | 保存并退出 |
| `:e [路径]` | `:edit` | 打开文件或目录；无参数时弹出 `Open: ` 输入行 |
| `:cd [目录]` | — | 切换工作区根目录（也接受 `D:\` 这样的盘符根）；无参数时显示当前根目录 |
| `:file-manager` | — | 打开 lf 风格文件管理器浮层（`Alt+Shift+F`） |
| `:split [路径]` | `:sp` | 水平分割窗格；无参数复制当前文档（见 8.1 节） |
| `:vsplit [路径]` | `:vs` | 垂直分割窗格；无参数复制当前文档（见 8.1 节） |
| `:only` | — | 只保留活动窗格 |
| `:close` | `:cl` | 关闭活动窗格（最后一个窗格时不动作） |
| `:enew` | — | 新建空 buffer（不接受参数，同时关闭欢迎页，本会话不再自动出现）。`:enew FILE` 会给出 usage 警告并被拒绝；要打开/新建带名字的 buffer 请用 `:e FILE`，要给当前 buffer 命名请用 `:saveas FILE` |
| `:welcome` | — | 重新开启欢迎页（在空的未命名 buffer 上显示） |
| `:bn` | `:bnext` | 下一个 buffer / 标签 |
| `:bp` | `:bprev` | 上一个 buffer / 标签 |
| `:bd` | — | 关闭当前 buffer / 标签 |
| `:42` | — | 跳转到第 42 行（命令行直接输入数字即行跳转，等价 `Ctrl+G`）；`:+3`/`:-2` 为相对当前行跳转 |

**界面与工具**

| 命令 | 说明 |
|---|---|
| `:files` | 快速打开文件面板（同 `Ctrl+P`） |
| `:palette` | 命令面板（同 `Alt+Shift+P`） |
| `:manual` | 打开用户手册（本手册） |
| `:changelog` | 打开双语变更日志浏览屏（`:changelog zh` / `:changelog en`，默认英文；检索与关闭方式与 `:manual` 一致） |
| `:help` | 键位参考浮层（同 `F1`） |
| `:explorer` | 显示 / 隐藏文件树（同 `Ctrl+B`） |
| `:term` | 显示 / 聚焦集成终端（别名 `:terminal`，见第 13 节）；消息行提示 `terminal shown` |
| `:termclose` | 隐藏集成终端（Shell 进程保持运行）；提示 `terminal hidden`，本就隐藏时给出警告 |
| `:font` | 检测并（必要时）安装随包 Nerd Font，配置 Windows Terminal |

**选项与外观（只影响当前会话，不写回 yaterc）**

| 命令 | 说明 |
|---|---|
| `:set keymap=vsc` 或 `:set keymap=vim` | 切换键位 |
| `:set theme=<名称>` | 切换主题 |
| `:vsc` | 切换到 vsc 键位 |
| `:vim` | 切换到 vim 键位 |
| `:normal` | `:vsc` 的别名 |
| `:theme [名称]` | 切换主题；不带参数时显示当前主题及全部可用主题 |
| `:colorscheme [名称]` | `:theme` 的别名 |
| `:set shell=<命令>` | 设置集成终端的 Shell（下次启动 Shell 时生效） |
| `:set terminal_height=<n>` | 终端面板高度（行数，`3`–`40`），立即生效 |
| `:set which_key=<布尔>` | which-key 面板的总开关；`false` 时面板彻底隐藏（含 F9 钉住式速查页） |
| `:set which_key_auto=<布尔>` | 仅控制自动触发：`false` 时挂起弦 / `ctrl+w` 的自动弹出停止，`F9` 钉住式速查页仍可用 |
| `:set wrap=on|off` | 切换软换行显示；折行仅影响显示（不改 buffer 文本、撤销历史与文件字节） |
| `:set readonly=<布尔>` | 设置当前缓冲区只读标志（`true`/`false`、`on`/`off`、`1`/`0`、`yes`/`no`）；只读缓冲区拒绝编辑与保存，状态栏显示锁形标记 |
| `:set filetype=<类型>` | 手动指定当前缓冲区的语法类型（别名 `ft` / `language` / `lang`），见第 17 节 FAQ |
| `:filetype [类型]` | 同上；不带参数时显示当前类型及全部可用类型（别名 `:ft`、`:language`） |
| `:set fileformat=CRLF\|LF` | 设置下次保存的换行符（立即显示于状态栏） |
| `:set fileencoding=<编码>` | 设置下次保存的编码（见下文） |

**编码与换行符。** 可选编码为 `utf-8`、`utf-8-sig`、`utf-16-le`、
`utf-16-be`、`gbk` 与 `gb18030`。打开文件时 yate 以确定性的顺序识别 UTF-8、UTF-8 BOM、
UTF-16 LE/BE BOM、GBK 与 GB18030，缓冲中不保留 BOM 字符，保存时按原编码回写
BOM。状态栏右侧显示当前编码及 `CRLF`、`LF` 或 `MIXED`（文件混用多种换行符时
显示主导形态并标记 MIXED）。缓冲内部始终统一为 LF，换行转换只发生在打开与
保存边界；未编辑的文件保存后逐字节一致（含 BOM 与混合换行），一旦编辑或显式
执行 `:set fileformat`，则按选定的单一换行符写出。若目标编码无法表示当前字符
（例如以 `gbk` 保存含 emoji 的内容），保存会报错并保持原文件不变。上述两个
`:set` 选项仅作用于当前文档，不改变新建文件的默认行为。

**Shell**

| 命令 | 说明 |
|---|---|
| `:!命令` | 运行 Shell 命令（如 `:!git status`），详见第 14 节 |

### 8.2 会话持久化

yate 在退出时保存会话；启动恢复需显式开启：

- 退出时，打开的标签、窗格树与每个窗格的视图状态（光标、anchor、滚动）
  写入 `~/.yate/data/sessions/default.json`（默认槽）。
  `:mksession NAME` / `:loadsession NAME` 保存的命名会话位于同目录的
  `sessions/<NAME>.json`；不带 NAME 调用同一命令可直接保存 / 载入默认槽
  （`session_persist` 关闭时仍然可用）。
- 退出时的自动保存由 `session_persist` 选项控制（默认开启）；设为
  `session_persist = False` 后不保存。启动时的自动恢复为可选：
  设 `session_restore = True` 后，无参数启动才会重开上次会话；
  默认是干净的欢迎页。
- 命令行显式目标优先于自动恢复：文件路径参数、`--hex FILE`、`--diff FILES`
  与 `--file-manager` 都会跳过自动恢复。损坏的快照记录 warning 后忽略；
  快照中已不存在的路径跳过并给出 warning。
- 快照同时记录 explorer 侧栏状态。启动恢复按保存值还原；而
  `:loadsession` 永远不会隐藏侧栏——只可能将其展开，载入会话不会收起
  已打开的文件树。
- 快照只存文件路径与视图状态——不含未保存的缓冲区内容，因此 `:q` 对
  未保存修改的拦截语义与从前完全一致。
- 最近文件（MRU）列表与会话槽同存于 `~/.yate/data/recent.json`
  （容量为 `mru_size`；`0` 表示禁用记录）。

## 9. 命令面板与快速打开

两个浮层共用一个组件，均为模糊匹配（fzf 式子序列打分：
查询字符须按顺序出现，词首/路径边界命中得分更高，命中字符高亮显示）。

- **快速打开**（`Ctrl+P` 或 `:files`）：列出工作区（或未打开目录时的当前
  工作目录）下的全部文件（上限 5000 个，忽略目录已剪除）；空查询时面板
  顶部先显示 Recent files 分组（最多 `min(mru_size, 10)` 条），非空查询
  按模糊分数排序、同分按最近使用优先。回车打开并聚焦编辑器。
- **命令面板**（`Alt+Shift+P` 或 `:palette`）：列出全部 `:` 命令（齿轮图标）
  与全部命名动作（键盘图标，含内建动作与扩展注册的动作），每项显示全称，
  可按全称模糊检索；命令模式下命令的描述文本也参与匹配（描述命中排在名称
  命中之后），回车执行。查询中的空格会被忽略（输入 `ctrlp` 能匹配
  `ctrl p`）。

浮层内按键：

| 按键 | 功能 |
|---|---|
| `↑` / `↓`（或 `Ctrl+P` / `Ctrl+N`） | 移动高亮行 |
| `Tab` / `Shift+Tab` | 向下 / 向上轮询高亮项；**仅剩唯一匹配时按 `Tab` 直接执行/打开**（bash 风格） |
| `Enter` | 打开选中文件 / 执行选中命令或动作 |
| `Esc` / `Ctrl+C` | 关闭浮层 |

最多同时显示 12 行结果；无匹配时显示 `no matches`。

> 为什么是 `Alt+Shift+P` 而不是 `Ctrl+Shift+P`？
> Windows Terminal 保留了 `Ctrl+Shift+P` 作为自己的命令面板，
> `Alt+Shift+P` 在常见终端中都未被占用，故选其为默认。

## 10. 配置文件 yaterc

yate 使用 **Python 语法的配置文件 yaterc**（类似 vim 的 `vimrc`）：
选项就是普通的模块级变量，文件里可以写任意 Python 代码。

### 快速初始化：`--setup-defaults` / `--cleanup-defaults`

不想手动建目录、找模板，可以一键初始化用户配置目录（执行后即退出，不启动编辑器）：

```text
yate --setup-defaults
```

该命令会创建 `~/.yate/` 并完成：

- 把随包的 `yaterc.example` 复制为 `~/.yate/yaterc`；**已存在则跳过不动**，
  加 `--force` 才会覆盖，覆盖前旧文件备份为 `yaterc.yate-bak`（已存在备份时
  保留最早的一份）；
- 把官方主题/扩展模板以 `.example` 原后缀放到 `~/.yate/themes/` 与
  `~/.yate/extensions/`（Dracula、Ayu 主题及八个扩展示例：batch、diff、
  fsharp、git、ini、Lua 入门模板 `lua`，以及 `example_ext` / `yatesh` 两个
  走查模板）。启动扫描加载 `*.py`/`*.lua`，把想用的模板**改名成 `.py` 或
  `.lua` 即激活**，删掉即停用；
- `.example` 模板由 yate 托管，**每次运行 setup 都会刷新覆盖**，请在改名后的
  `.py`/`.lua` 副本里定制，不要直接改 `.example`；
- 不创建 `data/`（崩溃日志在下次启动时按需生成）。

反向操作 `yate --cleanup-defaults` 删除 `yaterc`、`themes/`、`extensions/`：
终端中会提示 `proceed? [y/N]` 要求确认，非交互环境需加 `--force`；`data/`
（崩溃诊断）默认保留，加 `--include-data` 才一并删除；非 yate 创建的其他文件
不会被删除（会列入 preserved）；目录清空后 `~/.yate` 本身也会被移除。

### 10.1 位置与加载顺序

启动时按以下顺序加载，**后加载者覆盖先加载的同名选项**：

| 顺序 | 来源 | 路径 | 说明 |
|---|---|---|---|
| 1 | 用户级 | `~/.yate/yaterc` | 全局个人配置；不存在则跳过 |
| 2 | 项目级 | 从当前目录（或启动时打开文件所在目录）**逐级向上**查找 `yaterc` | 最近一级生效；适合随项目提交 |
| 3 | 命令行 | `yate -u <文件>` | **替换**前两者，只加载该文件 |

特例：`yate -u NONE` 完全跳过配置加载。

行为细节：

- 多个文件在**同一个命名空间**内依次执行，项目级配置能看到并覆盖用户级变量。
- 未被识别的变量会被**静默忽略**，可用于定义辅助函数/常量。
- 读取失败、语法错误、运行时异常都**不会导致编辑器崩溃**：出错的文件被跳过，
  问题以 `yaterc: ...` 前缀显示在启动消息栏，其余文件继续加载。
- 非法取值同样不中断加载：对应选项保持默认，错误信息出现在消息栏。

### 10.2 选项参考

| 选项 | 类型 | 默认值 | 合法值 | 说明 |
|---|---|---|---|---|
| `keymap` | `str` | `"vsc"` | `"vsc"` / `"vim"` | 按键映射；非法值回退默认并报错 |
| `theme` | `str` | `"mocha"` | 已注册主题名 | 配色方案，见第 11 节；未知主题在启动消息栏报警 |
| `tab_width` | `int` | `4` | 1–16 的整数（`True`/`False` 等布尔值会被拒绝） | Tab 键插入的空格数，也是 Tab 的显示宽度 |
| `use_spaces` | `bool` | `True` | `True` / `False` | `True` 时 Tab 插入空格，`False` 时插入真实制表符 |
| `extensions` | `str` 或 `list[str]` | 无 | 存在的文件/目录路径 | 额外扩展脚本路径，见 10.4 节 |
| `theme_dirs` | `str` 或 `list[str]` | 无 | 存在的文件/目录路径 | 存放客制化配色主题的目录（或单个 `*.py` 文件），见 10.3 节 |
| `shell` | `str` | 平台默认（见第 13 节） | 非空字符串 | 集成终端使用的 Shell，可带参数（如 `"pwsh -NoLogo"`）；若值是已存在的文件路径，含空格也可直接使用 |
| `terminal_height` | `int` | `12` | 3–40 的整数（布尔/浮点被拒绝） | 集成终端面板高度（行数） |
| `show_hidden` | `bool` | `False` | `True` / `False` | 文件树默认是否显示 dot 开头的隐藏文件 |
| `wrap` | `bool` | `False` | `True` / `False`（经 `:set` 时也接受 `on`/`off`、`1`/`0`、`yes`/`no`） | 软换行显示：长行按视口宽度以显示单元格折行（tab 展开、宽字符整字不拆）；续行行号槽留空；诊断仍按逻辑行显示。只影响显示——不改 buffer 文本、撤销历史与文件字节；横向滚动仅在 wrap off 时生效。会话内用 `:set wrap=on|off` 或 `Alt+Z` 切换 |
| `language_servers` | `list[dict]` | 无 | 见 16.2 节 | 声明式注册语言服务器；打开匹配语言的文件时**自动激活**，无需手写扩展 |

- `keymap` / `theme` 在启动时生效；`theme` 是进程级全局状态（同 vim 的
  colorscheme）。
- `tab_width` / `use_spaces` 会传播到**所有新建和打开的 buffer**。
- `shell` 在启动终端 Shell 时读取（修改后需重启 Shell 生效）；
  `terminal_height` 也可用 `:set terminal_height=<n>` 立即调整。
- `language_servers` 在启动时注册到 LSP 管理器，仅在打开匹配文件时惰性启动
  服务器进程，详见 16.2 节。

最小示例（可直接复制包内随附的 `yate/yaterc.example` 作起点）：

```python
keymap = "vim"
theme = "latte"
tab_width = 2
use_spaces = False
```

### 10.3 客制化主题目录（theme_dirs）

yaterc 命名空间中注入了 `register_theme()` 函数，少量改色可以直接写在
yaterc 文件里。若要维护可复用的主题库，可通过 `theme_dirs` 指定一个或多个
目录：启动时会加载其中所有 `*.py` 文件（下划线开头的跳过），也可以直接给
单个 `*.py` 主题文件：

```python
theme_dirs = "~/.yate/themes"           # 单个目录，字符串即可
theme_dirs = [
    "~/.yate/themes",                   # 自动展开 ~
    "./team-themes",                    # 相对路径：相对于本 yaterc 所在目录
    "./extras/solarized.py",            # 单个主题文件
]
theme = "my-mocha"                      # 从这些文件注册的主题中选用
```

主题文件就是普通 Python，作用域内已注入 `Theme` 与 `register_theme()`，也可
正常使用 `import`。最简单的做法是用 `dataclasses.replace` 复制内置主题再
覆盖少量颜色：

```python
# ~/.yate/themes/my_mocha.py
from dataclasses import replace
from yate.editor_components.theme import THEMES

register_theme(replace(
    THEMES["mocha"],
    name="my-mocha",        # 必须唯一；与内置主题重名会覆盖内置主题
    label="My Mocha",
    accent="#89b4fa",       # 主色：状态栏底色、活动 tab、选中项
    accent2="#cba6f7",      # 次色
))
```

不做任何配置也有默认扫描位置：工作目录下的 `./themes`（**仅受信任**的工作区
加载——`:trust` 后重启；见主题指南第 7 节）和 `~/.yate/themes`；临时目录可用
命令行 `--theme-dir DIR`（可重复）指定。`:trust` 授予的是针对**解析后的
工作区路径**的永久授权——不做内容指纹，也不会自动过期；授权记录在
`~/.yate/trusted_workspaces`，删除对应行即撤销信任。信任库文件本身为符号
链接时，读写两侧均拒绝。同名主题被多次注册时，
后加载者覆盖先加载者，优先级从低到高为：

1. 内置主题（最低）
2. `./themes`（仅受信任工作区）、`~/.yate/themes`
3. yaterc 中的 `theme_dirs`（先用户 rc、后项目 rc）
4. 命令行 `--theme-dir`（最高）

主题文件出错不会中断启动：错误会显示在启动消息栏，其余文件照常加载。注册后
的客制化主题与内置主题用法一致：yaterc 中 `theme = "my-mocha"`、运行时
`:theme my-mocha`，或用无参数 `:theme` 列出所有已注册主题名。

`Theme` 字段按用途分组：背景（`bg`/`panel`/`surface`/`gutter_bg`/`border`）、
叠加层（`selection_bg`/`match_bg`/`match_active_bg`/`on_accent`）、
前景（`fg`/`fg_dim`/`fg_muted`/`fg_bright`）、强调色
（`accent`/`accent2`/`green`/`yellow`/`red`/`orange`）、
模式色块（`mode_normal_bg`/`mode_insert_bg`/`mode_visual_bg`/`mode_command_bg`）、
语法色板（`syn_keyword`/`syn_string`/`syn_number`/`syn_comment`/
`syn_function`/`syn_type`/`syn_constant`/`syn_builtin`/`syn_decorator`/
`syn_operator`/`syn_property`）。

> 完整的 `Theme` 字段说明、从零构造主题的示例以及加载优先级，见
> [`yate/docs/themes.zh.md`](../docs/themes.zh.md)。

### 10.4 扩展路径（extensions）

`extensions` 接受一个路径字符串或路径列表，每项可以是：

- **目录**：加载其中所有 `*.py`/`*.lua`（下划线开头的文件跳过）；
- **`.py`/`.lua` 文件**：只加载该文件。

```python
extensions = "~/.yate/myext.py"          # 单个文件
extensions = [
    "~/.yate/extensions",                # 目录：加载其中所有 .py/.lua
    "./tools/yate_exts",                 # 相对路径：相对本 yaterc 所在目录
    "/opt/yate/extra.py",                # 绝对路径
]
```

规则：

- `~` 展开为用户主目录；**相对路径相对声明它的 yaterc 文件所在目录**解析，
  项目级配置随项目移动仍然有效。
- 用户级与项目级 yaterc 的 `extensions` **累加**（与标量选项"后者覆盖"不同）；
  同一路径重复声明只加载一次。
- 路径不存在或类型错误作为配置错误显示在消息栏，不影响其余选项。
- 即使同一脚本同时被 rc、默认目录和命令行参数命中，也只会加载一次
  （按解析后的绝对路径去重）。

除 rc 声明外，yate 会先自动加载**包内随附扩展**（`yate/extensions/` 中的
`python_lsp`，任何工作目录下都生效），再扫描默认目录
`./extensions/`、`~/.yate/extensions/`，也可用 `--ext <文件>` /
`--ext-dir <目录>` 追加（详见第 15 节）。要跳过某个随包默认扩展，在
yaterc 中按文件名主干设置 `disabled_extensions = ["python_lsp"]`。

## 11. 主题

内置八套主题：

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

切换方式：

| 方式 | 操作 |
|---|---|
| 命令 | `:theme latte`、`:colorscheme latte`（不带参数列出全部可用主题） |
| 选项 | `:set theme=latte` |
| 配置 | yaterc 中 `theme = "latte"` |
| 启动参数 | `yate --theme latte`（覆盖 yaterc 的 `theme`） |
| 自定义 | yaterc 中 `register_theme(...)` 内联注册，或将 `*.py` 主题文件放入 `theme_dirs` / `--theme-dir`，再按名切换（见 10.3 节） |

切换只影响当前会话；要永久生效请写入 yaterc。未知主题名会报错并列出可用主题。

> **来源声明**：本文件是 yate 应用内手册（`:help` 渲染）；本主题模板章节以本文件为
> **应用内权威**。站外阅读版见仓库 [yate/docs/themes.zh.md](../docs/themes.zh.md)
> （[English](../docs/themes.en.md)）；两处如有出入，以各自声明的权威范围为准。

随包还附带 Dracula 与 Ayu（dark/mirage/light）**官方主题模板**，位于
`yate/resources/theme_examples/` 下的 `*.example` 文件。模板不会自动
加载；拷贝为 `*.py` 放进 `~/.yate/themes/`（或 `./themes/`）后，下次启动
自动注册，`:theme dracula`、`:theme ayu-mirage` 即可切换，删除文件即卸载：

```bash
# Linux / macOS
mkdir -p ~/.yate/themes
cp <资源目录>/theme_examples/dracula_theme.example ~/.yate/themes/dracula.py
cp <资源目录>/theme_examples/ayu_theme.example     ~/.yate/themes/ayu.py
```

```powershell
# Windows (PowerShell)
New-Item -ItemType Directory -Force "$HOME\.yate\themes" | Out-Null
Copy-Item <资源目录>\theme_examples\dracula_theme.example "$HOME\.yate\themes\dracula.py"
Copy-Item <资源目录>\theme_examples\ayu_theme.example     "$HOME\.yate\themes\ayu.py"
```

资源目录可用 `yate --diag` 的 paths 节查看；完整主题定制说明见
[yate/docs/themes.zh.md](../docs/themes.zh.md)（[English](../docs/themes.en.md)）。

## 12. 字体与 Nerd Font 图标

yate 的文件树、标签栏、状态栏使用 **Nerd Font** 私有区码点绘制图标
（目录、按扩展名的文件类型图标、状态栏提示图标等）。终端模拟器决定使用
什么字体，程序无法自行选择，因此 yate 提供完整的字体兜底链：

1. **检测**：Windows 上扫描注册表字体项（HKLM 与 HKCU，含 Nerd 字样且
   文件可加载）；macOS / Linux 通过 `fc-list` 检测。
2. **按需安装**：未检测到 Nerd Font 时安装随包字体。
3. **终端配置**：检测到 Windows Terminal 时自动写入字体设置。

### 12.1 `yate --install-font`（或会话内 `:font`）

两种入口行为一致（`:font` 在编辑器内执行，`--install-font` 执行后退出）：

- **Windows（无需管理员权限，仅当前用户）**
  - 字体文件复制到 `%LOCALAPPDATA%\Microsoft\Windows\Fonts\`；
  - 在 `HKCU\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts` 写入注册表项。
    每个注册表值保存 TTF 的**完整路径**（裸文件名会被 Windows 静默忽略，
    导致图标显示为替代字形——这是旧版安装方式出错的常见原因）；
  - 清理同族的过期注册表项与 `_0.ttf` 之类的重复副本；
  - 广播 `WM_FONTCHANGE` 通知运行中的应用。
- **macOS / Linux**
  - 字体复制到 `~/.local/share/fonts/yate/`，随后运行 `fc-cache -f` 刷新缓存。
- **Windows Terminal 自动配置**
  - 定位
    `%LOCALAPPDATA%\Packages\Microsoft.WindowsTerminal*_8wekyb3d8bbwe\LocalState\settings.json`；
  - 把 `profiles.defaults` 的 `font.face` 设为 `JetBrainsMono NFM`（强制）；
  - 对**显式设置了 `font.face` 覆盖**的 profile（如 Cascadia Mono）一并改写，
    避免其覆盖默认值导致图标失效；未显式设置字体的 profile 继承默认值，不动；
  - 写入前在设置文件旁保留 `settings.json.yate-bak` 备份；
  - 幂等：已是目标字体则提示"already uses"。

随包字体为 **JetBrains Mono Nerd Font Mono**（OFL 许可，见
`yate/resources/fonts/OFL.txt`），GDI 家族名为 `JetBrainsMono NFM`。
安装完成后**重启终端**若图标仍未显示。

### 12.2 手动安装

1. 从 [nerdfonts.com](https://www.nerdfonts.com/) 下载任意 Nerd Font
   （或直接使用 yate 随包的 JetBrains Mono Nerd Font Mono TTF）。
2. 安装到系统或用户字体目录（Windows 可右键"为当前用户安装"）。
3. 在终端设置中把字体设为该 Nerd Font，重启终端。

验证：`yate --install-font` 会先打印检测结果
（`Nerd Font already available: ...` 或
`no Nerd Font detected -- run 'yate --install-font' or ':font'`）。

## 13. 集成终端

yate 在底部面板中内嵌了一个真实 Shell（VS Code 风格布局），通过伪终端连接，
因此 vim、htop、python REPL 等全屏 TUI 程序都能直接运行。Windows 后端为
ConPTY（Windows 10 1809+），macOS / Linux 使用 POSIX `pty` 设备。

**打开 / 隐藏**

- `` Ctrl+` `` 切换面板（反引号，Tab 上方的键）。打开时焦点进入终端，隐藏时焦点
  回到编辑器。
- **Windows 传统控制台**（conhost / 旧版 xterm）里 `` Ctrl+` `` 与 `Ctrl+Space`
  发送同一个 NUL 字节。此时该字节在编辑器里统一作为 `Ctrl+Space`（手动补全），
  不会打开终端；终端打开时仍可用它关闭。需要打开终端请用 `:term` 或命令面板。
- 隐藏**不会**结束 Shell：进程持续运行（与 VS Code 一致），再次切换回到的是
  同一会话。
- `:term`（别名 `:terminal`）显示并聚焦面板；`:termclose` 隐藏面板。

**终端操作**

- 所有按键（包括控制键与粘贴文本，支持 bracketed paste）都原样转发给 Shell；
  唯独 `` Ctrl+` `` 仍由 yate 拦截，用于键盘隐藏面板。
- `Shift+PageUp` / `Shift+PageDown` 或鼠标滚轮可回看历史，回滚缓冲保留最近
  5000 行。
- 面板标题栏显示 Shell 名、程序通过 OSC 转义序列上报的标题，以及状态：
  `starting` / `running` / `exited`。
- Shell 退出后，最后一行显示
  `[shell exited (exit code N); any key restarts]`，按任意键即启动新 Shell。
- 面板随窗口自动调整大小，并向 Shell 发送窗口尺寸变化（SIGWINCH /
  ResizePseudoConsole）。

**默认 Shell 与配置**

未配置时，yate 按以下顺序选择：

- Windows：`PATH` 中有 `pwsh` 则用它；否则用 Windows PowerShell
  （`%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe`，附加
  `-NoLogo`）；再否则用 `%COMSPEC%` / `cmd.exe`。
- macOS / Linux：`$SHELL`，否则 `bash`，再否则 `/bin/sh`。

在 yaterc 中设置 `shell` 可覆盖（见 10.2）：

```python
shell = "pwsh -NoLogo"
```

值按命令行形式拆分；Windows 上若值本身是已存在的文件路径则原样使用，因此
带空格的引号路径也可用（如 `shell = r"C:\Program Files\PowerShell\7\pwsh.exe"`）。
修改 `shell` 后在**下次启动 Shell** 时生效（等当前 Shell 退出后重新打开面板，
或重启 yate）。

面板高度默认 12 行；`terminal_height` 合法范围为 `3`–`40`，会话中可用
`:set terminal_height=<n>` 立即调整。

## 14. Shell 集成

- **入口**：`F2` 打开 Shell 输入行，或直接在命令行输入 `:!命令`
  （如 `:!git status`、`:!ls -la`）。
- **工作目录**：优先使用打开的工作区根目录；否则为当前文档所在目录；
  再否则为进程启动目录。输出浮层顶部会显示实际 cwd 与所用 Shell。
- **Shell 选择**：Windows 使用 `cmd.exe`，macOS / Linux 使用 `/bin/sh`
  （等价于 `subprocess.run(shell=True)`）。
- **非阻塞**：命令在后台 worker 线程中执行，编辑器始终可响应（命令运行时
  仍可按 F1 查看帮助）；消息行显示 `running: …`，命令结束后自动弹出输出浮层。
- **输出**：命令在可滚动浮层中显示，标题为 `$ 命令`，并标注退出码
  （0 显示绿色对勾，非零显示红色叉）；stdout 与 stderr 一并显示。
  超时 60 秒，返回码 124。
- `Esc` / `q` / `Ctrl+C` 关闭输出浮层。
- 扩展可通过 `api.shell(命令)` 静默执行命令（不弹输出浮层）。`:!` 与
  `api.shell(cmd)` 是完全权限接口：字符串直接交给系统 shell。
  `api.shell_argv(argv)` 与 Lua 的 `yate.shell_argv(argv)` 改传 argv 向量、
  不解释 shell 元字符——但仍以当前用户的完全权限运行程序。

### Git 状态可视化

yate 还以被动方式可视化 git 状态：状态栏显示分支名与干净/脏圆点，
gutter 以 `┃` 色条标注行级变更（共享标记格内诊断优先），文件树按
git 状态着色。集成绝不写仓库——无 `add` / `commit` / `checkout`；
轮询每数秒一次，非 git 目录静默降级，全量查询仍用 `:!git status`。
详见 [yate/docs/git.zh.md](../docs/git.zh.md)
（[English](../docs/git.en.md)）。

## 15. Python 扩展

扩展是任何暴露 `setup(api)` 的 `.py` 文件（可选 `teardown(api)`）：

```python
def setup(api):
    @api.command("hello", "greet from an extension")
    def hello(args):
        api.message("hello!")

    api.bind_key("<alt-h>", lambda ctx: hello(""), keymap="both")
```

`api` 提供的能力：

| 类别 | API |
|---|---|
| 注册 | `command(name, description)` 装饰器 / `register_command(name, func, description)` 注册 `:` 命令；`bind_key(key_spec, callback, keymap=...)` 绑定按键（`"vsc"` / `"vim"` / `"both"`，`normal` 是 `vsc` 的别名）；`register_action(name, func, description)` 注册命名动作 |
| 访问 | `api.buffer`、`api.doc`、`api.workspace`、`api.keymaps`、`api.app`（类型为 `ExtensionContext`，其字段即下文扩展参考中列出的各项具体服务） |
| 服务 | `api.message(text)`、`api.shell(command)`、`api.open_path(path)`、`api.save()` |
| 语言服务器 | `api.lsp.register_server(...)`（见第 16 节）；`api.lsp.statuses()` 返回 `{名字: 状态}` |
| 语法高亮 | `api.highlight.register(spec, *扩展名)` 注册/覆盖自定义语言的声明式高亮（`LangSpec`），注册后可用于 `:set filetype=` |

按键描述使用 yate 的键记法：`<ctrl-x>`、`<alt-x>`、`<shift-x>`、
`<f1>`…`<f12>`、`<enter>`、`<esc>`、`<tab>`、`<backspace>`、
`<up>`、`<down>`、`<left>`、`<right>`、`<home>`、`<end>`、
`<pageup>`、`<pagedown>`、`<delete>`、`<space>`；普通字符直接写
`"a"`、`"1"`、`":"`、`"/"`。修饰键用 `-` 连接，如 `<alt-shift-p>`、`<ctrl-]>`。

加载来源（可组合，按解析后的绝对路径去重）：

1. yaterc 的 `extensions` 选项（用户级先于项目级）；
2. 包内随附扩展 `yate/extensions/`（目前为 `python_lsp`，
   任何工作目录下都自动加载；yaterc 的 `disabled_extensions` 可按主干禁用）；
3. 默认目录 `./extensions/` 与 `~/.yate/extensions/`（启动自动加载）；
4. 命令行 `--ext <文件>` / `--ext-dir <目录>`。

扩展中的异常不会导致编辑器崩溃，错误以 `extension <名字>: ...` 显示在消息栏。
包内模板 `yate/extensions/example_ext.py.example`（去掉 `.example` 后缀后
使用，提供 `:upper` / `:lower` / `:words` / `:sh` 命令与 `Alt+U` 绑定），
可作模板；语法高亮模板 `batch_syntax.py.example` / `ini_syntax.py.example` /
`git_syntax.py.example` / `diff_syntax.py.example` 演示了如何用
`api.highlight.register` 为其它语言添加声明式高亮（如 Windows batch），
`fsharp_syntax.py.example` 则演示 `api.syntax.register_tree_sitter`。

Lua 同样受支持：安装可选桥接包（`pip install yate[lua]`）后，`.lua` 脚本
走同一条加载管线——chunk 顶层代码就是 setup，可选的全局 `teardown(api)`
对应 Python 钩子，`require("yate")` 暴露内置 API 库
（`yate/extensions/_yate.lua`）。`yate --setup-defaults` 会把带完整注释的
`lua.example` 模板放入 `~/.yate/extensions/`。Lua 扩展与 Python 扩展的
信任级别相同：未裁剪的 Lua 5.4 运行时，标准库 `io`、`os`、`package`、
`debug` 与 Python 桥接全部可用——没有沙箱，也没有 API 白名单。

多个文件也可打包成 `.yxp` 扩展包，用 `yate --install-extension FILE.yxp`
安装。缺 `checksum` 成员的包**默认被拒绝**；如果包是你自己构建并检查过的，
可用 `yate --install-extension FILE.yxp --allow-unverified` 显式放宽。
编辑器内的 `:install-extension` 命令不提供放宽开关——请用 CLI。详见
扩展指南的扩展包章节。

> 扩展 API 完整参考（命令、动作、按键绑定、buffer/doc/workspace 访问、
> LSP 注册、自定义语法高亮与 `LangSpec` 字段）见
> [`yate/docs/extensions.zh.md`](../docs/extensions.zh.md)。

## 16. 语言服务器（LSP）

yate 内置了一个精简的
[LSP](https://microsoft.github.io/language-server-protocol/)
客户端（无额外依赖）：通过 stdio 启动语言服务器进程，自行实现 JSON-RPC，
提供：

* **自动补全**——输入标识符时自动弹出（在服务器触发字符之后，如 Python
  的 `.`），也可随时按 `Ctrl+Space` 手动请求（无语言服务器时同样可用）。
  弹窗打开后**可以继续输入**：字符照常写入缓冲区，候选项按新的前缀实时
  过滤（退格同样会重新查询）。`↑` / `↓` 选择，`Tab` 或 `Enter` 接受，
  `Esc` 关闭。当当前文件没有可用的
  语言服务器时，补全回退为内建 **buffer 补全**：从所有已打开的缓冲区中
  收集已输入过的单词（当输入前缀包含 `/`、`\` 或 `~` 时还会补全文件系统
  路径），无需任何外部进程。
* **诊断**——错误与警告在编辑区内以下划线标出，装订槽显示 `✖`（错误）/
  `▲`（警告）并给行号着色；光标所在行的诊断会回显在消息栏，状态栏实时
  显示计数。`:diagnostics` 把当前文件的全部诊断发布到底部 quickfix 面板，
  可用 `<alt-j>` / `<alt-k>` 遍历。
* **悬停文档（hover）**——按 `F7`（vsc 与 vim 两套键位同一个键，无键弦）显示
  光标处符号的 API 文档卡片。开启 `support_mouse` 后，鼠标停在符号上短暂
  去抖即显示同一张卡片；移开鼠标、移动光标、输入或按 `Esc` 都会关闭它。
  没有文档时（服务器未启动 / 未就绪、该语言没有配置服务器、请求失败或超时）
  **绝对不显示任何东西**：不弹卡片、不显示"无文档"占位、不写消息栏/状态栏、
  不闪烁。卡片内容是服务器返回的签名与 docstring；它从不改变焦点、从不吞掉
  其它按键、从不启动服务器、也不改变同步。hover 只发一次性请求（不发
  `didOpen`/`didChange`）；扩展可用 `bind_key(..., keymap="both")` 一次改掉
  两套键位中的这个键。
* **导航与符号操作**——以下能力全部以服务器声明的 capability 为门，请求
  **异步**发出，结果与失败都以显式消息回显；服务器未就绪或未声明能力时
  给出明确提示、不动 buffer。`gd` 跳转到定义、`gr` 查找引用（多结果弹出
  选择器，Enter 跳转）、命令面板的 `show_outline` 动作列出文档大纲、
  另有 `rename_symbol`（重命名）、`show_code_actions`（代码操作）、
  `show_signature_help`（签名帮助）三个动作。键位如下：

  | 按键 | vim | vsc | 动作 |
  |---|---|---|---|
  | 跳转到定义 | `gd` | `<alt-g>` | `goto_definition` |
  | 查找引用 | `gr` | `<alt-r>` | `find_references` |
  | 悬停文档 | `K` / `F7` | `K` / `F7` | `show_hover_docs` |

文档采用全文同步：打开时、保存时，以及输入停顿短暂去抖后发送整个缓冲区。
服务器在首次打开匹配文件时惰性启动，每个（服务器 × 项目根目录）一个进程。
状态栏在就绪时显示服务器名，启动中显示 `LSP…`，启动失败显示 `LSP ✖`。

### 16.1 Python（内置扩展）

`yate/extensions/python_lsp.py` 是随包扩展，任何工作目录下启动都会自动
加载，为 `.py` / `.pyi` 文件注册 Python 语言服务器。不想加载时在
yaterc 中设置 `disabled_extensions = ["python_lsp"]`。具体实现需自行安装
（二者均不随 yate 分发）：

```powershell
pip install python-lsp-server     # 提供 pylsp
# 或
npm install -g pyright            # 提供 pyright-langserver
pip install pyright               # 另一种方式，同样会安装该可执行文件
```

服务器发现顺序：

1. 环境变量 `YATE_PYTHON_LSP`：完整命令行，支持 shell 风格引号，例如
   `set YATE_PYTHON_LSP=C:\tools\pyright-langserver.cmd --stdio`。
   设为 `0`、`off`、`false`、`none` 或 `no` 时彻底禁用 Python 服务器
   （保留注册，但绝不启动进程）。
2. `PATH` 上的 `pyright-langserver`（自动附加 `--stdio`）。
3. 运行解释器旁边的 `pyright-langserver`（虚拟环境的 scripts 目录，如
   `.venv\Scripts\pyright-langserver.exe` 或 `.venv/bin/pyright-langserver`）——
   当 pyright 由 `pip install pyright` 装进虚拟环境、而该环境的 scripts 目录
   不在 `PATH` 上时，这是唯一能发现它的途径。
4. `PATH` 上的 `pylsp`。

四者都没有时不会启动任何进程，也不弹错误；直到打开 Python 文件，状态栏
才会显示 `LSP ✖`。

### 16.2 在 yaterc 中声明语言服务器（自动激活）

不必编写扩展，直接在 yaterc（第 10 节）中用 `language_servers` 选项
声明语言服务器。配置后**不需要任何手动命令**：打开扩展名匹配的文件时，
yate 会自动启动对应服务器——每个（服务器 × 项目根目录）一个进程，首次
匹配时惰性启动。之后切换标签页、用 `:e` 打开文件或 `:set filetype=…`
切换类型，都会自动 didOpen/didClose：

```python
language_servers = [
    {
        "name": "rust-analyzer",                  # 必填：状态栏显示名
        "command": "rust-analyzer",               # 必填：可执行文件（非空）
        "args": [],                                # 可选：命令行参数
        "filetypes": ["rs"],                      # 必填：不带点的扩展名（".rs" 亦可）
        "language_ids": {"rs": "rust"},           # 可选：filetype -> LSP languageId
        "root_markers": ["Cargo.toml", ".git"],   # 可选：缺省用内置根标记
        # "env": {"RUST_LOG": "info"},            # 可选：额外环境变量
        # "initialization_options": {...},        # 可选：initializeOptions
        # "settings": {...},                      # 可选：服务器配置
    },
]
```

规则：

- 选项在扩展加载**之后**注册：同名条目会替换扩展注册（包括内置 Python
  服务器），因此可以用 `"name": "python"` 自定义 Python 服务器命令。
- 与其他标量选项一致，后加载的 yaterc 用整个列表**替换**前者（不合并）；
  非法条目会被跳过并在启动消息栏报错，列表中的其余条目照常注册。
- `filetypes` / `args` / `root_markers` 接受列表或元组；扩展名前导点会被
  自动去掉（`".rs"` → `"rs"`，但仅由点组成的非法值会报错）；`name` 与
  `command` 两端的空白会被去除。未识别的多余键将被忽略。
- 仅仅配置不会启动任何进程；未命名 buffer 或不匹配的文件完全不受影响。
- 未命名 buffer 没有文件 URI，故不会启动服务器，状态栏也不显示 LSP 状态
  （即使执行了 `:set filetype=`）。一旦通过 `:saveas FILE`（或从 `:w` 弹出的
  `Save as: ` 输入行）补齐路径，yate 会自动把该文档在匹配的服务器上打开。

### 16.3 在扩展中注册语言服务器

```python
def setup(api):
    api.lsp.register_server(
        "rust-analyzer",                       # 服务器名（显示在状态栏）
        command="rust-analyzer",               # "" 表示已知缺失，惰性失败
        args=[],
        filetypes=["rs"],                      # 不带点的扩展名
        language_ids={"rs": "rust"},           # textDocument 的 languageId
        root_markers=["Cargo.toml", ".git"],   # 项目根探测文件
        initialization_options=None,           # 原始 initializeOptions
        settings=None,                         # 随 didChangeConfiguration 发送
        env=None,                              # 额外环境变量
    )
```

`api.lsp.statuses()` 返回 `{名字: "ready"|"starting"|"failed"|...}`。
用同名重复注册会替换旧配置，并丢弃其缓存进程与诊断。

> 主流语言（Rust、TypeScript、Go、C/C++、Bash、JSON、HTML/CSS、Lua 等）
> 的安装命令与 `register_server` 食谱，见
> [`yate/docs/lsp.zh.md`](../docs/lsp.zh.md)。

## 17. 常见问题（FAQ）

**图标显示为方块、菱形或问号？**
终端没有使用 Nerd Font。运行 `yate --install-font`（或会话内 `:font`），
按第 12 节操作后**重启终端**。若用 Windows Terminal 且个别 profile 显式
设置了其他 `font.face`，`--install-font` 会一并改写。

**`Ctrl+Shift+P` 没有打开 yate 的命令面板？**
Windows Terminal 保留了该组合键。yate 的命令面板默认是 `Alt+Shift+P`。

**某个快捷键没反应或被终端"吃掉"了？**
终端模拟器会拦截部分组合键（如 `Ctrl+Shift+P`、部分终端的 `Ctrl+/`）。
可在终端设置中解除占用，或改用等价命令（`:explorer`、`:palette`、
`:set keymap=...` 等）。

**配置文件写错了会怎样？**
不会崩溃。出错的 yaterc 被跳过，错误以 `yaterc: ...` 显示在启动消息栏；
非法选项值保持默认。可用 `yate -u NONE` 验证是否为配置问题。

**退出时提示 unsaved changes？**
yate 会拦截带未保存修改的退出。`:w` 保存后 `:q`，或 `:q!` 放弃修改、
`:wq` 保存并退出。`:q` / `:quit` 无论开着多少窗格都直接退出整个 yate；
若只想关闭当前窗格而不退出，用 `:close` / `:cl` 或 `Ctrl+W q`（文档仍
保留在标签中，不拦截未保存修改）。

**支持哪些语言的语法高亮？**
内置高亮引擎按扩展名识别：Python（`py`/`pyi`/`pyw`）、C（`c`/`h`）、
C++（`cpp`/`cc`/`cxx`/`c++`/`hpp`/`hxx`/`h++`/`hh`/`ino`）、
C#（`cs`/`csx`）、Java（`java`）、Rust（`rs`）、Go（`go`）、
JavaScript（`js`/`mjs`/`cjs`/`jsx`）、TypeScript（`ts`/`tsx`/`mts`/`cts`）、
Shell（`sh`/`bash`/`zsh`/`fish`）、HTML（`html`/`htm`）、
CSS（`css`/`scss`/`less`）、JSON（`json`/`jsonc`）、
Markdown（`md`/`markdown`/`mdx`）、TOML（`toml`）、
INI（`ini`/`cfg`/`conf`/`properties`）、YAML（`yaml`/`yml`）、XML（`xml`）、
XAML（`xaml`）、PowerShell（`ps1`/`psm1`/`psd1`）、Lua（`lua`）、
Make（`mak`/`mk`）、Perl（`pl`/`pm`）、PHP（`php`）、Ruby（`rb`）、
SQL（`sql`）、Zig（`zig`）。
其他类型按纯文本渲染。安装可选 tree-sitter 后端（`pip install yate[ts]`）
后，这 30 种语言中的 25 种改由真实语法树解析驱动的高亮——除 JSONC、INI、
Perl、SCSS、LESS 外的全部内置语言。SCSS 与 LESS 沿用 CSS 单词表：PyPI 没有
对应语法包，而 CSS 语法会把 `$var` / `@mixin` / `//` 解析成错误节点。

**如何增加新语言（或覆盖某种语言）的语法高亮？**
通过扩展的 `api.highlight.register(spec, *扩展名)` 注册一个声明式的
`LangSpec`（注释标记、关键字、类型、常量等单词集合；字符串、数字、多行
状态由引擎处理），注册后即可自动高亮并用于 `:set filetype=`（对同一扩展名
会替换内置规格）。主流语言已内置——C# 等上文列出的语言无需扩展；
模板以 `*.py.example` 形式随包提供（`batch_syntax.py.example`、
`ini_syntax.py.example`、`git_syntax.py.example`、
`diff_syntax.py.example`、`fsharp_syntax.py.example`），去掉 `.example` 后缀
复制到扩展目录即可；完整字段说明见 [`yate/docs/extensions.zh.md`](../docs/extensions.zh.md) 的 4.7 节。

若要为自定义语言（例如你自己实现的 shell）提供基于语法树的精确高亮，
扩展可通过 `api.syntax.register_tree_sitter(...)` 绑定编译好的
tree-sitter grammar 与 `highlights.scm` 查询——需要 `pip install
yate[ts]`。参见 [`yate/docs/extensions.zh.md`](../docs/extensions.zh.md)
的 4.8 节与模板 `yate/extensions/yatesh_syntax.py.example`。

**如何手动指定语法类型（类似 VS Code 的 Change Language Mode / vim 的 `:set filetype`）？**
默认按文件扩展名识别；对无后缀文件、识别错误或临时缓冲区，可以手动覆盖，
且只影响当前缓冲区：

```
:set filetype=python   # 语言名或扩展名均可（python / .py / py 等价）
:set ft=rs             # vim 风格缩写；language/lang 是同义键
:filetype json         # 等价的独立命令（别名 :ft / :language）
:filetype              # 不带参数：显示当前类型与全部可用类型
:set filetype=auto     # 清除覆盖，恢复按路径扩展名自动识别
```

切换后语法高亮、状态栏右侧的类型标识立即更新；若该类型注册了语言服务器
（第 16 节），文档也会重新绑定到对应服务器。命令行中按 `Tab` 可轮询补全
类型名（`:set filetype=py<Tab>`、`:filetype r<Tab>`）。未知类型会被接受
（可能供 LSP 使用），但没有内建高亮，消息栏会给出提示。

**打开某些文件提示 not a text file？**
yate 按扩展名白名单判断可编辑文本（常见的代码/文本后缀，以及
`Dockerfile`、`Makefile`、`README`、`License` 等无后缀名单）；无后缀文件
会嗅探前 2048 字节是否为合法 UTF-8 且不含 NUL 字节。

**文件编码如何处理？**
打开时依次尝试 UTF-8 → 系统首选编码 → cp1252 嗅探；换行统一按 LF 处理，
保存时同样写 LF（Windows 的 CRLF 文件保存后保持一致的 LF）。
状态栏右侧显示当前文件类型与编码。

**中文/emoji 对齐正常吗？**
渲染按终端单元格宽度计算：宽字符（CJK、全角、多数 emoji）占 2 列、
组合字符占 0 列，制表符按 `tab_width` 展开对齐。

**忘了某个键位/命令？**
`F1` 打开当前键位的完整参考并列出全部 `:` 命令；`F8` / `:manual` 打开本手册。

## 18. 键位速查表

vsc 键位（默认）：

| 按键 | 功能 | 按键 | 功能 |
|---|---|---|---|
| `Ctrl+S` | 保存 | `Ctrl+P` | 快速打开文件 |
| `Ctrl+O` | 打开文件 | `Alt+Shift+P` | 命令面板 |
| `Ctrl+N` | 新建 buffer | `Ctrl+1` | 聚焦编辑器 |
| `Ctrl+W` | 关闭标签 | `Ctrl+F` | 查找 |
| `Ctrl+Q` | 退出 | `F3` | 下一个匹配 |
| `Ctrl+Z` / `Ctrl+Y` | 撤销 / 重做 | `F4` | 查找替换 |
| `Ctrl+X` / `Ctrl+C` / `Ctrl+V` | 剪切 / 复制 / 粘贴 | `Ctrl+B` | 显隐文件树 |
| `Ctrl+A` | 全选 | `Ctrl+E` | 聚焦文件树 |
| `Ctrl+D` | 复制行/选区 | `F2` / `F5` | Shell 命令 / 命令行 |
| `Ctrl+Shift+K` | 删除行 | `Ctrl+/` | 切换注释 |
| `Ctrl+Shift+/` | 切换键位 | | |
| `Alt+↑` / `Alt+↓` | 移动行 | `Ctrl+PageUp`/`PageDown` | 切换标签 |
| `Ctrl+]` / `Shift+Tab` | 缩进 / 反缩进 | `F1` | 键位帮助 |
| `Ctrl+J` | 合并行 | `F8` | 用户手册 |
| `Ctrl+G` | 跳转到行（或 `:42`） | `Ctrl+Home/End` | 文档开头 / 结尾 |
| `Ctrl+Space` | 触发自动补全 | 面板 `diagnostics` | 列出 LSP 诊断 |
| `` Ctrl+` `` | 切换集成终端 | `Shift+PageUp/PageDown` | 终端回滚 |
| `F7` | 显示光标处 API 文档 | `F7` | 显示光标处 API 文档 |
| `Alt+Z` | 切换软换行（`:set wrap=on|off`） | `Alt+J` / `Alt+K` | quickfix 下一个 / 上一个 |
| `Alt+Q` | quickfix 结果面板 | | |

文件树内：`j`/`k` 移动 · `l`/`Enter` 打开/展开 · `h` 折叠 ·
`a` 新建文件 · `A` 新建文件夹 · `r` 重命名 · `d`/`Del` 删除（`y` 确认） ·
`H` 切换隐藏文件 · `Esc` 回编辑器。

vim 键位：

| 按键 | 功能 | 按键 | 功能 |
|---|---|---|---|
| `h j k l` | 移动 | `i a I A o O` | 进入插入模式 |
| `w b e` | 词移动 | `Esc` | 回 NORMAL |
| `0` / `$` | 行首 / 行尾 | `x` | 删除字符 |
| `gg` / `G` | 文档首 / 尾（可加行号） | `dd` / `yy` | 删行 / 复制行 |
| `Ctrl+D` / `Ctrl+U` | 半页下 / 上 | `d{motion}` / `y{motion}` | 删除 / 复制到 motion |
| `Ctrl+F` / `Ctrl+B` | 翻页下 / 上 | `p` / `P` | 粘贴下 / 上 |
| `v` / `V` | 可视 / 行可视 | `u` / `Ctrl+R` | 撤销 / 重做 |
| `/` / `?` | 向下 / 向上查找 | `J` | 合并行 |
| `n` / `N` | 下 / 上一个匹配 | 数字前缀 | 计数（如 `3j`、`2dd`） |
| `:` | ex 命令行（`:42` 跳行） | `Ctrl+W` / `Ctrl+U`（插入模式） | 删词 / 删到行首 |
| `Ctrl+G` | 跳转到行 | `` Ctrl+` `` | 切换集成终端 |
| `Ctrl+W` `s/v/q/o` | 横切 / 竖切 / 关窗 / 只留本窗 | `Ctrl+W` `hjkl` | 窗格间移动焦点 |
| `Ctrl+W` `+-<>` | 调整窗格高 / 宽 | `Ctrl+W` `=` / `Ctrl+W Ctrl+W` | 等分 / 循环焦点 |
| `Shift+PageUp/PageDown` | 终端回滚 | `>` / `<` | 增 / 减缩进（计数按行数，如 `3>` = 缩进 3 行） |
| `gj` / `gk` | 按显示行移动（软换行） | `Alt+Z` | 切换软换行 |
| `Alt+J` / `Alt+K` | quickfix 下一个 / 上一个 | `Alt+Q` | quickfix 结果面板 |

命令行速查：`:w` `:saveas` `:q` `:q!` `:wq` `:e` `:enew` `:welcome` `:sp` `:vs` `:only` `:42` `:+5` `:bn` `:bp` `:bd`
`:files` `:palette` `:manual` `:changelog` `:help` `:explorer` `:font` `:term` `:termclose`
`:set keymap=…` `:set theme=…` `:set shell=…` `:set terminal_height=…` `:set wrap=…` `:set filetype=…` `:set readonly=…` `:filetype …` `:quickfix` `:cnext` `:cprev` `:vsc` `:vim` `:theme` `:colorscheme` `:!命令`

## 19. 构建与发布

独立可执行程序由 `pack/` 下的脚本用 PyInstaller 构建（Windows 用
`pack.ps1`/`pack.bat`，Linux 用 `pack.sh`，不支持交叉编译）。

**必须在 `.venv` 中打包**：脚本只使用 `.venv` 里的解释器，找不到 `.venv` 会
直接报错退出，不再回退到系统 Python——避免 `pip install -e` 把 `yate` 入口
脚本写进全局 `Scripts/` 污染环境。首次构建前执行：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[build,ts,lua]"
```

**归集产物到版本目录**：构建成功后加 `--dist <目录>`，会把产物按
`yate-<版本>-<系统>-<架构>/` 归集到指定目录，便于直接取包分发或上传 Gitee
Release。仅做本地复制，不执行任何网络操作。PowerShell 直接调用 pack.ps1 时
传 `-Dist`；`--dist` / `--no-zip` 写法由 pack.bat / pack.sh 包装脚本映射：

```powershell
.\pack\pack.ps1 -OneFile -Dist release
# -> release\yate-0.2.0-windows-x64\yate.exe
# -> release\yate-0.2.0-windows-x64\SHA256SUMS.txt
```

```bash
./pack/pack.sh --onefile --dist release
# -> release/yate-0.2.0-linux-x64/yate
# -> release/yate-0.2.0-linux-x64/SHA256SUMS.txt
```

归集步骤默认会把 stage 目录压缩为同名 `<stage>.zip`（zip 内顶层保留 stage
目录），并把该 zip 的 SHA256 追加进 dist 根的 `SHA256SUMS.txt`；加 `--no-zip`
则跳过压缩：

```powershell
.\pack\pack.ps1 -OneFile -Dist release -NoZip
# -> release\yate-0.2.0-windows-x64\yate.exe  （不生成 zip，stage 原样保留）
```

```bash
./pack/pack.sh --onefile --dist release --no-zip
# -> release/yate-0.2.0-linux-x64/yate  （不生成 zip，stage 原样保留）
```

归集时会先删除同名版本子目录（其他版本子目录保留）、写入
`SHA256SUMS.txt`（对 `yate.exe`/`yate`），并执行一次 `--version` 冒烟验证；
验证失败或复制失败时退出码 1，`dist/` 内的原始产物保留不动。注意 dist 根的
`SHA256SUMS.txt` 是归集产物（及产出的 zip）的清单文件，与各 stage 目录内
同名文件的语义不同。不传 `--dist` 时行为与之前一致，只构建到 `dist/`——
无论是否带 `--no-zip`，都不会产出 zip。

---

*yate 0.1.0 — MIT License — built with Textual*
