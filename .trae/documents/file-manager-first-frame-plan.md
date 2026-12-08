# file-manager-first-frame 实施方案（IL1416 后续：首个可见帧即全屏文件管理器）

> 状态：待批准。独占写入面：本文档。规划者不运行测试（只读探针已用 `.venv\Scripts\python.exe` 完成源码取证，未改任何源码/测试）。
> 前序：`.trae/documents/file-manager-welcome-flash-plan.md`（上一轮：构造期清 welcome 标记，已闭环 APPROVE）。

---

## 1. 需求与范围界定

### 1.1 用户反馈（2026-12-08，优先级最高）

`python -m yate --file-manager` 现状仍有闪动：不再闪欢迎页（上一轮已修），但**首个可见帧是空白底屏，第二帧才切到全屏 FileManagerScreen——切换本身仍可见**。用户要求：**彻底不闪，首个可见帧即全屏文件管理器**。

- 用户是 issue IL1416 作者；本反馈**推翻**原 issue 非目标「不改动 `call_after_refresh` 延迟推屏的整体时序」（原方案文档 §4.2，`file-manager-welcome-flash-plan.md:131`）。
- `--diff` / `--hex` 的同类 deferred-handoff 时序用户**未要求改**，本方案**保持不动**。

### 1.2 判据核对（plan-before-execute §一）

多可行方案（A/B/C 三条路线需调研裁决）+ 需先调研 Textual 源码 → 必须方案先行。
**大任务拆分判定**：预计产品改动 **1 个文件**（`yate/app.py`；测试文件不计入判据）、单层（仅 L4 外壳）、不触碰 L0/共享模型 → **非大任务**，单方案文档，不拆子计划、不设波次。

---

## 2. 调研取证（每条带 文件:行号）

### 2.1 yate 侧现状

| # | 事实 | 证据 |
|---|---|---|
| F1 | 闪动来源：`on_mount` 用 `call_after_refresh` 推屏，回调在**首次 paint 之后**执行 → 首帧渲染空白底屏（welcome 已被构造期标记关闭），第二帧才是 FM | `yate/app.py:244-249`；`file_manager_flows.py:100-130` |
| F2 | `call_after_refresh` 语义：post `InvokeLater` 消息，「run after all messages are processed **and the screen has been refreshed**」 | textual `message_pump.py:451-467`（463-464 注释原文） |
| F3 | `Editor._mounted` 在 `Editor.on_mount` 置 `True`；该 `on_mount` 由 `YateApp.on_mount` **显式调用**（`app.py:226 await self.editor.on_mount()`），不是 Textual 自动派发 | `yate/editor.py:370-372, 446-449`；`yate/app.py:226` |
| F4 | `open_fullscreen` 守卫 `if not self._mounted(): return`（`_mounted = lambda: ed.mounted`，`editor_compose.py:414`）→ 只要直推发生在 `app.py:226` **之后**，守卫为真 | `yate/flows/file_manager_flows.py:107`；`editor_compose.py:414` |
| F5 | 退出动词绑定 `bind_file_manager_exit(self.exit)` 在推屏前完成（保持不动） | `yate/app.py:245`；`yate/editor.py:220-222` |
| F6 | 非目录错误路径：`open_fullscreen` 校验 `exists()` / `is_dir()`（OSError 归 False），失败走 `_message`（error 级）后**不推屏**；`_message` → `PromptBar._show_message`（commandline.py:401-416）只写 widget 内部状态与 `display` reactive，**挂载期调用安全**（Textual reactive 挂载前赋值合法，渲染延后） | `file_manager_flows.py:109-121`；`yate/editor_components/commandline.py:401-416` |
| F7 | 构造期 welcome 标记（上一轮产物）仍需保留：FM pop 后底屏不再闪欢迎、`:welcome`/`:enew` 语义不变 | `yate/app.py:171-177` |
| F8 | 既有探针测试：`ProbeApp.on_mount` 末尾捕获 `first_frame_screens` / `first_frame_welcome`；现状断言 `["Screen"]` | `tests/test_app_file_manager.py:31-42, 348-369`（断言在 359） |
| F9 | 行数现状：`yate/app.py` 388 行、`yate/flows/file_manager_flows.py` 254 行（`splitlines()` 口径实测，见 §9） | 实测 |

