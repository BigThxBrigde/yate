# `--file-manager` 启动闪现欢迎页修复 实施计划

> **状态**：待评审批准（规划者不运行测试；验证由执行者按本文命令完成）。
> **worktree / 分支**：`yate-file-manager-welcome-flash` / `feature/fix-file-manager-welcome-flash`（parent `master` 67ec1b13）。
> **唯一规范来源**：Gitee issue IL1416 正文（`https://gitee.com/jermaine/yate/issues/IL1416`），要点已由主代理整理进任务书。
> **本文路径基准**：所有源码引用以本文档所在位置（`.trae/documents/`）为基准，写作 `../../yate/...`；命令基准为仓库根。
> **规则依据**：`../rules/plan-before-execute.md`、`../rules/architecture-boundaries.md`（R1–R15）、`../rules/python-coding-style.md`、`../rules/subagent-workflow.md`、`../rules/doc-conventions.md`。

---

## 1. 任务定性与拆分结论

### 1.1 走方案先行

命中 `plan-before-execute.md` §一 判据 3（多个可行方案需选型）与判据 4（需先调研代码才能确定做法），因此先出方案、批准后执行。

### 1.2 不是"大任务"，不拆子计划

按 `plan-architect-designer.md`「大任务必须拆分」的三条判据逐项核对：

| 判据 | 核对结果 |
|---|---|
| 预计改动 ≥ 3 个文件（测试不计） | 产品代码仅 **1 个**：`../../yate/app.py`；测试 1 个（不计入判据）→ **不命中** |
| 跨 L0–L4 多个层级 / 触碰架构边界 | 仅在 L4 `YateApp.__init__` 对已由 L1 持有的既有公开标志做一次赋值；无新增 import 连线、无新协议、无跨层新机制 → **不命中**（详见 §5） |
| L0 叶子或共享模型多处修改 | `session.py` / `registries.py` / `keymaps` 等**零改动** → **不命中** |

结论：单文件级聚焦修复，落盘为**单一主计划** `file-manager-welcome-flash-plan.md`，不创建 `<task>-plans/` 子目录与 `overview.md`。执行波次仅 1 波（见 §7）。

---

## 2. 调研结论（每条带 `文件:行号`）

### 2.1 CLI：两种 `--file-manager` 形态都没有 positional target

- `../../yate/cli.py:249-256`：`--file-manager` 用 `nargs="?"`、`const="."`，即 bare 形态取 `.`、带 PATH 形态取给定值。
- `../../yate/cli.py:298-314`：`--file-manager` 与 positional PATH、`--diff`、`--hex`、`--diag` 互斥 → 两种形态下 `args.path` 恒为空。
- `../../yate/cli.py:451-460`：`target = Path(args.path).expanduser() if args.path else None` → `target=None`；`fm_dir = Path(args.file_manager).expanduser().resolve()` → bare 形态解析为 cwd。
- `../../yate/cli.py:575-579`：`YateApp(..., target=target, file_manager_dir=fm_dir)`。
- 既有测试已钉住该 CLI 契约：`../../tests/test_app_file_manager.py:252-277`（互斥 + `"."` 默认值）。

**推论**：两种 `--file-manager` 启动都走"无 target → 种子空 buffer"路径，欢迎页触发条件完全相同。

### 2.2 启动种子与欢迎页判定

- `../../yate/app.py:162-170`：`YateApp.__init__` 构造 `Editor(...)`，传入 `target` 但**不传** `file_manager_dir`。
- `../../yate/editor.py:161-216`：`Editor.__init__` 组装顺序中 `210 _build_models`、`214 _open_startup_target(self, target)` —— 种子 buffer 在 `Editor` 构造期同步生成。
- `../../yate/editor_compose.py:266-276`：`_open_startup_target`：`target is None` 时跳过 `open_target`，`275-276 if not ed.session.docs: ed.session.new_buffer()`。
- `../../yate/session.py:410-414`：`EditorSession.new_buffer()` 只追加空文档并激活，**不触碰** `welcome_visible`。
- `../../yate/session.py:277-295`：`EditorSession.__init__` 在 `288-290` 将 `welcome_visible` 初始化为 `True`。
- `../../yate/editor_components/view.py:753-769`：`_welcome_active()` 的五个合取条件——`session.welcome_visible` / `doc.path is None` / `not doc.modified` / `buf.line_count == 1` / `buf.lines[0] == ""`——种子空 buffer 全部满足。
- 全仓 `welcome_visible` 写入点只有 **3 处**：`../../yate/session.py:290`（初始化 True）、`../../yate/flows/document_flows.py:360`（`:enew` / 用户新建 buffer 置 False）、`../../yate/flows/document_flows.py:366`（`:welcome` 置 True）。读取点只有 `../../yate/editor_components/view.py:764`。**欢迎页状态所有权确在 L1 session，无第二来源。**

