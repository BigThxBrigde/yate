# plan-h：M3 flows UI 解耦（最贵三模块，动词注入形态）（wave-4）

- 发现来源：IL3XKW M3（建议 2/3；建议 1 的治理语义已由 plan-d 落地）
- 波次：wave-4（与 plan-i 并行，文件互不重叠）
- 性质：行为保持型解耦——L2 类型引用移入 `editor_compose.py` 工厂闭包，flows 只收 `Callable`（§四既定机制"动词=绑定方法注入"；overview §四.3 裁决，否决 "PaneOps 门面"：命名违守卫且耦合换址不减）

## 一、目标与非目标

目标：
1. `flows/session_flows.py`、`flows/document_flows.py`、`flows/lsp_navigation_flows.py` 三个 pane 树操作形态模块**删除全部 `editor_components` import**；
2. `UI_FROZEN_FILES` 15 → **12 键**（同批删除 `UI_FROZEN_REPAYMENT` 对应 3 键，plan-d 守卫自动核对双向一致）；
3. flows 层 `editor_components` 耦合面从 15/20 降至 12/20（实测基线 overview §2.2），R11 从"名存实亡"回到"少数 UI 编排模块的显式例外"。

非目标：
- 不解耦 `overlay_flows`（8 模块 import——它本身就是 overlay UI 编排器，屏幕类是其领域对象；plan-d 已在 `UI_FROZEN_REPAYMENT` 记为"by design"）及其余 commandline/palette 型耦合模块（偿还路径已登记，后续 wave 逐模块清偿，不塞进本计划）；
- 不改任何流程行为（打开/保存/恢复/导航/悬停语义零变化）；
- 不新增 Protocol / TYPE_CHECKING（R2/R6）：注入签名只允许出现 L0/L1 类型与基元。

## 二、现状取证（实测调用点，overview §2.3）

| 模块 | L2 符号 | 调用点 |
|---|---|---|
| `session_flows.py` | `PaneManager`（`:25` import、`:159` 参数注解） | `self._panes.{active, apply_doc, capture_active, snapshot, restore}`（`:327/328/395/415/515`） |
| `document_flows.py` | `PromptBar`、`ExplorerTree`、`PaneManager`（`:28-30`） | `panes.{active×3, show_doc×3, document_closed}`、`explorer_tree.{refresh_tree×4, focus}`、`prompt_bar.activate×2`（`completion.close×4` 属 L3→L3 保留） |
| `lsp_navigation_flows.py` | `PromptBar`、`HoverPopup`、`lsp_chooser`、`PaneManager`（`:284-289` 登记面） | `_prompt.activate`、`_popup.{is_open, close, show}`、`_panes.{active_view, views_for}`（views_for 结果仅用于 `.refresh()` 与几何读取） |

`PaneManager.snapshot` 返回 `tuple[NodeSpec, int] | None`、`restore(spec, active_ordinal, resolve_doc)`（`editor_components/panes.py:326-352`）——`NodeSpec` 属 L1 `session_snapshot.py`，可进 flows 签名（向下边）。

## 三、改动设计（统一模式）

**模式**：动词在 `editor_compose.py` 工厂内以绑定方法或闭包注入；闭包内允许触碰 L2（`editor_compose` 本就在组装层 import 组件，非 UI_FROZEN 面）；凡"verb 签名会暴露 L2 类型"者，一律在闭包内消化为基元/L1 类型返回。

### 3.1 `flows/session_flows.py`

构造参数 `panes: PaneManager`（`:159`）替换为五个动词（类型别名内联，遵守回调别名 PEP 695 纪律，别名若跨模块复用则入 `flows/__init__.py`——本组仅 session_flows 用，**模块内 type 语句**）：

```python
type PaneSnapshotFn = Callable[[Callable[[Document], int | None]], tuple[NodeSpec, int] | None]
type PaneRestoreFn = Callable[[NodeSpec, int, Callable[[int], Document | None]], bool]
```

- `self._panes.active` → `self._active_leaf()`（`active_leaf: Callable[[], Leaf]`，L1 类型）；
- `apply_doc` / `capture_active` → `apply_doc: Callable[[Leaf], None]`、`capture: Callable[[], None]`；
- `snapshot` / `restore` → 上两别名。
`editor_compose._build_session_flows`（plan-g 后位于 shell 流程段）注入 `ed.panes.snapshot` 等绑定方法。删除 `:25` import。

### 3.2 `flows/document_flows.py`

- `attach_pane_stack(panes, completion)` 改为 `attach_pane_stack(show_doc, active_leaf, document_closed, completion)`（`completion` 仍为 `CompletionFlows`，L3 同层保留）；
- `explorer_tree: ExplorerTree` 参数 → `refresh_explorer: Callable[[], None]`（闭包 `lambda: ed.explorer_tree.refresh_tree()`，若 refresh_tree 有参按实签名收敛）+ `focus_explorer: Callable[[], None]`；
- `prompt_bar: PromptBar` 参数 → `activate_prompt: Callable[[str, str, str, Callable[[str], None], Callable[[str], None]], None]`（`activate(mode, initial, placeholder, on_submit, on_changed)` 全基元+回调，参数名以现调用点为准展开）；
- 删除 `:28-30` 三行 import；`reveal_explorer` 等既有回调参数不动。

