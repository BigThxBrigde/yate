# arch-review-closure-plan

- 日期：2026-12-20
- 来源评审：`../reviews/2026-12-18-arch-review.md`（基线 `master` @ `23290414`）
- 执行基线：`master` @ `0198f0ba`（v0.2.19，工作区干净）；worktree `../yate-arch-review`，分支 `feature/ref-arch-review-closure`
- 授权方式：用户 2026-12-20 明确指示「无人值守、无须过问」——本计划的【批准】环节由该指令一次性完成，执行不再逐波征求确认；纪律（提交粒度、门禁、回填）照常执行。

## 一、目标与非目标

### 目标

1. 按评审报告 §4 建议，把**仍未闭环**的 finding 落成代码守卫 / 文档修订 / 工具：
   P0-1 / P0-2 / P0-3 / P1-1(余项) / P1-2 / P1-3 / P1-5 / P2-1 / P2-2 / P2-6(可选子项) / C4 / C5(工具部分)。
2. 评审报告本身更新一份**现状附记**：逐 finding 标注「已闭环（IL3XKW !166）/ 本波闭环 / 维持开放（含理由）」。
3. 全量门禁绿：pyright / pytest / 架构测试 / 覆盖率 / smoke。

### 非目标

- 不重排 `keymaps/vim.py`（P2-1 只做文档诚实化；`big-module-split-2` 已把"不拆"列为非目标）。
- 不拆 `tests/test_architecture.py` 登记表外移（P2-3）：规则正文大量引用
  "`tests/test_architecture.py` 的登记表"作为唯一事实源，外移需全仓改写引用，风险收益失衡——登记为 backlog。
- 不做 `.trae/documents/` 243 处死链专项清扫（遵守"存量随下次修改迁移"既定裁定）；C5 只交付生成器 + 已登记链接有效性守卫。
- 不合流 `master`、不推送（闭环纪律：只提交不推送，合流由用户决定）。
- 不新增 `Editor` 方法面收缩改造（P2-4 的工厂合并已随 IL3XKW plan-g 完成，余项为观察类，登记 backlog）。

## 二、现状核实（2026-12-20 实测）

评审发布后 `master` 已合入 IL3XKW `aa186ea4`（!166），部分 finding 已闭环：

| 评审条目 | 现状（实测） | 处置 |
|---|---|---|
| C2 规则正文计数漂移（49/6-7/7、行数表锚点） | **已闭环**：M5 删行数表、正文数字清零；`test_size_exemption_line_counts_match_source` 单源化 | 附记标注 |
| C2 wiki 陈旧（editor_view/、31 用例、93 文件、行号锚点） | **未闭环**（本轮 grep 复现 10 处） | W7 |
| C3 `session_snapshot.py` 规则 0 提及 | **未闭环**（正文 0 命中；`_LAYER_RANKS`/`UI_FREE_FILES` 已登记） | W5 |
| C4 账本 21 未销 | **未闭环**（21/0 复测） | W8 |
| A1 13 处裸 `run_worker`、无守卫 | **未闭环**（13 处逐行复现；56 守卫无 worker 生命周期条目） | W1 |
| A2 R8/R9/R10 零执法 | **未闭环**（无对应守卫；R9 的 `#file-manager-head` 自相矛盾已被既有波次修掉） | W2 |
| A3 7 处 `type: ignore` 无登记面 | **未闭环**（逐行复现） | W4 |
| C1 文档改动不触发 CI | **未闭环**（`paths-ignore: .trae/**` 仍在） | W3 |
| C5 索引失能 | **未闭环**（无 `tools/docs/index.py`） | W9 |
| E5 dev/ts grammar 双份 | **未闭环**（25+25 逐行复现） | W10 |
| D3 豁免净增长 | **已闭环**（IL3XKW M4 增量预算 + M5 单源） | 附记标注 |
| B1/B2/B3/B4、D1、E1/E2/E3、C6、A4 | 文档/裁决类，按 §三 波次处理或登记 | W7/W10/附记 |

## 三、备选方案与否决理由

1. **A1 守卫形态**：备选 a) 禁 `run_worker` 属性调用改 AST 白名单（采纳，与 `UI_FROZEN_FILES` 同构）；
   b) 立即改造 6 个 L2 组件经 `Editor.spawn` 接线——否决：跨 6 文件行为面，无人值守下回归风险高，
   评审原文也允许"先守卫后接线、逐波清零"；登记偿还路径即可。
