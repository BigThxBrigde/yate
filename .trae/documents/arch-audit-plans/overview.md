# arch-audit（IL3XKW 全仓库架构审核修复）总纲

- 来源 issue：Gitee IL3XKW（转录见 [`../../reviews/2026-12-18-arch-audit-il3xkw.md`](../../reviews/2026-12-18-arch-audit-il3xkw.md)）
- 基线：`master` 23290414；工作分支 `feature/ref-arch-audit`
- 判定：复杂任务（≥3 文件、跨层 L0-L3、多方案选型、需调研）→ 按 `plan-before-execute.md` §一与 `task-orchestration.md` §二走闭环，子计划拆分落盘本目录。

## 一、目标与非目标

### 目标

1. 对 issue 的 6 MAJOR + 10 MINOR 全部 16 项发现给出修复或裁决归属（M1-M6、m1-m10 无遗漏）；
2. 消除守卫面复制（M2）、恢复治理机制的约束力（M3/M4/M5/M6）、瘦身 L3 组装层（M1/m8）、完成小步清理（m1-m7）；
3. 全程行为保持（除 m1 的 `:set` 警告文案合并与 m4 的公开别名更名外，无用户可见行为变化），每波可独立验收、独立提交。

### 非目标

- 不新增 `Protocol`（R2）、不引入 `TYPE_CHECKING` / 未登记 `Any`（R6 / ANY_REGISTRY）、不建中央接口层或共享 context 类型（§三.1 红线、§三.8）；
- 不做存量文档批量归档搬迁（M6 裁决：本波只立约定，理由见 §四裁决 5）；
- 不改 `session.py` 双职责（m9：观察项，评估结论登记于 plan-g，不单独立项）；
- 不触碰 `UPWARD_EDGES_FROZEN`（保持空集）、不放宽任何既有守卫语义——只收敛与收紧。

## 二、取证事实清单（2026-12-18 实测，守卫口径 `splitlines()`）

> 本节是全部子计划的事实来源；与 issue 文本不符处以本节为准（差异已标注）。

### 2.1 行数实测

| 文件 | 实测 | issue 口径 | 差异 |
|---|---|---|---|
| `yate/editor.py` | 1060 | 1060 | 一致 |
| `yate/editor_compose.py` | 569 | 569 | 一致 |
| `yate/editor_dispatch.py` | 302 | — | — |
| `yate/session.py` | 761 | 761 | 一致 |
| `yate/config.py` | 696 | — | — |
| `yate/commands.py` | 889 | 889（豁免表） | 一致 |
| `yate/keymaps/vim.py` | 1771 | 1771 | 一致 |
| `yate/editor_core/buffer.py` | 1565 | 1565 | 一致 |
| `yate/editor_lsp/manager.py` | 1275 | 1275 | 一致 |
| `yate/editor_lsp/sync.py` | 160 | — | — |
| `yate/editor_components/view.py` | 977 | 977 | 一致 |
| `yate/editor_components/file_manager/screen.py` | 1051 | 1051 | 一致 |
| `yate/editor_syntax/langdefs.py` | 841 | 841 | 一致 |
| `tests/test_architecture.py` | **2415** | 2416 | -1（尾行口径） |
| `tests/test_lsp.py` | **3447** | 3448 | -1（同上） |
| `.trae/rules/architecture-boundaries.md` | 903 | 903 | 一致 |

### 2.2 守卫面实测（`tests/test_architecture.py`）

- 51 个 `def test_*` 守卫（与 issue 一致）；7 条键位漂移守卫位于 `:1807`（hover）、`:1845`（lsp_navigation）、`:1922`（quickfix）、`:1980`（macro）、`:2035`（soft_wrap）、`:2074`（jumplist）、`:2171`（toggle_comment）——同一 AST 骨架，仅三处差异（常量集合 / 禁字面量 / 运行时期望），另含两处可选附加断言（jumplist 的 `key_label` 断言、jumplist/toggle_comment 的 `keys.py` 模块级常量归属断言）；
- `UI_FROZEN_FILES` 15 键（`:203-297`，与 issue 一致）；flows/ 共 20 个流程模块（不含 `__init__.py`），其中 **15 个** import `editor_components`（75%，与 issue 一致）；
- `SIZE_EXEMPT_FILES` 8 键（`:444-453`）、`SIZE_EXEMPT_LINE_COUNTS` 8 键（`:459-468`）、`MAX_SOURCE_LINES = 800`（`:361`）；
- `ANY_REGISTRY` 实测 **7 键**（`:2293-2315`）；规则文本 `architecture-boundaries.md:683` 写"初始为 … 10 个符号键"——**漂移证实**（M5）；
- 命名守卫：`BANNED_SUFFIXES = ("Feature", "Host", "Ops", "Delegate", "Controller")`（`:350`），`BANNED_SUFFIX_WHITELIST = {"PaneHost"}`（`:351`）——issue M3 建议的 `PaneOps` **直接违反命名守卫**；
- `flows/__init__.py` 零子模块 import **无守卫**（全 tests/ 检索无对应断言）——plan-e 需补；
- `test_size_exemption_line_counts_match_rule`（`:1047-1064`）当前三方比对：规则 §三.7 表文本 × `SIZE_EXEMPT_LINE_COUNTS` × `splitlines()` 实测；
- `test_editor_size_exemption_is_registered`（`:2149-2168`）硬编码 `len(SIZE_EXEMPT_FILES) == 8`。

