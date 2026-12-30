# dead-code-sweep 全仓死代码/死注释/无用文档清理 — 方案

> 闭环流程步骤 2【方案】产物。无人值守任务：用户显式指令「进入无人值守，无须过问」，
> 【批准】按通过处理（先例：unused-symbols-cleanup-plans/overview.md §七 D3）。
> 分支 `feature/ref-dead-code-sweep`（parent `master` @ `61aee759`，与 origin/master 同步），
> worktree 独立 `.venv` 已自证（`import yate` 指向本 worktree）。

## 一、目标与非目标

**目标**

1. 全仓（`yate/` / `tools/` / `pack/` / `tests/`）静态扫描未被引用的定义与常量，
   逐条源码回读 + 全仓 grep 复核后，能安全删除的全部删除，并同步修正关联 docstring。
2. 扫描注释面（含 Lua）与标记面（TODO/FIXME/deprecated/legacy 等），确认死注释并清理；
   合法语义说明与登记性叙述保留并登记。
3. 扫描文档面（根 README×2、FEATURES×2、yate/docs 双语对、in-app manual×2、
   screenshots 画廊、冒烟基线、扩展示例、yaterc.example）的死链/孤儿/过期引用；
   `.trae/documents` 归档资格按 90 天规则逐目录判定。
4. 产出「保留登记表」（契约类误报逐条分类）与「删除清单」，数量可对账。

**非目标**

- 重命名、性能优化、架构调整、行为改动（纯删除 + docstring 一致性维护）；
- 未使用导入/变量专项（pyright strict `reportUnusedImport` / `reportUnusedVariable`
  已是零诊断硬门槛，存量即零）；
- 引入 linter（ruff/vulture 入 pyproject）或改动门禁配置（探针工具只装在 worktree venv）；
- `.trae` 存量死链批量修复（arch-review C5 裁定「存量随下次修改迁移，不批量清理」）；
- `.trae/reviews`、根级单计划文档的清理（doc-conventions §一 归档条款只定义
  `<task>-plans/` 目录，根级文件无归档规则，不发明规则）。

## 二、备选方案与否决理由

| 方案 | 内容 | 裁决 | 否决理由 |
| --- | --- | --- | --- |
| A | 按 vulture/AST 粗扫结果直接全删 | **否决** | 粗扫含大量契约类误报（Textual `BINDINGS`/`@on`/watcher、pytest fixture、pymarkdown 插件命名约定、kwarg 消费的 dataclass 字段），直接删会 `TypeError` / 丢功能；前例 unused-symbols-cleanup 已证明逐条复核是唯一安全路径 |
| B | 引入 vulture 进 pyproject 设告警长期执法 | **否决** | 非目标；本仓 pyright strict + 65 条架构守卫已覆盖大部分死码形态，告警面收益低、误报面大 |
| C | 只删 `yate/` 产品代码，外围不动 | **否决** | 用户要求全仓扫描；tools/pack/tests 的死 helper 同样是维护负担 |
| D | AST 探针（Name/Attribute Load + 字符串常量 + 形参名索引）→ 逐条源码回读 + 全仓 grep 复核 → 保留登记 → 分波删除 → 全量门禁 | **采纳** | 唯一同时满足「能删则删」「契约类登记」「可对账」「零行为改动」的路线；与前例 IKTR5Q 同构 |

## 三、事实基础（实测取证，非估计）

### 3.1 领会与扫描方法

- 前例消化：`unused-symbols-cleanup-plans/overview.md`（IKTR5Q，2026-11-08，
  12 删 / 1243 保留，其删除项为形参签名级，与本轮定义级互补不重叠）；
  `../reviews/2026-12-28-full-repo-audit-r4.md`（r4 MINOR/SUGGESTION 均为性能/登记项，
  非死码，!171 已闭环）；full-repo-sweep-plans / closure-sweep-plans 为旧清扫，主题不同。