### 2.3 首帧闪烁的时序根因

- `../../yate/app.py:199-242`：`YateApp.on_mount` → `219 await self.editor.on_mount()` → `233-242` 仅在 `file_manager_dir is not None` 时 `238 bind_file_manager_exit` + `239-242 call_after_refresh(open_fullscreen, dir)`。
- `../../yate/editor.py:370-416`：`Editor.on_mount` 在 `410 refresh_ui()` 后仅对"预打开的二进制 target"再挂一次 `call_after_refresh`（`414-416`），与 file-manager 无关。
- `call_after_refresh` 回调在**首次 refresh/paint 之后**才执行 → 基础屏先绘制一帧（此时 `_welcome_active()` 为 True），随后才 push `FileManagerScreen`。这与 issue 的探针记录一致：`on_mount: screens=['Screen'] welcome_active=True` → `after_refresh: screens=['Screen', 'FileManagerScreen'] welcome_active=True`。
- 既有测试 `../../tests/test_app_file_manager.py:80-93` 只用 `wait_until` 断言最终屏幕类型，**未断言首帧**，故缺陷一直未被捕获。

### 2.4 历史核对

自引入提交 `ea5d1c55` 起即为此形态，非近期回退（issue 已核对）；本方案不改动 `--diff` / `--hex` 的同类 deferred-handoff 时序。

---

## 3. 时序图：缺陷与修复

```mermaid
sequenceDiagram
    participant CLI as cli.py (L4)
    participant App as YateApp (L4)
    participant Ed as Editor (L3)
    participant Ses as EditorSession (L1)
    participant View as EditorView (L2)
    participant Stack as Textual screen stack

    CLI->>App: YateApp(target=None, file_manager_dir=cwd)
    App->>Ed: Editor(...)
    Ed->>Ses: new_buffer() 种子空 buffer
    Ses-->>View: welcome_visible 初始 True
    rect rgb(255, 235, 235)
    Note over App,Ses: 现状：构造期未关闭 welcome 标记
    App->>Stack: compose() + on_mount()
    Stack-->>View: 首帧 render_line → _welcome_active() == True
    Note over Stack: 基础屏先绘制一帧欢迎页（闪烁）
    end
    App->>App: call_after_refresh(open_fullscreen)
    App->>Stack: push FileManagerScreen
    Note over Stack: 后续帧全屏覆盖，但已闪一帧
```

```mermaid
sequenceDiagram
    participant CLI as cli.py (L4)
    participant App as YateApp (L4)
    participant Ed as Editor (L3)
    participant Ses as EditorSession (L1)
    participant View as EditorView (L2)
    participant Stack as Textual screen stack

    CLI->>App: YateApp(target=None, file_manager_dir=cwd)
    App->>Ed: Editor(...)
    Ed->>Ses: new_buffer() 种子空 buffer
    rect rgb(230, 245, 230)
    Note over App,Ses: 新增：构造期按 file_manager_dir 显式置 False
    App->>Ses: welcome_visible = False
    end
    App->>Stack: compose() + on_mount()
    Stack-->>View: 首帧 _welcome_active() == False
    App->>App: call_after_refresh(open_fullscreen) 时序不变
    App->>Stack: push FileManagerScreen
    Note over Stack: 首帧无欢迎页（空白底屏），全屏屏在 refresh 后推入
```

---

## 4. 目标与非目标

### 4.1 目标（对应 issue 验收标准）

1. bare `--file-manager`（解析为 cwd）与 `--file-manager PATH` 两种启动，首帧均**不出现欢迎页哪怕一帧**（底屏为空白编辑器）；全屏文件管理器在 `call_after_refresh` 后推入，推屏时序不变。
2. 普通无参启动（`python -m yate`）欢迎页行为完全不变。
3. `:welcome` / `:enew` 语义不变（仍可开启 / 关闭欢迎页）。
4. `<alt-shift-f>` / `:file-manager` overlay 入口行为不变。
5. 新增 pilot 测试覆盖**无 positional target** 启动形态，断言首帧 welcome 不 active。
6. pyright 零诊断、`pytest -n auto` 全绿、架构测试全绿、覆盖率 ≥75%、冒烟全绿。

### 4.2 非目标 / 边界

