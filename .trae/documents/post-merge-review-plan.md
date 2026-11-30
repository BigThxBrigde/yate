# post-merge-review-plan — 2026-11-30 合并增量多维评审闭环计划

- 分支：`feature/enh-full-repo-review`；评审时点 HEAD `8af42acc`（merge 提交，
  `Merge branch 'master' into feature/enh-full-repo-review`）；`master` = `805b8b19`。
- 合并增量口径：`git diff f504aef4..HEAD` = **52 文件 / +3756 −76**（`f504aef4` 为合并前
  分支 tip）。实测 `git diff master HEAD` 为空——分支树与 master 树完全一致，
  本轮评审对象即合入 master 的 quickfix-nav 特性全部增量。
- 方法论唯一规范来源：[multi-dim-review SKILL](../skills/multi-dim-review/SKILL.md)
  （13 维度、Step 4 证据纪律、Step 6 fan-out、Step 7 门禁、Step 8 输出、Step 9 豁免台账）；
  流程骨架见 `../rules/task-orchestration.md` §二，文档形态见 `../rules/doc-conventions.md`。
- 前序闭环记录：[2026-11-26 全仓评审](../reviews/2026-11-26-full-repo-review.md) →
  [full-repo-review-fixes-plan.md](full-repo-review-fixes-plan.md)（33 findings 闭环）→
  [2026-11-28 pr-review](../reviews/2026-11-28-pr-review-enh-full-repo-review.md)
  （3 MAJOR 已修 `66d97279`，19 MINOR 登记）→ quickfix-nav 两轮
  （[闭环评审](../reviews/2026-11-26-quickfix-nav.md)、
  [合并前 pr-review](../reviews/2026-11-26-pr-review-quickfix-nav.md)）。

## 一、目标与非目标

**目标**

1. 对合并增量（`f504aef4..HEAD`，quickfix-nav 特性主体）完成 13 维度只读评审，
   按 SKILL.md Step 6 fan-out 先例分两波派 5 名只读审查员，主代理逐条回读复核并裁定严重级；
2. 复核既有登记项现状：2026-11-28 pr-review 的 19 条 MINOR（M1–M19）、
   full-repo-review-fixes-plan §七 的 D-15 / D-16、quickfix-nav 两轮评审的已闭环项与
   登记不修项，产出逐条登记复核清单（Step 6.4）；
3. 主代理亲跑六道硬门禁并记录真实退出码与测量时点 HEAD；
4. 按裁定结果执行修复波（BLOCKER/MAJOR 必修回炉；MINOR 修或登记附理由；
   SUSPECT/SUGGESTION 只登记），每波验收命令全绿；
5. 收尾：评审记录落 `.trae/reviews/2026-11-30-post-merge-review.md`（只写事实）+
   README 索引增量段 + 本计划回填执行日志；分步提交，禁止 push。

**非目标**

- 不做全仓库重新审计（2026-11-26 已闭环，无新证据不重提）；
- 不处置 D-11（M4 退出语义，待用户裁决，本轮不动、不重提为 finding）；
- 不修改 quickfix-nav 两轮评审已闭环项对应逻辑（除非本轮取得**新证据**）；
- 不推送远端、不合流 master（工作分支已合入，本轮为合流后的质量闭环）；
- 评审阶段不改任何产品代码——修复只发生在批准后的修复波。

## 二、范围与基线

### 2.1 合并增量 13 维评审（diff 口径 `f504aef4..HEAD`）

增量构成（`git diff --stat` 实测，53 文件——本计划文档自身落盘使 52→53；
复测口径 `git diff f504aef4..b95167ed --name-only`）：

