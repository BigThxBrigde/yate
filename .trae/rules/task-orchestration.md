---
alwaysApply: true
scene: task_orchestration
---

# task-orchestration（任务闭环编排）

本规则是**执行任务的总入口**：任务开始时先按 §一 分流——简单任务走快速通道
（§1.1）直接执行，非平凡任务在**主代理会话**内按角色剧本推进闭环（§1.2 → §二）。
角色定义文件（`.trae/agents/*.md`）是唯一执行剧本，本规则只做强制入口与分流，
细节以剧本为准。

## 一、总入口：任务分流

任何任务开工前先在本节分流；**拿不准是否简单时，一律按非平凡任务处理**（走闭环）。

### 1.1 简单任务：快速通道（不走闭环）

**适用**：typo 修正、单个文档/规则条目的修改、措辞与格式调整、简单 fix 等满足
以下全部条件的任务：

- 改动小而局部（通常 1~2 个文件），不触碰架构边界、不跨层；
- 无多方案选型，无需先调研代码；
- 不满足 `plan-before-execute.md` §一任何判据，且用户消息不含
  「新任务」「新issue」「新计划」关键字。

简单任务**不走闭环流程**，但必须：

- **做简单 review**：完成后自查一遍 diff，确认与意图一致、无意外附带改动、
  未违反已加载规则、未引入新缺陷或既有行为回退——无须派 `code-review-expert`，
  但不得跳过自查；
- **修复类改动加严**（2026-12-10 用户裁决）：执行修复必须认真仔细——修复前
  先重读受影响代码与相关规则条款（禁止凭记忆改）；修复后跑受影响面既有用例；
  被修行为没有用例钉住时，先补回归用例再修；
- 代码改动遵守 `python-coding-style.md`；
- 文档改动遵守 `doc-conventions.md`（命名 / 相对路径引用 / 双语同步等）；
- 提交信息遵守 `git-commit-message.md`；完成即单独提交，粒度最小化
  （见 §二「提交纪律」），不得攒批。

### 1.2 非平凡任务：闭环流程

满足 `plan-before-execute.md` §一任一判据（≥3 文件 / 跨层触架构边界 / 多方案需选型 /
需先调研 / 用户要求），即走 §二闭环流程。

**关键字触发**：用户消息中出现「新任务」「新issue」「新计划」任一关键字，
即视为新任务，必须走闭环流程，无需再对照其余判据。

**优先级最高**：本规则与其他规则（含 `plan-before-execute.md`、`subagent-workflow.md`）
同时被触发时，**以本规则为准**——§一分流是唯一入口；对非平凡任务，闭环流程是
唯一执行路径，其它规则的流程要求（如方案先行、子代理并行）并入本闭环的对应环节
（【方案】/【执行】）执行，不各自独立成流程。

### 1.3 子代理模型选择（按主代理来源）

> **适用范围**：本节规则依据**主 agent 或 chat 的来源**决定子代理的模型分配；
> 不再按本地时段调度。模型选择由任务编排总入口统一管辖，是 spawn 子代理前的
> 强制判定项；其它文件（含 `subagent-workflow.md`）不再重复定义，以本节为唯一规范来源。

1. **若主 agent 或 chat 来自 CodeBuddy 插件**（spawn 时按下表指定模型）：

   | 子代理 | 模型 |
   |---|---|
   | `plan-architect-designer` | Hy4 preview |
   | `plan-executor` | GLM-5.3-Flash |
   | `code-review-expert` | DeepSeek-V4.1-Flash |

2. **若主代理来自 Trae IDE**（spawn 时按下表指定模型）：

   | 子代理 | 模型 |
   |---|---|
   | `plan-architect-designer` | qwen-3.7-plus |
   | `plan-executor` | glm-5.3-flash |
   | `code-review-expert` | DeepSeek-V4.1-Flash |