- 探针（worktree 本地临时脚本，收尾删除）：全仓 516 个 `.py` 收集
  Name/Attribute Load 计数 + 字符串常量（含 docstring）+ 函数形参名 + import 图，
  对 top-level/嵌套 def、class、模块常量、PEP 695 type 别名逐个判定零引用。
- 复核：每个候选全仓 grep（含字符串引用 / `cast("X", ...)` 引号注解 / getattr 动态引用）
  + 源码回读上下文；三路只读 Explore 子代理分区扫注释/文档/外围，主代理逐条复证。

### 3.2 数量对账

| 域 | 候选定义 | 判定删除 | 判定保留（契约/误报） |
| --- | --- | --- | --- |
| `yate/` | 47 | 19（6 组，见 4.1） | 28 |
| `tools/` | 21 | 4（3 组） | 17 |
| `pack/` | 1 | 1 | 0 |
| `tests/` | 57 | 4（2 组） | 53 |
| 合计 | 126 | **28（12 组）** | **98** |

- 死模块（从未被 import 的 `.py`）：**0**。
- 死文件面：**0**（双语手册 9 对齐全、截图画廊与文件集双向一致、
  冒烟 129 场景 vs 121 基线 0 孤儿（8 个无快照场景为 check-only 设计））。
- `.trae/documents` 归档：75 个 `<task>-plans/` 目录按「目录最后提交日」倒序实测，
  最老 8 个为 2026-10-05..10-08（code-review-fix / remove-inline-default-css /
  theme-layer-refactor / theme-ownership-refactoring / ctrlp-preview / fancy-sym /
  big-module-split / abs-import-api-style）。今日 2026-12-30 距其 86..89 天，
  且规则口径是「功能合入 master 满 90 天」（文档回填常晚于合并，合并主题与目录名
  映射不干净，无法诚实归因）→ **本轮 0 个目录可无条件归档**，登记后续批次（§六）。
- 注释/标记面：yate/ 与 tools/ 均无注释掉的代码块（三路扫描 + 主代理复核一致）；
  TODO/FIXME/legacy/deprecated 命中逐条分类见 §4.3。

## 四、判定口径与登记表

### 4.1 删除清单（计划 12 组 / 28 符号；实删 9 组，撤回见 §八 D2/D3）

| # | 文件:行 | 删除内容 | 死亡证据（全仓零引用，AST + grep 双口径） |
| --- | --- | --- | --- |
| 1 | `yate/logs.py:330-333,335-338` | `CrashService.err_path` / `had_crash` 两个 property | 零 Name/Attribute Load、零字符串引用；测试走 `build_err_path` 与 `_err_path` 内部属性 |
| 2 | ~~`yate/editor_components/icons.py`~~ | **用户指令撤回，未删除**：11 个 glyph 常量（CHEVRON_DOWN / SAVE / CODE_FORK / BAN / ARROW_RIGHT / TRIANGLE_RIGHT / TRIANGLE_LEFT / LINE_NUMBERS / LIGHTNING / EYE / CLOCK）已原样恢复至 master 内容 | 静态判定「零引用」成立，但按用户 2026-12-30 指令保留完整 glyph 面；见 §八 D3 |
| 3 | `yate/editor_lsp/manager.py:68` | `TRIGGER_CHARACTER` 常量 | 零引用；补全请求只发 `TRIGGER_INVOKED` |
| 4 | ~~`yate/keyproto/chords.py`~~ | **用户指令撤回，未删除**：6 个 VK 常量（VK_OEM_1 / VK_OEM_PLUS / VK_OEM_COMMA / VK_OEM_MINUS / VK_OEM_PERIOD / VK_OEM_7）已原样恢复至 master 内容 | 静态判定「零引用」成立，但按用户 2026-12-30 指令保留完整 VK 表；见 §八 D3 |
| 5 | `yate/editor_components/file_manager/model.py:142-156` | `RowSpec` 数据类（含 `is_marked` 字段） | 零 Name Load（构造/注解均无）；screen.py 已直接构建行数据 |
| 6 | `yate/editor_components/theme/themes.py:499-504` | `_MAPPED_COLOR_FIELDS` 常量；同步改写 `:506` `_OPAQUE_FIELDS` 文档引用 | 校验已改走 `_COLOR_FIELDS`（:494），该子集零引用 |
| 7 | `tools/mdlint/batch.py:161-165` | `run_batches` 函数；同步改写 `:200` fix_texts docstring 的 twin 引述 | 零引用；发布器走 `fix_texts` / `iter_batches` |
| 8 | `tools/smoke_test/harness.py:397-399` | `current_app` helper | 零引用（场景经 `new_app` / `submit_app` 持有句柄） |
| 9 | `tools/smoke_test/scenarios/diffview.py:36-37` | `_CLEAN_HINT` 常量及其注释 | 零引用（场景只断言 `_UNSAVED_HINT`） |
| 10 | ~~`pack/_common.py:121-123`~~ | **评审轮撤回，未删除**：`pack/yate.spec:74` 与 `pack/yate-onefile.spec:63` 经 `inputs.pkg_path("__main__.py")` 消费该方法（`.spec` 不在 `.py` 探针扫描面，属取证盲区），删除将打断两个 PyInstaller 构建入口；方法与两处 docstring 引述已原样恢复（与 master 逐字节一致） | 原「零引用」判定错误——spec 消费走方法（closure-sweep R10 统一到方法），非模块级 `_pkg_path`；见 §八 D2 |
| 11 | `tests/test_cli.py:468-471` | `_THEME_FIXTURES` 元组及反静态分析注释 | 元组零引用；fixture 本体由 pytest 参数名解析（下方两测试），元组只为消警 |
| 12 | `tests/lua_game_harness.py:262-265,318-320` | `GameRuntime.load_entry` 方法 + `read_module_file` 函数 | 零引用；测试经 `launch()` / `bundled_source()` 直达 |