| 域 | 文件（增删行数） |
|---|---|
| quickfix 核心（新增） | `yate/flows/quickfix_flows.py` +181（实测 155 行）、`yate/editor_components/quickfix_panel.py` +140（实测 120 行）、`yate/session.py` +79 |
| 编辑器接线 | `yate/editor.py` +35、`yate/editor_compose.py` +41、`yate/flows/__init__.py` +7、`yate/flows/overlay_flows.py` +6、`yate/actions.py` +11、`yate/commands.py` +12 |
| LSP / 搜索 / 键位 | `yate/flows/lsp_sync.py` +44、`yate/flows/lsp_navigation_flows.py` +35、`yate/editor_components/find_replace.py` +30、`yate/keymaps/keys.py` +6、`yate/keymaps/vim.py` +19、`yate/keymaps/vsc.py` +6 |
| 样式资源 | `yate/resources/app.tcss` +6 |
| 测试（新增 5 + 改 9） | `tests/test_quickfix_{flow,keys,model,panel,providers}.py`（+271/+206/+71/+213/+309）、`tests/test_architecture.py` +74、`tests/test_action_table.py` +4、`tests/test_app_find_replace.py` +33、`tests/test_app_lsp.py` +11、`tests/test_events.py` +2、`tests/test_lsp_navigation_flows.py` +8、`tests/test_hex_view.py` +2、`tests/test_overlay_flows_hex.py` +2、`tests/test_changelog_view.py` +2 |
| 冒烟 | `tools/smoke_test/scenarios/lsp_navigation.py` +104 |
| 文档 | `yate/docs/lsp.{en,zh}.md`、`yate/resources/manual.{en,zh}.md`、`CHANGELOG.md` / `CHANGELOG.zh.md`、`yate/resources/changelog.{en,zh}.md` |
| 过程文档 | `.trae/documents/quickfix-nav-*.md`（7 份）、`.trae/reviews/2026-11-26-quickfix-nav*.md`（2 份）、`.trae/reviews/README.md`、`.trae/rules/architecture-boundaries.md` +43 |

噪声过滤（Step 5，只提一次不评内容）：`CHANGELOG.*` 与 `yate/resources/changelog.*`
为 `tools.changelog` 生成物——内容不逐行评审，仅由 `tools.changelog check` 门禁把关。

### 2.2 登记项复核清单（Step 6.4：逐条一行——id、现状、unchanged / new evidence）

| 组 | 条目 | 来源 |
|---|---|---|
| MINOR 登记未处置 | M1–M19（已抽查 M1/M17/M19 确认未修） | [2026-11-28 pr-review §①](../reviews/2026-11-28-pr-review-enh-full-repo-review.md) |
| 性能残留 | D-15：`editor_core/diff.py:124` 1999 字符空白行×200 对约 77 s；`keymaps/vim.py:1015,1022` `p`/`P` 10 万 count 约 1 s | [full-repo-review-fixes-plan §七:198](full-repo-review-fixes-plan.md) |
| 测试耦合 | D-16：`tests/test_theme_reset_fixture.py:22-28` 断言 `theme._listeners` 私有全局 | 同上 :199 |
| 待用户裁决 | D-11：M4 受控 exit 1 vs 130 语义——**本轮不动**，仅在记录中维持原状引用 | 同上 :194 |
| quickfix-nav 已闭环 | 首轮 3 BLOCKER / 6 MAJOR / 5 MINOR 全闭（`6808e062`、`983b1e77`）；pr-review 6 MAJOR 全闭（`2a67fe4b` 等 5 提交） | [2026-11-26-quickfix-nav.md](../reviews/2026-11-26-quickfix-nav.md)、[2026-11-26-pr-review-quickfix-nav.md](../reviews/2026-11-26-pr-review-quickfix-nav.md) |
| quickfix-nav 登记不修 | pr-review §3 M1（搜索自动开面板，既定设计）、M2（替换使旧选择失效，措辞漂移）、M3（`on_key` 死路径）、A-12（`Text` 全量重建，毫秒级非 hot-path） | 同上 §3 §4 |

已闭环项**不得无新证据重提**；登记不修项只复核现状是否仍成立（如相关代码已被本轮
增量改动，即为 new evidence，按 finding 重报）。

### 2.3 六道硬门禁

见 §五.2 精确命令；红灯即 `[BLOCKER]`（Step 13/D13）。

### 2.4 明确排除项

- 全仓存量代码中不在 `f504aef4..HEAD` 的改动（master 侧历史，2026-11-26 轮已覆盖）；
- D-11 退出语义（待用户裁决）；
- 本机 `%TEMP%` 积压、safe-delete 收尾伪影、CI 专有行为（沿用 2026-11-28 排除口径）；
- 生成物内容（CHANGELOG 四文件逐行）、截图 SVG 像素；
- `develop` 相关历史记载（已弃用分支，不作口径）。

## 三、备选方案与否决理由

