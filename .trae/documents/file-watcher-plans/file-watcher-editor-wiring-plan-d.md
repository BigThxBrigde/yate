# file-watcher plan-d：editor/compose/commands 接线 + 规则与行数表同步

所属波次：**wave-3**（依赖 wave-2 plan-c 的 `FileWatchFlows` 与
`DOCUMENT_RELOADED` 验收通过）。issue：IL1YIP §三.6 / §五第 8-9 条 /
§六 / §八。总纲见 `overview.md`。

## 输入

- plan-c 产物：`FileWatchFlows`（`poll` / `reload_active` / `close`）、
  `EditorEvent.DOCUMENT_RELOADED`。
- plan-b 产物：`config.file_watch` / `config.file_watch_interval`。
- 代码取证（当前行号，已逐条复核）：
  - [editor.py](../../../yate/editor.py)（实测 1008 行，豁免名单在册）：
    class 属性声明区 115-163（`git_flows: GitFlows` 162、`session_flows` 163）、
    `__init__` 组装序列与注释 196-229（`_build_git_flows(self)` 224）、
    `_git_timer` 188-190、`on_mount` git 武装 440-445、`on_unmount` git 停用
    470-478、`message()` 535-545、`set_git_enabled` 881-905（运行时武装先例）、
    editor_compose 工厂导入 34-39；
  - [editor_compose.py](../../../yate/editor_compose.py)：`_build_git_flows`
    147-175（注入形态）、`_build_macro_flows` 138-144；
  - [commands.py](../../../yate/commands.py)（实测 870 行，豁免名单在册）：
    `_apply_git_enable` 159-161、`_apply_git_poll_interval` 164-168、
    `SET_APPLY.update` 196-213、`_fullload` 446-447 与 `reg("fullload",...)`
    478-479、`_edit` 408-413；
  - [test_architecture.py](../../../tests/test_architecture.py)：
    `SIZE_EXEMPT_FILES` 434-443、`SIZE_EXEMPT_LINE_COUNTS` 449-458
    （editor.py 1008 / commands.py 870）、守卫 #28/#40/#46 三方同步执法、
    豁免历史注释块 400-433；
  - [architecture-boundaries.md](../../rules/architecture-boundaries.md)：
    §一 L3 flows 清单、R11 枚举（151-176）、§三.7 行数表（456-470 与 471-513
    的实测注记）、§三.8 接入清单 556-597。

## 目标

1. `Editor` 持有 `file_watch_flows`：类属性注解 + `_build_file_watch_flows`
   工厂接线 + 组装顺序注释（§三.8 接入清单第 1-4、6 条）；
2. timer 生死期对齐 git 先例：`on_mount` 按 `config.file_watch` 武装
   `set_interval`，`on_unmount` 链在 git 停用之后立即先停本 timer；
3. `set_file_watch_enabled`：开关单一路径（镜像 `set_git_enabled`——config
   置位、武装 / 停止、即时 poll、消息行；无 repaint 依赖故不调 refresh_ui）；
4. `:set file_watch` / `:set file_watch_interval` 两个 applier 进 SET_APPLY；
5. `:reload` 命令登记（`editor.file_watch_flows.reload_active()`）；
6. 体量同步：editor.py / commands.py 增量后实测 `splitlines()`，回填
   `SIZE_EXEMPT_LINE_COUNTS` + 规则 §三.7 表 + 注释块（守卫 #46 三方一致）；
7. 规则文本同步：§一 L3 清单、R11 枚举、§三.8 登记注记登记新 flow
   （不 import editor_components → 免登记 `UI_FROZEN_FILES`）。

## 非目标

- 不改 `set_readonly` / readonly 语义（解锁后冲突分支由 plan-c 的
  `doc.modified` 判定天然覆盖，验收走 plan-c/d 的既有测试）；
- 不动 git_flows / IdleTracker 既有形态；不新增架构守卫。

## 备选方案与否决理由

- **applier 内直接改 config 而不走 `set_file_watch_enabled`**：否决——
  git_enable 评审迭代波的定案（editor.py:881-889 docstring 自述）：开关的
  config 置位、timer 武装、即时 poll、消息必须单一路径，applier 只委托；
  否则 `:set` 与运行时两条路径漂移。
- **interval 变更即时重启 timer**：否决——沿用 `_apply_git_poll_interval`
  先例（「next mount」+ 消息明示）；即时重排 timer 需要停 + 武装 + 换 interval
  三步而收益仅是省一次挂载，违背最小改动。issue 的「运行时置位即时生效」
  指开关（总纲 §三.6 引文对齐 set_git_enabled），开关路径即时生效已满足。
