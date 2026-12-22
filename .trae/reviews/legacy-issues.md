# yate Code Review — 历史问题（早期登记，无日期）

## 历史问题

- [x] 输入时候，屏幕会闪烁，影响输入体验，加入放抖动机制。
- [x] yate 输入一个不存在的文件名，进程会卡住无任何输出，希望和vim一样，直接进入enew新建一个bug。

## 已知设计权衡与守卫局限（2026-10-01 登记）

来源：语义能力注入 PR 的 AI 审查（2026-10-01 00:18 第四轮，无阻断项、3 个改进建议）。
三条均为方案文档已登记的权衡或有意设计，当前不修复；触发条件出现时再评估。
2026-12-22 清零复核：前两条按「已裁决为有意设计、不修」销账（非已修复），第三条已核实销案。

- [x] `spawn` 动词签名擦除：`Callable[..., Worker[object]]` 的 `...` 使调用处关键字
  参数（`group=` / `exclusive=` / `exit_on_error=`）失去静态拼写校验，目前靠冒烟
  测试兜底（6 个流程模块，如 `yate/document_flows.py`）。若 `run_worker` 调用形态
  扩张或需更强静态保障，再评估更具体的 Callable 签名（注意 R2 禁新增 Protocol）。
- [x] AST 守卫 `_stringified_imprecise` 仅匹配顶层精确形态（`"App[Any]"` /
  `"App[object]"`），不捕获嵌套字符串化注解（如 `"list[App[Any]]"`）；当前仓库无
  此形态，扫描面已由方案声明（变量 / 参数 / 返回值三处顶层）。
- [x] 守卫 `test_flow_modules_hold_no_app_handle` 为非递归扫描——2026-12-20
  arch-review P2-6 顺手核实：现状扫描面 = `yate/` 顶层 + `yate/flows/` 全量
  （docstring 已声明该范围，与 plan Stage 3 一致）；L2（`editor_components/*`）
  经 Textual `self.app` 持有 App 属框架惯例，由 R3 守卫与 §六 #21-#23 覆盖，
  扩大扫描面会造成海量误报。扫描范围与 docstring 一致，按"已核实为有意设计"销案；
  模块布局调整时仍须同步复核。

## pack wiki 进度刷新与 Ctrl+C 治理：审查轮问题（2026-10-06 登记）

> **已迁出**：本轮 skill 审查的发现与逐条证据按 `doc-conventions.md` §二登记在独立
> 评审记录 [2026-10-06-pack-wiki-progress-skill-review.md](2026-10-06-pack-wiki-progress-skill-review.md)，
> 修复方案与执行记录见
> [pack-wiki-progress-refresh-plan.md](../documents/pack-wiki-progress-refresh-plan.md)
> §6.8–§6.12。本节只保留跟踪指针与仍未处置的流程风险。

- **本轮跟踪指针**：R-01…R-32 的状态以
  [评审记录](2026-10-06-pack-wiki-progress-skill-review.md) §二/§三/§四/§五之二/§五之三/§六点五 与
  方案的处置表为准；接受项为 R-09 / R-10 / R-13 / R-31（附理由），其余已修。
- **R-11 · 分支落后 master** → ✅ 已处置（2026-10-06 第 5 轮：`merge master`，
  唯一冲突为 reviews 索引双 #29/#30，已解：smoke 评审保留 30、本轮顺延 31）。
- **R-15 · 中断后的退出延迟** → ✅ 已处置（2026-10-06 第 5 轮定位、第 6 轮落地：
  取消信号改为由 stage 通过 `threading.local` 发布给拥有该翻译的 worker，
  判定不再依赖 emit 策略——旧设计只在一个约 100 ms 宽的收尾窗口内可见，
  窗口外的轮询永远看不到信号）。
- **skill 归位** → ✅ 处置（2026-10-06：本会话曾在 `.codebuddy/skills/` 建的
  skill 副本已删除；`.trae/skills/` 下的 skill **未作任何改动**，用户明确要求）。

### 流程风险（非代码缺陷，终态登记：纪律已固化 / 外部阻塞）

- [x] **跨会话的未验证改动**：第 5 轮的改动留在 worktree 里没提交、也没跑过
  （4 red + 恒真断言 + 引用不存在的符号），而本文件的指针当时已按"已修"记账。
  收尾门禁必须由主代理亲自跑完再记账；`git status` 非空即视为未完成。
  *已裁决销账（2026-12-22）：该纪律已固化进 `task-orchestration.md` §二.7 与
  `subagent-workflow.md` §五.6「只认落盘结果」，为永久性流程约束，非待办。*
- [x] **真实 TTY 目验缺位**：无人值守会话无法投递 SIGINT、无法目验页级推进与
  最终帧形态，只能靠注入断言与探针背书（本轮沿用第 4 轮的同一遗留）。
  *外部阻塞（2026-12-22）：需人工在真实 TTY 下投递 SIGINT / 目验帧，本地无法闭环；
  记为已知验证边界，不伪装为已目验。*
- [x] **R-29 的管道交接属加固而非修复**：`proc.stdin = None` 消除了"主线程
  `communicate()` 与写侧线程共用一条管道"的竞态，但 A/B 实测 3/3 次整页送达
  （靠 `io.BufferedWriter` 的锁），没有可观测的截断可作判别力。若将来有人
  还原这一行，用例不会变红——这是记账口径，不是遗漏。
  *已裁决销账（2026-12-22）：本条是记账口径说明而非待修缺陷，登记即闭环。*