### 2.2 Textual 8.2.8 启动时序取证（`.venv/Lib/site-packages/textual/app.py`）

| # | 事实 | 证据（textual/app.py） |
|---|---|---|
| T1 | 整个启动序列（Compose → Mount/on_mount → ready）包在 `with self.batch_update():` 里，**期间 suspend 一切 repaint**（docstring："suspend all repaints until the end of the batch"）；首次 paint 只发生在 batch 结束、进入 `_process_messages_loop` 之后 | `3420-3458`（batch 在 3429）；`batch_update/_begin_batch/_end_batch` 在 `1061-1078`；首帧循环 `3460-3461` |
| T2 | 时序细节：`Compose` 派发（3432 → `_on_compose` 3544-3554 挂载默认屏+外壳 widgets）→ `Resize`（3433）→ `default_screen = self.screen`（3436）→ `stylesheet.apply(self)`（3437）→ **`await self._dispatch_message(events.Mount())`（3438，App.on_mount 在此执行）** → `_mounted_event.set()`（3441-3442）→ animator start（3449）→ `_ready()`（3457，3452-3541 仅日志/截图钩子） | `3429-3458` |
| T3 | **Textual 明确预期「on_mount 期间推屏」**：Mount 派发后若栈顶已不是默认屏，会显式 `stylesheet.apply(default_screen)`（为后续 pop 回底屏补样式） | `3446-3447` |
| T4 | `push_screen` **同步**完成：screen append 进栈（2954）、`_load_screen_css`（2952）、`screen_change_signal.publish`（2957）；screen 自身 compose/Mount 经其消息泵异步完成，但任何 paint 都渲染**栈顶屏**——而 repaint 在 T1 的 batch 内被挂起，故 on_mount 里推的屏必然先于首帧成为栈顶 | `2895-2967`（append 2954） |
| T5 | `_get_screen` 对未运行 screen 走 `self._register(self, _screen)`（注册 widget 树、`_start_messages` 启泵）+ `call_next(AwaitMount)` | `2797-2820`；`_register` 递归注册与 `_start_messages` 在 `3621-3672` |
| T6 | `App.SCREENS` 只是「名字 → screen/工厂」的**惰性注册表**（`_installed_screens`，`__init__` 751-752），**不是安装期挂点**；只有 `push_screen("name")` 时才实例化 | `393-394, 751-752` |
| T7 | `get_default_screen()`（1380-1391）是首屏替换挂点，但替换的是**栈底默认屏**；`MODES`/`switch_mode`（361-390, 2630-2675）按模式建独立屏栈——两者都会让「栈底=FM」从而 pop 后栈空 | `1380-1391, 361-390, 2630-2675` |

### 2.3 结论

**方向 A（on_mount 内去掉 `call_after_refresh`、直接 `open_fullscreen`）可行且充分**：T1 证明 on_mount 期间 repaint 全程挂起、T2 证明 `Editor.on_mount` 先于推屏点完成（F3/F4 守卫为真）、T3 证明 pop 回底屏有官方样式兜底、T4 证明推屏同步入栈。首帧即 FM，无需触碰 flows/screen/editor。

---

## 3. 时序图：改动前后首帧对比

```mermaid
sequenceDiagram
    participant App as YateApp.on_mount (L4)
    participant Ed as Editor (L3)
    participant Fl as FileManagerFlows (L3)
    participant Tx as Textual batch_update
    participant Scr as Terminal paint

    Note over Tx,Scr: 现状（闪空白底屏）
    Tx->>App: Mount 派发（repaint 挂起）
    App->>Ed: await editor.on_mount()（_mounted=True）
    App->>App: bind_file_manager_exit
    App->>App: call_after_refresh(open_fullscreen) — 仅排队
    App->>Scr: batch 结束 → 【首帧 paint：空白底屏】
    App->>Fl: InvokeLater 执行 open_fullscreen
    Fl->>Tx: push FileManagerScreen
    Scr->>Scr: 【第二帧 paint：全屏 FM】← 切换可见 = 闪动
```