- **`:reload` 带 `!` 强制形态**：否决——命令帮助与冲突提示语都已明说
  「discards local edits」，单一显式形态足够；vim 的 `:e!` bang 语义在
  yate 命令表无先例（`q!` 是唯一带 bang 命令，语义是「强制退出」）。

## 分步实施

### 步骤 1：editor.py 接线

- 改动文件清单：`yate/editor.py`。
- 具体修改（定位）：
  1. 工厂导入区（34-39）：按字母序在 `_build_git_flows` 之前追加
     `_build_file_watch_flows as _build_file_watch_flows,`（来自
     `yate.editor_compose`）；
  2. flow 导入区（75-89）：`from yate.flows.file_watch_flows import FileWatchFlows`
     （字母序插在 document_flows 与 git_flows 之间）；
  3. 类属性（162 `git_flows: GitFlows` 之后）：`file_watch_flows: FileWatchFlows`；
  4. `__init__`：`self._git_timer`（190）之后新增
     `# Interval timer for the file-watch poll (armed in on_mount, stopped\n        # right after the git timer in the on_unmount teardown chain).\n        self._file_watch_timer: Timer | None = None`；
  5. 组装序列注释（215-222 git 段之后）追加两行说明 + `_build_git_flows(self)`
     （224）之后插入 `_build_file_watch_flows(self)`；
  6. `on_mount`：git 武装块（440-445）之后新增：
     ```python
             if self.config.file_watch:
                 # File-watch polling follows the same IdleTracker shape as the
                 # git poll: the interval is the detection-latency ceiling;
                 # poll() self-guards.
                 self._file_watch_timer = self.app.set_interval(
                     float(self.config.file_watch_interval),
                     self.file_watch_flows.poll,
                 )
     ```
  7. `on_unmount`：git 停用块（475-478）之后、session 保存注释之前新增：
     ```python
             # File-watch polling goes next: same "stop the timer before any
             # further teardown" reasoning as the git timer above.
             if self._file_watch_timer is not None:
                 self._file_watch_timer.stop()
                 self._file_watch_timer = None
             self.file_watch_flows.close()
     ```
  8. `set_git_enabled`（881-905）之后新增：
     ```python
     def set_file_watch_enabled(self, enabled: bool) -> None:
         """Set the external file-change watcher switch (``:set file_watch=``).

         Single owner of the whole switch, mirroring :meth:`set_git_enabled`:
         the config flag, the poll timer (armed like :meth:`on_mount`, so
         unmounted editors never touch ``self.app``), one immediate
         :meth:`~yate.flows.file_watch_flows.FileWatchFlows.poll` and the
         message all live here -- the ``:set`` applier only delegates.  No
         repaint is needed: the watcher has no chrome, its notices ride the
         message line.
         """
         self.config.file_watch = enabled
         if enabled:
             if self.mounted and self._file_watch_timer is None:
                 self._file_watch_timer = self.app.set_interval(
                     float(self.config.file_watch_interval),
                     self.file_watch_flows.poll,
                 )
             self.file_watch_flows.poll()
         elif self._file_watch_timer is not None:
             self._file_watch_timer.stop()
             self._file_watch_timer = None
         self.message(f"file watch {'on' if enabled else 'off'}", kind="ok")
     ```

### 步骤 2：editor_compose.py 工厂

- 改动文件清单：`yate/editor_compose.py`。
- 具体修改：import 区追加
  `from yate.flows.file_watch_flows import FileWatchFlows`（字母序）；
  `_build_git_flows`（147-175）之后新增：

```python
def _build_file_watch_flows(ed: yate.editor.Editor) -> None:
    """Build the external file-change watcher flow (L3; git_flows shape).

    The message / refresh callbacks are editor-owned callables; the spawn
    verb is the bound ``App.run_worker`` (no App handle is held here).
    """
    ed.file_watch_flows = FileWatchFlows(
        ed.config,
        ed.session,
        ed.events,
        spawn=ed.app.run_worker,
        mounted=lambda: ed.mounted,
        message=ed.message,
        refresh_ui=ed.refresh_ui,
    )
```

### 步骤 3：commands.py applier 与 :reload