**连带动作（一致性维护，非逻辑改动）**：删除后因 pyright strict `reportUnusedImport`
新变未用的 import 一并删除；被删符号的 docstring 引述（`:func:` / `:meth:` 交叉引用）
同步改写；不改任何可执行行为。

### 4.2 保留登记表（98 项契约类，分类汇总）

| 类别 | 数量 | 代表 | 保留理由 |
| --- | --- | --- | --- |
| Textual 框架消费面 | 20 | `YateApp.ENABLE_COMMAND_PALETTE`、9 处 `*.BINDINGS`、`get_theme_variable_defaults`、`DocBody.get_content_height(@override)`、`DiffScreen._pane_changed(@on)` | Textual 按 name/reactive/message 装饰器反射调用 |
| Textual 驱动契约 | 1 | `YateWindowsDriver.start_application_mode(@override)` | Textual driver 生命周期内部调用，docstring 钉住 8.2.8 行为基线 |
| LSP 协议完整性 | 2 | `DiagnosticSeverity.INFORMATION/HINT` | IntEnum 按 wire int 动态构造，枚举值域必须完整 |
| dataclass 字段（kwarg 消费，探针盲区） | 8 | `Theme.gutter_bg` / `syn_*`（STR 标记者经映射消费） | `gutter_bg=` 在三处内置主题 kwarg 实参中出现 |
| pytest 面具 | 55 | autouse fixture、`Test*` 类、`pytestmark`、`_FakeCoord._fields_`（ctypes）、装饰器注册的测试 handler | pytest/ctypes/装饰器运行时解析 |
| pymarkdown 插件命名约定 | 4 | `YmChineseQuotes` 等四插件类 | pymarkdown 按插件类名自动发现加载 |
| 引号注解 / 字符串引用 | 1 | `driver_windows.py:60 EventDeliverer` | `:130` 经 `cast("EventDeliverer", ...)` 引号注解运行时消费 |
| 有意保留的兼容面 | 2 | `tools/pack/cli.py --force`（deprecated no-op，help 自述 kept for compatibility）、`wiki/run.py force` 参数 | 文档化的向后兼容 CLI/参数面，删除改变兼容契约 |
| 登记性叙述注释 | 5 | `panes.py:643` TODO(perf)（登记在案的性能债说明）、`terminal.py:200` 语义解释、`flows/overlay_flows.py:3` 模块 docstring、`editor_lsp/manager.py:553` 校验叙述、`extensions/_yate.lua` API 映射注释 | 合法语义/审计文档，非死文本 |