3. **判定时点**：以**当前会话的主代理来源**为准；整批任务按同一来源的模型下发，中途不切换。
4. 本节未列出的子代理类型不受模型调度约束。
5. **模型失败回退**：spawn 时若 agent 定义文件（`.trae/agents/*.md`）frontmatter 的
   `model:` 值在运行时报错（模型未注册 / 不可用等，如 `Model "X" not found`），
   **不得修改定义文件**，直接改在 spawn 任务书中指定**本节表格中当前主代理来源
   对应的模型**重试一次（最多一次；重试时模型参数已变更，符合
   `subagent-workflow.md` §五.4）；重试仍失败则按 §三 兜底，主代理亲自按剧本
   执行并如实标注"子代理零产出"。本表格是模型分配的唯一规范来源，定义文件的
   静态 `model:` 字段与表格冲突时以本节为准（定义文件保持只读，运行时以 spawn
   指定的模型为准）。

## 二、闭环流程（逐步登记，文档是唯一事实来源）

> **分支模型（单主干 `master`）——本节是分支基线的唯一规范来源**
> （2026-11-08 起恢复原先基线）：
>
> - `master`：**唯一基线，也是全部工作分支的合并 / PR 目标**——所有新分支
>   （含 worktree 分支）一律以 `master` 为 parent，起点须为已与 `origin/master`
>   同步的本地 `master`；工作分支只合入 `master`；
> - **`develop` 分支已弃用**：不再作为 parent、合并 / PR 目标或 diff 基线，
>   闭环流程内不得向 `develop` 合流或推送；既有 `develop` 分支及其在计划 /
>   评审记录中的相关记载仅作 2026-11-07..08 期间的历史事实，不作操作口径，
>   也不自动删除该分支；
> - 其它规则 / skill / agent 剧本涉及默认 base ref 或合并目标时，一律以本节为准：
>   评审 / 审计未显式给 base ref 时按 `master` 取 merge-base；`main` / `develop`
>   不作为本仓库默认基线，通用 skill 中 `main` 优先 / fallback 的表述不得覆盖本节。

1. 【领会】只负责动手前的**环境与情报准备**，不做任务分析（任务分析属规划，见步骤 2）：
   - **新任务**先建独立 worktree 与分支，**一律以 `master` 为 parent**
     （`git worktree add ../yate-<task> -b feature/<feat|fix|docs|ref|enh>-<task> master`，
     起点须为已与 `origin/master` 同步的本地 `master`），符合单主干分支规范；
     **禁止以 `develop` 或其它分支为起点**；
   - **worktree 不与主仓共享虚拟环境**——新建 worktree 后必须在其目录内重建沙箱，
     否则后续 pyright / pytest / 冒烟全部指向主仓 `.venv`，污染主环境：
     ```powershell
     python -m venv .venv
     .venv\Scripts\python.exe -m pip install -e ".[dev]"
     ```
     安装完成须在 worktree 内自证沙箱生效
     （`.venv\Scripts\python.exe -c "import yate; print(yate.__file__)"` 应指向该 worktree 路径）；
   - **续作任务**先 `git worktree list` 复用现有 worktree（含其已有 `.venv`，不得重复新建）；
   - **issue 文本读取整理**：读取并梳理任务相关的 issue / 需求文本、约束与既有上下文，
     作为步骤 2 规划者的输入素材——只整理、不分析，不产出方案。
2. 【方案】按 [plan-architect-designer](../agents/plan-architect-designer.md) 剧本**先分析任务、再产出方案**（任务分析并入规划角色，承接步骤 1 整理的 issue 素材），落盘
   `.trae/documents/<task>-plan.md`（相对路径；复杂任务拆子计划到
   `.trae/documents/<task>-plans/` 并严格定制执行波次）。计划/子计划的命名规范
   以 `doc-conventions.md` §一 为唯一规范来源，本节不再重复。