- 不改 welcome 功能本身，不新增欢迎页配置或 rc 选项。
- **不改动 `call_after_refresh` 延迟推屏的整体时序**（避免布局竞态），不动 `--diff` / `--hex`。
- 不重构 file-manager 或欢迎页分层；不改 `FileManagerScreen` / `EditorView` 任何代码。
- 不改变 `:welcome` / `:enew` 对 `welcome_visible` 的既有写入语义。
- 不新增 `Protocol` / `TYPE_CHECKING` / `Any` / `# type: ignore`，不引入 EventBus / 字符串事件名。

---

## 5. 架构边界核对（R1–R15）

| 条款 | 本方案影响 | 结论 |
|---|---|---|
| R1 仅 `cli.py` 可 import `app` | 无 import 变化 | 无触碰 |
| R2 禁新 `Protocol` | 无新增 | 无触碰（守卫 #1–#3 不受影响） |
| R3 `editor_components/*` 不 import `editor` / `app` | 不改 `view.py` | 无触碰（守卫 #6） |
| R4 模型层 UI-free | 不改 `session.py` 的 import 面；只在 L4 写一个既有 `bool` 属性 | 无触碰（守卫 #8） |
| R5 内置表单向 | 无变化 | 无触碰（守卫 #10） |
| R6 禁 `TYPE_CHECKING` | 无新增 | 无触碰（守卫 #4） |
| R7 外壳装载内置表 | 装载代码位置不变（插入点在装载之前） | 无触碰（守卫 #11） |
| R8 共享模型用具体对象 | 通过既有具体对象 `self.editor.session` 写既有公开属性，不建窄协议 | 符合 |
| R9 组件 id 归调度层 | 无新 widget / id | 无触碰 |
| R10 一次按键只派发一次 | 无按键路径变化 | 无触碰 |
| R11 UI 耦合冻结 | 无 flows 新 import | 无触碰（守卫 #9） |
| R12 日志统一 tracing | 新增注释为英文、无 `log.*` 调用 | 无触碰（守卫 #14–#18） |
| R13 主题归组件自持 | 无样式写入 | 无触碰（守卫 #19–#20） |
| R14 扩展机件子包化 | 无扩展相关改动 | 无触碰（守卫 #31–#32） |
| R15 滚动条主题一致 | 无可滚动组件变化 | 无触碰（守卫 #37） |

**架构测试**：本方案**不新增、不修改** `../../tests/test_architecture.py` 的任何守卫或豁免集合（无新连线、无新文件、无豁免文件行数变化）。执行者仍须跑该文件确认 49 条全绿。

**代码风格与 800 行阈值**：

| 文件 | 当前 `splitlines()` | 改动后预估 | 结论 |
|---|---|---|---|
| `../../yate/app.py` | 381 | ≈390（+9：2 行代码 + 6 行英文注释 + 1 空行） | < 800，无需豁免 |
| `../../tests/test_app_file_manager.py` | 330 | ≈430（新增 3 个测试） | `tests/` 不在体量守卫面（`architecture-boundaries.md` §三.7） |
| `../../yate/editor.py` | 935（豁免） | **零改动** | 豁免行数表不变 |
| `../../yate/editor_components/view.py` | 932（豁免） | **零改动** | 豁免行数表不变 |
| `../../yate/session.py` | 710 | **零改动** | < 800 |

新增代码全部英文注释、4 空格缩进、行宽 ≤100、不引入 `Optional` / `Union` / 相对导入。

---

## 6. 备选方案与否决理由

```mermaid
flowchart TD
    A["--file-manager 首帧闪欢迎页"] --> B{"在哪个环节消除?"}
    B -->|"取消 call_after_refresh, on_mount 直接 push"| X1["否决: issue 明确禁止改推屏时序; 与 --diff/--hex handoff 竞态同源"]
    B -->|"EditorView._welcome_active 读启动模式标志"| X2["否决: R3 禁止 L2 反向依赖 CLI 概念; 且会让 :welcome 在 file-manager 会话永久失效"]
    B -->|"L0 config/rc 新增 welcome 开关"| X3["否决: welcome 所有权在 L1 session; 制造双源并扩大 rc 语义"]
    B -->|"on_mount 内 call_after_refresh 之前赋值"| Y["可行但次优: 仍依赖 mount 回调顺序"]
    B -->|"构造期显式关闭 L1 标记"| Z["采纳: 早于任何 mount/render, 零时序依赖"]
    Y --> Z
    Z --> W["首帧 welcome 不 active; 推屏时序与 :welcome/:enew 均不变"]
```

