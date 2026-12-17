# plan-d：M5 单一事实源 + M6 规则去编年史 + M3 偿还语义 + M4 增量预算（wave-2）

- 发现来源：IL3XKW M5、M6、M3（治理语义部分）、M4（治理条款部分；阈值分层**否决**，依据 overview §四.4）
- 波次：wave-2（与 plan-e ∥ plan-f 并行，文件互不重叠）
- 性质：治理机制修订——规则文本 + `tests/test_architecture.py` 登记表/守卫；零产品代码

## 一、目标与非目标

目标：
1. **M5①**：豁免行数以 `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS` 为唯一事实源；规则 §三.7 删除行数表（实测 `architecture-boundaries.md:463-495` 含表 + 三方同步注记），只留名单与豁免理由；
2. **M5②**：规则文本中的数字型快照断言改为"以 `tests/test_architecture.py` 登记表为准"的引用（实测漂移点：`:683` "ANY_REGISTRY … 初始为 N1/N2/N3 三类共 10 个符号键"，实际 7 键；`:679` "51 个用例"；`:835` "49 passed" 系列复测流水）；
3. **M5③**：`test_editor_size_exemption_is_registered`（`:2149-2168`）的 `len == 8` 硬编码改为与规则 §三.7 名单互查；
4. **M6①**：`architecture-boundaries.md` 903 行 → **<400 行**：正文只保留 R1-R15 条款 + 当前名单 + 守卫索引；历史登记/复测流水/逐波注记迁往新文件 `.trae/documents/arch-boundary-ledger.md`（不强制加载，可查证）；
5. **M6②**：ledger 每节带"何时可删"退出条款；
6. **M6③**：documents 归档**立约定不动存量**（裁决依据 overview §四.5：657 md、1253 条内部互链、409 处外部引用、`tools/pack/wiki/sources.py:139-172` 按目录名生成 wiki 分组路径）——约定落 `doc-conventions.md` §一；
7. **M3 治理**：R11 登记语义由"冻结存量"改"限期偿还"：`UI_FROZEN_FILES` 每个键必须同批在 `UI_FROZEN_REPAYMENT` 写明偿还路径，守卫执法；已解耦模块及时出名单；
8. **M4 治理**：§三.7 增"增量预算"条款（豁免文件单次修改净增 >50 行须先附拆分评估）与 `editor.py` 硬约束条款（plan-g 完成后行数冻结，下次越线必须拆分而非续豁免）。

非目标：
- 不迁 `.trae/documents/` 存量文件（约定先行，专项批次另行闭环）；
- 不改任何 R 条款的规范语义（只搬取证记录）；
- 不改 §一/§三/§六 的章节编号与标题主干（外部引用锚点必须稳定：`plan-architect-designer.md`、`python-coding-style.md`、各计划文档大量引用"§三.7 / §三.8 / §六 #NN"）。

## 二、现状取证（实测）

- 规则 903 行；膨胀面：§一 L3 清单逐波接入注记（`:18-44`）、R11 登记叙事（`:153-196`）、§三.7 豁免复测流水（`:354-578`，含 12+ 个"已出名单"历史条目）、§三.8 逐波接入记录（`:591-629`）、§六 前言复测流水（`:679-721`）与"49 passed"计数史（`:835-837`）；
- `test_size_exemption_line_counts_match_rule`（`tests/test_architecture.py:1047-1064`）：以 `"Current measured line counts (2026-11-30"` 与 `"2026-10-09 复核口径修正"` 为锚解析规则表文本三方比对——锚字符串本身即版本漂移源；
- `test_editor_size_exemption_is_registered`（`:2149-2168`）：`assert len(SIZE_EXEMPT_FILES) == 8` + 6 名子集断言；
- `UI_FROZEN_FILES` 15 键（`:203-297`）无任何偿还/退出信息位；
- `SIZE_EXEMPT_LINE_COUNTS`（`:459-468`）与实测行数当前一致（plan-b/c 若扰动 commands.py 行数，wave-1 已要求两处同步回填，wave-2 开工时以回填后的值为基线）。

## 三、改动设计

### 3.1 `tests/test_architecture.py`（守卫与登记表）

1. **改写** `test_size_exemption_line_counts_match_rule` → `test_size_exemption_line_counts_match_source`：
   - 删除规则文本解析（`text.index(...)` 段）；
   - 断言一：`set(SIZE_EXEMPT_LINE_COUNTS) == set(SIZE_EXEMPT_FILES)`；
   - 断言二：逐键 `len((YATE / key).read_text(encoding="utf-8").splitlines()) == SIZE_EXEMPT_LINE_COUNTS[key]`；
   - docstring 注明：本表是行数唯一事实源（IL3XKW M5），规则 §三.7 不再携带数字。
