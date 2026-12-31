# architecture-review-fixes-plan

> **实施状态**：✅ 已实施 —— 2026-12-31 在 `feature/fix-architecture-review-fixes`
> 完成全部 14 项；收尾门禁与复核记录见
> [2026-12-31-architecture-review-fixes-closure.md](../reviews/2026-12-31-architecture-review-fixes-closure.md)

- 日期：2026-12-31
- 来源评审：[2026-12-31-architecture-review.md](../reviews/2026-12-31-architecture-review.md)（基线 `master` @ `15af93a5`，v0.2.20）
- 执行基线：`master` @ `0915e2dd`（来源评审基线 `15af93a5` 之后的文档批次，工作区干净）；
  worktree `../yate-architecture-review-fixes` + 独立 `.venv`
- 范围裁决（2026-12-31 用户批准）：**全部 14 项**；F-4 走①全仓扩登记；
  F-6 拆分 `register_commands` / `populate`；F-12 本次一并执行

## 一、目标与非目标

### 目标

把来源评审中 12 条未闭环 finding（P1-1…P1-4、P2-5…P2-12）落成代码修正 / 守卫 / 文档修订，
并按"成本 ÷ 判别力"排序，使前段可无人值守执行。

### 非目标

- **不做 `.trae/documents/` 存量批量归档**：`arch-audit-plans/overview.md` §四.5 已裁决"立约定不动存量"
  （1253 条内部互链 + 409 处外部引用 + wiki 分组名按目录生成）。本计划只处理**增量与校验面**（F-8、F-9），
  存量迁移另案。
- **不改 `keymaps/keys.py`、`services/extensions/` 的既有导入路径**：R14 冻结 14 个插件公共名，
  包路径即插件契约。P2-8 只交付"何时建子包"的成文判据，不做重命名波次。
- **不拆 `tests/test_architecture.py` 的登记表外移**：规则正文大量引用"该文件的登记表"为唯一事实源
  （2026-12-20 arch-review-closure 已把同一判断登记为 backlog，维持）。
- 不重排 `keymaps/vim.py`（上轮 P2-1 只做文档诚实化，维持）。
- 不合流 `master`、不推送。

## 二、现状核实（2026-12-31 实测）

| 评审条目 | 现状（实测） | 处置 |
|---|---|---|
| P1-1 图标默认源不存在 | **未闭环**：`DEFAULT_SOURCE.is_file()` → `False`；`yate/yate.png` 全仓 0 引用 | F-1 |
| P1-2 README/FEATURES 结构段失真 | **未闭环**：10 处偏差逐条复现（`completion.py`、`*_flows.py`、7 个根模块、Lua 游戏、`*.lua` 自动装载、docs 6 vs 9、tools 5 vs 9、`六篇`、随包死链 `editor_components/theme.py`） | F-2 / F-3 |
| P1-3 widget 冻结只扫 `flows/` | **未闭环**：名单外 35 条 `editor_components` 依赖 | F-4 |
| P2-5 800 行阈值贴线 | **未闭环**：16 个文件在 640–799，5 个 ≤14 行到线 | F-5 |
| P2-6 函数级零预算 | **未闭环**：无任何函数长度守卫（`git grep "end_lineno - .*lineno" tests` 空） | F-6 |
| P2-12 规范行号锚点 | **未闭环**：`python-coding-style.md:45` 指向 `client.py:76`，实为 `:104` | F-7 |
| P1-4 索引数字漂移 / 状态覆盖 25% | **未闭环**：`overview.md:28` 582 vs 实测 687（计划自身 +1）；`docs-consistency.yml` 以 report 模式跑 | F-8 / F-9 |
| P2-11 README-only 零检查、`docs/**` 死条目 | **未闭环** | F-10 |
| P2-9 源码含内部编号 | **未闭环**：46/188 文件 / 107 处 | F-11（只约束新增） |
| P2-7 `tests/` 平铺 | **未闭环** | F-12（改动面最大，末位） |
| P2-10 架构契约在 IDE 目录 | **未闭环** | F-13 |
| P2-8 分层/子包判据不统一 | **未闭环** | F-14（只成文，不动路径） |
| 上一轮 P0-1 / P0-2 / P0-3 / P1-2 / P1-5 | **已闭环**（worker 闸门 #57、`TYPE_IGNORE_REGISTRY` #60/#61、`docs-consistency.yml`、`session_snapshot.py` 补登 #62、行数表清零 #54）——逐条实测确认，不在本计划范围 | 不动 |

## 三、修复矩阵