| 方案 | 做法 | 裁决 |
|---|---|---|
| **A（采纳）** | 在 `YateApp.__init__` 中、`Editor` 构造完成后，按 `file_manager_dir is not None` 将 `self.editor.session.welcome_visible` 置 `False` | 唯一同时满足"首帧前生效 / 不改推屏时序 / 不动 welcome 功能 / 单文件改动"的路线 |
| B | 删除 `call_after_refresh`，在 `on_mount` 直接 `push_screen(FileManagerScreen)` | **否决**：任务书边界明文禁止改延迟推屏时序；`--diff` / `--hex` 采用同一 handoff 正是为避免基础屏首轮 layout 竞态；改动面扩大到 `app.py` 时序与布局 |
| C | 在 `EditorView._welcome_active()` 里判断"当前为 file-manager 启动" | **否决**：L2 组件需知晓 L4 CLI 概念，违反 R3 与职责单一；且会让 `:welcome` 在该会话永远无法显示（破坏验收 #3）；还需新增跨层标志与守卫 |
| D | 在 `config.py` / yaterc 新增 `welcome.enable` 类开关 | **否决**：welcome 状态所有权在 L1 `EditorSession`（`session.py:288-290`），新增 L0 开关制造双源；`config.py` 属 R4 UI-free 面，扩大 rc 语义超出边界 |
| E | 在 `YateApp.on_mount` 内、`call_after_refresh` 之前赋值 | **可行但次优**：也能赶上首帧（首 paint 在 `on_mount` 之后），但依赖 mount 回调顺序；构造期赋值更早且无时序依赖，故作为 A 的实现位置优化而非独立路线 |
| F | 在 `call_after_refresh` 回调里先隐藏、推屏后再恢复 `welcome_visible=True` | **否决**：退出全屏后种子空 buffer 仍会显示欢迎页，与"file-manager 会话不闪欢迎"意图不符；且增加回调耦合，无验收收益（全屏 `q` 直接退出 app，见 `../../tests/test_app_file_manager.py:190-214`） |

---

## 7. 推荐方案详细设计（代码级）

### 7.1 唯一产品改动：`../../yate/app.py`

**插入点**：`YateApp.__init__` 中 `self.editor = Editor(...)` 调用结束之后（当前 `162-170` 行的 `)` 之后）、内置表装载注释（当前 `171` 行）之前。

**现状（`../../yate/app.py:162-174`）**：

```python
        self.editor = Editor(
            self,
            self.config,
            target=target,
            keymap=keymap,
            readonly=readonly,
            ext_files=ext_files,
            ext_dirs=ext_dirs,
        )
        # The built-in tables are loaded by the shell (R7): the table modules
        # import the editor, so the editor must never import them back.
        populate(self.editor.actions, self.editor)
```

**改为**：

```python
        self.editor = Editor(
            self,
            self.config,
            target=target,
            keymap=keymap,
            readonly=readonly,
            ext_files=ext_files,
            ext_dirs=ext_dirs,
        )
        # --file-manager suppresses the one-time welcome page from the very
        # first frame: the base screen would otherwise paint welcome before
        # call_after_refresh pushes the fullscreen file manager.  The flag is
        # owned by L1 EditorSession; setting it here (before mount/render)
        # keeps :welcome / :enew semantics intact for the rest of the session.
        if file_manager_dir is not None:
            self.editor.session.welcome_visible = False
        # The built-in tables are loaded by the shell (R7): the table modules
        # import the editor, so the editor must never import them back.
        populate(self.editor.actions, self.editor)
```

**数据流**：`CLI --file-manager` → `fm_dir: Path`（`cli.py:456-460`）→ `YateApp.__init__(file_manager_dir=...)` → `self.editor.session.welcome_visible = False` → `EditorView._welcome_active()`（`view.py:764`）在首帧返回 `False`。

**不新增依赖边**：`app.py` 已 import `Editor`（`app.py:27`），`Editor.session` 为其既有公开属性（`editor.py:115`）；`welcome_visible` 为 `EditorSession` 既有公开实例属性（`session.py:290`）。零新增 import、零新协议。

**为何构造期而非 `on_mount`**：`Editor.__init__` 已在 `editor.py:214` 完成种子 buffer；构造期赋值发生在 `run_test()` / `run()` 的任何 mount、compose、refresh 之前，是"首帧前"的强保证，不受 mount 回调优先级影响。

### 7.2 测试改动：`../../tests/test_app_file_manager.py`

新增 3 个用例（详见 §9），沿用该文件已有的 `pytest` / `asyncio.run` / `wait_until` 模式与 `# pyright: reportPrivateUsage=false`（文件头 `8-9` 行）。

### 7.3 明确不改的文件

`../../yate/session.py`、`../../yate/editor.py`、`../../yate/editor_compose.py`、`../../yate/editor_components/view.py`、`../../yate/flows/document_flows.py`、`../../yate/cli.py`、`../../yate/app.py` 的 `on_mount`、`../../tests/test_architecture.py`、全部 `.tcss` 资源。