2. **改写** `test_editor_size_exemption_is_registered`：
   - 删 `len == 8`；
   - 新增规则名单互查：从 `RULES` 文本 §三.7"豁免名单"段（锚：`- 豁免名单` 起、`**Current measured` 删除后的 `- 负面清单` 止）正则提取 `` `([a-z_./]+\.py)` `` 路径名集合，断言 `== SIZE_EXEMPT_FILES`；
   - 保留 `editor.py` / `commands.py` 在名单内的显式断言（历史语义）。
3. **新增** `UI_FROZEN_REPAYMENT: dict[str, str]`（紧随 `UI_FROZEN_FILES`）：15 键逐一写明偿还路径（英文），基线值：
   - `flows/session_flows.py` → "repay in arch-audit plan-h: pane verbs injected as callables, drop the panes import"；
   - `flows/lsp_navigation_flows.py` → "repay in arch-audit plan-h: prompt/popup/views verbs injected"；
   - `flows/document_flows.py` → "repay in arch-audit plan-h: pane/explorer/prompt verbs injected"；
   - `flows/overlay_flows.py` → "by design: this flow IS the overlay UI orchestrator (screens are its domain); exit = none, reviewed per wave"；
   - 其余 11 键：按"widget 直引 → 回调注入"或"UI 编排本职"两类如实填写（执行者逐模块 grep `editor_components` 符号用法后撰写，禁止套话）。
4. **新增守卫** `test_ui_frozen_files_carry_repayment_paths`：
   - `set(UI_FROZEN_REPAYMENT) == set(UI_FROZEN_FILES)`（双向，多键少键都红）；
   - 每值非空、纯 ASCII、≥20 字符（防空串占位）；
   - 该守卫为 §六 对照表新行 **#52**（用例总数 51→52；plan-a 的演练用例使收尾计数为 53，§六 表注记同步）。
