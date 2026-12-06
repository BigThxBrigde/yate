# 子计划 d：命令与 `:set` 运行时副作用 — wave-3

前置：wave-2 全部验收（`Editor.session_flows`、`OverlayFlows.open_recent` 就位）。
必读 [overview.md](overview.md)（含 D5 行数豁免决策）。

## 1. 输入与取证事实（worktree @ 67ec1b13 实读）

- [commands.py](../../../yate/commands.py)（实测 795 行）：`SET_OPTION_INDEX` :42；
  `SET_APPLY` :53；`_apply_*` 系列 :56-166（`_apply_git_poll_interval` :162-166
  为 int 先例）；`SET_APPLY.update` :169-；文件/面板命令闭包与 `reg(...)` :419-457
  （`_files` → `editor.overlays.open_file_palette()` :419-420 是 `:recent` 的
  直接先例）；`_set` :461-492（SET_APPLY 缺失时的运行时守卫 ：482-491）；
  `reg("set", ...)` :518-521。
- [config.py](../../../yate/config.py)：`session_persist` / `mru_size` spec
  （plan-a 产物，`settable=True`），`SET_OPTION_SPECS` 派生自动收编。
- [session_flows.py](../../../yate/flows/session_flows.py)（plan-b 产物）：
  `save_named_session` / `load_named_session` / `list_sessions` /
  `delete_session` / `persist_recent`。
- [overlay_flows.py](../../../yate/flows/overlay_flows.py)（plan-c 产物）：
  `open_recent()`。
- [editor.py](../../../yate/editor.py)：`run_command` :866-893 统一入口；
  `overlays.show_output(title, text)` 输出面板（overlay_flows.py :118-121）。
- 触发架构条款：R5/R7（commands.py 是 L3 表、由 app.py 装载，不新增表模块 ——
  overview 备选 B5 否决）；§三.7 体量阈值（commands.py 795 → 必破 800，见 D5）。

## 2. 独占文件清单（wave-3 与 plan-e 不重叠）

| 文件 | 操作 |
|---|---|
| `yate/commands.py` | 修改（5 个命令 + 2 个 SET_APPLY，约 +70 行） |
| `tests/test_set_options.py` | 修改（`mru_size`/`session_persist` 的 `:set` 用例） |
| `tests/test_session_persistence.py` | 修改（命令冒烟级用例补充，若 4.1 的 pilot 用例未覆盖全部命令路径） |
| `tests/test_architecture.py` | 修改（commands.py 豁免登记 + 行数 + 断言 7→8） |
| `.trae/rules/architecture-boundaries.md` | 修改（§三.7 豁免名单 + 行数表同步） |

## 3. 具体修改

### 3.1 `commands.py` 五个会话命令（`reg("trust", ...)` :456-457 之后新开
「---- sessions ----」小节，闭包风格照抄 :419-457）

```python
def _mksession(args: str) -> None:
    name = args.strip()
    if not name:
        editor.message("usage: :mksession NAME", "warn")
        return
    editor.session_flows.save_named_session(name)

def _loadsession(args: str) -> None:
    editor.session_flows.load_named_session(args.strip())

def _listsession(args: str) -> None:
    names = editor.session_flows.list_sessions()
    if not names:
        editor.message("no saved sessions", "info")
        return
    editor.overlays.show_output("sessions", "\n".join(names))

def _delsession(args: str) -> None:
    name = args.strip()
    if not name or not editor.session_flows.delete_session(name):
        editor.message(f"no such session: {name or '(none)'}", "warn")
        return
    editor.message(f"session deleted: {name}", "ok")

def _recent(args: str) -> None:
    editor.overlays.open_recent()

reg("mksession", _mksession, "save the current session to sessions/<name>.json")
reg("loadsession", _loadsession, "restore a saved session (sessions/<name>.json)")
reg("listsession", _listsession, "list saved sessions")
reg("delsession", _delsession, "delete a saved session")
reg("recent", _recent, "quick open over recently used files")
```

（空参 `:loadsession` 的提示语、`arg_completer` 是否补 session 名补全 ——
v1 不做参数补全，`:listsession` 已覆盖发现需求；如执行者认为低成本可加
`arg_completer=lambda _prefix: tuple(editor.session_flows.list_sessions())`，
属可选增强，不阻塞验收。）

### 3.2 `commands.py` 两个 SET_APPLY（:162-166 区段之后、`SET_APPLY.update` :169 之前）