```mermaid
sequenceDiagram
    participant App as YateApp.on_mount (L4)
    participant Ed as Editor (L3)
    participant Fl as FileManagerFlows (L3)
    participant Tx as Textual batch_update
    participant Scr as Terminal paint

    Note over Tx,Scr: 改动后（首帧即 FM）
    Tx->>App: Mount 派发（repaint 挂起）
    App->>Ed: await editor.on_mount()（_mounted=True）
    App->>App: bind_file_manager_exit
    App->>Fl: 直接调用 open_fullscreen(dir)（校验+push 同步入栈）
    Fl->>Tx: push FileManagerScreen（栈顶已是 FM）
    Tx->>Scr: batch 结束 → 【首帧 paint：全屏 FileManagerScreen】
    Note over Scr: 无中间帧；pop 回底屏样式由 textual/app.py:3446-3447 兜底
```

---

## 4. 目标与非目标

### 4.1 目标

1. `--file-manager`（bare=）/ `--file-manager <dir>` 启动：**首个可见帧即全屏 FileManagerScreen**，无空白底屏中间帧（用户 2026-12-08 验收标准）。
2. `--file-manager <file>`（非目录）/ 不存在路径：错误提示行为不变（error 级消息、不推屏），错误显示在底屏消息行。
3. 打开文件 / 进入目录 / `q` 退出等全屏交互路径零回归（pop 回底屏首渲染正常、exit 动词不变）。
4. 普通启动、`<alt-shift-f>` / `:file-manager` overlay、`:welcome` / `:enew` 语义零回归。
5. `--diff` / `--hex` 的 `call_after_refresh` handoff 时序**保持不动**。
6. 门禁：pyright 0 诊断、pytest 全绿、架构守卫 49 passed、覆盖率 ≥75%、冒烟全绿。

### 4.2 非目标 / 边界

- 不改 `FileManagerScreen`、`FileManagerFlows`、`Editor`、`EditorSession`、welcome 功能本身。
- 不新增 rc 选项、Protocol、TYPE_CHECKING、Any、`# type: ignore`、EventBus、字符串事件名。
- 不改 `--diff` / `--hex` / pending-hex（`editor.py:414-416`）的延迟 handoff。
- 原 issue 非目标「不改 `call_after_refresh` 推屏时序」**由用户指令显式推翻**，仅限 `--file-manager` 路径。

---

## 5. 架构边界核对（R1-R15）

改动仅落在 L4 `yate/app.py` 的 `on_mount` 方法体内部：

- 无 import 变化（`Editor` / flows 均为既有依赖边 `APP --> ED` / `APP --> FLOWS`，架构图既有实线）。
- `open_fullscreen` 调用从「`call_after_refresh` 回调」变为「on_mount 内直调」，调用方仍是 L4 外壳 → 方向合法。
- 不触碰 R1-R15 任一禁线；无新增 `editor_components` 导入（R11 免登记）；无 `self.app` / `app.log`（R12）；无样式直改（T2 不涉 `editor.py`）。
- 守卫面：`tests/test_architecture.py` 49 用例全部照旧通过（本方案不新增/不修改守卫——无边界条款变更）。
- 能力注入条款（§四 表：L3 需要外壳能力）：不变——flows 仍经 `ed.app.push_screen` 注入动词，`_mounted` 守卫照旧生效（F4）。

---

## 6. 备选方案与否决理由