3. 【批准】向用户呈现方案，**未经批准不得进入执行**（plan-before-execute 硬性流程）。
4. 【执行】按 [plan-executor](../agents/plan-executor.md) 剧本实施：独占文件清单 + 计划内验收命令；
   文件不重叠的步骤按波次并行，波次间串行。
   **修复执行纪律（2026-12-10 用户裁决，修复轮与首轮实现同效）**：执行修复
   （评审迭代波 / pr-review 修复波 / 用户报障修复）必须认真仔细——
   ① 修复前重读计划文档对应小节与受影响代码现状，禁止凭记忆改；
   ② 修复后逐行自查 diff：与意图一致、无意外附带改动、不违反已加载规则
   （架构边界 / 编码风格 / 文档约定）；
   ③ 跑受影响面验收命令，确认未引入新缺陷、未造成既有行为回退；能钉住
   被修行为的回归用例随修复一并落地；flake 一律 `-n 1` 复核（见步骤 7 与
   `python-coding-style.md` §4.7），不得记成"偶发、重跑即过"。
5. 【审核】按 [code-review-expert](../agents/code-review-expert.md) 剧本评审全部改动：pyright / pytest /
   架构测试 / 覆盖率（`--cov-fail-under=75`）/ 冒烟，结论附实测结果与退出码。
6. 【迭代】存在 blocker / major → 回到步骤 2 重新设计；仅 minor → 登记待办。
   迭代上不封顶，直至无 blocker / major。每轮修复重走步骤 3→4，同受步骤 4
   的修复执行纪律约束：不违反规则、不引入新缺陷、不造成既有行为回退。
7. 【收尾】主代理亲自跑全量门禁（pyright + pytest + 架构测试，退出码 0）；
   **统一用并行口径**（与 CI 命令一致，禁止用串行跑法浪费时间）：
   ```powershell
   .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
   .venv\Scripts\python.exe -m pytest tests/ -q -n auto
   .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
   .venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
   .venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
   ```
   并行下出现时序 flake 时必须用 `-n 1` 复核并修用例（`python-coding-style.md` §4.7），
   不得把 flake 记成"偶发、重跑即过"；
   局部（单文件 / 目录）覆盖率运行须加 `--cov-fail-under=0`，否则会被
   `[tool.coverage.report] fail_under` 判红；
   回填文档（真实前后数字、偏离记录），按 `git-commit-message.md` 提交。

> **提交纪律（最小化提交，2026-12-10 用户裁决加严）**：
> 1. **每一小步执行完即提交一次**：粒度取可独立验证的最小语义单元——步骤内
>    的单个子计划 / 执行波次 / 单个评审 finding 修复 / 单条守卫或用例落地 /
>    单份文档回填，完成即按 `git-commit-message.md` 单独提交（scope 取该步
>    对象，如 `docs(rules): ...`），不等步骤收口、不攒到收尾一起提；
> 2. **一笔提交只含一个语义单元**：不混提无关文件、不把多步或多主题攒成
>    大批量提交——大提交稀释 `git log` / `blame` / `bisect` 的定位能力，
>    更改记录难查；
> 3. **只提交、不推送**——闭环流程内禁止执行 `git push`，推送必须由用户
>    显式要求后才进行。工作分支只合入 `master`；闭环流程内不自动合流，
>    也不向已弃用的 `develop` 合流或推送。

## 三、调度方式

- 子代理可以派发时：派 `general-purpose` 成员，任务书指定其先读对应角色文件
  再干活（「先读 `.trae/agents/<role>.md`，严格按其职责执行」），并遵守
  `subagent-workflow.md` 的批大小、探活、判死与只认落盘结果纪律。
- 无法派发或成员零产出时：主代理亲自按剧本执行，如实标注，不得阻塞主任务。
- 每步的输入、产出、审核结论、迭代轮次必须回填方案文档；偏离计划须显式记录并附实测依据。

## 四、上下文管理（context 压缩）

- context 占用达到 90% 才压缩：先落盘进度（已完成步骤、结论、下一步），
  再执行压缩；压缩后凭落盘记录续作，不得凭记忆重建事实。
- 派发子代理任务书时同样要求成员遵守本条。
