# Textual 框架钩子：`YateApp` 中"零引用"成员的由来

> 对应源码：`yate/app.py`
>
> `YateApp` 里有若干成员在文件内部（甚至整个 yate 代码库内）**没有任何调用点**，
> 例如 `get_theme_variable_defaults`、`action_quit`、`ENABLE_COMMAND_PALETTE`、
> `get_driver_class`、`on_event`。
> 它们并非死代码，而是 Textual 框架的**内置扩展点（模板方法模式）**：
> 子类覆写，框架反向回调。因此在这个文件里 grep 不到调用是正常的。
>
> 本文一律以「符号名（`YateApp.成员`）」定位成员，不引用行号——行号随文件增长
> 漂移失效，符号名可通过编辑器跳转直接定位。

## 1. `YateApp.get_theme_variable_defaults`

### 是什么

Textual `App` 的内置方法，基类默认实现返回 `{}`。框架在构建样式表时通过
`App.get_css_variables()` 调用它，把返回的自定义变量与主题变量合并后传给
`Stylesheet` 做 CSS 变量解析。

### yate 覆盖它的原因

手册 / changelog 查看器 `yate/editor_components/manual.py::MarkdownDocScreen`
（`DEFAULT_CSS = load_tcss("markdown-doc-screen.tcss")` 装载资源样式表
`yate/resources/markdown-doc-screen.tcss`）历史上在 CSS 里引用过两个自定义变量
`$doc-hit-background` / `$doc-hit-current-background`；当前这两处着色已改由
`MarkdownDocScreen._hit_styles` 直接从 yate 调色板自绘，内置 tcss 不再引用它们。

但只要任何样式表或主题仍引用了未定义的自定义变量，Textual 的 CSS 解析器在
启动时会因变量缺省而**直接解析失败**。内置桥接主题
（`yate/editor_components/theme/themes.py::to_textual_theme`）现已不再携带
这两个变量，这个 override 仍提供解析期兜底默认值，取自当前 yate 主题的
黄色高亮：

```python
{
    "doc-hit-background": f"{t.yellow} 12%",
    "doc-hit-current-background": f"{t.yellow} 40%",
}
```

### 相关约束

`tests/widgets/test_theme_palettes.py::test_bridge_exact_mapping_for_every_builtin`
断言桥接主题的变量表中不含 `doc-hit-background`（着色责任归手册屏自绘）。
若未来恢复在 CSS 中引用 `$doc-hit-*`，需同步评估本 override 的兜底值。

**删除后果**：任何引用 `$doc-hit-*` 而未定义它的主题/样式表会在启动时因 CSS
变量缺失而崩溃；当前内置面已不引用，该覆盖保留为防御性兜底。

## 2. `YateApp.action_quit`

### 是什么

Textual `App` 内置 `ctrl+q` 优先级绑定（见 `textual/app.py` 的 `BINDINGS`）：

```python
Binding(
    "ctrl+q",
    "quit",
    "Quit",
    tooltip="Quit the app and return to the command prompt.",
    show=False,
    priority=True,
)
```

触发时框架通过 action 机制调用 `action_quit`。

### yate 覆盖它的原因

把 Textual 自带的 `ctrl+q` 退出路径重定向回注册表：实现是
`self.editor.execute_action("quit")`，与 palette / 扩展走同一条分发路径，
而不是直接调 `Editor.quit()`，因此仍经过 yate 自己的退出守卫
（例如有未保存修改时的确认流程）。yate 代码库内没有任何地方
绑定 `ctrl+q`，正是依赖 Textual 的这个内置绑定。

**删除后果**：`ctrl+q` 会绕过退出守卫直接强退。

## 3. `YateApp.ENABLE_COMMAND_PALETTE = False`

### 是什么

Textual `App` 的类属性，框架启动时读取。设为 `False` 禁用 Textual 内置的
`ctrl+p` 命令面板。

### yate 设置它的原因