| 方案 | 做法 | 裁决 |
|---|---|---|
| **A（采纳）** | `YateApp.on_mount` 中 `--file-manager` 分支去掉 `call_after_refresh`，`bind_file_manager_exit` 后**直接调** `self.editor.file_manager_flows.open_fullscreen(self._file_manager_dir)`（仍在 `await self.editor.on_mount()` 之后，F3/F4 守卫为真） | T1-T4 取证支撑：batch 内 repaint 挂起 → 推屏先于首帧；单文件、零新增依赖边；与 F1 闪动根因一一对应 |
| **B（否决）** | 实例级覆盖 `App.SCREENS` / 覆盖 `get_default_screen()` 把 FM 设为默认屏 | T6：`SCREENS` 只是惰性名字注册表，非安装期挂点，仍需 `push_screen("name")` 才实例化——并不消除 `call_after_refresh`，还得引入按名查找；T7：若走 `get_default_screen` 真替换栈底，则打开文件 pop 后**屏栈为空**（ScreenStackError），且非目录错误路径无底屏可显示错误。破坏 F6/目标 2/3 |
| **C（否决）** | `MODES` 多屏栈机制（如 `"fm"` 模式，base screen = FM） | T7：独立屏栈 + `switch_mode` 改变全局导航语义（`has_modal_screen` 按 `_default` 栈判断、`screen_stack` 语义分裂），改动面远超需求；同一 pop 空栈问题。过度设计 |
| **D（否决）** | 保留 `call_after_refresh`，用 `App.delay_update()`（textual/app.py:1080-1084，"mask a brief transition"）掩盖首帧 | 只**延迟**首个可见帧 0.05s，到期后仍是先画空白底屏——掩盖不修复，且引入人为延迟（用户明确要求首帧即 FM） |
| E（否决，备选里供对照） | 保持 on_mount 直推，但把推屏挪到 `editor.on_mount` **之前** | `_mounted()` 守卫为假（F3/F4）→ 静默不推屏，功能回归。顺序约束（先 `await editor.on_mount()` 再推）写进实施步骤 |

---

## 7. 分步实施（每步：输入 / 改动文件 / 输出 / 验收命令）

### Step 1：`yate/app.py` — `--file-manager` 分支去掉延迟推屏

- **输入**：现状 `yate/app.py:240-249`：

  ```python
        # CLI --file-manager request: bind the fullscreen exit verb before
        # the screen is pushed, then open the file manager fullscreen after
        # the base screen has laid out (same deferred-handoff shape as
        # --diff/--hex above).
        if self._file_manager_dir is not None:
            self.editor.bind_file_manager_exit(self.exit)
            self.call_after_refresh(
                self.editor.file_manager_flows.open_fullscreen,
                self._file_manager_dir,
            )
  ```

- **改动文件**：`yate/app.py`（唯一产品文件）。
- **输出**（替换为）：

  ```python
        # CLI --file-manager request: bind the fullscreen exit verb before
        # the screen is pushed, then open the file manager fullscreen right
        # here.  on_mount runs inside Textual's startup batch_update
        # (textual/app.py _process_messages) which suspends every repaint,
        # so a screen pushed here is already on the stack top before the
        # first paint: the first visible frame is the fullscreen file
        # manager (IL1416 follow-up).  No call_after_refresh handoff here
        # (unlike --diff/--hex): deferring would paint the empty base
        # screen first -- the flash this removes.
        if self._file_manager_dir is not None:
            self.editor.bind_file_manager_exit(self.exit)
            self.editor.file_manager_flows.open_fullscreen(self._file_manager_dir)
  ```

- **不变式（硬性顺序）**：直推必须位于 `await self.editor.on_mount()`（当前 226 行）之后、`bind_file_manager_exit` 之后；`--diff`（227-233）与 `--hex`（236-239）分支一字不动。
- **同步更新** `yate/app.py:171-177` 构造期注释（旧注释引用 "call_after_refresh pushes the fullscreen file manager"，时序已改）：改述为「fullscreen FM screen is the first visible frame; the flag governs what the base screen shows after the FM pops and keeps :welcome / :enew semantics intact」。代码行为（`welcome_visible = False`）不变。
- **注释纪律**：新注释全 ASCII（守卫 #34 `test_comments_and_docstrings_stay_ascii`），日志零改动（R12 本就无新日志）。
- **验收命令**：
  ```
  .venv\Scripts\python.exe -m pyright yate/app.py
  .venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1
  ```

### Step 2：`tests/test_app_file_manager.py` — 更新探针断言 + 新增负路径用例

