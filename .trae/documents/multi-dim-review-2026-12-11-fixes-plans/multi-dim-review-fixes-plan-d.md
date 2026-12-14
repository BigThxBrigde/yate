# 子计划 d（wave-4）：两处评审文档漂移（路径脱敏 + #81 状态）

> 主计划：[`../multi-dim-review-2026-12-11-fixes-plan.md`](../multi-dim-review-2026-12-11-fixes-plan.md) ·
> 总纲：[`overview.md`](overview.md)
> 覆盖 finding：**9 + 10（MINOR / doc-drift）**。
> 波次：wave-4。纯文档变更，按 `misc-rules.md` §三 豁免执行者侧测试；
> **最终合并全量六门禁仍由主代理运行**。

## 1. 输入

- 主代理分诊结论：finding 9（评审记录暴露本机盘符路径）、finding 10（#81 状态仍写"待批准"）。
- 取证事实（主计划 §三 #9 / #10）：
  - `.trae/reviews/2026-12-08-file-manager-first-frame.md:5` 含本机盘符绝对路径
    （真实原文不在本计划内复述，遵守 `doc-conventions.md` §五；执行者按行号取证），
    违反该条「禁止绝对路径 / 真实路径脱敏」；
  - `.trae/reviews/README.md:235`（叙述段）、`:434`（#81 表行）写
    `修复方案待用户批准`，而同文件 `:343-344` 已写明
    "其修复已随本分支后续修复轮落地，合并回 master 时销账"；
  - 调研补充（**同一 finding 的第三处同文表述**，不是新 finding）：
    `README.md:538`（按日期排列的评审一览表中 2026-11-26 行）也有完全相同的
    `👀 仅出评审记录，修复方案待用户批准（本轮零产品代码改动）`。三处必须一起改，
    否则"待批准"状态仍残留、验证无法零命中。

## 2. 独占文件清单（执行者）

1. `.trae/reviews/2026-12-08-file-manager-first-frame.md`
2. `.trae/reviews/README.md`

不触碰任何产品代码、测试、规则、计划文件。

## 3. 具体修改（定位到文件:行号）

### 3.1 finding 9 — 工作区路径脱敏

**文件**：`.trae/reviews/2026-12-08-file-manager-first-frame.md:5`

```markdown
<!-- 改前（本机盘符绝对路径原文见该文件 :5，本计划不复述具体路径） -->
- 工作区：`<本机盘符绝对路径>`，分支 `feature/fix-file-manager-welcome-flash`
<!-- 改后：用可移植 worktree 措辞，保留分支名供追溯 -->
- 工作区：独立 worktree（分支 `feature/fix-file-manager-welcome-flash`）
```

> 改前行的 `<本机盘符绝对路径>` 是占位符；执行者以
> `.trae/reviews/2026-12-08-file-manager-first-frame.md:5` 实际文本为替换源，
> 只改该行"工作区："之后到逗号前的路径片段。

- 依据 `doc-conventions.md` §五第 2 段「真实路径脱敏」：环境事实用可移植写法表达；
  分支名不是文件路径，保留不违反规则。
- 不新增本机绝对路径、不引入 URL；其余行（`:6-10` 的提交号与基线）不动。

### 3.2 finding 10 — #81 状态对齐（三处同改，不 invent facts）

**文件**：`.trae/reviews/README.md`

#### 3.2.1 叙述段 `:235`（属 `:226-237` 的 2026-11-26 增量段）

```markdown
<!-- 改前（句尾） -->
... / changelog 0。本轮不修改产品代码，修复方案待用户批准。
<!-- 改后（句尾；沿用 :344 的既有事实措辞） -->
... / changelog 0。本轮评审零产品代码改动；其修复已随本分支后续修复轮落地，合并回 master 时销账。
```

- "本轮评审零产品代码改动"是评审轮自身的事实，与 `:343-344` 不矛盾；
- "已随本分支后续修复轮落地 / 合并回 master 时销账"逐字取自 `:344`，**不编造**
  修复提交的 hash、门禁数字或关闭日期。

#### 3.2.2 注册表 #81 表行 `:434` 的状态单元格

```markdown
<!-- 改前 -->
| 👀 仅出评审记录，修复方案待用户批准（本轮零产品代码改动）；门禁全绿：pyright 0 / 全量 pytest `-n auto` 0（4062 收集·0 failed·10 skipped）/ 架构 47 / 覆盖率 92.76% / 冒烟 128/128·1554 checks / changelog 0 |
<!-- 改后 -->
| ✅ 修复已落地（评审轮自身零产品代码改动；其修复已随本分支后续修复轮落地，合并回 master 时销账，见本索引 2026-11-30 复核登记）；评审轮门禁全绿：pyright 0 / 全量 pytest `-n auto` 0（4062 收集·0 failed·10 skipped）/ 架构 47 / 覆盖率 92.76% / 冒烟 128/128·1554 checks / changelog 0 |
```

- 只替换状态单元格；表行的 finding 描述、证据链接、评审轮门禁数字**逐字保留**
  （这些是 2026-11-26 评审时点的真实数字，不得改写为修复轮数字）。
- "见本索引 2026-11-30 复核登记"指 `:336-344` 段（含 `:343-344`），
  不新增链接、不伪造 commit hash。

#### 3.2.3 评审一览表 2026-11-26 行 `:538`（同 finding 的第三处同文表述）