- 改动文件清单：`yate/commands.py`。
- 具体修改：
  1. `_apply_git_enable`（159-161）之后新增：
     ```python
     def _apply_file_watch(editor: Editor, value: object) -> None:
         """Apply ``:set file_watch`` (delegates to Editor.set_file_watch_enabled)."""
         editor.set_file_watch_enabled(cast(bool, value))


     def _apply_file_watch_interval(editor: Editor, value: object) -> None:
         """Apply ``:set file_watch_interval`` (the next mount applies it)."""
         interval = cast(int, value)
         editor.config.file_watch_interval = interval
         editor.message(f"file watch interval: {interval}s (next mount)", kind="ok")
     ```
  2. `SET_APPLY.update`（196-213）：`git_poll_interval=` 行之后按行序插入
     `file_watch=_apply_file_watch,` 与 `file_watch_interval=_apply_file_watch_interval,`；
  3. open/buffers 段 `_fullload`（446-447）之前新增闭包，`reg("fullload",...)`
     （478-479）之后新增登记：
     ```python
         def _reload(args: str) -> None:
             editor.file_watch_flows.reload_active()
     ...
         reg("reload", _reload,
             "re-read the active file from disk (:reload; discards local edits)")
     ```

### 步骤 4：体量豁免表回填（守卫 #46 三方同步）

- 改动文件清单：`tests/test_architecture.py`、
  `.trae/rules/architecture-boundaries.md`。
- 具体修改：步骤 1-3 落地后实测
  `python -c "import pathlib; print(len(pathlib.Path('yate/editor.py').read_text(encoding='utf-8').splitlines()))"`
  （commands.py 同法）；把实测值写入：
  1. `tests/test_architecture.py` `SIZE_EXEMPT_LINE_COUNTS`（449-458）的
     `editor.py` / `commands.py` 两个值；注释块 400-433 追加一行
     `file-watcher wave-3 re-measure: editor.py NNN / commands.py MMM`；
  2. 规则 §三.7 表（456-470）两行同值；§三.7 下方实测注记追加同款一行
     （「与 `SIZE_EXEMPT_LINE_COUNTS` 同步回填」句式，471-513 先例）。
- 预期量级：editor.py 约 +33 行（≈1041）、commands.py 约 +19 行（≈889）——
  以实测为准，文档不得预填未测数字。

### 步骤 5：规则文本同步（flow 登记三项）

- 改动文件清单：`.trae/rules/architecture-boundaries.md`。
- 具体修改：
  1. §一 L3 flows 清单：`git_flows.py` 条目之后追加
     `file_watch_flows.py（file-watcher 任务接入：外部文件变更 stat 轮询与
     分流通知，不 import editor_components，免登记 UI_FROZEN_FILES）`；
  2. R11 枚举段（151-176）：在 git_flows 说明之后补一句
     `file_watch_flows.py（2026-12-XX file-watcher wave-c 接入：不 import
     editor_components，故不进 UI_FROZEN_FILES）`（日期以实际合入为准）；
  3. §三.8：接入清单注记段（566-597）追加一条
     「（file-watcher wave-3 已按上述 6 条接入 `file_watch_flows.py`：
     `Editor.file_watch_flows` 类属性注解 + `_build_file_watch_flows` 工厂
     （注入 config / session / events / `spawn=app.run_worker` / `mounted` /
     message / refresh_ui）+ 组装顺序注释 + 不 import `editor_components`
     故免登记 `UI_FROZEN_FILES` + §一 L3 清单与本清单已同步。）」。

### 步骤 6：新增测试

- 改动文件清单：`tests/test_file_watch_editor.py`（新增）。
- 构造形态：editor 级用例沿 test_git_flows.py 文件头声明的「App-level
  lifecycle case follows tests/test_app_idle.py asyncio.run precedent」降级
  变体（`YateApp(...).run_test` 之外的 asyncio.run 构造路径——执行时打开
  test_git_flows.py 对应 App 级用例照抄其 harness）；commands applier 用例
  沿 test_session_commands.py / test_set_options.py 的 editor fixture 形态
  （headless editor + 命令注册表）。

用例三要素：

1. `test_on_mount_arms_file_watch_timer_when_enabled`
   - 前置：`YateConfig()`（file_watch 默认 True）的 app/editor harness。
   - 操作：挂载（on_mount）。
   - 断言：`editor._file_watch_timer is not None`；unmount 后 `is None` 且
     `editor.file_watch_flows._worker` 已被 close 路径收尾（无 RuntimeWarning，
     pytest filterwarnings 即断言）。
2. `test_on_mount_skips_timer_when_disabled`
   - 前置：`YateConfig(file_watch=False)`。
   - 操作：挂载。
   - 断言：`editor._file_watch_timer is None`。