### 2.3 组装层实测

- `yate/editor.py`：47 条类属性注解（`:121-166`），其中 20 个流程类型属性（19 个 `*Flows` + `lsp_sync: LspSync`）；`Assembly order:` 注释 `:202-230` 实测 **29 行**（issue 写 28）；`__init__` 组装调用 `:231-238` 共 8 行；
- `yate/editor_compose.py`：8 个 `_build_*` 工厂（`:79/:140/:149/:180/:197/:306/:523/:546`）；`_build_pane_stack` `:306-520` 实测 **215 行**，构造 PaneManager、PaneHost、HoverFlows、MouseFlows、PromptFlows、OverlayFlows、NavigationFlows、QuickFixFlows、LspNavigationFlows、FileManagerFlows、LspSync、ShellFlows、CompletionFlows 并做 3 处晚绑定（`attach_pane_stack` / `explorer_tree.window_prefix` / `window_flows.on_chord_change`）；
- `OverlayFlows.__init__`（`yate/flows/overlay_flows.py:46-68`）实测 **20 参数**；`DocumentFlows.__init__`（`yate/flows/document_flows.py:67-83`）实测 **14 参数**；
- L2 调用点枚举（M3 解耦面）：
  - `session_flows.py`：`self._panes.{apply_doc, capture_active, snapshot, restore, active}` 共 5 个 API；
  - `document_flows.py`：`panes.{active×3, show_doc×3, document_closed×1}`、`explorer_tree.{refresh_tree×4, focus×1}`、`prompt_bar.activate×2`（`completion.close×4` 属 L3→L3，不在解耦面）；
  - `lsp_navigation_flows.py`：`_prompt.activate×1`、`_popup.{is_open, close, show}`、`_panes.{active_view, views_for}`。

### 2.4 m2 异步基础设施实测

- 同形 `loop.call_later` debounce **4 处**：`editor_lsp/manager.py:578`（L0）、`flows/hover_flows.py:104`、`flows/prompt_flows.py:81`、`flows/completion_flows.py:149`；`editor_components/highlighting.py` 用的是 Textual `set_timer`（`:125/:394`），**不同机制且属 L2**；
- `Bound ``App.run_worker``` 注释逐字 **7 处**（issue 写 6）：`flows/window_flows.py:110`、`shell_flows.py:44`、`lsp_sync.py:48`、`lsp_navigation_flows.py:125`、`hover_flows.py:46`、`document_flows.py:84`、`completion_flows.py:70`（定义处 `flows/__init__.py:35` 不计）；
- staleness token 模式：3 个 flows 文件 22 处命中（`lsp_navigation_flows.py` 10、`hover_flows.py` 8、`completion_flows.py` 4），约 13 个语义位点（bump/check）与 issue 一致。

### 2.5 M6 文档面实测

- `.trae/documents/`：**657 个 md**（issue 写 656，file-watch 转录文档入库后+1）/ 6.98 MB / 根级 215 个 / 子目录 72 个；
- 互链规模：documents 内部 328 个文件含相对 `.md` 链接共 **1253 条**；`.trae/rules|reviews|agents` 与 `yate/docs` 对 `documents/` 的外部引用 **409 处**；
- `tools/pack/wiki/sources.py:139-172`：`_collect_trae_dir` 以 `rglob("*.md")` 递归收集，`documents/` 嵌套目录的第一级目录名直接成为 wiki 页面分组与路径——整体迁 `archive/` 会改变全部归档文档的 wiki URL 与站内锚点。