- **输入**：现状探针断言 `tests/test_app_file_manager.py:359` 为 `assert app.first_frame_screens == ["Screen"]`；`ProbeApp`（31-42）捕获语义不变（`super().on_mount()` 返回后 = on_mount 全部执行完 = 首帧将渲染的状态）。
- **改动文件**：`tests/test_app_file_manager.py`。
- **输出**：
  1. `test_file_manager_startup_no_positional_target_has_no_welcome_first_frame`（348-369）：
     - 359 行断言改为 `assert app.first_frame_screens == ["Screen", "FileManagerScreen"]`；
     - docstring（352 行）改为 "the first visible frame is the fullscreen file manager (no welcome, no blank base screen)"；
     - 其余断言（`first_frame_welcome is False`、`fullscreen` class、`welcome_visible is False`）保留。
  2. **新增** `test_file_manager_startup_non_directory_first_frame_is_base_screen`（置于 `test_fullscreen_startup_rejects_non_directory` 之后，详案见 §8.2）。
- **验收命令**：
  ```
  .venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1 -k "no_positional_target or non_directory"
  ```

### Step 3：负向演练（证明探针有判别力）

- **输入**：Step 1 完成后的工作区。
- **操作**：临时把 `yate/app.py` 的直推改回 `call_after_refresh(...)` 三行形态 → 跑 Step 2 命令 → 确认 `test_file_manager_startup_no_positional_target_has_no_welcome_first_frame` **红**（`first_frame_screens == ["Screen"] != ["Screen", "FileManagerScreen"]`）→ 还原直推 → 复跑转绿。演练过程不落提交（仓库惯例：演练后还原，结论记入本文档 §10 回填）。
- **验收命令**：同 Step 2；红→绿两次退出码记录在案。

### Step 4：全量回归门禁（执行者收尾）

- **验收命令**（依次）：
  ```
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n auto
  .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
  .venv\Scripts\python.exe -m pytest tests/ -q -n auto
  .venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto --cov-fail-under=75
  .venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
  ```
- **通过判定**：pyright 0 诊断；架构 49 passed；全量与文件级 exit 0（已知环境坑：并行 `-n auto` 偶发 safe-delete 收尾锁超时，非测试失败，以串行 `-n 1` 权威复核）；覆盖率 ≥75%；冒烟全绿。

### Step 5：手工验证（无法自动化的首帧肉眼确认）

- 操作：真机终端运行 `python -m yate --file-manager`（bare）与 `python -m yate --file-manager <dir>`。
- 预期现象：从敲下回车到界面出现，**第一眼看到的就是全屏文件管理器**，无空白底屏帧、无欢迎页帧；`q` 退出正常；`--file-manager <file>` 报错后显示正常编辑器底屏。
- 对照：`python -m yate --diff a b` 与 `--hex <bin>` 行为与 master 一致（未改）。

---

## 8. 测试用例详细设计

### 8.1 修改：`test_file_manager_startup_no_positional_target_has_no_welcome_first_frame`（参数化 bare / with-path）

- **前置条件与 fixture**：`tmp_path`；`fm_dir = Path.cwd()`（bare）或 `tmp_path/"fm"`（mkdir，with-path）；**不传 `target`**（维持原参数化语义）。
- **操作步骤（arrange / act）**：
  1. `app = ProbeApp(file_manager_dir=fm_dir)`；
  2. `async with app.run_test(size=(120, 36)) as pilot:`（进入时 on_mount 已完成）；
  3. 直接读 `app.first_frame_screens` / `app.first_frame_welcome`；
  4. `screen = app.screen`（此时栈顶已是 FM，无需 wait_until）+ `has_class("fullscreen")`。
- **断言（具体值）**：
  - `app.first_frame_screens == ["Screen", "FileManagerScreen"]`（首帧栈顶即 FM——本次修复的核心契约）；
  - `app.first_frame_welcome is False`；
  - `isinstance(app.screen, FileManagerScreen)` 且 `screen.has_class("fullscreen")`；
  - `app.editor.session.welcome_visible is False`。
- **验证方案**：命令 Step 2/3；目标 = 首帧行为契约 + 负向演练证明断言对「回退到延迟推屏」回归有判别力；判定 = 2 参数化用例绿、演练红→绿。

### 8.2 新增：`test_file_manager_startup_non_directory_first_frame_is_base_screen`