2. **R9 守卫形态**：备选 a) 断言 `app.tcss` id 集合 ⊆ `editor_compose.py`/`app.py` 传入 id（采纳）+
   组件自持 tcss 用显式映射表钉到组件源码；b) 全量双向集合相等——否决：`app.tcss` 还有非 id 选择器，
   双向相等会产生大量假阳性。
3. **P1-5 形态**：登记面（`TYPE_IGNORE_REGISTRY`，仿 `ANY_REGISTRY`）——采纳；`pty_posix.py` 拆分——否决
   （触碰 `pty_proc.py` 平台占位类签名契约，评审原文同判）。
4. **C5 守卫面**：pytest 守卫（采纳，跨 CI 两边都跑、零成本）+ `tools/docs/index.py` 供人工生成报告；
   只在 CI job 跑——否决：Gitee 侧无该 job，守卫会在那里永远缺席。
5. **A4 收口**：改 `code-review-expert.md` 词汇与路由声明 + 孤儿 `coder.md` 视引用核查结果删除——采纳；
   保留三套词汇并存——否决（评审原文明确建议收口）。

## 四、分步实施计划

### W1（P0-1）worker spawn 冻结守卫

- 文件：`tests/test_architecture.py`（新常量 `WORKER_SPAWN_LEGACY_SITES` + 守卫
  `test_worker_spawns_go_through_the_gated_spawn`）、`.trae/rules/architecture-boundaries.md`（§六 新行 + §四 交互表补一行）。
- 形态：AST 扫 `yate/**/*.py`，`Call(func=Attribute(attr="run_worker"))` 逐文件计数；
  `editor_compose.py` 的 `spawn=ed.app.run_worker` 是属性引用（非调用）天然不计入；
  L4 `app.py` 自持闸门单独登记。登记面 `{relpath: 允许调用数}`，初值 = 实测存量；
  新增即红。偿还路径注释列出 manual/palette/find_replace/terminal/highlighting/file_manager screen 六文件。
- 验收：`pytest tests/test_architecture.py -q` 全绿；在临时副本加一处裸调用判红（负向演练，演练后还原）。

### W2（P0-2）R9 / R10 守卫 + R8 注记

- 文件：`tests/test_architecture.py`（`test_r9_widget_ids_and_tcss_are_in_sync`、
  `test_key_dispatch_stops_after_handling`）、`architecture-boundaries.md`（R8 注记"由 R2 覆盖" + §六 新行）。
- R9：`app.tcss` 的 `#id` 选择器 ⊆ `editor_compose.py` + `app.py` 的 `id="..."` 字面量；
  组件自持 tcss（statusbar/which-key/hover-docs/file-manager*）以显式映射钉到对应组件源码。
- R10：AST 取 `editor_components/view.py` 的 `on_key`，断言消费路径存在 `event.stop()` +
  `event.prevent_default()`（沿用 #27 的 AST 形态）。
- 验收：两守卫绿；负向演练（改一个 app.tcss id / 删一处 stop）判红后还原。

### W3（P0-3）文档一致性 CI

- 文件：新增 `.github/workflows/docs-consistency.yml`（`paths: ['.trae/**']`，checkout + 3.12 +
  `pip install -e .` + `pytest tests/test_architecture.py -q -k "…doc/rule 面守卫…"`)；
  `.workflow/test.yml` 头注释补一行"文档触发语义已在 GitHub 侧由 docs-consistency.yml 对齐"。
- 验收：yaml 语法（本地 `python -c "import yaml; yaml.safe_load(...)"` 或 actionlint 若可用）；
  不在本轮实际触发 CI（推送由用户执行）。

### W4（P1-5）`TYPE_IGNORE_REGISTRY`

- 文件：`tests/test_architecture.py`（常量 + `test_type_ignores_are_registered` +
  `test_type_ignore_registry_has_no_dead_entries`）、§六 新行；`architecture-boundaries.md` §三.3 补登记面说明。
- 登记初值：`yate/editor_term/pty_proc.py` 全部 7 处（5×`import-not-found` POSIX + 2×`attr-defined` ctypes），
  理由 = pyright 以 Windows 为分析平台。
- 验收：两守卫绿；新增未登记 ignore 判红（负向演练后还原）。

### W5（P1-2）`session_snapshot.py` 补登 + 层秩键守卫

- 文件：`architecture-boundaries.md`（§一 L1 清单补 `session_snapshot.py` + 出处注）；
  `tests/test_architecture.py`（`test_layer_ranks_keys_appear_in_rule_text`，`_LAYER_RANKS` 每键须在规则正文出现）。