### 2.6 其它

- `m6`：`yate/cli.py:316-346` 是安装面（`--install-extension/--uninstall-extension/--list-extensions`），`tools/yxp/cli.py` 是制包面（`--create/--pack/--verify`）——**功能互补而非重叠**（issue 表述偏重），修复收敛为 docstring 分工注明；
- `m7`：`tests/test_lsp.py` 3447 行、91 个用例、5 个辅助类（`FakeReader/FakeProc/ServerHarness/FakeClient/ManagerSession`）、12 个 section 注释（framing / loopback fake server / fake client / manager core / python extension discovery / best-effort notifications / sync kind / incremental didChange / path gate / retarget / wire-level frame capture / teardown spawn gates）；
- `tests/conftest.py:240-258` autouse 重定向 home（测试口径基线）；
- `m10`：`git worktree prune` 已在环境准备阶段完成，无代码改动，标记完成。

## 三、发现 → 子计划映射

| 发现 | 处置 | 子计划 | 波次 |
|---|---|---|---|
| M2 键位守卫 7 连复制 | 参数化 helper 收敛 | `arch-audit-keyguard-convergence-plan-a.md` | wave-1 |
| m1 OPTION_SPECS 表外逻辑 | aliases 推导 / large_file 收表 / 双文本合并 / theme provider 钩子 | `arch-audit-option-spec-residue-plan-b.md` | wave-1 |
| m3 sync 撞名 + m4 `_WelcomeRow` 泄露 + m5 theme 门面直引 | 更名 / 公开别名 / 门面统一 | `arch-audit-naming-facade-cleanup-plan-c.md` | wave-1 |
| M5 三方同步冗余 + M6 规则编年史 + M3 治理语义 + M4 增量预算条款 | 单一事实源 + ledger 迁移 + 偿还登记 | `arch-audit-governance-single-source-plan-d.md` | wave-2 |
| m2 flows 异步基础设施 + m6 yxp 双 CLI 分工 | helper 落地 + 迁移 + docstring | `arch-audit-flows-async-infra-plan-e.md` | wave-2 |
| m7 `test_lsp.py` 拆分 | 按域拆 6 文件 + 共享 fixture 上移 conftest | `arch-audit-test-lsp-split-plan-f.md` | wave-2 |
| M1 组装层膨胀 + m8 顺序注释流水账 | compose 单入口 + 子工厂拆分 + frozen dataclass 注入 | `arch-audit-editor-assembly-slim-plan-g.md` | wave-3 |
| M3 flows UI 解耦（最贵 3 个） | 动词注入替代 L2 直引，UI_FROZEN 缩名单 | `arch-audit-flows-ui-decouple-plan-h.md` | wave-4 |
| M4 `manager.py` 行为保持型拆分 | 请求编排迁出 `requests.py` | `arch-audit-lsp-manager-split-plan-i.md` | wave-4 |
| m9 session.py 双职责 | 观察项，评估结论登记于 plan-g §六，不单独立项 | — | — |
| m10 worktree prune | 环境准备阶段已完成 | — | — |

## 四、关键选型裁决（含否决理由）