---

## 8. 分步实施

### Step 1 — 产品代码：构造期关闭 welcome 标记

- **输入**：本文 §2 调研结论、§7.1 代码片段。
- **改动文件清单**：`../../yate/app.py`（唯一）。
- **输出**：`YateApp.__init__` 新增 1 个 `if` 分支（2 行可执行代码 + 英文注释）；`file_manager_dir is None` 时行为逐字不变。
- **验收命令**（执行者在仓库根运行）：

```powershell
.venv\Scripts\python.exe -m pyright yate/app.py
.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1
```

- **通过判定**：pyright 0 诊断；`test_app_file_manager.py` 既有 14 个用例全绿（本步尚无新用例）。

### Step 2 — 测试：首帧可观测性与语义回归

- **输入**：§9 的全部用例定义。
- **改动文件清单**：`../../tests/test_app_file_manager.py`（唯一）。
- **输出**：新增 3 个用例 + 1 个模块级 `ProbeApp` 探针类；既有 CLI / overlay / 全屏用例不动。
- **验收命令**：

```powershell
.venv\Scripts\python.exe -m pyright tests/test_app_file_manager.py
.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1 -k "welcome or cli_file_manager"
.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n auto
```

- **通过判定**：pyright 0 诊断；`-k` 过滤命中的新用例与 CLI 用例全绿；整文件并行口径全绿。若并行下单条 timing 失败，按 `python-coding-style.md` §4.7 用 `-n 1` 复核并修用例，不得记为"偶发"。

### Step 3 — 全量门禁与文档回填