5. **新增守卫** `test_rule_size_exemption_carries_no_line_count_table`：
   - 对 `RULES` 文本 §三.7 区段正则 `\|\s*`[^`]+\.py`\s*\|\s*\d+\s*\|` 断言零命中——防行数表回潮（M5 红线的自动化）。

### 3.2 `.trae/rules/architecture-boundaries.md`（903 → <400）

迁移原则：**规范留正文，取证进 ledger**。逐节处置：

| 正文节 | 保留 | 迁出（→ ledger 对应节） |
|---|---|---|
| §一 L3/L1/L0 清单 | 模块名单本身 | 每模块"2026-11-xx wave-x 接入/补登"注记（`:18-44`、`:52-69`） |
| R2/R4/R6/R12/R14 条款 | 条款与白名单 | 核对补入历史括注（"2026-09-28 核对补入"等） |
| R11（`:153-196`） | 条款 + "先登记后 import" + **新语义：限期偿还**（每键须有 `UI_FROZEN_REPAYMENT` 条目；已解耦即出名单，援引 `git_flows`/`file_watch_flows` 免登记先例） | 逐波登记叙事（document_flows/hex-view/which-key/marks/lsp-nav/quickfix/session-persist 六段） |
| §三.7（`:352-580`） | 800 阈值、拆分判据、**8 文件名单 + 各一句豁免理由**（无行数）、增量预算新条款、editor.py 硬约束新条款、负面清单（logs.py） | 全部复测流水（`:359-461` 内嵌数字史、`:463-543` 行数表与 re-measure 注记）、"已出名单"12 条史（`:544-578`） |
| §三.8 | 6 条接入清单本身 | 5 段逐波接入记录（`:591-629`） |
| §六 | R 条款→守卫名对照表（51+1 行，守卫索引属规范） | 前言复测流水（`:679-721`）、"49 passed"计数史（`:835-837`）、表内用例描述中的日期/commit 括注压缩为守卫名 |

新条款文本（§三.7 内，替换被删表格的位置）：

```markdown
   - 行数唯一事实源：实测行数只登记在 `tests/test_architecture.py` 的
     `SIZE_EXEMPT_LINE_COUNTS`（守卫 `test_size_exemption_line_counts_match_source`
     逐项比对 `splitlines()`）；本节不再携带数字，改文件时只回填该表。
   - 增量预算（2026-12-18，IL3XKW M4）：豁免文件单次修改净增 **>50 行**
     （`splitlines()` 口径）必须先附拆分评估结论（拆缝在哪、为何本次不拆），
     否则不得续豁免；评审环节执法，不设自动守卫。
   - `editor.py` 硬约束（IL3XKW M1.3）：组装瘦身（arch-audit plan-g）完成后
     其豁免行数冻结为当次实测值；后续 wave 再触发增长须先拆分（新工厂/新子模块），
     不得以续豁免吸收。
```

ANY_REGISTRY 句改写（`:679-683`）："（键 `相对路径#符号/字段名`，值非空英文理由；**当前键集以 `tests/test_architecture.py` 的 `ANY_REGISTRY` 为准**）"——删除"初始为 … 10 个符号键"快照。§六 首句改："守卫用例以 `tests/test_architecture.py` 为准（下表为条款索引，计数不设快照）"。

### 3.3 新建 `.trae/documents/arch-boundary-ledger.md`

结构：

```markdown
# arch-boundary-ledger（架构边界登记簿：取证流水与历史名单）
> 本文件是 architecture-boundaries.md 的取证附件：只读历史，不强制加载。
> 每节末尾为"何时可删"退出条款。

## 1. §一 逐波接入注记（原 :18-69）
## 2. R11 登记叙事（原 :153-196）
   - 何时可删：对应 flows 模块解耦出 UI_FROZEN_FILES 后，其登记段落保留至
     下一个年度归档窗口即可删（解耦事实已由守卫与 git 历史承载）。
## 3. §三.7 豁免复测流水与行数史（原 :359-543）
   - 何时可删：文件出豁免名单（拆分完成）即删其流水段。
## 4. §三.7 已出名单（原 :544-578）
   - 何时可删：永久保留（防"拆了又长回"无据可查）。
## 5. §三.8 逐波接入记录（原 :591-629）
## 6. §六 守卫复测流水（原 :679-721, :835-837）
   - 何时可删：仅保留最近 3 次复测计数，更早的删。
```

迁移为**纯搬运 + 锚点句**，不改写历史内容（历史数字在 ledger 内保留原样，含"初始 10 键"等当时快照，并在 §6 顶部加一行勘误注记："ANY_REGISTRY 现势键数以守卫表为准，2026-12-18 实测 7 键"）。

### 3.4 `.trae/rules/doc-conventions.md`（归档约定，M6③）

§一 末尾追加：

- 归档约定：`<task>-plans/` 目录在对应功能合入 `master` **满 90 天**后，可由专项批次迁入 `.trae/documents/archive/`；迁移批次必须同批修复指向被迁文件的相对链接（grep 清单法），并复核 `tools/pack/wiki` 收集面（分组名变为 `archive`）；
- "既有计划即模板"的指引只指向活跃集（`documents/` 根与非 archive 子目录）；
- 本约定自 2026-12-18 生效，**存量不批量迁移**（裁决记录见 `arch-audit-plans/overview.md` §四.5）。

## 四、Mermaid：三方同步 → 单一事实源

```mermaid
flowchart LR
    subgraph before[改前三方比对]
        R1[规则 §三.7 行数表] --- G1[守卫解析表文本×映射×实测]
        M1[SIZE_EXEMPT_LINE_COUNTS] --- G1
    end
    subgraph after[改后单一事实源]
        R2[规则 §三.7 仅名单+理由] -->|名单互查守卫| S[SIZE_EXEMPT_LINE_COUNTS]
        S -->|逐键 splitlines 守卫| F[(源文件实测)]
    end
```

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -c "import pathlib; print(len(pathlib.Path('.trae/rules/architecture-boundaries.md').read_text(encoding='utf-8').splitlines()))"
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

判定：
1. 第一条输出 **< 400**；
2. `test_architecture.py` 全绿且用例数 = 上波收尾值 + 2（#52 偿还守卫 + 行数表防回潮守卫；plan-a 演练用例另计 +1）；
3. `grep -c "Current measured line counts" .trae/rules/architecture-boundaries.md` = 0；`grep -c "初始为 N1/N2/N3" ...` = 0；
4. `.trae/documents/arch-boundary-ledger.md` 存在且含 6 节与退出条款；
5. 全量回归 0 红（守卫改名不得有残留引用：`grep -rn "line_counts_match_rule" tests/ .trae/` 仅允许历史文档命中）。

## 六、风险与回滚

- 风险 1：瘦身误删规范条款 → 执行者按 §3.2 表逐节"先加 ledger 锚、再删正文段"，收尾用 `git diff --stat` 复核删除行全部能在 ledger 中 grep 到原文；
- 风险 2：外部引用断锚（agents/rules/plans 引用 §三.7/§六 #NN）→ 章节编号与守卫名全部保留；守卫改名一处（`match_rule`→`match_source`）已列入验收 grep 清单；
- 风险 3：`UI_FROZEN_REPAYMENT` 15 条偿还路径质量参差 → plan-h 完成后其中 3 条转为"已偿还"删除，其余在下次评审按"限期"复核；
- 回滚：`git revert <plan-d commit>`（规则 + 测试 + ledger 单提交；ledger 为新文件随 revert 删除）。