- 验收：守卫绿；临时删掉正文补登判红（演练后还原）。

### W6（P1-1 余项）守卫表 ↔ 用例互查

- 文件：`tests/test_architecture.py`（`test_rule_guard_table_covers_collected_cases`：AST 收集
  `tests/test_architecture.py` 全部 `test_*` 名，与规则 §六 表行名集合双向相等）。
- 说明：本守卫落盘后，W1-W5 新增守卫必须同批补 §六 表行——顺序上 W6 最后落盘，前面各波手工同步。
- 验收：守卫绿；删一行表判红（演练后还原）。

### W7（P1-3 + C2 wiki）文档（可并行，独立文件）

- 文件：`.trae/wikis/textual-framework-hooks.md`（行号锚点→符号锚点；新增"widget 生命周期谓词"节
  `is_mounted` vs `is_attached`、`run_worker` 拆解窗口约束；新增"延迟回调与 timer 退订责任"节）；
  `.trae/wikis/yate-architecture.md`（`editor_view/` → `editor_components/` 5 处、硬数字改指向
  `tests/test_architecture.py`、mermaid 同步）；`architecture-boundaries.md`（§三.7 vim.py 豁免理由诚实化 +
  §二 L1 注、R4 补 services/extensions 裁定）；`app-layering-refactoring-plans/overview.md`（R8/R9/R10 状态行更新）。
- 验收：纯文档 → 按 misc-rules §三 豁免测试；grep 无 `editor_view/`、无 `app.py:\d+` 型行号锚点残留。

### W8（C4）post-merge 账本销账（可并行，独立文件）

- 文件：`.trae/documents/post-merge-followup-fixes-tasks.md`（逐项核对代码后勾选 + 一行证据）；
  `post-merge-followup-fixes-plan.md`（状态行回填 + F3 `is_mounted`→`is_attached` 偏离注记）。
- 验收：纯文档豁免测试；逐项证据可复核（file:line）。

### W9（C5）`tools/docs/index.py` 生成器 + 守卫

- 文件：新增 `tools/docs/index.py`（stdlib-only：扫描 `.trae/documents/`，输出 文件数/行数/
  状态块覆盖率/未登记清单/死链报告；`--check` 模式对 overview.md 已登记链接做有效性断言，退出码判红）；
  `tests/test_architecture.py` 或独立 `tests/test_docs_index.py`（调 `--check` 语义，守卫"已登记链接全部有效"）。
- 边界：`tools/` print 天然豁免；文件体量阈值适用于 `tools/`（<800 行）。
- 验收：`.venv\Scripts\python.exe -m tools.docs.index --check` 退出码 0（先跑通再挂守卫）；
  守卫入 §六 表。

### W10（P2 批量 + A4）

- 文件与动作：
  - E5：`tests/test_architecture.py`（`test_ts_and_dev_grammar_groups_match`：解析 pyproject 两组
    tree-sitter 集合相等）+ §六 新行。
  - P2-2：`tests/test_architecture.py` 的 `test_keymaps_services_and_models_stay_ui_free` rglob 排除
    `services/extensions/` + 守卫注释指向规则裁定。
  - A4：`.trae/agents/code-review-expert.md`（词汇统一 BLOCKER/MAJOR/MINOR、
    multi-dim-review 为全仓唯一入口声明）；`coder.md` 先 grep 引用，孤儿则删除；
    `.trae/agents/*` 中 context 阈值 75% 改为引用 task-orchestration §四（90%）。
  - 测试口径：`.trae/skills/pr-review/**`、`.trae/skills/textual-pilot-smoke/**` 的收尾门禁命令
    统一 `-n auto` 与 `.venv\Scripts\python.exe`（引用 misc-rules §二）。
  - E3：核对 pyproject 覆盖率注释已写明"75 = 两腿并集下界"，缺则补一句。
- 验收：架构测试全绿；`grep -r "75%" .trae/agents` 无独立 75% 阈值残留。

### W11 评审报告现状附记

- 文件：`.trae/reviews/2026-12-18-arch-review.md` 追加 `## 8. 2026-12-20 现状附记`（只记事实与处置去向，
  不放排期），逐 finding 标注现状。
- 验收：纯文档豁免测试。

### W12 收尾