| 备选路线 | 否决理由 |
|---|---|
| A. 全仓库 13 维再审计 | 分支树 == master 树，全仓面 2026-11-26 刚闭环（33 findings 全处置）；无新证据全量重审违反 Step 6.4 且成本失衡。增量是唯一新增质量面。 |
| B. 单审查员全 13 维一遍过 | 52 文件 × 13 维超出单代理可靠覆盖能力，Step 4 miss sweep 无交叉验证；r3 审计与 2026-11-26 轮先例均为分维 fan-out。 |
| C. 5 名审查员一波全并行 | 违反 subagent-workflow 批大小 ≤3；且 wave-2（SD/SE）应能利用 wave-1 已确认的 finding 做交叉排查（如 SA 报的正确性问题由 SD 从类型面复核）。 |
| D. 直接开修 M1–M19 再评审 | 登记项须先复核现状有效性（master 侧可能已改动相关文件）；先修后评违反只读评审先行纪律。 |
| E. 评审记录与修复方案合并成一份文档 | doc-conventions §二.1/§二.2：评审记录只写事实、修复方案独立成文且互链，禁止合并。 |

## 四、Fan-out 波次表（评审阶段）

按 SKILL.md Step 6 先例（r3 审计 5 名审查员分维形状），5 名**只读**审查员分两波 3+2；
同一波内主责文件域互不重叠，可并行下发；波间串行（wave-1 全部交付并回读后进入 wave-2）。

### 4.1 波次表

| 波次 | 审查员 | 维度 | 主责文件域（本域内报告，跨域只作上下文） |
|---|---|---|---|
| wave-1 | SA | D1 正确性 + D2 健壮性/错误处理 | `yate/flows/quickfix_flows.py`、`yate/editor_components/quickfix_panel.py`、`yate/session.py`、`yate/editor.py`、`yate/editor_compose.py` |
| wave-1 | SB | D3 安全 + D4 算法复杂度 + D5 性能 | `yate/flows/lsp_sync.py`、`yate/flows/lsp_navigation_flows.py`、`yate/flows/overlay_flows.py`、`yate/editor_components/find_replace.py`、`yate/keymaps/keys.py`、`yate/keymaps/vim.py`、`yate/keymaps/vsc.py` |
| wave-1 | SC | D6 架构边界 + D7 结构与职责 | `yate/actions.py`、`yate/commands.py`、`yate/flows/__init__.py`、`yate/resources/app.tcss`、`.trae/rules/architecture-boundaries.md`、`tests/test_architecture.py`、`tests/test_action_table.py` |
| wave-2 | SD | D8 类型纪律 + D9 风格惯用法 + D10 并发/运行时/可观测性 | 全部 `yate/**/*.py` 增量文件（15 个，与 wave-1 各域重叠属跨波允许——维度透镜不同） |
| wave-2 | SE | D11 测试与验证 + D12 文档/双语/提交卫生 + D13 硬门禁素材 | `tests/**` 增量 13 文件、`tools/smoke_test/scenarios/lsp_navigation.py`、`yate/docs/lsp.{en,zh}.md`、`yate/resources/manual.{en,zh}.md`、`.trae/documents/quickfix-nav-*.md`、`.trae/reviews/2026-11-26-quickfix-nav*.md` 与 `README.md` 索引行 |

wave-1 内 SA ∥ SB ∥ SC 文件域零交集；wave-2 内 SD（产品 py）∥ SE（测试/工具/文档）零交集。

### 4.2 审查员通用输入（任务书必含）

1. **剧本与规范**：先读 `.trae/skills/multi-dim-review/SKILL.md`（Step 3 维度定义、
   Step 4 证据纪律、Step 8 输出、Step 9 豁免台账），再读
   `.trae/rules/architecture-boundaries.md`（R1–R15、§三.7/§三.8、§五自检、§六守卫表）、
   `.trae/rules/python-coding-style.md`、`.trae/rules/doc-conventions.md`；
2. **diff 范围**：`git diff f504aef4..HEAD -- <主责域路径>`；全量口径
   `git diff f504aef4..HEAD` 可作上下文阅读，但只对主责域出候选；