- **输入**：Step 1 + Step 2 的落盘改动。
- **改动文件清单**：无产品/测试源码改动；仅按实际结果回填本计划文档的"实施状态/实测数字"段落（由主代理执行）。
- **输出**：六项门禁实测结果 + 计划文档回填。
- **验收命令**（统一并行口径，与 CI 一致）：

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
```

- **通过判定**：pyright exit 0；pytest exit 0；架构测试 49 passed exit 0；覆盖率 ≥75%（本仓库实测基线 ≈93%）；冒烟全绿。

---

## 9. 详细测试用例与验证方案

### 9.1 用例一：`test_file_manager_startup_no_positional_target_has_no_welcome_first_frame`

**验证点**：验收 #1 + #5——bare 与带 PATH 两种形态、无 positional target、首帧 welcome 不 active。

- **前置条件 / fixture**：
  - `tmp_path: Path`（pytest 内建）；创建 `(tmp_path / "fm").mkdir()` 作为带 PATH 形态的目标目录。
  - 模块级探针类：

    ```python
    class ProbeApp(YateApp):
        """Capture the last pre-first-paint state for the startup probe."""

        first_frame_welcome: bool | None = None
        first_frame_screens: list[str] | None = None

        @override
        async def on_mount(self) -> None:
            await super().on_mount()
            view = self.editor.panes.active_view
            self.first_frame_welcome = bool(view is not None and view._welcome_active())
            self.first_frame_screens = [s.__class__.__name__ for s in self.screen_stack]
    ```

  - 探针依据：`super().on_mount()` 只调度 `call_after_refresh`，不执行它；首次 paint 在 `on_mount` 返回之后发生，故此刻 `screen_stack` 仍只有基础屏，`_welcome_active()` 正是首帧将渲染的值（与 issue 探针同一观测点）。
  - 参数化：`@pytest.mark.parametrize("form", ["bare", "with-path"])`；`fm_dir = Path.cwd()`（bare，对应 CLI `const="."`）或 `tmp_path / "fm"`（with-path）。两例均**不传 `target`**。
- **操作步骤（arrange / act）**：
  1. `app = ProbeApp(file_manager_dir=fm_dir)`（无 `target`）。
  2. `async with app.run_test(size=(120, 36)) as pilot:` 进入运行态。
  3. 直接读取 `app.first_frame_screens` / `app.first_frame_welcome`（无需 `pilot.pause`，`run_test` 进入时 `on_mount` 已完成）。
  4. `assert await wait_until(pilot, lambda: isinstance(app.screen, FileManagerScreen))`；再次断言标志仍为 `False`。
- **断言（具体值）**：
  - `app.first_frame_screens == ["Screen"]`（探针时全屏尚未 push）。
  - `app.first_frame_welcome is False`（首帧 welcome 不 active）。
  - `wait_until(...)` 返回 `True`，且 `app.screen` 为 `FileManagerScreen` 且 `has_class("fullscreen")`。
  - `app.editor.session.welcome_visible is False`（推屏后未被任何路径改回）。
- **验证方案**：
  - 目标：证明两种启动形态的首帧均无欢迎页（行为契约，不钉死赋值发生在 `__init__` 还是 `on_mount`），同时证明 `call_after_refresh` 时序未被改动（探针时栈内仍只有 `Screen`）。
  - 命令：`.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1 -k "no_positional_target"`；再跑 `-n auto` 与 `-n 1` 各一次比对。
  - 通过判定：2 个参数化用例均通过；`-n auto` 与 `-n 1` 结果一致；无 `WaitForScreenTimeout`。
  - 手工补充（UI 可观测性，仅当执行者需要肉眼确认）：在终端运行 `python -m yate --file-manager` 与 `python -m yate --file-manager <dir>`，观察进入全屏文件管理器前不出现 VS Code 风格欢迎页。

### 9.2 用例二：`test_normal_startup_keeps_welcome_active`

**验证点**：验收 #2——普通无参启动 welcome 行为不变（防止本修复误伤默认路径）。

- **前置条件 / fixture**：无（`YateApp()` 无参构造；种子为空 buffer）。
- **操作步骤**：
  1. `app = YateApp()`；同步断言 `app.editor.session.welcome_visible is True`。
  2. `async with app.run_test(size=(120, 36)) as pilot:`。
  3. `await pilot.pause()`；`view = app.editor.panes.active_view`。
  4. 读取 `view._welcome_active()`。
- **断言（具体值）**：
  - `app.editor.session.welcome_visible is True`。
  - `view is not None`。
  - `view._welcome_active() is True`。
  - `len(app.screen_stack) == 1`（未被误推全屏文件管理器）。
- **验证方案**：
  - 目标：证明 `file_manager_dir is None` 分支零行为变化。
  - 命令：`.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1 -k "normal_startup_keeps_welcome"`。
  - 通过判定：用例通过；配合 `../../tests/test_app_render.py::test_welcome_rows_cached_per_theme_and_keymap`（既有欢迎页渲染测试）回归全绿。

### 9.3 用例三：`test_file_manager_startup_welcome_verbs_still_work`

**验证点**：验收 #3——构造期关闭 welcome 后，`:welcome` / `:enew` 仍可分别开启/关闭欢迎页。

- **前置条件 / fixture**：`tmp_path: Path`；`app = YateApp(file_manager_dir=tmp_path)`（无 `target`）。
- **操作步骤（在 `run_test` 内进行，避免未挂载时的 `_refresh_ui` 噪声）**：
  1. `async with app.run_test(size=(120, 36)) as pilot:`；`await pilot.pause()`。
  2. 断言初值 `app.editor.session.welcome_visible is False`。
  3. `app.editor.document_flows.show_welcome()`（`:welcome` 语义）；`await pilot.pause()`；读取 `view._welcome_active()`。
  4. `app.editor.document_flows.new_buffer()`（`:enew` 语义）；`await pilot.pause()`；读取 `view._welcome_active()`。
- **断言（具体值）**：
  - 步骤 2：`welcome_visible is False`。
  - 步骤 3：`welcome_visible is True` 且 `view._welcome_active() is True`（种子/当前 buffer 为空且未改）。
  - 步骤 4：`welcome_visible is False` 且 `view._welcome_active() is False`（新 buffer 仍满足其他四个条件，故该断言对标志位有判别力）。
- **验证方案**：
  - 目标：证明修复未改变 L1 标志的读写契约，`:welcome` / `:enew` 语义完整。
  - 命令：`.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1 -k "welcome_verbs"`，并回归 `../../tests/test_welcome.py` 与 `../../tests/test_app_render.py`。
  - 通过判定：用例通过；`test_welcome.py`（6 条）与 `test_app_render.py` 全绿。

### 9.4 既有测试回归（无需新增，执行者必须跑）

| 用例 | 守卫的验收点 |
|---|---|
| `../../tests/test_app_file_manager.py:30-46` `test_alt_shift_f_opens_overlay_and_esc_restores` | #4 overlay 入口不变 |
| `../../tests/test_app_file_manager.py:49-64` `test_command_file_manager_opens_overlay` | #4 `:file-manager` 入口不变 |
| `../../tests/test_app_file_manager.py:80-93` `test_fullscreen_startup_pushes_file_manager_screen` | 最终仍推屏（本修复不得破坏） |
| `../../tests/test_app_file_manager.py:252-277` CLI 互斥/默认用例 | #1 两种形态契约 |
| `../../tests/test_app_file_manager.py:280-300` `test_fullscreen_startup_rejects_non_directory` | 非目录路径错误提示不变（见 §10 风险 2） |

### 9.5 验证方案汇总

| 验证目标 | 可执行命令 | 通过判定 |
|---|---|---|
| 新用例（首帧 / 普通启动 / 动词语义） | `.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1 -k "welcome"` | 命中 4 条（含 2 参数化）+ 动词用例全绿，exit 0 |
| 文件级并行回归 | `.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n auto` | exit 0，与 `-n 1` 一致 |
| 类型检查 | `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` | 0 诊断，exit 0 |
| 全量测试 | `.venv\Scripts\python.exe -m pytest tests/ -q -n auto` | exit 0 |
| 架构守护 | `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` | 49 passed，exit 0（本方案未改守卫） |
| 覆盖率 | `.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto` | ≥75%，exit 0 |
| 冒烟 | `.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4` | 全绿，exit 0 |

---

## 10. 风险清单与回滚路径

| # | 风险 | 影响 | 缓解 / 处置 |
|---|---|---|---|
| 1 | 构造期关闭标志后，若将来出现"全屏被非 `q` 方式关闭且仍停在空 buffer"的路径，底屏将不显示欢迎页 | 行为差异，但当前全屏 `q` 直接退出 app（`../../tests/test_app_file_manager.py:190-214`），打开文件则 doc.path 非空（`../../tests/test_app_file_manager.py:96-135`），实际不可见 | 记录为已知设计取舍；若产品要求恢复，另案评估，不得在本案 `call_after_refresh` 回调里直接改回（会使首帧回归） |
| 2 | `--file-manager <file>`（非目录）也会抑制欢迎页，但无全屏推出 | 错误提示路径（`../../tests/test_app_file_manager.py:280-300`）仍显示空 buffer 且无欢迎页 | 与 issue"仅处理 `--file-manager` 启动模式的欢迎页抑制"一致；既有错误提示测试钉住核心行为。若需保留欢迎页，改为 `file_manager_dir.is_dir()` 门控（**备选，不采纳**：重复 `open_fullscreen` 的校验、构造期多做一次 stat，且让非法 PATH 的 `--file-manager` 仍闪欢迎） |
| 3 | pilot 探针在并行负载下时机漂移，误报首帧状态 | 测试 flake | 采用"构造期同步断言 + `on_mount` 捕获"双保险；`-n auto` 与 `-n 1` 双口径复核；按 `python-coding-style.md` §4.7 修用例而非放宽断言 |
| 4 | 未来有人在 `session.py` 初始化之后新增写回 `welcome_visible=True` 的启动路径 | 首帧重新闪欢迎 | 用例一在推屏后再次断言标志为 `False`，可捕获该回归 |
| 5 | 插桩 `on_mount` 的 `ProbeApp` 子类与 `@override` 使用 | pyright strict 诊断 | 测试文件沿用已有 `# pyright: reportPrivateUsage=false`，并从 `typing` 导入 `override`（与 `app.py:16` 同款）；pyright 零诊断为准 |
| 6 | 首帧是"无欢迎页的空白底屏"而非"全屏文件管理器"：`call_after_refresh` 在下一次 refresh 后才 push 全屏屏 | 与 issue「首个可见帧即全屏文件管理器」的字面措辞有差异；用户报告的欢迎页闪烁已消除 | 按非目标保持推屏时序不变；验收措辞在 §4.1 #1 精确为「首帧不出现欢迎页，全屏屏在 refresh 后推入」。若产品要求字面首帧即全屏，须另案改 handoff 时序并回归 `--diff` / `--hex`，本案不扩大范围 |
| 7 | 测试若断言"构造期标志为 False"会把行为契约耦合到方案 A 的实现位置（等价的 `on_mount` 赋值方案 E 会被误判回归） | 测试可维护性；不改变运行时行为 | 首帧用例只保留行为化断言（`first_frame_welcome is False` + 推屏后标志仍为 `False`），不断言赋值发生的具体时机；`__init__` 赋值仍由 §7.1 与评审记录说明为本案选定实现 |