- 全量门禁（worktree venv，并行口径）：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/ -q -n auto
  .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
  .venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
  .venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
  ```
- 回填本计划（真实数字、偏离记录）、按提交纪律逐波单独提交。

## 五、风险与回滚

| 风险 | 缓解 | 回滚 |
|---|---|---|
| 新守卫误伤既有合法形态（R9 id 解析、worker AST） | 守卫落盘前先跑通存量；负向演练验证判别力 | 单笔 revert |
| `--check` 文档守卫在存量死链上判红 | 只约束 overview.md **已登记**链接（实测 100% 有效）；未登记只报告 | 降低守卫面至 rules/wikis |
| 子代理并行改文档与主会话提交冲突 | 子代理只改不提交，主会话核实后统一提交 | git checkout 单文件还原 |
| CI yaml 无法本地验证触发语义 | 只做语法校验，不实际推送触发 | 单笔 revert |

## 六、Mermaid：波次与文件互斥关系

```mermaid
flowchart TD
    subgraph SER["串行波（tests/test_architecture.py 独占）"]
        W1[W1 worker 守卫] --> W2[W2 R9/R10 守卫] --> W4[W4 type-ignore 守卫]
        W4 --> W5[W5 层秩键守卫] --> W10a[W10 P2-2/E5 守卫] --> W6[W6 表互查守卫]
    end
    subgraph PAR["可并行（独立文件）"]
        W3[W3 CI yaml]
        W7[W7 wiki/规则文档]
        W8[W8 账本销账]
        W9[W9 docs/index.py]
        W11[W11 评审附记]
    end
    W6 --> W12[W12 全量门禁+回填]
    PAR --> W12
```

## 七、执行结果回填（2026-12-20 实测收尾）

分支 `feature/ref-arch-review-closure` 共 **15 笔提交**（逐波最小语义单元）；未合流 `master`、未推送。

### 门禁实测（worktree venv，并行口径）

| 门禁 | 命令 | 结果 |
|---|---|---|
| pyright strict | `-m pyright yate/ tests/ tools/ pack/` | **0 errors / 0 warnings**（首轮 1 诊断：R10 守卫局部注解未容纳 `AsyncFunctionDef`，已修并复跑 exit 0） |
| pytest 全量 | `-m pytest tests/ -q -n auto` | **4508 passed / 10 skipped**（208.53s） |
| 架构守卫 | `-m pytest tests/test_architecture.py -q` | **64 passed**（51 → 56 → 64） |
| 覆盖率 | `-m pytest tests/ --cov=yate --cov-branch -n auto` | **92.89% ≥ 75**，exit 0 |
| smoke | `-m tools.smoke_test run --jobs 4` | **129/129 scenarios**，exit 0 |

### 落地清单（与 §四 对应）

W1 → #57；W2 → #58/#59 + R8 注记；W3 → `.github/workflows/docs-consistency.yml` +
`.workflow/test.yml` 注释；W4 → #60/#61；W5 → #62 + §一补登；W6 → #64；W7 → 两 wiki +
`app-layering-refactoring-plans/overview.md`；W8 → 账本 21/21 勾选 + plan 回填；
W9 → `tools/docs/index.py`（pyright 0）+ `tests/test_docs_index.py`；W10 → P2-2 裁定、
#63、vim.py 诚实化、R6 取舍注记、A4 词汇统一、`coder.md` 删除、阈值/口径统一、
legacy-issues 销案；W11 → 评审报告 §8 现状附记。每条新守卫均做负向演练（判红后还原）。

### 偏离记录

1. **评审 §3C5 二手断言被实测推翻**：已登记文档相对死链实测 **179 处 / 57 篇**（非 0）。
   守卫面按预案收窄：overview.md 自身零死链 + `.trae/rules/` 允许清单（唯一命中
   `doc-conventions.md → .trae/documents/archive/` 前瞻引用）；未登记/死链维持
   "随下次修改迁移"裁定。生成器语义未为变绿篡改。
2. **W3 CI 的 `--check` 步改为 report 模式**：`--check` 会因存量死链 exit 1，
   门禁面移至 `test_docs_index.py` 不变量。
3. **W5 负向演练事故**：规则编辑未提交即被演练的 `git checkout` 还原（#62 表行随之丢失），
   发现后重新补登——教训：**演练前先提交守卫与登记变更**。
4. **W7 任务书偏差**：行号锚点实际 6 处（任务书写 5）；`textual-framework-hooks.md` §1 叙述
   与现实现矛盾（`doc-hit` 变量已改自绘），子代理按现实现改写并以用例名钉证据。
5. **pyright 1 诊断**：R10 守卫注解收窄问题，随修复提交收口。
6. **P2-3 / P2-4 / smoke Linux 腿 / C5 存量死链清扫**：按 §一 非目标登记 backlog，未动作。