3. **豁免台账**（命中登记集＝合规，报告仍须列 file:line + 吸收集名，Step 9）：
   `tests/test_architecture.py` 的 `UPWARD_EDGES_FROZEN`（:169，空集）、
   `UI_FROZEN_FILES`（:199，含 `flows/lsp_sync.py` 等登记项）、
   `SIZE_EXEMPT_FILES`（:397，7 文件）与 `SIZE_EXEMPT_LINE_COUNTS`（:411，
   实测 editor.py=881、vim.py=1737 与镜像一致）、`NON_ASCII_COMMENT_EXEMPT`（:445，冻结）、
   `SCROLLBAR_EXEMPT`（:504，空集）、`PRINT_EXEMPT_SITES`（:528）；
   R2 `Protocol` 白名单与命名守卫白名单见 architecture-boundaries.md 原文；
4. **已有登记项清单**（§2.2 全表）：命中登记项不重复报 finding，改入「登记复核」小节；
5. **纪律**：只读——不改文件、不跑门禁命令（门禁由主代理亲跑，Step 6.2/4.4）；
   每条候选必须现读现证（`file:line` 以当前工作树为准，禁止凭 diff 记忆）；
   每个维度即使 clean 也要给「查了什么 + 至少一条被否决的代表性候选」。

### 4.3 各审查员重点提示（基于已核实事实，非预设定论）

- **SA**：quickfix 面板逻辑条目号与物理滚动行的映射（pr-review MAJOR#3 修复后形态）、
  `jump_to` 成败通道（MAJOR#1 修复后 `reveal_match` 返回值契约）、空批次隐藏条件
  （MAJOR#2 修复后 `_list.entries` 整体判空）、`session.py` quickfix 模型
  `replace` 原位切片语义与选择失效契约（M2 登记项现状复核）；
- **SB**：`lsp_sync.py` 诊断→面板发布链路的复杂度与缓存（D4 by-construction 判据）、
  `find_replace.py` 结果批处理是否全量重建（A-12 登记项现状复核——若本轮增量改动了
  该路径即为 new evidence）、键位层 `alt+j/k/q` 派发与 R10 单派发不吞键、
  诊断/命中条目渲染是否存在注入面（D3：`Text.append` 渲染非 markup 解析）；
- **SC**：R11——`flows/quickfix_flows.py` 等新增 import 是否已登记 `UI_FROZEN_FILES`；
  R9——`#quickfix-panel` 等新 widget id 是否同步 `app.tcss` 与规则 §五冻结清单
  （pr-review M9 修复现状复核）；§三.8 流程模块接入清单（`*Flows` 命名、`Editor` 声明、
  `_build_*` 工厂注入、无 App 句柄）；`flows/__init__.py` 是否保持惰性（§三.5）；
  新文件 155/120 行远低于 800 阈值——给出「无需拆分也无需豁免」结论并核对镜像表；
  守卫增量 `tests/test_architecture.py` +74 行是否与规则 +43 行双向同步（M19 现状复核）；
- **SD**：新增/改动 15 个 py 文件逐文件核 `from __future__ import annotations` 首行、
  全量公共 API 注解、绝对导入、`@override`、无 `Any`/`type: ignore`；注释/docstring
  英文纯度（NON_ASCII 守卫）；R12 日志——quickfix 链路跨层调用（flows→components、
  LSP 回调）失败是否留痕（D10「跨层调用无日志即 finding」）；`lsp_sync` worker 协程
  真实启动（`filterwarnings error::RuntimeWarning`）；
- **SE**：5 个新测试文件判别力（负向演练是否存在、断言是否钉具体值而非「应正常」）、
  时序用例无真实 sleep（`wait_until`/monkeypatch 窗口常量）、`caplog` 是否
  `propagate=True`；冒烟场景 `lsp_navigation.py` +104 行断言强度（pr-review M12
  SVG `or` 弱匹配修复现状复核）；双语手册 `lsp.{en,zh}.md`、`manual.{en,zh}.md`
  成对同步与 `:diagnostics` 新文案一致性（MAJOR#5 修复现状复核）；
  过程文档相对路径合规（§五）；D13 素材——报告各测试文件收集数供主代理门禁对账。

### 4.4 交付格式（每人一份，落盘 `.trae/reviews/` 外的临时目录或任务书回报）