**回滚路径**：

1. 代码回滚：删除 `../../yate/app.py` 中新增的 9 行（1 个 `if` 分支及其英文注释 + 空行）；无 schema、无数据迁移、无配置兼容负担。
2. 测试回滚：删除 `../../tests/test_app_file_manager.py` 中新增的 3 个用例与 `ProbeApp` 类。
3. 版本控制回滚：`git revert <本案提交>` 即可；不影响 `--diff` / `--hex` / 欢迎页其它功能。
4. 若回滚后发现首帧闪烁复现，属预期（缺陷恢复），须重新走方案流程，不得直接改 `call_after_refresh` 时序。

---

## 11. 实施状态回填（主代理 2026-12-07 实测）

- 实施提交：`9f6b6a4e`（方案）、`f4c6550b`（产品修复）、`8e4ff1c8`（测试）、`d69e994e`（评审记录）
- 评审结论：`code-review-expert` APPROVE，0 blocker / 0 major / 2 minor（措辞精确性 + 测试实现耦合，登记待办不阻塞）
- pyright 诊断数：0（`.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/`，exit 0）
- pytest 结果：`4296 passed, 10 skipped`（`pytest tests/ -q -n auto`，exit 0）
- 架构测试：`49 passed`（`pytest tests/test_architecture.py -q`，exit 0）
- 覆盖率：92.85%（`pytest tests/ --cov=yate --cov-branch -n 1`，exit 0；≥75%）
- 冒烟：`129/129 scenarios, 1579/1579 checks (100%)`（`python -m tools.smoke_test run --jobs 4`，exit 0）
- 行为前后实测对照（主代理临时 pilot 探针，验证后已删除）：
  - 修复前：`--file-manager` bare 与带 PATH 两种形态构造期 `welcome_visible=True`，`on_mount` 首帧 `welcome_active=True`；普通启动同为 `True`。
  - 修复后：两种 `--file-manager` 形态构造期与首帧均 `welcome_visible=False` / `welcome_active=False`，`screen_stack=['Screen']`（推屏时序未变）；普通启动仍 `True`。