- **验证目标**：F6 错误路径在直推时序下仍完整——非目录启动**不推屏**、首帧仍是底屏、错误提示在首帧后的消息行可达（反向路径覆盖）。
- **前置条件与 fixture**：`tmp_path`；`file = tmp_path/"a.txt"` 写入 `"x\n"`。
- **操作步骤**：
  1. `app = ProbeApp(file_manager_dir=file)`（指向文件而非目录）；
  2. `async with app.run_test(size=(120, 36)) as pilot:`；
  3. 直接断言探针值；再 `assert await wait_until(pilot, lambda: ...)` 等消息行。
- **断言（具体值）**：
  - `app.first_frame_screens == ["Screen"]`（非目录不推屏，底屏首帧）；
  - `app.first_frame_welcome is False`（构造期标记照旧生效）；
  - `wait_until` 命中 `app.editor.prompt_bar._message is not None` 且 `"not a directory" in app.editor.prompt_bar._message[0]` 且 `str(file) in message[0]` 且 `message[1] == MESSAGE_COLORS["error"]`（与既有 295-315 用例同一断言面）；
  - `not isinstance(app.screen, FileManagerScreen)`。
- **验证方案**：命令 `.venv\Scripts\python.exe -m pytest tests/test_app_file_manager.py -q -n 1 -k "non_directory"`；与既有 `test_fullscreen_startup_rejects_non_directory` 一起跑；判定 = exit 0。若挂载期调 `PromptBar._show_message` 出现问题（F6 取证认为安全），此用例即为第一道拦截。

### 8.3 既有回归面（不改动、必须保持绿）

| 用例 | 保护点 |
|---|---|
| `test_fullscreen_startup_pushes_file_manager_screen`（95-108） | 直推后 fullscreen class 不变 |
| `test_fullscreen_open_file_switches_workspace`（111-150） | pop 回底屏 + workspace 切换（T3 样式兜底 + screen.py is_attached 守卫回归面） |
| `test_restore_index_skips_removed_list_pane`（153-171） | pop 后 deferred 回调守卫 |
| `test_fullscreen_open_dir_sets_root`（174-202） | 目录进入路径 |
| `test_fullscreen_q_exits_app`（205-229） | exit 动词绑定（F5 不变） |
| `test_dirty_blocks_switch_and_reports`（232-264） | Q1 脏门禁 |
| `test_alt_shift_f_opens_overlay_and_esc_restores` / `test_command_file_manager_opens_overlay` | overlay 入口不受影响 |
| `test_normal_startup_keeps_welcome_active` / `test_file_manager_startup_welcome_verbs_still_work` | 普通启动与 `:welcome`/`:enew` 零回归 |
| `test_fullscreen_startup_rejects_non_directory`（295-315） | 非目录错误内容断言（与 8.2 互补：既有用例管内容，新用例管首帧） |

### 8.4 架构守卫

无新增守卫：改动不触碰任何边界条款（§5）。`tests/test_architecture.py` 49 用例作为回归面照跑；特别关注 #27/#49（`on_event` 闸门不受影响）、#22（`Screen[None]` 注解，无涉）、#28（app.py 388 行，远低于 800）。

---

## 9. 行数与 800 阈值结论

| 文件 | 现状（splitlines 实测） | 预计改动后 | 结论 |
|---|---|---|---|
| `yate/app.py` | 388 行 | ≈386 行（-4 行 call_after_refresh 包装、+注释净 -2） | 职责单一（L4 外壳），远低于 800，无需豁免 |
| `yate/flows/file_manager_flows.py` | 254 行 | 不变 | 无涉 |
| `tests/test_app_file_manager.py` | 408 行 | ≈440 行（tests 不设限） | 不适用阈值 |

---

## 10. 风险清单与回滚路径