```markdown
<!-- 改前（状态单元格） -->
| 👀 仅出评审记录，修复方案待用户批准（本轮零产品代码改动）；门禁 pyright 0 / 全量 pytest `-n auto` 0（4062 收集·0 failed·10 skipped）/ 架构 47 / 覆盖率 92.76% / 冒烟 128/128·1554 / changelog 0 |
<!-- 改后 -->
| ✅ 修复已落地（评审轮自身零产品代码改动；其修复已随本分支后续修复轮落地，合并回 master 时销账，见本索引 2026-11-30 复核登记）；评审轮门禁 pyright 0 / 全量 pytest `-n auto` 0（4062 收集·0 failed·10 skipped）/ 架构 47 / 覆盖率 92.76% / 冒烟 128/128·1554 / changelog 0 |
```

- 与 3.2.2 同措辞，保持两个索引视图一致；其余单元格与链接不动。

### 3.3 文档规则核对

| 规则 | 状态 |
|---|---|
| `doc-conventions.md` §二.1 评审记录是只读事实文档 | 本次只改**索引** README 的状态列与评审记录的**环境脱敏**，不新增 finding 内容、不放修复排期 |
| `doc-conventions.md` §五 相对路径 / 路径脱敏 | 改后无盘符路径；README 中既有相对链接保持原样 |
| `misc-rules.md` §三 纯文档豁免 | 本波 2 个 `.md`、零可执行行为变更 → 执行者免跑测试；主代理最终门禁不豁免 |

## 4. 备选方案与否决理由

| 备选 | 否决理由 |
|---|---|
| 只改 #81 表行 `:434`，不改 `:235` / `:538` | 同一评审的状态在三个索引视图出现，留一处即残留漂移，`待用户批准` 无法零命中 |
| 把"待批准"改成"已合并进 master" | `:344` 明写"合并回 master 时销账"，当前尚未合并；这样写是 inventing facts |
| 删除该行 / 改用日期排序重排索引 | 超出 finding 范围，破坏编号与交叉引用 |
| 顺带脱敏全仓其余历史路径 | `doc-conventions.md` §五末条明定"存量随下次修改逐步迁移、不做专项清扫"；本波只处理明确点名的 `:5` |

## 5. 新增测试与验证方案

本波**不新增测试**（纯文档，`misc-rules.md` §三）。验证以文本断言与人工复核为主：

### 5.1 验证目标

1. finding 9：评审记录 `:5` 无本机盘符 / 家目录形态路径，分支名保留。
2. finding 10：README 三处 "待用户批准" 全部替换为 closure 措辞，且评审轮门禁数字未被改动。

### 5.2 执行者验收命令（纯文档，无需 pytest）

```powershell
git --no-pager diff --check
Select-String -Path .trae/reviews/2026-12-08-file-manager-first-frame.md -Pattern '[a-zA-Z]:[/\\]' | Measure-Object | Select-Object -ExpandProperty Count
Select-String -Path .trae/reviews/README.md -Pattern '修复方案待用户批准' | Measure-Object | Select-Object -ExpandProperty Count
Select-String -Path .trae/reviews/README.md -Pattern '其修复已随本分支后续修复轮落地' | Measure-Object | Select-Object -ExpandProperty Count
```

通过判定：

- `git diff --check` 退出码 0（无尾随空白 / 冲突标记）；
- 第 2 条输出 `0`（无本机路径命中）；
- 第 3 条输出 `0`（无残留"待批准"）；
- 第 4 条输出 `3`（`:235` / `:434` / `:538` 三处均已对齐）。

### 5.3 人工复核步骤

1. 打开 `.trae/reviews/2026-12-08-file-manager-first-frame.md:5`，确认工作区描述为
   "独立 worktree（分支 `feature/fix-file-manager-welcome-flash`）"，无盘符。
2. 打开 `.trae/reviews/README.md:434` 与 `:538`，确认状态列为 `✅ 修复已落地`，
   且评审轮门禁数字仍为 pyright 0 / 4062 收集 / 架构 47 / 92.76% / 128/128·1554 / changelog 0。
3. 打开 `:235`，确认段尾不再说"待批准"，且未新增任何 commit hash 或合并声明。
4. 确认两个文档的其它行 `git diff` 零改动（改动范围仅 4 处文本）。

## 6. 执行者定点验收命令（wave-4，汇总）

即 §5.2 的四条命令；执行者**不运行** pyright / pytest / 冒烟 / changelog 门禁
（按 `misc-rules.md` §三 豁免）。主代理在最终收口时运行完整六门禁
（见主计划 §六 / 总纲 §三），确认文档改动未触发任何门禁（预期全部与基线一致）。

## 7. 风险与回滚

| 风险 | 触发条件 | 影响 | 缓解 |
|---|---|---|---|
| 改到评审轮门禁数字 | 整行替换时手误 | 历史事实失真 | 只替换状态单元格 / 句尾；§5.3 人工复核逐字比对 |
| 残留第四处"待批准" | 漏掉 `:538` | 漂移未闭合 | §5.2 第 3 条要求零命中；三处同改 |
| 相对链接被破坏 | 误改证据列 | 索引断链 | 不动链接列；`git diff` 范围复核 |
| 脱敏措辞引入新绝对路径 | 写了绝对 worktree 路径 | 违反 §五 | 用"独立 worktree"概括，只保留分支名 |

回滚：

```powershell
git checkout -- .trae/reviews/2026-12-08-file-manager-first-frame.md .trae/reviews/README.md
```

回滚后 §5.2 的四条验证命令应恢复改前输出（路径命中 1、"待批准" 命中 3、
closure 措辞命中 0）；主代理最终门禁仍按基线全绿。