```
维度小结表（D?-?：clean/计数，clean 附检查证据与被否决候选 ≥1 条）
候选清单（全部，不过滤）：
  [级别建议] file:line -> 证据（现读引用原文） -> 候选描述 -> 自评处置
    （keep / demote-to-suspect / kill+一句话反证）
登记复核小节：命中 §2.2 条目逐行（id、现状、unchanged/new evidence）
豁免台账小节：被登记集吸收的 file:line + 集名
```

严重级由主代理终裁；审查员建议仅作参考（Step 6.2「readers do not pre-filter」）。

### 4.5 流程图

```mermaid
flowchart TB
    BASE["基线 HEAD 8af42acc<br/>diff 口径 f504aef4..HEAD（52 文件）"] --> W1
    subgraph W1["wave-1（并行 3，文件域互不重叠）"]
        SA["SA D1-D2<br/>quickfix 核心+接线 5 文件"]
        SB["SB D3-D5<br/>LSP/键位/搜索 7 文件"]
        SC["SC D6-D7<br/>注册/守卫/规则 7 文件"]
    end
    W1 --> RV1["主代理回读复核<br/>（Step 4 逐条现读现证）"]
    RV1 --> W2
    subgraph W2["wave-2（并行 2，文件域互不重叠）"]
        SD["SD D8-D10<br/>yate/** 全部增量 py"]
        SE["SE D11-D13<br/>tests/tools/docs/.trae"]
    end
    W2 --> RV2["主代理回读复核 +<br/>登记项复核清单（Step 6.4）"]
    RV2 --> GATES["主代理亲跑六道门禁<br/>+ git diff --check"]
    GATES --> ADJ["裁定表：BLOCKER/MAJOR/MINOR/<br/>SUSPECT/SUGGESTION/Deferred"]
    ADJ -->|"存在 BLOCKER/MAJOR 或需修的 MINOR"| FW
    subgraph FW["修复波（批准前只登记）"]
        FWA["FW-a 产品代码"] --> FWB["FW-b 测试/工具"] --> FWC["FW-c 文档"]
    end
    FW --> RE["回炉复审（fix diff 只读评审）<br/>+ 六道门禁重跑"]
    RE -->|"仍有 blocker/major"| ADJ
    RE -->|"归零"| DONE["收尾：评审记录 + README 索引<br/>+ 计划回填 + 分步提交（禁 push）"]
    ADJ -->|"仅登记项"| DONE
```

## 五、主代理职责

### 5.1 候选逐条回读复核（Step 4）

- 每条候选现读 `file:line` 反证或确认；上下文使候选失效的**降级**（SUGGESTION /
  Suspect）而非删除，仅同行直接反证（引用原文）才可 kill；不确定即入 Suspect 并写明
  缺什么证据、如何取得；
- 汇总后做 miss sweep：13 维全表重走一遍查漏；审查员自报的任何数字一律不引用，
  由主代理独立重跑；
- 输出裁定表：`id | file:line | 维度 | 裁定级别 | 处置（修/登记/撤回） | 理由`。

### 5.2 亲跑六道硬门禁（精确命令，测量时点 HEAD 记入结果行）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

辅助：`git diff --check f504aef4..HEAD`。注意：pyright 需 node 在 PATH
（`$env:PATH = "$env:LOCALAPPDATA\pyright-python\nodeenv\Scripts;$env:PATH"`）；
并行失败必须 `-n 1` / `--jobs 1` 复核并按真缺陷处理，禁记「偶发重跑即过」
（task-orchestration §二.7）；局部覆盖率运行加 `--cov-fail-under=0`。
本 worktree 为续作任务，复用既有 `.venv`，不重建沙箱。

### 5.3 严重级裁定（Step 8 表）

`[BLOCKER]`＝安全漏洞/架构违例/门禁红灯/常规使用崩溃；`[MAJOR]`＝边界 bug、显著性能
问题、吞异常、双语断裂；`[MINOR]`＝风格/可读性/死代码/命名/文档漂移；SUSPECT＝依赖
未验证假设；SUGGESTION＝确证但仅建议。裁定表随评审记录落盘。

## 六、修复策略

### 6.1 分级处置规则

| 级别 | 处置 |
|---|---|
| BLOCKER / MAJOR | **必修**；修复后回炉复审（§6.3）+ 六道门禁重跑，归零前不得收尾 |
| MINOR | 修，或登记待办（登记必须附一句话理由：既定设计/成本/待裁决） |
| SUSPECT / SUGGESTION | 只登记入评审记录 Deferred/Suspects 节，不排期 |