| # | 条目 | 改动 | 触及 | 风险 | 验收 |
|---|---|---|---|---|---|
| F-1 | P1-1 | `DEFAULT_SOURCE` 改指 `yate/yate.png`（或补回 `.jpg`）；同步 8 处文本；新增守卫断言默认源存在 | `tools/pack/icon.py`、`tools/pack/cli.py`、双语 README、`tests/test_pack_icon.py` | 极低（`.ico` 已提交，构建不受影响） | 守卫 + `python -m tools.pack icon --help` |
| F-2 | P1-2 | 重写双语 README 结构段（补 `flows/`、7 个根模块、Lua 游戏面）与 `*.lua` 自动装载描述 | `README.md`、`README.zh.md` | 低 | 人工比对 + F-3 守卫 |
| F-3 | P1-2 | 新增"README 结构段 ↔ 真实树"双向比对守卫（列出的 `yate/*.py`/目录名必须存在，真实根模块与顶层包必须被列出）；顺带修 `yaterc.*.md:219/:197` 的 `editor_components/theme.py` 死链、FEATURES 的「六篇」计数 | `tests/test_architecture.py`、`yate/docs/yaterc.{en,zh}.md`、`FEATURES.md`、`FEATURES.zh.md` | 低；与既有 #62/#64 同类"文档即登记表"执法 | 新守卫；构造一条指向不存在模块的 README 行应判红（负向演练，仿 #49/#53） |
| F-4 | P1-3 | ① `UI_FROZEN_FILES` 扩为全仓 `editor_components` 依赖点快照（只减不增，沿用 #52 双向镜像）；规则正文 §一 R11 / §五 与守卫口径统一 | 规则正文 §一 R11 / §五、`tests/test_architecture.py` | 中（首次登记 35 条存量键，按文件聚合为 6 个键） | 新增一条未登记 widget import 应判红 |
| F-5 | P2-5 | 临近阈值信号（>720 行进观察清单，不判红）+ 豁免登记值净增 >50 行即红（比对上一版 `SIZE_EXEMPT_LINE_COUNTS`），把 §三.7 的 M4 预算与 `editor.py` 冻结从"人治"变可执行 | `tests/test_architecture.py`、规则 §三.7 | 低（只加守卫不改代码） | 把某登记值 +60 应判红 |
| F-6 | P2-6 | 函数级登记制（模块级函数/方法阈值 120 行，`FUNC_EXEMPT` 表 + 死键反向守卫）；按用户裁决**拆分** `register_commands`（536 行）与 `populate`（321 行）为委托子函数，保持 R7 单表形态；其余存量超线函数登记并附拆分结论 | `tests/test_architecture.py`、规则 §三.7、`yate/commands.py` / `yate/actions.py` | 中：拆分需保持 R7「单表」语义（注册入口不变，内部按命令族分组） | 守卫 + pyright 零诊断 + 现有命令/动作用例全绿 |
| F-7 | P2-12 | 规范正文一律改引符号名（`editor_lsp/client.py::LspConnectionError`），或加一条"`path:line` 锚点须在该行匹配所声称符号"的守卫 | `.trae/rules/python-coding-style.md:45`、`tests/test_architecture.py` | 低 | 改锚点后守卫仍绿；故意错位应判红 |
| F-8 | P1-4 | `overview.md` 的计数改为由 `python -m tools.docs.index` 生成后 `--check` 入 `docs-consistency.yml`（当前 report-only，exit 0） | `tools/docs/index.py`、`.github/workflows/docs-consistency.yml`、`.trae/documents/overview.md` | 低；但会让历史上漂的索引首次变红，需一次性刷新 | 本地跑 `--check` 归零 |
| F-9 | P1-4 | 状态块补齐：686 篇中 511 篇无「实施状态」；按"随下次修改注入"执行，并给索引加"状态覆盖率"一项可核对数字 | `.trae/documents/*`、`tools/docs/index.py` | 低（纯文档） | 索引报告覆盖率数字上升且可复算 |
| F-10 | P2-11 | 删 `paths-ignore` 的死 `docs/**` 条目；把 `README.md`/`README.zh.md`/`yate/docs/**` 纳入 `docs-consistency.yml` 触发面（与 F-3 守卫联动，否则新守卫在 README-only PR 上不跑） | `.github/workflows/test.yml`、`docs-consistency.yml` | 低 | 构造 README-only 提交观察触发 |
| F-11 | P2-9 | 成文一条：新增注释/ docstring 不得携带波次与 issue 编号（`IL[A-Z0-9]{6,}`、`wave [a-z]`、`plan-[a-z]` 型字面量），守卫执法；存量随下次修改消化 | `.trae/rules/misc-rules.md` 或 `python-coding-style.md`、`tests/test_architecture.py` | 低（只约束新增） | 一条含 `IL3XKW` 的新注释应判红 |
| F-12 | P2-7 | `tests/` 按被测包分组（子目录 + 共享根路径常量），测试文件名继续表达被测主题；拆 `test_architecture.py`（2,786 行）为按 R 条款的多文件并调整守卫表收集面 | 233 个测试文件的 `git mv` + 守卫 #64 的收集面 + CI 路径 | **高**（`docs-consistency.yml` 硬编码 `tests/test_architecture.py`，需同步） | 全量 `pytest tests -q -n auto` |
| F-13 | P2-10 | 架构契约移至中立路径（如 `docs/architecture/boundaries.md`），`.trae/rules` 只留 IDE 适配层引用；`.qwen/` 写进仓内 `.gitignore` | 3 个测试的 `RULES` 常量、规则文件位置、`.gitignore`、`test.yml` 的 `paths-ignore: .trae/**` | 中（搬迁必须同步 CI 触发面，否则重演 P0-3 那类真空） | `pytest tests/test_architecture.py tests/test_macro_wiring.py tests/test_docs_index.py` |
| F-14 | P2-8 | 成文"何时建子包"判据（例：同一 UI 域 ≥2 个模块或含私有基类即建子包）；跨层成员仅登记说明，不改路径 | 规则 §三、§一 | 低（纯成文） | 人工核对判据可判定 `editor_components` 现有 3 个子包均合规 |