3. `test_set_file_watch_enabled_toggles_timer_and_reports`
   - 前置：已挂载 harness。
   - 操作：`editor.set_file_watch_enabled(False)`。
   - 断言：`config.file_watch is False`；`editor._file_watch_timer is None`；
     messages 含 `"file watch off"`（kind ok）。
   - 操作续：`editor.set_file_watch_enabled(True)`。
   - 断言：timer 重新武装（非 None）；messages 含 `"file watch on"`；
     poll 被即时调用一次（`file_watch_flows._in_flight is True` 或 spawn 记录
     非空——按 harness 能力选其一断言）。
4. `test_set_file_watch_enabled_before_mount_never_touches_app`
   - 前置：未挂载 editor。
   - 操作：`set_file_watch_enabled(True)`。
   - 断言：不抛异常（`self.mounted` 短路保护，set_git_enabled 893 同款）；
     timer 保持 None。
5. `test_apply_file_watch_delegates_to_editor_switch`
   - 前置：headless editor + `SET_APPLY`。
   - 操作：`SET_APPLY["file_watch"](editor, True)`。
   - 断言：`editor.config.file_watch is True`（开关消息经 `editor.message`
     的未挂载丢弃路径不报错——`message()` L542 未挂载直接 return，天然安全）。
6. `test_apply_file_watch_interval_stores_and_reports`
   - 操作：`SET_APPLY["file_watch_interval"](editor, 7)`。
   - 断言：`editor.config.file_watch_interval == 7`；captured message 文本含
     `"7s (next mount)"` 且 kind ok。
7. `test_reload_command_is_registered_and_dispatches`
   - 前置：`register_commands` 后的 registry + editor；
     `tmp_path` 文件已 open 为活动文档；本地插入 edit。
   - 操作：`registry.dispatch("reload", "")`（或项目现行 dispatch 入口）。
   - 断言：buffer 回到磁盘内容；`doc.modified is False`；消息 `"reloaded ..."`
     kind ok；`doc.chunked` 场景下消息指向 `:fullload`（复用 plan-c 用例 15
     语义，此处验证命令面接通）。
8. `test_usage_message_lists_file_watch_options`
   - 操作：触发 `:set` 无参 usage 行（commands.py `_make_set_completer`
     / usage 文案路径）。
   - 断言：usage 文案含 `file_watch` 与 `file_watch_interval`
     （OPTION_SPECS 行序派生，无需改文案源）。

- 验证方案：
  - 验证目标：§三.8 六条接线形态、timer 生死期（issue §五第 9 条）、
    `:set` 双侧一致、`:reload` 命令面、体量三方同步（守卫 #46）。
  - 命令：`.venv\Scripts\python.exe -m pytest tests/test_file_watch_editor.py tests/test_file_watch_flows.py tests/test_set_options.py tests/test_session_commands.py tests/test_architecture.py -q`。
  - 通过判定：退出码 0；`test_size_exemption_line_counts_match_rule` /
    `test_source_files_within_size_threshold` /
    `test_editor_size_exemption_is_registered` 全绿。
  - 类型门禁：`.venv\Scripts\python.exe -m pyright yate/ tests/` → 0 diagnostics
    （editor.py 增量在本步全量核）。

## 风险清单与回滚路径

| 风险 | 缓解 | 回滚 |
|---|---|---|
| editor.py / commands.py 增量后越过阈值但未同步表 | 步骤 4 强制实测回填；守卫 #46 拦截任何漂移（两处名单 `SIZE_EXEMPT_FILES` 不变，仍 8 项） | revert 接线三文件 + 表回填 |
| `on_unmount` 次序不当导致飞行 worker 收尾遗漏 | 步骤 1.7 紧跟 git 停用块；plan-c 用例 17 + 步骤 6 用例 1 锁行为 | revert |
| `:reload` 在未挂载时触发 | `reload_active` 全路径无 UI 依赖（message/report 经 editor 注入回调，未挂载丢弃），headless 用例 5-7 覆盖 | — |
| `:set` usage 文案硬编码遗漏新选项 | usage 行由 SET_OPTION_SPECS 派生（config.py 632-642）；用例 8 锁 | — |

## 触碰的架构边界

- **R5**：commands.py → editor 方向既有合法边，零新增反向边（守卫 #10）。
- **§三.8 接入清单 6 条**：全部执行（步骤 1/2 + 步骤 5 登记）。
- **§三.7 体量**：editor.py / commands.py 仍在豁免名单，行数表三方同步
  （守卫 #28/#40/#46）。
- **R7**：`register_commands` 调用点不变（app.py 装载，守卫 #11）。
- **能力注入**：editor_compose 工厂不持 App 句柄（`spawn=ed.app.run_worker`
  绑定方法注入，守卫 #23 对 compose 不适用但其形态与 git_flows 一致）。