### 6.2 修复波（预排——以登记项复核确认仍有效为前提；本轮新 findings 裁定后并入对应波）

修复波文件清单按既有登记项预排；同波文件互不重叠、可并行（批 ≤3），波间串行。
若评审裁定后总修复面 ≥3 文件且跨层（本表已满足），执行时按 doc-conventions §一
将各波细化为 `.trae/documents/post-merge-review-plans/`（`overview.md` +
`post-merge-review-fixes-plan-<a|b|c>.md`）子计划，本文件为总纲。

**FW-a（产品代码，L0/L1）**——输入：裁定表中标「修」的 M 级/D 级条目；独占文件清单：

| 项 | 文件 | 内容 |
|---|---|---|
| M1 | `yate/editor_lsp/sync.py` | docstring 回收点改指 `_close_uri` 并列三条调用路径 |
| M2 | `yate/editor_components/completion.py` | 路径候选优先预算，`MAX_ITEMS` 不再整体挤掉路径项 |
| M3 | `yate/keymaps/base.py` + `yate/registries.py` | 抽 `DOMAIN_ERRORS` 常量共用（两文件同项绑定） |
| M4+M5 | `yate/services/workspace.py` | `os.name == "nt"` 平台守卫 + 补 `CONIN$`/`CONOUT$`/`COM¹⁻³`/`ord<32` 校验，docstring 同步契约 |
| M6 | `yate/editor_lsp/client.py` | `copy.deepcopy` 替换浅拷贝 |
| M7+D-15a | `yate/editor_core/diff.py` | 按 `expandtabs(8)`/显示宽度计 cap；行对总量预算或 cap 降至约 500 |
| M8+D-15b | `yate/keymaps/vim.py` | `p`/`P` 单独较小上界并保留宏告警路径（或批量原语） |
| M9 | `yate/editor_components/manual.py` | 记录 `_pending_width`，去抖重排 |

验收命令（每项修复后定点 + 波尾全量）：

```powershell
.venv\Scripts\python.exe -m pyright yate/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
```

**FW-b（测试与工具）**——独占文件清单：

| 项 | 文件 | 内容 |
|---|---|---|
| M10 | `tests/test_lsp.py` | 删 `inspect.getsource` 文本钉，改 spy 截获 spawn kwargs |
| M11 | `tools/lint_lua.py` | `require` 规则用 masked 判定调用位置、原文取实参 |
| M12 | `tests/test_screenshots_driver.py` | monkeypatch 记录 `driver→scrub→embed` 顺序 + 极小 timeout 判红 |
| M13 | `tests/test_smoke_cli.py` | 改 spy `run_shard` 断言收到的 seed |
| M14+D-16 | `tests/test_theme_reset_fixture.py` | 补 autouse 撤销顺序断言；`theme._listeners` 私有断言改公共 API 哨兵 |
| M15 | `tools/pack/zip_dist.py` | 覆盖 `backup is None` 分支，记录 `replaced` 标志修正文案 |
| M16 | `tools/smoke_test/harness.py` | 全 App 不变量扫描去重 + 跳过已 `exit()` 的 app |
| M19 | `tests/test_architecture.py` | 注释块行数 1704/848/1189 同步为 dict 实际值 |

验收命令：

```powershell
.venv\Scripts\python.exe -m pyright tests/ tools/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/test_theme_reset_fixture.py tests/test_lsp.py tests/test_smoke_cli.py tests/test_screenshots_driver.py -q
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
```

**FW-c（文档）**——独占文件清单：M17（`.trae/skills/pr-review/SKILL.md`：`impact main`
→`master`、R 条款范围 R1–R15）、M18（`.trae/documents/full-repo-review-fixes-plan.md`
§八 待裁决项随 D-6 订正派生修正）+ 本轮评审产生的文档订正。验收：人工回读 diff 确认
措辞与实测一致、相对路径合规（doc-conventions §五）、`git diff --check` 0。

**波尾统一门禁**：每波全部条目合入后，主代理重跑 §5.2 六道门禁（退出码 0 才进下一波）。

### 6.3 回炉复审