1. **M2（采纳 + 加强）**：抽 `_assert_shared_key_bindings(required, forbidden, runtime, labels=(), keys_owned=())` 参数化 helper，7 条守卫各缩为数据驱动 5-10 行；否决"删除冗余守卫只留运行时断言"（丢失 AST 侧防字面量漂移能力）；否决"pytest.mark.parametrize 7 元组"（元组本身仍是 7 份复制的变体，且丢失 docstring 语义）。补 1 条 helper 判别力负向演练用例。
2. **M1（部分采纳）**：采纳"冻结 dataclass 注入"（沿 `KeyUi` 先例，§三.2 明文允许 `*Ui` 记录）与"`_build_pane_stack` 拆三个子工厂"；**否决字面的"声明式数据表 + `Editor.__init__` 遍历表 setattr"**——setattr 装配丢失 pyright 对"注解类型 × 实际赋值"的静态核对，且表 DSL 向 §三.1 中央接口层红线靠拢；替代形态：`editor_compose.compose_editor()` 单入口 + 模块级有序工厂清单 `ASSEMBLY_STEPS: tuple[AssemblyStep, ...]`（frozen dataclass：步骤名 + `Callable[[Editor], None]` 类型化工厂），顺序即数据、赋值仍静态可查。
3. **M3（改名采纳）**：issue 建议的 `PaneOps` **违反命名守卫**（`BANNED_SUFFIXES` 含 `"Ops"`）；"注入 L2 侧门面对象"亦否决——新类仍居 L2，flows import 它等于耦合换址不减。**采纳 §四既定机制"动词=绑定方法注入"**：把 PaneManager/PromptBar/ExplorerTree/HoverPopup 的用法收敛为 `Callable` 注入（签名只出现 L0/L1 类型与基元），三个 flows 的 `editor_components` import 全部删除、`UI_FROZEN_FILES` 键出名单。治理语义（限期偿还 + `UI_FROZEN_REPAYMENT` 登记守卫）归 plan-d。
4. **M4 阈值分层（否决，实测依据）**：L0/L1=700 将新增 6 个 yate 越线（`editor_term/pty_proc.py` 788、`editor_term/emulator.py` 780、`editor_syntax/ts_backend/backend.py` 765、`session.py` 761、`editor_lsp/client.py` 740、`logs.py` 720）+ 2 个 tools 越线（`smoke_test/harness.py` 773、`screenshots/scenarios.py` 726）——豁免名单从 8 膨胀到 13+，恰是 M4 要治的"常态化豁免"；L2/L3=900 则给 800-900 增长带（`manual.py` 776 / `palette.py` 775 / `panes.py` 774）放行空间，`commands.py` 889 只是"名义出名单"而非变短。**保留 800 单阈值**，改采：增量预算条款（plan-d 规则文本）+ `manager.py` 拆分（plan-i）+ `editor.py` 组装瘦身（plan-g）。
5. **M6 documents 归档（缩小范围，裁决为"立约定不动存量"）**：实测 1253 条内部互链 + 409 处外部引用 + `tools/pack/wiki/sources.py` 按目录名生成 wiki 分组路径——批量迁 `archive/` 需重写全量链接且改变已发布 wiki URL 面，风险收益失衡。本波：规则中立归档约定（合并满 90 天的 `<task>-plans/` 目录迁入 `documents/archive/`，新文档一律遵守）+ 规则正文瘦身与 ledger 迁移（纯文档、可验收）。
6. **m2（范围修正）**：helper 落 `flows/__init__.py` 后，L0（`manager.py`）与 L2（`highlighting.py`）的 debounce 位点**不可迁移**——向上 import L3 违反层秩守卫（`test_no_unregistered_upward_imports`），且 `highlighting.py` 用的是 Textual `set_timer` 另一机制。迁移面收敛为 3 个 flows 文件；`manager.py` 位点保持并注记。补 `flows/__init__.py` 零子模块 import 守卫（现状无守卫）。
7. **m6（降级）**：实测两 CLI 功能互补（安装面 vs 制包面），不存在 parser 收敛需求；只做 docstring 分工边界注明，否决"超集合并"（会把 dev 工具面塞进产品入口）。

## 五、执行波次表（task-coordinator 并行调度的唯一依据）

| 波次 | 子计划 | 并行性 | 触及文件面（独占清单见各子计划） | 验收命令要点 |
|---|---|---|---|---|
| wave-1 | plan-a ∥ plan-b ∥ plan-c | 三者文件互不重叠 | a: `tests/test_architecture.py`；b: `yate/config.py` `yate/commands.py` `yate/yaterc_options.py` + 对应 tests；c: `yate/editor_lsp/` `yate/editor_components/` + lsp 相关 tests | 各自 targeted pytest + `tests/test_architecture.py -q`；b/c 加全量 `-n auto` |
| wave-2 | plan-d ∥ plan-e ∥ plan-f | 互不重叠（d 完成后 test_architecture.py 才允许 e/f 之外触碰；e 限 flows/ 与 cli docstring，f 限 tests/test_lsp*） | d: 规则文件 + ledger + `tests/test_architecture.py`；e: `yate/flows/__init__.py` 等 3 flows + 两 CLI docstring；f: `tests/test_lsp.py` 拆分 | d: `test_architecture.py -q`；e/f: 全量 `-n auto` |
| wave-3 | plan-g | 单独执行 | `yate/editor.py` `yate/editor_compose.py` `yate/flows/overlay_flows.py` `yate/flows/file_manager_flows.py` `yate/flows/__init__.py` + 守卫 | 全量门禁 + `python -m tools.smoke_test run --jobs 4` |
| wave-4 | plan-h ∥ plan-i | h 限 flows 3 文件 + editor_compose 注入点 + UI_FROZEN 登记；i 限 `editor_lsp/` | 互不重叠 | 全量门禁 + smoke（h 涉 UI 注入面）|
| wave-5 | 收尾门禁（主代理） | — | 回填文档 | §七 五条命令 |