```python
def _apply_session_persist(editor: Editor, value: object) -> None:
    """Apply ``:set session_persist`` (the save/restore gates read it per call)."""
    enabled = cast(bool, value)
    editor.config.session_persist = enabled
    editor.message(f"session persistence {'on' if enabled else 'off'}", "ok")


def _apply_mru_size(editor: Editor, value: object) -> None:
    """Apply ``:set mru_size`` (trim the in-memory list immediately)."""
    size = cast(int, value)
    editor.config.mru_size = size
    editor.session.recent.trim(size)
    editor.message(f"mru size: {size}", "ok")
```

`SET_APPLY.update(...)`（:169-181）追加 `session_persist=_apply_session_persist,
mru_size=_apply_mru_size,`。

### 3.3 体量豁免（overview D5，三处同步）

- 执行前先 `.venv\Scripts\python.exe -c "import pathlib; print(len(pathlib.Path('yate/commands.py').read_text(encoding='utf-8').splitlines()))"`
  实测新行数（预估 ~865）；
- `tests/test_architecture.py`：`SIZE_EXEMPT_FILES` :415-423 追加
  `"commands.py"`；`SIZE_EXEMPT_LINE_COUNTS` :429-437 追加
  `"commands.py": <实测值>` 并更新 `"editor.py"` 为 plan-b 后的实测值；
  `test_editor_size_exemption_is_registered`（:2118-2134）断言
  `len(SIZE_EXEMPT_FILES) == 7` 改为 `== 8`，并把 `"commands.py"` 加入断言集合；
- `.trae/rules/architecture-boundaries.md` §三.7：豁免名单追加
  `commands.py`（一句话理由：内置 `:` 命令注册表单一职责，闭包+reg 声明式
  数据，拆表违反 R7 单表形态）+「Current measured line counts」表追加行。

## 4. 新增测试与验证方案

### 4.1 `tests/test_set_options.py` 追加

| 用例名 | 前置 / 操作 / 断言 |
|---|---|
| `test_set_mru_size_trims_recent_immediately` | 构造 EditorSession（或经 pilot editor），record 5 条路径；`:set mru_size=2`；assert `config.mru_size == 2` 且 `session.recent.items()` 长度 2（最新在前）、消息行 `mru size: 2` |
| `test_set_mru_size_zero_clears_recent` | `:set mru_size=0`；assert `items() == ()` |
| `test_set_mru_size_rejects_out_of_domain` | `:set mru_size=999`；assert 消息行含 `between 0 and 500` 且 `config.mru_size` 不变 |
| `test_set_session_persist_off_and_on` | `:set session_persist=off` → `config.session_persist is False` + 消息 `off`；`:set session_persist=on` → True |
| `test_set_session_persist_invalid_value_warns` | `:set session_persist=maybe`；assert 消息含 `must be on|off` 且值不变 |
| `test_set_usage_lists_new_options` | 触发 `:set`（无 `=`）usage 输出；assert 含 `session_persist=on|off` 与 `mru_size=100` 片段（SET_OPTION_SPECS 派生面） |

命令：`.venv\Scripts\python.exe -m pytest tests/test_set_options.py tests/test_option_specs.py -q`（退出码 0）。

### 4.2 `tests/test_session_persistence.py` 补充（命令入口冒烟，若 plan-b 已覆盖
roundtrip 可只补以下两条）

| 用例名 | 前置 / 操作 / 断言 |
|---|---|
| `test_recent_command_opens_recent_palette` | pilot 打开 2 个文件（MRU 非空）；`:recent`；assert 屏幕栈顶是 `PaletteScreen` 且 `mode == "recent"` |
| `test_listsession_empty_reports_message` | 无任何保存会话时 `:listsession`；assert 消息行 `no saved sessions`（不开 OutputScreen） |

### 4.3 验收命令（本计划整体）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/
.venv\Scripts\python.exe -m pytest tests/test_set_options.py tests/test_session_persistence.py tests/test_recent_files.py tests/test_architecture.py -q -n auto
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

全部退出码 0。

## 5. 输出

- `:mksession` / `:loadsession` / `:listsession` / `:delsession` / `:recent`
  五命令注册并委托 flows；`:set session_persist=` / `:set mru_size=` 运行时
  副作用（mru_size 即时裁剪）就位；commands.py 豁免三处同步完成。

## 6. 风险与回滚（本计划局部）

- 风险：commands.py 破 800 未登记 → `test_source_files_within_size_threshold` 红
  （3.3 已列同步步骤，且 `test_size_exemption_line_counts_match_rule` 会同时校验
  规则表/守卫映射/实测三方一致 —— 必须一次改齐）；`:listsession` 输出面板与
  `show_output` 复用既有豁免（`OutputScreen` 属 modals，无新 UI 依赖）。
- 回滚：commands.py 还原 + 豁免三处还原即回原状；无数据文件残留。