BLOCKER/MAJOR 修复提交后，派 1 名只读 `code-review-expert` 对 fix diff
（`<修复前 HEAD>..HEAD`）复审：确认修复闭合、无新引入回归、负向演练先红后绿；
结论回写评审记录「回填区」。仍有 blocker/major → 回 §五.3 再裁定，迭代上不封顶。

### 6.4 修复面裁剪

若用户批准时裁剪修复面（例如只修 BLOCKER/MAJOR），FW-a/b 条目相应移出并转登记待办，
移出记录回填本节，不得静默缩范围。

## 七、收尾

1. **评审记录**：`.trae/reviews/2026-11-30-post-merge-review.md`——Step 8 格式
   （verdict 行、13 维小结表、findings 分级、Suspects、Suggestions、Deferred、
   Strengths、登记复核清单、豁免台账、门禁实测表含测量时点 HEAD）；
   **只写事实，不放修复排期**（doc-conventions §二.1）；与修复波互链：
   记录 → 本计划；本计划 §十 → 记录；
2. **README 索引**：`.trae/reviews/README.md` 按既有「**2026-11-30 … 增量**」段落格式
   追加一条（编号顺延，含范围口径、各级计数、门禁摘要、记录与方案链接）；
3. **计划回填**：本文件 §十 执行日志——波次实际、候选/裁定对账、门禁真实数字、
   偏离记录（偏离必须附实测依据）；
4. **提交纪律**（每步单独提交，禁止 push，`git-commit-message.md` 格式）：
   - 本计划落盘：`docs(plans): add post-merge review closure plan`；
   - 评审记录 + 索引：`docs(review): record 2026-11-30 post-merge multi-dim review`；
   - 每个修复波一笔：`fix(<scope>): <summary>`（scope 取模块，如 `fix(lsp)`、
     `fix(tests)`）；文档订正：`docs(review): ...`；
   - 收尾回填：`docs(plans): backfill post-merge review execution log`。

## 八、风险清单

| # | 风险 | 缓解 |
|---|---|---|
| R1 | 审查员零产出/超时（先例 D-9/D-13） | 同步任务书 + 分相回报；零产出即主代理按剧本亲自兜底该域，如实标注，不阻塞 |
| R2 | 登记项在 master 侧已被后续改动顺带修复/失效 | §2.2 复核先行，FW 条目以复核结论为准，失效项转「已闭合」不重修 |
| R3 | 已闭环项无新证据重提 | 任务书内置 §2.2 清单 + 主代理回读反证撤回（先例：2026-11-28 两条 MAJOR 撤回） |
| R4 | 并行门禁 flake | `-n 1`/`--jobs 1` 复核并修用例，禁记偶发 |
| R5 | 基线口径漂移（先例：pr-review-quickfix-nav MAJOR#6） | 文档头部钉死 `f504aef4`/`8af42acc`，门禁表标注测量时点 HEAD |
| R6 | 修复面膨胀超单波容量 | FW 按文件域切波、批 ≤3；新 findings 裁定后并入对应波而非加塞 |
| R7 | 误手改 CHANGELOG 生成物 | 修复波禁触 `CHANGELOG.*` / `resources/changelog.*`，仅走 `tools.changelog` 机制 |
| R8 | 评审阶段被诱导改代码 | 任务书声明只读；审查员无写权限要求，落盘产物仅报告文本 |

## 九、回滚步骤

1. **单项修复回滚**：`git revert <fix-sha>`（修复波保持一项一提交或一波一提交，
   revert 粒度与提交粒度一致）；
2. **整波回滚**：波内提交连续时 `git revert --no-commit <波首>^..<波尾> && git commit`；
3. **文档回滚**：评审记录/索引/回填提交同样 `git revert`；评审记录事实性错误优先
   **追加订正段**而非删除历史事实（只读事实文档纪律）；
4. **兜底基线**：`git reset --hard 8af42acc` 回到本轮起点（该提交树 == master 树，
   无独有产物丢失；执行前确认无未回填的独有文档提交，若有先 `git stash -u` 留存）；
5. 回滚后必须重跑六道门禁确认回到全绿态，并在 §十 登记回滚事件与原因。

## 十、执行日志回填区（执行时填写）