## 四、执行顺序与波次

按"成本 ÷ 判别力"分三波，前波不动运行时行为：

- **wave-a（工具与文档，零架构风险）**：F-1 → F-2 → F-3 → F-7 → F-10
- **wave-b（执法面补强）**：F-4 → F-5 → F-8 → F-9 → F-11 → F-14
- **wave-c（改动面最大，末位）**：F-6（先拆两函数）→ F-13 → F-12

每波收尾门禁：`python -m pyright`、`python -m pytest tests -q -n auto`、
`python -m pytest tests/architecture -q`、覆盖率与冒烟按 `misc-rules §二` 的收尾门禁执行。

## 五、验收对照

| 评审条目 | 闭环判据 |
|---|---|
| P1-1 | `python -m tools.pack icon` 可跑通到写出 `pack/yate.ico`；`git grep "yate\.jpg"` 归零 |
| P1-2 | 新守卫在 README 缺项/多项时双向判红；`yate/docs/` 主题数与 README/FEATURES 一致（9） |
| P1-3 | `UI_FROZEN_FILES` 覆盖 `editor.py`/`editor_compose.py` 的 28 条依赖，或 §五 措辞与 R11 一致 |
| P2-5 | 净增 >50 行的豁免上调在无拆分结论登记时判红 |
| P2-6 | `register_commands` 要么被拆，要么带理由进函数级登记表 |
| P2-12 | 规范正文不再出现裸 `file:NN` 锚点，或锚点由守卫校验 |
| P1-4 | `overview.md` 计数与 `rglob("*.md")` 实测相等且 CI 会因不等而红 |
| P2-11 | README-only 提交能触发至少一条包含 README 断言的守卫 |

## 六、实施结果与偏离（2026-12-31 收尾实测）

- 状态：14 项全部闭环；逐条证据、复核发现与门禁流水见
  [2026-12-31-architecture-review-fixes-closure.md](../reviews/2026-12-31-architecture-review-fixes-closure.md)。
- 偏离登记（`plan-before-execute.md` §二.4）：
  1. **F-5 预算实现**：计划写"比对上一版 `SIZE_EXEMPT_LINE_COUNTS`"，实际落为静态
     授权上限 `SIZE_EXEMPT_BUDGETS`（基线 +50，`editor.py` 恒等冻结）。理由：
     在 worktree / CI 下解析 `git show HEAD:` 的旧表脆弱（浅克隆、未提交工作区都会
     误判）；静态上限的变更在同一 diff 中可见，等价于"拆分评估结论"的评审闸门。
  2. **F-6 登记面**：阈值按计划固定为 120 行；拆分两大函数后，其余 21 个 >120 行的
     存量函数一并登记 `FUNC_EXEMPT`（计划只点名两个，但守卫会对全部超线函数判红），
     每条附拆分评估结论。
  3. **F-12 重组形态**：选择"按被测包分组"（而非统一改名）：
     `tests/{app,architecture,core,flows,keys,lsp,services,syntax,term,tools,widgets}/`，
     并把 3,350 行守卫按 R 条款拆为 6 个文件 + `_support.py`；测试文件名继续表达
     行为而非逐模块同名。收尾复核另发现发布工具仍指向旧路径，已修复并新增
     `test_tool_test_path_literals_exist` 守卫。
- 收尾门禁（本机 worktree，独立 `.venv`）：`python -m pyright` 0 errors；
  `pytest tests --cov=yate --cov-branch -n auto` 4681 passed / 10 skipped、
  覆盖率 92.90%（阈值 75）；`pytest tests/architecture -q` 73 passed；
  `python -m tools.docs.index --check` 计数一致；冒烟 129/129 场景、
  1579/1579 检查通过。
- 残余风险：`tests/widgets/test_hex_view.py` 在 `-n auto` 下曾出现一次执行器回收
  超时，单进程与整批重跑均通过，未在 master 侧复现对照（复核记录登记为 SUSPECT，
  非本波引入）。