### 4.3 标记面分类（全部复核）

- 真 pending-cleanup：`panes.py:643` TODO(perf) —— 但其内容是已登记、有复评条件的
  性能债说明（「revisit once pane counts exceed ~8」），删除会丢失登记，**保留**。
- 历史叙述（合法）：`tools/pack/cli.py:250` unreachable 说明（含评审编号）、
  `tests/test_architecture.py:486`、`.workflow/test.yml:12-36` 等 —— 保留。
- 功能分支/协议术语：`legacy code page` / `legacy palette DOM` / `legacy encoding` 等
  为技术名词，非陈旧标记 —— 保留。
- 唯一被删的「注释形态」物：4.1 #11 的反静态分析注释（随元组一并删除）。

## 五、分步实施与波次

**波次内文件互不重叠；波次间串行，上一波验收退出码 0 才进下一波。每波单独提交。**

| 波次 | 独占改动文件 | 输出 | 验收命令（worktree，`.venv\Scripts\python.exe`） |
| --- | --- | --- | --- |
| wave-1（yate/ 6 组） | `yate/logs.py`、`yate/editor_components/icons.py`、`yate/editor_lsp/manager.py`、`yate/keyproto/chords.py`、`yate/editor_components/file_manager/model.py`、`yate/editor_components/theme/themes.py` | 删除 #1-#6 + 连带 import/docstring 清理 | `.venv\Scripts\python.exe -m pyright yate/`；`.venv\Scripts\python.exe -m pytest tests/test_crash.py tests/test_lsp_manager.py tests/test_theme_files.py tests/test_theme_palettes.py tests/test_theme_trust.py tests/test_file_manager_model.py tests/test_keymaps.py -q --cov-fail-under=0`；`git diff --check` |
| wave-2（tools/pack/tests 6 组） | `tools/mdlint/batch.py`、`tools/smoke_test/harness.py`、`tools/smoke_test/scenarios/diffview.py`、`pack/_common.py`、`tests/test_pack_spec.py`、`tests/test_cli.py`、`tests/lua_game_harness.py` | 删除 #7-#12 + docstring 改写 | `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/`；`.venv\Scripts\python.exe -m pytest tests/test_mdlint_batch.py tests/test_mdlint_cli.py tests/test_smoke_harness.py tests/test_smoke_baselines.py tests/test_pack_spec.py tests/test_cli.py tests/test_lua_games_visual.py -q --cov-fail-under=0`；`git diff --check` |
| wave-3（收尾） | 删除 worktree 探针（`probe_dead_defs.py` / `probe_fmt.py` / `probe_out.json` / `probe_err.txt` / `probe_baselines.txt`）；评审记录落盘 `.trae/reviews/2026-12-30-dead-code-sweep.md`；计划回填 | 全量门禁 + 文档 | §5.1 全量门禁 |

### 5.1 全量门禁（主代理亲自，并行口径）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
```

附加：覆盖率 ≥ 75（删除死码只会升不会降，若降即误删活码）、架构 65 守卫全绿、
冒烟全过；flake 用 `-n 1` 复核并修用例，不记「偶发」。

```mermaid
flowchart TD
    S["AST 探针 516 文件<br/>126 候选 + 0 死模块"] --> R{"逐条源码回读<br/>+ 全仓 grep 复核"}
    R -->|"12 组 / 28 符号"| D["删除清单 4.1"]
    R -->|"98 项契约/误报"| K["保留登记表 4.2"]
    D --> W1["wave-1: yate/ 6 组<br/>pyright + 定向 pytest"]
    D --> W2["wave-2: tools/pack/tests 6 组<br/>pyright 全仓 + 定向 pytest"]
    W1 --> G["验收退出码 0"]
    W2 --> G
    K --> W3["wave-3: 探针删除 + 评审记录 + 全量门禁"]
    G --> W3
    W3 --> REV["code-review-expert 评审<br/>blocker/major 迭代清零"]
    REV --> COMMIT["逐波提交，只提交不推送"]