- 偏离计划的实测依据：
  1. 并行覆盖率命令 `pytest tests/ --cov=yate --cov-branch -n auto` 测试全部跑完至 100% 但 exit 1，原因为本机 safe-delete 钩子拦截 pytest 收尾删除 11 个 `.coverage.*` 临时文件（项目已记载的环境伪影，非测试失败）；残留收敛为单个 `.coverage` 后按 `python-coding-style.md` §4.7 用 `-n 1` 权威复核，得 92.85% / exit 0。
  2. 评审 minor #1：计划 §4.1 #1「首个可见帧即全屏文件管理器」措辞严格来说应为「首帧不出现欢迎页（底屏为空白编辑器），全屏屏在 `call_after_refresh` 后推入」；本次修复按非目标保持推屏时序不变，消除的是用户报告的欢迎页闪烁。登记为文档措辞待办，不在本案扩大范围。
  3. 评审 minor #2：首帧用例中的构造期同步断言 `welcome_visible is False` 耦合方案 A 的实现位置（等价的 `on_mount` 方案会被误判）；行为断言 `first_frame_welcome is False` 已覆盖首帧语义。登记为测试可维护性待办。

## 12. pr-review 后续修复（2026-12-08，无人值守）

pr-review（`.trae/reviews/2026-12-07-pr-review-file-manager-welcome-flash.md`，Overall APPROVE）提出的两条 minor 已在本轮闭合：

1. **测试实现耦合**：删除首帧用例的构造期同步断言（原 `tests/test_app_file_manager.py:358`），保留 `first_frame_welcome is False`（行为契约）与推屏后 `welcome_visible is False`（回归捕获）两条断言；§9.1 的操作步骤、断言清单与验证目标同步更新，§10 风险 7 登记该口径。
2. **验收措辞**：§3 时序图注记与 §4.1 #1 改为「首帧不出现欢迎页（空白底屏），全屏屏在 `call_after_refresh` 后推入」；§10 风险 6 补登该行为差异与另案边界。

本轮仅改 `tests/test_app_file_manager.py`（删 1 行）与本文档；产品源码 `yate/app.py` 零改动，架构守卫不变。

**验证结果（2026-12-08 主代理实测）**：
- `.venv\Scripts\python.exe -m pyright tests/test_app_file_manager.py` → 0 errors / exit 0。
- `.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1` → 18 passed / exit 0；`-q -n auto` → 18 passed / exit 0（双口径一致，无 timing flake）。
- 负向演练（临时把 `app.py:176-177` 改为 `if False: welcome_visible = True`）：`-k "no_positional_target"` 两条参数化用例均因 `first_frame_welcome is True` 判红（exit 1），证明删除构造期断言后首帧行为断言仍有判别力；随后已还原，`git diff -- yate/app.py` 为空，还原后该 `-k` 用例 exit 0。
- §11 的两条 minor 待办状态改为已闭合（见本节）。
- 全量门禁（主代理 2026-12-08 亲自跑，统一并行口径）：pyright `0 errors` / exit 0；`pytest tests/ -q -n auto` 全绿（10 skipped）/ exit 0；架构 `49 passed` / exit 0；覆盖率 `pytest --cov=yate --cov-branch -n 1` 92.87% / exit 0；冒烟 `129/129 scenarios, 1579/1579 checks` / exit 0。
- 本轮提交：`3ff6637c`（测试修复）、`70e9a5e4`（方案回填）；均未推送。
