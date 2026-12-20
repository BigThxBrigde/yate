# plan-g：M1 组装层瘦身 + m8 顺序注释治理（wave-3）

- 发现来源：IL3XKW M1（建议 1/2/3）、m8；选型裁决见 overview §四.2（否决 setattr 表驱动，采纳"顺序即数据 + 类型化工厂 + frozen 注入记录"）
- 波次：wave-3（单独执行；依赖 plan-d 的行数单一事实源与 plan-e 的 flows/__init__ 词汇表职责）
- 性质：行为保持型组装重构——**工厂体内构造逻辑零改动，只改调用组织与注入参数打包**

## 一、目标与非目标

目标：
1. `yate/editor.py` 摆脱"每 wave 四步仪式"：`__init__` 内 8 行工厂调用 + 29 行 Assembly order 注释（实测 `:202-230/:231-238`）收敛为单行 `compose_editor(self, keymap, target)`；新流程模块的接入点变为"editor.py 1 行注解 + editor_compose.py 1 个工厂 + ASSEMBLY_STEPS 1 项"；
2. `_build_pane_stack`（实测 `yate/editor_compose.py:306-520`，215 行串行构造 13 个对象 + 3 处晚绑定）按"窗格树 / 面板流程 / 外壳流程与晚绑定"拆为三个子工厂；
3. 上帝构造函数收敛：`OverlayFlows.__init__` 20 参数（`yate/flows/overlay_flows.py:46-68`）→ 10；`FileManagerFlows` 13 → 12；注入参数按主题打包为 frozen dataclass（`ScreenStackUi` 入 `flows/__init__.py` 词汇表、`OverlayVerbs` 入 overlay 模块——沿 `KeyUi` 先例，architecture-boundaries §三.2 明文允许 `*Ui` 记录，传具体对象不违 R2）；
4. m8：Assembly order 注释只保留"为什么顺序有约束"的依赖说明（迁入各工厂 docstring / ASSEMBLY_STEPS 行注释），删除逐对象流水叙述；
5. §三.8 接入清单同步修订（仪式从 6 步减为 4 步的文本口径）——规则文本改动随 plan-d 已建立的正文结构落 §三.8（本计划是该节唯一后续编辑者，波次串行保证无冲突）。

非目标：
- 不改任何工厂的构造顺序语义与注入值（lambda 惰性解引用、晚绑定挂点原样保留）；
- 不动 `DocumentFlows` 14 参数（其收敛属 plan-h 解耦面，避免同文件双波扰动）；
- 不新建 flows 注册 DSL / 中央接口层（§三.1 红线）；
- R5/R7 零触碰：`editor.py` 仍不 import `actions/commands`；`compose_editor` 居 `editor_compose.py`（L3 同层既有边，`_LAYER_RANKS` 已登记）。

## 二、改动设计

### 2.1 `yate/flows/__init__.py`：ScreenStackUi

```python
@dataclass(frozen=True)
class ScreenStackUi:
    """The screen-stack verbs an overlay-driving flow receives (no App handle).

    Bundles what :class:`OverlayFlows` and :class:`FileManagerFlows` used to
    take as three separate ``push_screen`` / ``pop_screen`` / ``current_screen``
    parameters (audit IL3XKW M1); the editor injects bound methods, so the
    record holds callables, never the App itself (R11 / capability injection).
    """

    push: Callable[..., object]
    pop: Callable[[], object]
    current: Callable[[], Screen[None]]
```

（plan-e 已把本模块职责扩为"vocabulary and helpers"；`dataclass` import 入 stdlib 组；零子模块 import 承诺不变，守卫 `test_flows_root_imports_no_flow_submodules` 继续绿。）

### 2.2 `yate/flows/overlay_flows.py`：OverlayVerbs + 构造签名 20→10

模块内新增：

```python
@dataclass(frozen=True)
class OverlayVerbs:
    """Editor-owned verbs the overlay flow reaches back through (M1)."""

    message: MessageFn
    mounted: StateQuery
    refresh: Callable[[], None]
    readonly_notice: Callable[[], None]
    focus_editor: Callable[[], None]
    open_path: Callable[[Path], None]
    reveal_match: RevealFn
    execute_action: ActionRunner
    run_command: Callable[[str], None]
```

`__init__(self, stack: ScreenStackUi, verbs: OverlayVerbs, config, keymaps, commands, actions, session, workspace, prompt: PromptBar, on_search_results: SearchResultsFn | None = None)`；构造体首行起把既有 `self._push_screen = push_screen` 等赋值改为从 `stack.*` / `verbs.*` 解包（属性名不变 → 方法体零改动）；`self.config/keymaps/...` 原样。