`ctrl+p` 是 yate 自己的命令提示（command prompt），需要让位，避免按键冲突。

## 4. `YateApp.get_driver_class`

### 是什么

Textual `App` 的内置方法，框架在启动时调用它决定用哪个输入驱动类。

### yate 覆盖它的原因

Windows 上原驱动的按键记录会退化成字符，虚拟键码与修饰位丢失，`ctrl+数字`、
`ctrl+\`` 之类根本到不了键位层。覆写在 `sys.platform == "win32"` 且 yaterc
`key_protocol != "legacy"` 时返回 `yate/keyproto/driver_windows.py::YateWindowsDriver`
（从控制台记录合成规范键名）；headless / pilot 运行显式请求 `HeadlessDriver`，不受影响。

**删除后果**：Windows 下键弦失效，`ctrl+数字` 等绑定不可达。

## 5. `YateApp.on_event`

### 是什么

Textual `App` 的事件总入口，`App.on_event` 在焦点 widget 之前看到每一条
Key / Mouse 记录。

### yate 覆盖它的原因

它是唯一可靠的"用户仍在活动"探针：屏保空闲跟踪（`IdleTracker.poke()`）挂在这里；
无论事件是否被 widget 消费，都会继续走 `super().on_event(event)` 正常分发。

**删除后果**：被 widget 消费掉的按键不再重置空闲计时，屏保会在用户正在输入时弹出。

## 6. widget 生命周期谓词：`is_mounted` vs `is_attached`

### 语义差别

- `is_mounted`（`Widget.is_mounted`）：Textual 只在挂载流程把它置 `True`，之后
  **从不复位**——screen 被 pop、widget 被摘出 DOM 后仍然是 `True`。它回答的是
  "这个 widget 是否走过 mount 流程"，不能用来判断"现在还在不在 DOM 里"。
- `is_attached`（`MessagePump.is_attached`，docstring 即
  "Is this node linked to the app through the DOM?"）：沿 `_parent` 链一直走到
  DOM 根（App）才为 `True`；App 正在退出（`app._exit`）、无活动 App、或父链
  已断（节点被摘出 DOM）都返回 `False`。Textual 自己的 `Widget.mount` 就拿它
  做前置检查——未 attached 时 `mount` 直接抛 `MountError`。

### 为什么延迟回调守卫必须用 `is_attached`

凡"调度后再执行"的回调（`call_after_refresh` 链、worker 落笔、手工
`asyncio.call_later`），执行时刻 DOM 可能已被摘除：用 `is_mounted` 判守卫
**恒真**，随后对已摘除节点的 `query_one` 会抛 `NoMatches`。案例：
`yate/editor_components/file_manager/screen.py` 的 deferred-restore 守卫在
2026-12-03 由 `is_mounted` 收紧为 `is_attached`（`_wire_mount` / `_restore_index`
/ 预览 worker 落笔处），且对 screen 自身与目标 widget 分别检查——列表窗格可能
先于 screen 本体摘除。取证：`yate/editor_components/file_manager/screen.py`
（`_wire_mount` docstring 与 `_restore_index` 注释）、
`tests/keys/test_app_file_manager.py`（pop 后 `is_mounted` 仍 `True` 而 `is_attached`
翻 `False` 的分叉断言）、`tests/widgets/test_git_file_manager.py`（两态 monkeypatch
演练）。

### 拆解窗口的 `run_worker` 闸门

`YateApp` 在 `on_unmount` 第一步置 teardown 标记（`_shutdown_started`）：此后
经闸门的 `run_worker` 只注册 worker 而不启动（`start=False`），关停窗口内触发
的防抖 spawn 不会留下越过 drain 快照、在事件循环关闭时仍 pending 的任务。
闸门的覆盖面是**选择性**的：

- 经注入动词 `spawn=app.run_worker` 的调用（L3 流程模块一律走这条注入路径，
  见架构规则 §四「L3 需要外壳能力」行）都通过 `YateApp.run_worker` 覆写，
  受闸门保护；