```

## 六、风险清单与回滚路径

| 风险 | 触发信号 | mitigation | 回滚 |
| --- | --- | --- | --- |
| 契约类误删（框架反射调用） | 全量 pytest / 冒烟红 | 逐条保留登记（§4.2）；删除前 grep 双口径 | `git revert` 该波单笔提交 |
| 动态字符串引用漏检（getattr/f-strings 拼名） | 同上 | 探针已收字符串常量全量索引 + 逐条 `cast("` / getattr grep | 同上 |
| 删除后 import 变未用 | pyright reportUnusedImport | 连带删除（§4.1 连带动作） | 补删或 revert |
| docstring 引述残留死引用 | 评审发现 | 删除当波同步改写（#6/#7/#10/#11） | 改写补丁 |
| 覆盖率下降 | `--cov` < 75 | 死码删除只会提升覆盖率；下降即误删活码，回滚重判 | revert |
| 架构守卫回归 | test_architecture 红 | 纯删除不触碰依赖连线/行数豁免面（logs.py/icons.py 不在 SIZE_EXEMPT / UI_FROZEN 名单） | revert |
| 行为夹带 | `git diff` 出现非删除改动 | 每波 `git diff --check` + 逐行自查 | 该波 revert 重做 |

## 七、后续批次登记（不在本轮）

1. **归档批次（2027-01-03 起）**：§3.2 的 8 个最老 `<task>-plans/` 目录届时满
   90 天口径；届时须逐目录以合并提交归因（merge 主题 ↔ task 名）确认「功能合入
   master 满 90 天」，再按 doc-conventions §一 迁入 `.trae/documents/archive/` +
   grep 清单法修复相对链接 + 复核 `tools/pack/wiki` 收集面（分组名 archive）。
2. `.trae` 存量死链：维持 arch-review C5「随下次修改迁移」口径，不批量清理。

## 八、偏离登记

| # | 偏离 | 依据 |
| --- | --- | --- |
| D1 | 【方案】由主代理亲自执行（plan-architect-designer 未派发） | 扫描取证已由主代理完成且高度上下文密集，方案是该取证的直接整理；子代理重读全部取证材料的收益低于成本。按 task-orchestration §三「无法派发或成员零产出时主代理亲自执行」条款如实登记 |
| D2 | 【评审轮】#10 组删除判 blocker 并全额撤回：`.spec` 文件不在 `.py` 探针与 grep 扫描面，`inputs.pkg_path` 消费被漏（pyright 只扫 `.py`、pytest 不执行 spec、既有守卫只查字段不查方法，三重盲区叠加）；补双向 AST 守卫（spec 读取的每个 `inputs.<attr>` 必须是 `SpecInputs` 成员）+ 负向演练 | code-review-expert 评审 1 BLOCKER / 2 MINOR / 2 SUGGESTION；修复 `609dd940`、守卫 `8a0c7d50` |
| D3 | 【收尾后】#2（icons.py 11 glyph）与 #4（chords.py 6 VK）两组按用户 2026-12-30 指令全额撤回，两文件恢复至与 master 逐字节一致，实删降为 9 组 | 用户指令；恢复 `2645e6bd`，全量门禁复跑全绿（pyright 0 / pytest 4671 passed·10 skipped / 架构+spec 100 / 覆盖率 92.90% / 冒烟 129/129·1579/1579） |
| D2 | 文档面本轮零改动 | 双语对/画廊/基线/README 链接全部健康；`.trae` 归档 0 目录满足 90 天口径（§3.2）；死链接 C5 裁定不批量清理。用户目标中的「无用文档」经实测无对象 |
| D3 | 探针工具 vulture 未引入 | 自写 AST 探针（前例 IKTR5Q 同构）已足够精确；外部工具的误报面反而增加复核成本 |