### 2.3 `yate/flows/file_manager_flows.py`：同用 ScreenStackUi

`push_screen` / `pop_screen` 两参合并为 `stack: ScreenStackUi`（`current` 字段本 flow 不用，注入同一记录无害——docstring 注明）。其余不动。

### 2.4 `yate/editor_compose.py`：子工厂拆分 + ASSEMBLY_STEPS + compose_editor

1. `_build_pane_stack` 拆三（构造语句整段平移，顺序不变）：
   - `_build_pane_tree(ed)`：`PaneManager` + `PaneHost`（原 `:317-326`）；
   - `_build_pane_flows(ed)`：`HoverFlows`、`MouseFlows`、`PromptFlows`、`OverlayFlows`（含 `bind_hex_opener`）、`NavigationFlows`、`QuickFixFlows`、`LspNavigationFlows`（原 `:327-425`）；
   - `_build_shell_flows_and_late_bindings(ed)`：`FileManagerFlows`、`LspSync`、`ShellFlows`、`CompletionFlows`、`document_flows.attach_pane_stack`、`_build_session_flows`、`WindowFlows`、`explorer_tree.window_prefix`、`WhichKeyFlows`、`window_flows.on_chord_change`（原 `:426-520`）；
   - `_build_pane_stack(ed)` 保留为三者的 3 行编排壳（`editor.py` 外部零感知，且 plan-h 的注入点有明确归属）。
2. 组装序数据化：

```python
#: Ordered assembly steps (audit IL3XKW M1): the tuple *is* the order;
#: per-step dependency notes live in each factory's docstring (m8).
@dataclass(frozen=True)
class AssemblyStep:
    name: str
    build: Callable[[yate.editor.Editor], None]

ASSEMBLY_STEPS: tuple[AssemblyStep, ...] = (
    AssemblyStep("models", _build_models),
    AssemblyStep("git-flows", _build_git_flows),
    ...  # 与 editor.py:231-238 现序一一对应
)

def compose_editor(ed: yate.editor.Editor, keymap: str | None, target: str | Path | None) -> None:
    """Run the ordered assembly steps against a bare editor (single entry)."""
    for step in ASSEMBLY_STEPS:
        step.build(ed)
    _open_startup_target(ed, target)   # 保持原 :236 的序位（models 后、pane_stack 前）
```

   注意现序为 models → git → file_watch → macro → widgets → **_open_startup_target** → pane_stack → key_ui；`_open_startup_target` 夹在工厂之间，故 ASSEMBLY_STEPS 直接把它作为一步（`AssemblyStep("startup-target", _open_startup_target)` 需把签名对齐 `(ed)`——target 经 `ed` 暂存或 lambda 包装会破坏类型；裁决：`compose_editor` 保留显式一行插在两步之间，ASSEMBLY_STEPS 拆为前段/后段两个元组，或给 `_open_startup_target` 增加 `ed` 单参重载。**最简方案（采纳）**：`compose_editor` 内显式顺序调用 8 个类型化工厂（顺序即代码），`ASSEMBLY_STEPS` 元组仅作为**顺序断言数据**供守卫比对（`test_assembly_order_matches_steps` 用 AST 比对 compose_editor 体内调用序与元组序一致）——避免为迁就表驱动而扭曲签名，同时保住"顺序是数据、可被守卫钉"的收益。
3. m8 注释迁移：editor.py `:202-230` 29 行中，纯依赖约束（chunked 随 models、whichkey 需 window_flows、session_flows 在 attach 后、git/file_watch timer 生命周期）压入对应工厂 docstring 各 1-2 行；其余逐对象叙述删除。

### 2.5 `yate/editor.py`

- `:231-238` → `compose_editor(self, keymap, target)`；`:202-230` 注释块删除（去向 §2.4.3）；
- 类属性注解块保留（静态类型面）；
- 预计 1060 → **~1020 行**：回填 `SIZE_EXEMPT_LINE_COUNTS["editor.py"]`（plan-d 后唯一事实源）；§三.7 正文理由句不变。

### 2.6 `tests/test_architecture.py` 追加守卫

- `test_flow_constructors_within_param_budget`：AST 扫 `yate/flows/*.py` 全部 `*Flows`/`LspSync` 类 `__init__`，位置+关键字参数（除 self）≤ **14**（当前最大 DocumentFlows=14，plan-h 后收敛；预算即 M1 的"下次越线须拆分"硬约束的守卫化）；
- `test_assembly_order_matches_steps`：AST 解析 `editor_compose.compose_editor` 调用序 == `ASSEMBLY_STEPS` 名序（startup 行除外，按 §2.4.2 注记）；
- 守卫负向演练（执行者手工）：临时把某工厂参数加到 15 → 守卫红 → 还原，记录于提交注。