波次间串行：上一波全部子计划验收命令退出码 0 才进入下一波。每子计划完成即按 `git-commit-message.md` 单独提交（`test(arch)` / `refactor(editor)` / `docs(rules)` 等）。

## 六、依赖关系图

```mermaid
flowchart LR
    A[plan-a M2 守卫收敛<br/>wave-1] --> D[plan-d M5+M6+治理<br/>wave-2]
    B[plan-b m1 选项表<br/>wave-1] --> D
    C[plan-c m3/m4/m5 清理<br/>wave-1] --> D
    D --> E[plan-e m2/m6<br/>wave-2]
    D --> F[plan-f m7 test_lsp 拆分<br/>wave-2]
    E --> G[plan-g M1/m8 组装瘦身<br/>wave-3]
    F --> I[plan-i M4 manager 拆分<br/>wave-4]
    G --> H[plan-h M3 flows 解耦<br/>wave-4]
    D -.规则文本先行.-> H
    D -.单一事实源先行.-> G
    H --> Z[wave-5 收尾门禁]
    I --> Z
```

- plan-d 先于 g/h/i：行数/名单登记改为以 `SIZE_EXEMPT_LINE_COUNTS` 为唯一事实源后，后续波次触碰豁免文件只需回填一处；
- plan-e 先于 plan-g：`ScreenStackUi` 记录落位 `flows/__init__.py` 的词汇表职责扩展在 e 中先立 docstring 口径，g 追加记录类型；
- plan-g 先于 plan-h：h 的动词注入点在 g 拆分后的子工厂内进行，避免二次冲突。

## 七、收尾门禁清单（主代理，wave-5，引用 task-orchestration §二.7）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
```

全部退出码 0；并行 flake 一律 `-n 1` 复核并修用例（`python-coding-style.md` §4.7）。

## 八、风险清单与回滚总路径

| # | 风险 | 等级 | 缓解 | 回滚 |
|---|---|---|---|---|
| 1 | plan-a 收敛后守卫判别力下降（漏报字面量漂移） | 中 | helper 负向演练用例 + 收敛前后各键位断言逐条对照表（plan-a §5） | `git revert` 单提交 |
| 2 | plan-g 组装重构引入启动序变化 | 高 | 行为保持纪律：工厂体零逻辑改动只挪调用序；smoke 全场景 + `tests/test_app_*.py` 回归 | `git revert`（g 独立提交） |
| 3 | plan-h 动词注入漏改调用点（运行期 AttributeError） | 中 | 每 flow 先补"注入面清单×调用点"对照测试；UI_FROZEN 键删除即守卫回归 | `git revert` |
| 4 | plan-i 拆分破坏 `_clients/_open` 封装（豁免理由） | 中 | 只迁"纯请求编排函数"（参数注入 client/state，沿 `sync.py::dispatch_change` 先例）；`test_lsp_*` 全量回归 | `git revert` |
| 5 | plan-d 规则瘦身误删规范条款 | 中 | 迁移前后条款计数对照 + `test_architecture.py` 引用面 grep 清单 | `git revert`（纯文档） |
| 6 | plan-b 双文本合并改变用户可见警告 | 低 | 变更点显式列入验收断言；手册双语面 grep 确认无引用 | `git revert` |
| 7 | 豁免文件行数联动（c/g/i 触碰 view.py/manager.py/editor.py） | 低 | 每子计划含"行数同步"步骤（d 后只回填 `SIZE_EXEMPT_LINE_COUNTS` 一处） | 守卫即红，当场修 |
| 8 | 并行波成员互扰（pilot/冒烟时序 flake） | 低 | 波内文件独占 + 验收命令含 `-n 1` 复核条款 | 主代理串行重跑 |

全局回滚：每子计划一笔独立提交，任何一波验收红且无法当场修复 → `git revert` 该子计划提交，波次冻结并回报，不得带红进下一波。

## 九、提交纪律

按 `task-orchestration.md` §二「提交纪律」：每子计划完成即单独提交，`type(scope)` 英文（预期：`test(architecture)`、`refactor(editor-compose)`、`refactor(editor-lsp)`、`docs(rules)`、`chore(tests)` 等）；只提交不推送。