- widget 级裸 `self.run_worker(...)` 直连 Textual 基类实现，**不经闸门**——
  同样的 teardown 窗口竞态对它们不设防。

治理：`tests/architecture/::test_worker_spawns_go_through_the_gated_spawn`
以登记表双向比对冻结存量裸调用点（新点禁止；存量逐波收敛到注入动词后从登记表
移除）。存量规模以该守卫的登记表为准，本文不写会漂移的计数。

## 7. 延迟回调与 timer 的退订责任

延迟执行的句柄分两类，归属规则不同：

- **模块级防抖（无 widget 归属，L0/L1 层）**：用
  `asyncio.get_running_loop().call_later`（架构规则 §四「异步任务」行：防抖定时
  一律用它）。asyncio 句柄 Textual 不感知，**必须由持有方自己保存、自己退订**：
  重排前先取消旧句柄，让突发折叠成一次迟到回调——共享形态在
  `yate/flows/__init__.py::arm_debounce` / `cancel_debounce`；L0 侧
  `yate/editor_lsp/manager.py` 以 `_change_timers` 按文档保存句柄，teardown 路径
  不再重新布防。组件内的手工句柄同理（`yate/editor_components/manual.py` 的搜索
  防抖、`yate/editor_components/find_replace.py` 与
  `yate/editor_components/diff/screen.py` 的重算句柄，均为「保存句柄 + re-arm
  先取消」形态）。
- **widget 级心跳（`self.set_interval`，如屏保
  `yate/editor_components/screensaver.py`）**：句柄登记在该 widget 的 message
  pump（`MessagePump._timers`），泵随卸载关闭时由 Textual 统一回收。但退订
  责任仍然成立：要么在组件卸载路径显式停掉并清空句柄，要么保证回调幂等；凡
  回调里触碰 DOM 的，按 §6 用 `is_attached` 守卫。

L3 侧例外：`yate/editor.py` 是 `set_interval` 的最大用户——git / file-watch
轮询 timer 经 `self.app.set_interval` 挂在 App 泵上（`Editor` 不是 widget，
没有自己的泵）。归属规则：开关单一属主（`:set` applier 只委托
`set_git_enabled` / `set_file_watch_enabled`），启用时挂、停用时 `timer.stop()`
并清空句柄，开关翻转幂等；回调自身自守卫（间隔只是 spawn 频率上限，逻辑在
poll 内自查）。

调用点规模以 grep 为准（`set_interval` / `call_later`），本文不写会漂移的计数。

## 总结：识别模式

| 成员 | 类型 | 调用方 | 删除后果 |
| --- | --- | --- | --- |
| `get_theme_variable_defaults` | 方法覆写 | Textual 构建 stylesheet 时 | 特定主题下启动崩溃 |
| `action_quit` | 方法覆写 | Textual `ctrl+q` 内置绑定 | `ctrl+q` 绕过退出守卫 |
| `ENABLE_COMMAND_PALETTE` | 类属性覆写 | Textual 启动/按键路由 | `ctrl+p` 冲突 |
| `get_driver_class` | 方法覆写 | Textual 启动选驱动 | Windows 键弦失效 |
| `on_event` | 方法覆写 | Textual 事件总入口 | 空闲计时失真，屏保误触发 |

> 注：yate 对基类成员的覆写统一加 `@override`（`typing.override`），
> 可作为"这是框架钩子而非自有方法"的可检索标记。

判断一个"零引用"成员是否为框架钩子的方法：

1. 在框架源码（如 `site-packages/textual`）中搜索该成员名，确认基类是否有
   同名定义及调用点；
2. 若基类有定义，即模板方法——子类覆写后由框架回调，项目内无引用属正常；
3. 注意此类覆写与框架行为强耦合，升级 Textual 版本时应检查基类签名与调用
   时机是否变化。