### 3.3 `flows/lsp_navigation_flows.py`

- `_prompt.activate` → 同 3.2 的 `activate_prompt` 动词（别名此模块独立定义，勿建跨 flows 共享 context 记录——§三.8 红线）；
- `_popup.{is_open, close, show}` → `popup_open: StateQuery`、`popup_close: Callable[[], None]`、`popup_show: Callable[[str, int, int], None]`（内容 + 行列基元；执行者核实 `HoverPopup.show` 实签名后在闭包内完成 markup/几何转换——**若 show 需要 L2 专属参数对象，转换逻辑落在 editor_compose 闭包，flows 签名保持基元**）；
- `_panes.{active_view, views_for}` → `refresh_doc_views: Callable[[Document], None]`（闭包 = `for v in ed.panes.views_for(doc): v.refresh()`）与 `active_view_info: Callable[[], tuple[int, int] | None]`（几何读取按实际用途收敛为基元组）；
- `lsp_chooser` 构造 → `show_locations: Callable[[list[LspLocation], str], None]` 动词，`LspChooserScreen` 构造移入 editor_compose 闭包（`LspLocation` 为 L0 `editor_lsp` 类型，可进签名）；
- 删除 `:284-289` 登记面对应的四行 import。

### 3.4 登记表与守卫

- `tests/test_architecture.py`：`UI_FROZEN_FILES` 删 3 键；`UI_FROZEN_REPAYMENT` 同批删 3 键（守卫 `test_ui_frozen_files_carry_repayment_paths` 双向核对）；`test_collaborators_keep_widget_coupling_frozen` 自动执法"删除 import 后若回潮必须重新登记"；
- 规则 R11 正文的 flows 枚举同步（去 3 名，注记"arch-audit plan-h 偿还，ledger 记录偿还事实"——ledger 追加"已解耦（2026-12-18）"条目，兑现 plan-d 退出条款）。

## 四、新增/修改测试

### 4.1 新增 `tests/test_flows_ui_verbs.py`

| 用例 | 前置/操作 | 断言 |
|---|---|---|
| `test_session_flows_stores_and_restores_via_verbs_only` | fake 动词（记录入参、返回预制 `tuple[NodeSpec, int]`）构造 `SessionFlows`（**不传任何 L2 对象**）；act：save 路径 | snapshot 动词收到 doc-index 回调且返回值进入编码；restore 路径动词按 `(spec, ordinal, resolve)` 收到原值 |
| `test_document_flows_open_refreshes_explorer_via_verb` | fake `refresh_explorer` 计数；act：`open_path` 完成（fake session/document） | 动词被调 ≥1 次；模块源码无 `editor_components` import（AST） |
| `test_lsp_navigation_show_locations_verb_receives_primitives` | fake `show_locations`；act：find_references 结果派发（fake client 返回预制 `LspLocation` 列表） | 动词收到 `(list[LspLocation], str)`；无 chooser 类型泄漏进 flows 签名（`inspect.signature` 参数注解 AST 文本断言不含 `editor_components`） |
| `test_three_flows_have_no_editor_components_import` | AST 扫三个文件 | `ImportFrom.module` 无 `yate.editor_components` 前缀（本计划核心断言，三文件×正反路径：其余 flows 文件仍允许，不误伤） |

### 4.2 行为保持回归（不得改断言）

`tests/test_session_persistence.py`、`tests/test_session_commands.py`、`tests/test_lsp_navigation_flows.py`、`tests/test_quickfix_providers.py`、`tests/test_overlay_flows_hex.py`、`tests/test_app_session*.py`（如有）+ smoke 全场景。注入面变化只允许改**测试构造 helper**（如 fixture 里以 `ed.panes.snapshot` 换绑定时动词的等价写法）。

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -m pytest tests/test_flows_ui_verbs.py tests/test_session_persistence.py tests/test_session_commands.py tests/test_lsp_navigation_flows.py -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
python -m tools.smoke_test run --jobs 4
```

判定：全退出码 0；`UI_FROZEN_FILES` 键数 == 12（`.venv\Scripts\python.exe -c "import tests.test_architecture as t; print(len(t.UI_FROZEN_FILES))"`，仓库根执行）；三 flows 文件 grep `editor_components` 为空。

## 六、风险与回滚

- 风险 1：动词化后 pane 树操作的返回值语义漂移（`restore` 返回 bool 分支、`snapshot is None` 剪枝分支）→ §4.1 用例正反路径双钉（None 返回 → 不落盘；False → 错误提示路径）；
- 风险 2：`HoverPopup.show` / `PromptBar.activate` 实签名含 L2 专属参数 → 决策规则已定（闭包内转换，flows 只见基元）；执行时若发现转换需要状态（如 popup 缓存键），停下上报而非把 L2 类型塞进签名；
- 风险 3：`document_flows` 与 plan-g 的工厂拆分交互（attach 二段构造）→ 本波在 g 之后，attach 点已固化于 `_build_shell_flows_and_late_bindings`；
- 回滚：`git revert <plan-h commit>`（三 flows + editor_compose 注入 + 登记表 + 新测试单提交；UI_FROZEN 键随 revert 复原）。