| # | 风险 | 取证/缓解 | 残余处置 |
|---|---|---|---|
| 1 | 挂载期直推时 FM screen 自身 compose/Mount 未完成即首帧，内容未就绪 | T4：paint 只渲染栈顶屏且 repaint 在 batch 内挂起；screen 的 B1 启动竞态接线（call_after_refresh + is_attached 守卫重试，screen.py 豁免登记在案）本就为挂载期竞态设计；既有 listing 等待用例（111-150）拦截 | 若实机出现内容空白一闪，另案在 screen 层补首帧 ready 门控（不回滚本方案——栈顶正确性独立于内容就绪） |
| 2 | pop 回底屏首渲染异常（底屏从未 paint 过） | T3：textual 在 Mount 派发后对 default_screen 显式补 stylesheet（3446-3447）；screen.py 的 is_attached 收紧与 `_restore_index` 守卫已覆盖 pop 后时序；`test_fullscreen_open_file_switches_workspace` 全程验证 pop→编辑器可见 | 若真机复现，回滚本方案（见下）并另案调研 `switch_screen` |
| 3 | `_message` / `PromptBar._show_message` 在挂载期调用异常 | F6：只写内部状态与 `display` reactive，挂载前赋值合法；8.2 新用例第一道拦截 | 回滚路径同上 |
| 4 | overlay 路径（alt+shift+f / `:file-manager` 命令）被误伤 | 改动仅限 `on_mount` 的 `--file-manager` 分支；overlay 走 `open_overlay()`（flows:89-98）未触碰；8.3 两条 overlay 用例拦截 | 局部回滚 |
| 5 | `--diff` / `--hex` 时序被误改 | Step 1 明文「分支一字不动」；`--diff`/`--hex` 无专属测试在 test_app_file_manager.py，冒烟与手工对照兜底（Step 5） | 局部回滚 |
| 6 | 并行测试 flake（历史：safe-delete 锁超时、负载敏感冒烟） | 已知非本方案引入；`-n 1` 串行权威复核 | 按 memory 惯例复跑判定 |

**回滚路径**：单提交（产品改动仅 `yate/app.py` 一处 if 块 + 注释）；回滚 = `git revert` 该提交，探针断言随同一提交回滚（测试与产品改动同提交，避免断言先行）。回滚后恢复 master 行为（延迟推屏、闪一次空白底屏），无数据/状态迁移。

---

## 11. 批准与实施记录（主代理 2026-12-08 回填）

- 方案状态：已批准（无人值守按规则视为批准，提交 6e97aa0f 后进入实施）。
- 实施提交：`097e8b84`（产品：on_mount 直推）、`e400ecfd`（测试：首帧契约 + 非目录用例）、`149d6eae` / `41596887`（评审 M1/M2 修复）。
- Step 3 负向演练（主代理独立复演）：临时还原 `call_after_refresh` 形态 → `-k "no_positional_target" -n 1` 两条参数化用例红（`['Screen'] != ['Screen', 'FileManagerScreen']`，exit 1，预期红）→ 编辑工具精确还原（`git diff -- yate/app.py` 为空）→ 复跑 exit 0 转绿。评审者亦独立复演并 `git checkout` 还原，结论一致。
- 门禁结果（主代理 2026-12-08 最终态实测，统一口径）：pyright `0 errors` / exit 0；`pytest tests/ -q -n auto` 全绿（10 skipped）/ exit 0；架构 `49 passed` / exit 0；覆盖率 `pytest tests/ --cov=yate --cov-branch -n 1` 92.85% / exit 0（≥75）；冒烟 `129/129 scenarios, 1579/1579 checks` / exit 0。
- 评审记录：`.trae/reviews/2026-12-08-file-manager-first-frame.md` — **APPROVE（0 blocker / 0 major / 3 minor）**；M1（构造期注释失真）与 M2（docstring 闭合格式）已分别随 `149d6eae` / `41596887` 闭合，M3（本回填）随本提交闭合。
- 偏离记录（1 处，行为无偏离）：§8.1 操作步骤原文写 `async with app.run_test(size=(120, 36)) as pilot:`；移除 `wait_until` 后 `pilot` 成为未用变量，触发 pyright `reportUnusedVariable`，故实施改为无名 context manager 形式（`async with app.run_test(size=(120, 36)):`）。实测依据：pyright 首跑 exit 1（pilot 未用）→ 调整后 exit 0；断言面与判定不变。其余 Step 1/2 改动均逐字落地；`--diff` / `--hex` 分支与 overlay 路径零改动（评审逐行核对确认）。