## 三、新增测试（`tests/test_editor_assembly.py`，新文件）

| 用例 | 前置/操作 | 断言 |
|---|---|---|
| `test_compose_editor_populates_every_flow_attribute` | `app.run_test` fixture 起 `YateApp`（沿 `tests/test_app_*.py` 既有 fixture） | `Editor` 的 20 个流程属性全部存在且类型逐一匹配（`isinstance` 表驱动断言，列表硬编码于用例内） |
| `test_assembly_survives_without_widgets` | arrange：构造至 `_build_models` 后（直接调工厂序列前段） | `git_flows`/`file_watch_flows`/`macro_flows` 已就绪而 widgets 未建时其回调 lambda 不被调用（惰性解引用行为保持） |
| `test_overlay_ctor_takes_stack_and_verbs` | `inspect.signature(OverlayFlows.__init__)` | 参数名集合 == `{self, stack, verbs, config, keymaps, commands, actions, session, workspace, prompt, on_search_results}`；`len == 11` |
| `test_screen_stack_ui_is_frozen` | `dataclasses.fields(ScreenStackUi)`；`ScreenStackUi(...)` 实例 setattr | 三字段名正确；赋值抛 `FrozenInstanceError` |
| `test_overlay_push_still_clears_stale_message` | 迁移行为回归：以 fake prompt/message 构造 OverlayFlows，act `push(screen)` | 既有语义（push 前清 bottom message，模块 docstring `:3-6`）不变——对照迁移前用同一 fake 跑原实现录得的断言 |

## 四、触发的架构条款与守卫

- R11/能力注入（§四"动词=绑定方法注入"）：ScreenStackUi/OverlayVerbs 字段全是注入 Callable，Editor 仍是唯一 App 句柄持有者——`test_flow_modules_hold_no_app_handle` 必须保持绿（本计划是最大扰动面，验收含它）；
- §三.5：`flows/__init__.py` 新增 dataclass 属词汇表职责，非 re-export；
- §三.7：editor.py 行数钉值回填；editor_compose.py 预计 ~610 行 < 800 不触发豁免（显式结论）；
- R5/R7：`editor.py` 无新增 import（`compose_editor` 已在既有 import 面）。

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -m pytest tests/test_editor_assembly.py tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
python -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -c "import pathlib; print(len(pathlib.Path('yate/editor.py').read_text(encoding='utf-8').splitlines()))"
```

判定：全退出码 0（smoke 全场景 PASS 是组装序行为保持的主证据）；末条输出 < 1060 且与回填进 `SIZE_EXEMPT_LINE_COUNTS` 的值一致；`grep -n "Assembly order:" yate/editor.py` 为空。

## 六、m9 观察项评估结论（登记）

`session.py`（761 行）双职责（文档模型属主 + 窗格树模型属主）：本波**不拆**，理由——(1) 拆 `DocSession`/`PaneTree` 触及全部 flows 与 editor_components 的 `session` 注入面，风险收益失衡（issue 自评"低优先级观察项"）；(2) plan-h 的动词注入若需要"只读窗格树模型"，届时以 `session.py` 内既有 `Leaf/Split/ViewState` 类型即可满足，无需分域。触发再评估条件（写入规则 §三.7 观察注记）：`session.py` 越过 800 行，或出现第三个属主域。

## 七、风险与回滚

- 风险 1：晚绑定顺序（`bind_hex_opener` / `attach_pane_stack` / `window_prefix` / `on_chord_change`）在子工厂重切后错位 → 三段拆分严格保持原行序（只加 def/docstring，不动语句序）；smoke 全场景 + `tests/test_app_*.py` 回归兜底；
- 风险 2：OverlayFlows 属性解包遗漏（`self._current_screen` 等名称漂移）→ 方法体零改动的纪律 + pyright strict 全绿即证；
- 风险 3：`compose_editor` 改变 `Editor.__init__` 异常时序（半构造态暴露）→ 工厂调用序不变，异常面不变；`tests/test_editor_assembly.py::test_assembly_survives_without_widgets` 钉惰性回调契约；
- 回滚：`git revert <plan-g commit>`（editor/editor_compose/两 flows/test_architecture/新测试单提交；行数钉值随 revert 回原值）。