- [x] 合并与冲突解决：`8af42acc`（§三.7 行数表与镜像按合并后实测 1737/881 取
      master 侧，`test_architecture.py` 49 用例全绿；合并后分支树 == master 树）。
- [x] wave-1 交付与回读结论：SA 3 keep（2 MAJOR：open 重绘时序缺口、label 换行击穿；
      1 MINOR：reveal 边框 off-by-one）+ 2 SUGGESTION + 5 kill（均附同行反证）；
      SB 2 MINOR（lsp_sync 循环不变量/重复复制）+ 1 SUGGESTION + 2 SUSPECT + 4 kill；
      SC 2 MINOR（用例计数 48→49、包根惰性 docstring）+ 4 SUGGESTION + 2 kill。
      主代理逐条现读复核全部成立（quickfix_panel/quickfix_flows/lsp_sync/manager/
      test_architecture/flows_init 现读核实）。
- [x] wave-2 交付与回读结论：SD 6 MINOR（回调别名缺失、lsp_sync docstring、
      UI_FROZEN 死登记 modals、QuickFixList 摘要行、面板空 severity 悬空段、
      quickfix_flows 零 logger）+ 4 SUGGESTION + 1 SUSPECT；SE 4 MINOR
      （replace 选择契约无钉、push_jump 枚举过期、计划文档计数矛盾、冒烟场景
      docstring 计数）+ 5 SUGGESTION。D13 素材：新 5 测试文件 collect 28、
      14 文件合计 260、architecture 49。
- [x] 登记复核清单结果：2026-11-28 pr-review M1–M19 中 17 条未处置（M18 已闭、
      M4/M15 部分形态在位），本轮 FW 全量处置；D-15a/D-15b/D-16 复核仍有效并
      随修复波闭合；D-11 维持待用户裁决；quickfix-nav 轮登记 M1/M2/M3/A-12
      现读 unchanged 维持；2026-11-26 轮修复形态抽查未回归。
- [x] 裁定表与修复波实际文件清单：
      FW-a `76d029be`（26 文件 +499/−80）：产品面 2 MAJOR + 全部当轮 MINOR +
      pr-review M1–M9 + D-15；偏离：SD1 别名落 `find_replace.py` 而非
      `flows/__init__.py`（L2 owner 先例 `RevealFn`，放 flows 将迫使 screen 反向
      import L3 触 `UPWARD_EDGES_FROZEN` 空集守卫）；A1 实测 Textual 8.2.8
      display 翻转必发 Resize，故未加 `call_after_refresh` 兜底；D-15a 采
      cap 500+显示宽度候选（累计预算需跨调用状态，弃）；D-15b 采小上界钳制
      （批量原语需动 `buffer.py`，弃）。
      FW-b `c71348e8`（16 文件 +389/−81）：M10–M16、M19、SD4、M1 残留
      （manager.py 注释）、SE4、M17、SC C2、SC date、SC C1、SE3。
      迭代 `f0da7316`（7 文件 +90/−5）：复轮 MAJOR-1 + MINOR-1..4。
- [x] 回炉复审结论：`code-review-expert` 对 `76d029be~1..c71348e8` 交付
      0 BLOCKER / 1 MAJOR / 4 MINOR / 3 SUGGESTION / 1 SUSPECT；闭合对账逐条
      通过（含 SIZE 三方 vim 1744、R10/R12/R13 守卫、判别力回滚推演 4 例）；
      MAJOR 与 4 MINOR 已随 `f0da7316` 归零，余项入评审记录 §③/§⑤。
- [x] 门禁实测（测量时点 HEAD `f0da7316`，全部 exit 0）：pyright 四路径 0 errors；
      `pytest -n auto` 全绿；架构 49 passed；覆盖率 **92.88%**（4172 passed·10 skipped，
      阈值 75）；冒烟 129/129 场景（检查数 1579 于 `c71348e8` 实测）；
      changelog released 段一致（Unreleased 滞后 84 提交，规则容忍）；`diff --check` 0。
- [x] 提交序列：`8af42acc`（merge）→ `b95167ed` docs(plans) 方案 →
      `76d029be` fix(review) FW-a → `c71348e8` fix(review) FW-b →
      `f0da7316` fix(review) 复轮回炉 → docs(review) 评审记录 + 索引 + 本回填
      （见下一提交）。
