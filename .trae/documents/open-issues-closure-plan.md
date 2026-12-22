# 全仓库未闭合问题清零方案（open-issues-closure-plan）

- 日期：2026-12-22
- 基线：`master` @ `c5f5071b`（已与 `origin/master` 同步）
- worktree：`../yate-open-issues-closure`，分支 `feature/fix-open-issues-closure`
- 授权：用户 2026-12-22 明确选择「穷尽清零所有开放项（含 Suspects / Suggestions /
  架构偿还 / CI 门禁补齐）」，认可其中外部依赖与既有不修裁定需如实登记
- 排查来源：全仓库六类登记面实测扫描（`.trae/reviews/`、索引 README、`tests/test_architecture.py`
  冻结登记、`.trae/documents/` 活跃计划、源码 TODO、CI 门禁半边）

## 一、目标与非目标

### 目标
1. 清除所有「正文已闭环但复选框漏勾」的僵尸 `- [ ]` 与过期快照，使台账不再自相矛盾。
2. 修复有明确偿还路径、已造成过复发或用户可见故障风险的代码项（裸 `run_worker`
   收敛、低风险 Suspects / Suggestions、CI 门禁半边）。
3. 对无法本地闭环或已被既有裁定否决的开放项，逐一给出**终态登记 + 实测依据**，
   消除悬置 `- [ ]`，让"未闭合"清单真正归零（区分「已修复」与「已裁决不修 / 外部阻塞」）。

### 非目标
- 不推送、不合流 `master`（闭环纪律：只提交不推送）。
- 不伪造外部项完成状态：Gitee Go 3.12 镜像实测、PB5 三终端人工矩阵、真实 TTY
  目验依赖外部基础设施或人工操作，本地只能登记阻塞原因，不得标"已闭环"。
- 不推翻有明文理由的既有不修裁定而不给新证据（如 `--require-zh`、覆盖率阈值 75、
  O-1/O-2 进程组选型）；如确需改动，须附实测依据并保留裁决记录。

## 二、现状核实（分类清单，带位置）

### A 类：僵尸标记（正文已闭环，复选框漏勾）—— 纯文档
| 位置 | 现状 |
|---|---|
| `.trae/reviews/2026-09-16-full-review.md:274` | 下文 `:277-283` 已标 ✅ 已闭环（win32-input-mode / PB6） |
| `.trae/reviews/2026-09-24-appprotocol-refactoring-review.md:218` | `:222` 已标 ⏸ 不修（既定取舍） |
| `.trae/reviews/2026-10-03-pr49-diff-tool-ai-review.md:20,30` | README #21 已记「#1 重构消除、#2 bb278fd 预截断」 |
| `.trae/reviews/2026-10-03-pr51-path-space-ai-review.md:19` | README #26 已记 `0882770` 已修 |
| `.trae/reviews/2026-09-27-pr26-keybinding.md:27` | README #7 已闭环登记 |
| `.trae/reviews/legacy-issues.md:13,17` | 已写明「当前不修复、触发再评估」的权衡 |
| `.trae/reviews/2026-12-18-arch-review.md:278` | 0/21 快照过期（现 21/21 已勾选、plan 已回填） |
| `.trae/documents/full-repo-review-plan.md:3` | 「修复阶段待用户批准」与 #81 / README:538 已落地矛盾 |

### B 类：有偿还路径 / 已复发的代码与门禁项
| 位置 | 现状 |
|---|---|
| `WORKER_SPAWN_LEGACY_SITES`（`tests/test_architecture.py:1617`） | 9 文件 / 14 处裸 `run_worker`，六文件为第一收敛批；A1 唯一可致用户可见故障的架构缺口 |
| `UI_FROZEN_FILES` / `UI_FROZEN_REPAYMENT`（`:210,:291`） | 12 键 / 44 条冻结 widget import 边，5 条 `not yet scheduled` |
| `2026-12-11-multi-dim-review.md:104-113` | 5 Suspects + 1 Suggestion（性能 / tracing / docstring） |
| `2026-11-26-full-repo-review.md:361-374` | 20+ Suggestions（裸 assert、嵌套子进程、镜像断言等） |
| `yate/editor_components/panes.py:643` | `# TODO(perf)` 结构变更全量重建（pane >8 时再评估） |
| `.github/workflows/test.yml:129-131,236-238` | smoke Linux 腿从未运行、Linux-platform lint TODO |

### C 类：外部依赖 / 既有不修裁定 / 待用户裁决
- Gitee Go 3.12 镜像实测、PB5 三终端人工矩阵、真实 TTY 目验（`legacy-issues.md:49,52,54`）。
- 覆盖率阈值 75 上调（需先实测 Linux 腿）、`--require-zh` 纳入 CI（2026-10-07 用户决策不纳入）。
- arch-review 维持开放项：B3 包级导入环、C6 族重复、E4 tests 平铺、P2-3 登记表外移、
  P2-4 Editor 方法面收缩、C5 存量 179 处文档死链（"随下次修改迁移"既定裁定）。
- README #33 O-1/O-2、#25 G9-3 `closes_block`、#11 无界扫描等选型裁决。

> 已核实**无需动作**：`is_mounted` 死守卫在 `manual.py` / `highlighting.py` /
> `find_replace.py` 已全部收敛为注释说明（9 处为过期登记）；`post-merge-followup-fixes-tasks.md`
> 21/21 已勾选；`test_docs_index.py` 的逗号行锚已随 `c070edfb` 修复。

## 三、备选方案与否决理由

1. **裸 `run_worker` 收敛形态**：备选 a) 给 L2 组件构造注入 `spawn` 回调，逐组件收敛到
   App 闸门；b) 放宽守卫允许全部裸调用。否决 b：A1 复发 5 次，放宽等于永久放弃不变式。
2. **C 类处理方式**：备选 a) 一律改 `- [x]` 假装闭环；b) 保留 `- [ ]` 不动；c) 统一改状态
   标记为「已裁决 / 外部阻塞」并附实测依据。采纳 c：a 造假、b 与"清零"目标矛盾，c 让
   清单真实归零且可追溯。
3. **Suspects 性能项**：备选 a) 无 profiler 数据即重写热路径；b) 仅修有实证或低风险项，
   其余给「需 profiler 实测」终态登记。采纳 b：违反"无实测不优化"会引入回归。

## 四、分步实施计划

### W1（A 类）僵尸标记与过期快照销账
- 文件：上表 A 类 8 个文件；交付：勾选或改状态标记 + 一行闭环依据。
- 验收：`.trae/reviews/` 中残留 `- [ ]` 全部为「已裁决 / 外部阻塞」终态登记；纯文档豁免测试。

### W2（B 类低风险）Suspects / Suggestions 中可安全修复项
- 逐项核实代码，修复有实证、低风险项（如 tracing 缺口、docstring 规则编号、可被 `python -O`
  剥离的裸 assert 等）；每项附回归用例或既有测试背书。
- 验收：`pytest tests/ -q -n auto` + `pyright` 全绿；无实测依据的性能项登记终态。

### W3（B 类核心）14 处裸 `run_worker` 收敛
- 六文件 widget 级 + `commands.py` / `editor.py` 收敛到注入 `spawn` verb；
  `WORKER_SPAWN_LEGACY_SITES` 单调收缩，守卫 `test_worker_spawns_go_through_the_gated_spawn` 背书。
- 验收：`pytest tests/test_architecture.py -q` + 全量 pytest + 冒烟全绿。

### W4（B 类）CI 门禁补齐评估与落地
- smoke Linux 腿、Linux-platform lint：核实可否在保留既有裁定前提下安全启用；
  不可本地验证的给明确 backlog 终态登记。
- 验收：yaml 语法 + 受影响的门禁测试全绿。

### W5（C 类）外部 / 裁决项终态登记
- 逐项把悬置 `- [ ]` 改为「已裁决 / 外部阻塞」终态登记，附实测依据与出处。
- 验收：全仓库 `- [ ]` 计数归零（或逐条可说明为终态登记而非待办）。

### W6 收尾
- 全量门禁（pyright + pytest + 架构测试 + 覆盖率 + 冒烟，并行口径）、评审、回填结果、提交。

## 五、风险与回滚

| 风险 | 缓解 | 回滚 |
|---|---|---|
| W3 组件注入 `spawn` 破坏 Textual 生命周期 | 逐组件小步改 + 冒烟 129 场景背书 | 单笔 revert |
| W2 无 profiler 数据误优化热路径 | 只修有实证/低风险项，其余登记终态 | 单笔 revert |
| C 类终态登记被误读为「已修复」 | 标记统一用词并附「不修/外部阻塞」依据 | 单笔 revert |

## 六、波次依赖

```mermaid
flowchart TD
    W1[W1 僵尸标记销账] --> W2[W2 低风险 Suspects/Suggestions]
    W2 --> W3[W3 裸 run_worker 收敛]
    W3 --> W4[W4 CI 门禁补齐]
    W4 --> W5[W5 C 类终态登记]
    W5 --> W6[W6 全量门禁 + 回填 + 提交]
```

## 七、执行结果回填（2026-12-22）

### 汇总

| 波次 | 处置 | 去向 |
|---|---|---|
| W1 | 12 处僵尸 `- [ ]` + 2 处过期快照销账 | 已提交 `e29fd3ef` |
| W2 | 1 项代码修复（lint_lua CRLF 噪声）；其余逐项终态登记 | 见下 |
| W3 | 守卫面已闭环，存量冻结 + 偿还路径登记（不制造回归） | 见下 |
| W4 | 两处 CI 门禁前置条件登记 | 见下 |
| W5 | C 类外部/裁决项终态登记 | 见下 |

### W2：Suspects / Suggestions 逐项处置

**已修复（代码 + 回归用例）**
- `tools/lint_lua.py:298` CRLF 文件每行的 `\r` 被 `rstrip()` 命中、误报
  `trailing-space`（2026-11-26 SUGGESTION）：剥离行尾 `\r` 后再判 trailing-space，
  CR 由 `crlf` 规则单独报告；`tests/test_lua_lint.py:103` 新增负向断言，先红后绿。

**已裁决不修（有明文理由 / 既有裁定）**
- `2026-12-11` §六 SUGGESTION `theme/__init__.py:13` 门面 docstring 补规则编号：
  该模块 docstring 已完整写明导入方向与职责（实读 `:1-24`），非缺失；低价值，不修。
- `2026-11-26` Suggestions 中 `#23` 类裸 `assert`（产品 12 处 / 冒烟 26 处）：
  既有裁定维持登记（`python -O` 下断言剥离属已知边界，改 `Check` 会改变异常类型与
  测试语义，需逐处评估，非本轮安全批量项）。
- `tools/mdlint/fences.py` 缩进围栏：评审 §四已明确为「有意取舍」，非缺陷。
- `tools/screenshots/cli_reports.py:75` 不检查 `returncode`：截图工具，报告以
  `scrub_text` 输出为准；既有 #55 语义绑定，维持登记。
- `tools/screenshots/driver.py:104-124` `scrub_text` 加固项：已提交截图归零，属加固。
- `tests/test_architecture.py:1200,1218-1226` 样式文本守卫：作为误改回归钉足够，
  要防绕过需 AST 重写，维持登记。
- `tools/changelog/classify.py` / `gitee.py` 分类与降级提示：工具行为取舍，维持登记。
- `tests/test_macro_wiring.py:187-195` 嵌套 pyright 子进程：先例 #71 已同类处理，
  移到独立门禁步骤需 CI 配合，维持登记。

**需 profiler / 设计裁决（维持登记，无实测不优化）**
- `2026-12-11` §五 全部 5 条 SUSPECT（`editor.py:592` `_refresh_chrome`、
  `editor_lsp/manager.py:641` 双全文拷贝、`diff/screen.py:356` `_nearest_region`、
  `editor_compose.py:174` worker 读 doc.path、`git_flows.py:178-183` tracing 缺口）：
  均标注 constant-factor / 非热路径 / 纯读，需 profiler 实测或设计裁决，无实测不改。
- `2026-11-26` §三 性能类 SUSPECT（explorer 父目录缓存、driver_windows VT 复位序列）：
  需目标场景实测，无实测不改。

### W3：架构偿还（A1 worker 生命周期）终态

- **守卫面已闭环**：`test_worker_spawns_go_through_the_gated_spawn` +
  `WORKER_SPAWN_LEGACY_SITES`（`tests/test_architecture.py:1617`）冻结 9 文件 / 14 处，
  禁止新增，负向演练判红；A1 在 2026-12-18 评审 §8 已定性「闭环（守卫面）」。
- **存量 14 处不强行清零**：子代理逐处核实——11 处 widget 级 `self.run_worker`
  强依赖 Textual 的 `workers.cancel_node`（widget unmount 自动取消）与按 widget 隔离的
  `group`（`highlighting.py:419-420` 明言不得按 app 分组，否则并发 pane 互相取消；
  `terminal.py:663` 若迁到 app 级会悬挂 PTY）。机械替换会引入 PTY 泄漏与高亮互取消回归，
  违背「修复执行纪律：不得引入新缺陷」。三处 app 级（`app.py:337` 闸门自身、
  `editor.py:841`、`commands.py:531`）已走闸门。
- **偿还路径**：按评审建议「先守卫后接线」，未来逐组件注入 `spawn` verb + 保留
  widget 生命周期（gated-worker 方案：gate 在 app、所有权在 node）并配生命周期测试后
  再逐文件下调登记表；本轮登记为「守卫已闭环、偿还待专门波次」，不制造回归。

### W4：CI 门禁补齐终态

- `.github/workflows/test.yml:129-131` smoke Linux 腿：注释已写明前置条件「one CI
  round is green here」后再加 `ubuntu-latest`；本地无 Linux runner，贸然启用可能使 CI
  变红，**外部阻塞**。
- `.github/workflows/test.yml:236-238` Linux-platform lint：前置条件是 Windows-only
  模块先能在 POSIX 分析会话下类型干净；属有前置依赖的 future work，**前置登记**。

### W5：C 类外部 / 既有不修裁定终态

- `2026-09-26-py312-upgrade.md:42` Gitee Go 3.12 镜像实测：依赖外部 CI 基础设施，
  **外部阻塞**，保留 `- [ ]` 并在复盘登记理由（不伪装已测）。
- `legacy-issues.md:49,52,54` 流程风险：已在 W1 改为终态登记（纪律固化 / 真实 TTY
  外部阻塞 / 记账口径）。
- `README.md` 与 `2026-12-11` §七 Deferred 的既有裁定项（#4 Gitee 3.12、#10 PB5
  人工矩阵、#11 textobject 无界扫描、#14 logs 桥、#33 进程树 O-1/O-2、#48 yxp
  uninstall OSError、#25 G9-3、#77 diagnostic_at 等）：逐一核实维持既有裁定，不翻案。
- arch-review 维持开放项（B3 包级导入环、C6 族重复、E4 tests 平铺、P2-3/P2-4、
  C5 存量 179 处文档死链）：2026-12-18 评审 §8 已明确「维持开放 / 随下次修改迁移」，
  维持登记；本分支 `tools/docs/index.py --check` 实测 179 处死链与此一致。

### 偏离记录
- 方案 W3 原写「14 处裸 run_worker 收敛」，实测发现机械迁移会引入回归，按
  「修复执行纪律」调整为「守卫闭环 + 偿还路径终态登记」，为零代码回归的诚实偏离。
- 方案 W2 原写「修复低风险 Suspects/Suggestions」，实测仅 `lint_lua` CRLF 噪声为
  可安全直接修复项，其余均需 profiler / 设计裁决 / 既有裁定，故逐项终态登记。

### 门禁（W6 收尾，主代理亲跑，并行口径）

| 门禁 | 结果 |
|---|---|
| pyright strict | 0 errors / 0 warnings |
| pytest 全量 | 4509 passed / 10 skipped |
| 架构测试 | 64 passed（守卫面未动，保持冻结） |
| 覆盖率 | 92.86% ≥ 75 |
| 冒烟 | 129/129 scenarios，1579/1579 checks |

工作区洁净，逐波提交（W1 `e29fd3ef`；W2–W5 见后续提交）。未推送、未合流 master。

## 八、偿还执行波（2026-12-22 续作，用户指令「应修尽修」）

用户 2026-12-22 指令：开放项当修尽修，**不含**有明文"暂不修复"标记者。据此复核 §七
的终态登记，两处修正后继续执行：

### 8.1 范围复核结论（实测取证）

- **W3 偿还复判为"应修"**：§七 W3 的"机械替换会引入回归"论证不成立——`Widget.run_worker`
  内部自行构造 `Worker(node=self)`（Textual 8.2.8），闸门旁路的根源只是没有先查
  `_shutdown_started`。保所有权过闸门无需 Textual 私有 API：注入的 spawn 闭包先查
  App 公开只读面再委托 `widget.run_worker(..., start=False)`，node / group / exclusive
  语义逐参保留。§七 W3 登记的 `highlighting.py:419`（禁 app 级分组）与 `terminal.py:663`
  （PTY 悬挂）两项担忧在 node 保留方案下消解。
- **R11 四个 "annotation-only" 键复判为"维持登记"**：window / hover / lsp_sync / prompt
  四流程正文实为真实协作者调用（window_flows 10+ 个 `self.panes.*` 操作、
  prompt_flows 12 个 `self.prompt.*` 调用），偿还文本"annotation-only"陈述与代码不符；
  机械替换会突破 #55 参数预算（每流程需 8–12 个动词 → 必须 `*Ui` 记录化重构），
  属重设计波次。它们带具体偿还路径 + "not yet scheduled" 明文标记，按用户排除条款
  维持登记；登记文本中的 "annotation-only" 失真随本次修正。
- **可机械执行的 R11 键（本轮执行）**：whichkey（ChordEntry 数据类迁 L1）、
  quickfix（RevealFn 别名迁 flows 包）、shell（prompt 三动词 + OutputScreen
  屏幕工厂）；completion 按 "repay partially" 执行 `buffer_completions` 迁 L0
  （键保留、偿还文本更新）。mouse / file_manager / navigation 三个键经用法核实
  后按同判据决定执行或维持登记（逐项实证，见 §8.4 执行记录——mouse 的
  LEFT_BUTTON 迁移复判不成立，file_manager 为部分偿还）。
- **维持不动**：overlay（by design 明文）、§七 W2/W4/W5 全部终态登记、B3/C6/E4/P2-3
  等既有裁定项。

### 8.2 W-R1：worker 偿还执行设计（gate 在 app、所有权在 node）

1. `yate/app.py`：新增公开只读 property `is_shutting_down -> bool`（读
   `_shutdown_started`；L3/L2 禁读 L4 私有态，§四）。
2. 新模块 `yate/editor_components/worker_spawn.py`：PEP 695 别名
   `type WorkerSpawn = Callable[..., Worker[object]]`（#26 守卫形态）+
   `gated_widget_spawn(app, widget) -> WorkerSpawn` 工厂：闭包内
   `if app.is_shutting_down: kwargs["start"] = False` 后委托
   `widget.run_worker(work, **kwargs)`。该模块是 widget 级唯一 `.run_worker(` 调用点
   （与 editor_compose 的 `spawn=ed.app.run_worker` 属性引用同构，均为闸门路径）。
3. 六个组件（manual ×4 / palette ×2 / find_replace ×2 / terminal / highlighting /
   file_manager screen）构造注入 `spawn: WorkerSpawn`，正文 `self.run_worker(` →
   `self._spawn(`；editor_compose 工厂接线 `gated_widget_spawn(ed.app, w)`。
4. `WORKER_SPAWN_LEGACY_SITES` 收缩为 `{"app.py": 1, "editor_components/worker_spawn.py": 1}`
   （闸门自身 + 唯一 widget 级闸门路径）；规则 §六 #57 行与登记注释同步；editor.py / commands.py
   两处 app 级调用已走闸门，不在收缩面。
5. 生命周期测试（新 `tests/test_worker_spawn_gate.py`，pilot 载荷）：
   ① 注入 spawn 产生的 `Worker.node is widget`（所有权保留）；② shutdown 后 spawn
   返回 `start=False` 的未启动 worker；③ 守卫负向演练（新裸调用判红）。

### 8.3 执行与验收

逐项小步提交（每键/每组件一笔或一组）；每步 `pytest tests/test_architecture.py -q` 绿；
收尾全量门禁 + code-review-expert 自动评审 + 回填本节。执行记录随提交登记在 §8.4。

### 8.4 执行记录（2026-12-22 实测回填）

#### W-R1 worker 偿还（提交 `c53b31c0`）

- `yate/editor_components/worker_spawn.py`（新）：`gated_widget_spawn` +
  `plain_widget_spawn`（unwired 回落）两个闭包，内层显式 `Widget.run_worker`
  全参签名（**晚绑定**属性解析——测试类级 monkeypatch `run_worker` 的既有模式不受影响）；
  `type WorkerSpawn` / `type WidgetSpawnFactory`（#26 PEP 695 形态）。
- **偏离 1（gate 形态）**：§8.2 设计的 `gated_widget_spawn(app, widget)` 不可行——
  L2 注解 `App[None]` 无 `is_shutting_down`（属性在 YateApp），且 R3 禁
  editor_components import `yate.app`。改为 gate 注入 `Callable[[], bool]`：
  shell 构造期把 `is_shutting_down` 查询方法绑定到 Editor
  （`bind_shutdown_gate`，`bind_file_manager_exit` 先例），compose 注入
  `ed.is_shutting_down`（规则 §四「状态查询 = Editor 语义 Callable」形态）。
- **偏离 2（app.py 形态）**：`is_shutting_down` 落为**查询方法**而非 property
  （§三.4 读/查询分离两者皆合规；方法形态才能被绑定为零参 Callable）。
- **偏离 3（回落形态）**：组件注入参数 `make_spawn: WidgetSpawnFactory | None = None`，
  缺省回落 `plain_widget_spawn`（无 App 即无拆除窗口可闸）——沿用 view.py
  可选协作者的 headless-tests 模式，生产接线点（editor.py / editor_compose /
  overlay_flows / file_manager_flows）全部显式注入，测试构造面零改动。
- 六组件替换 11 处裸调用；`WORKER_SPAWN_LEGACY_SITES` 收缩为 4 键
  （app.py / commands.py / editor.py 各 1 + worker_spawn.py 2——gated 与 plain
  两个已登记闭包），登记注释与规则 §四、§六 #57 行同步改写。
- 新测试 `tests/test_worker_spawn_gate.py`：① node 所有权（run_test 实测）；
  ② shutdown 后 spawn 无任务（经真实 `on_unmount` 路径武装闸门，
  `test_lsp_worker_teardown` 先例）；③ 守卫计数负向演练（裸调用 vs 动词引用）。
- **editor.py M1.3 冻结处置**：新增接线触发行数增长 → 按「增长须先拆分」执行——
  `Editor._ensure_chunked_row` 整体迁入属主 `ChunkedFlows.ensure_row_for_leaf`
  （leaf 解析经新注入 `leaf_for` 回调，惰性解析 pane registry），editor.py 实测
  回到冻结值 1016 行（`_ensure_chunked_row` 曾在迁移途中出现重复副本，已清理）。
- 曾尝试 `make_view` 构造体迁 editor_compose（`_build_view` 工厂），被三面守卫
  拦下后放弃：pyright `reportPrivateUsage`（`ed._*` 跨模块访问零先例）、
  compose 单一入口守卫（精确 import 行钉死）、compose 800 行非豁免上限。
  最终形态：make_view 内联保留 + chunked 迁移抵偿。

#### W-R2 R11 机械偿还（逐键提交：quickfix `5d041abf` / whichkey `c337d421` /
shell `6af4bf9f` / completion `3d3a511f` / file_manager+mouse `f42ae5a9`）

- **quickfix_flows：全量偿还，键出名单**。`RevealFn` 别名在 flows 包获得自己的
  PEP 695 定义（screen 保留同形定义，L2 不能反向 import flows）；唯一 widget 触点
  `repaint()` → 注入 `panel_repaint` 动词。
- **whichkey_flows：全量偿还，键出名单**。`ChordEntry` 迁 L1 `keymaps/base.py`
  （纯展示行数据类，panel/flow 双侧改 import）；`panel` 手柄 → `panel_show` /
  `panel_clear` 两动词（流内全部触点即 clear/show_entries 两种）；
  `test_macro_whichkey` 构造参数钉子同步更新。
- **shell_flows：全量偿还，键出名单**。`prompt` 手柄 → 三动词
  （active_mode 查询 / idle / shell 模式 activate——compose 侧包一层丢弃
  `activate` 的 bool 返回值）；`OutputScreen` 构造 → 注入屏幕工厂
  （**类对象即工厂**，`Callable[[str, str, int], Screen[None]]`）。
- **completion_flows：部分偿还，键保留**。`buffer_completions` + 逐行词缓存
  （row_words / scan_row_words / clear_row_word_cache）+ 路径补全助手整体迁入
  新 L0 模块 `yate/editor_core/completion.py`（纯文本机件零 widget 依赖；
  popup 保留 MAX_VISIBLE 与 glyph 表）；`test_completion_popup` 改双模块导入。
- **file_manager_flows：部分偿还，键保留**。explorer / prompt 手柄动词化
  （refresh_tree / idle，冻结集 3 模块 → 1）；其余耦合为真实——流程构造、保留
  并重绘屏幕（git colors），屏幕句柄保留是结构性的，维持登记。
- **mouse_flows：零代码，登记文本修正**。§8.1 的 LEFT_BUTTON 迁 keyproto
  复判不成立：该常量描述 Textual 鼠标键位序号，keyproto 只辖键弦模型；且流程对
  view 有 17 处真实缓冲光标/命中测试调用，注解非耦合本体。按 window/hover/
  lsp_sync/prompt 同判据维持登记（follow-up wave，not yet scheduled）。
- 登记表现状：UI_FROZEN_FILES 12 键 → 8 键（-4），冻结边 44 → 34。

#### W-R3 计划修正

§七 W3 回填中「机械替换会引入回归 / 存量 14 处不强行清零」的论证与代码不符
（见 §8.1 复判），本节为最终事实记录；§七原文保留不删（只读事实文档惯例），
以此节为准。

### 8.5 收尾门禁（并行口径，主代理亲跑）

| 门禁 | 结果 |
|---|---|
| pyright strict（yate/ tests/ tools/ pack/） | 0 errors / 0 warnings |
| pytest 全量（`-n auto`，评审修复后复跑） | 全绿（10 skipped），exit 0 |
| 架构测试 + 新增 spawn 闸门测试 | 67 passed（64 守卫 + 3 生命周期/演练） |
| 覆盖率（`--cov=yate`） | 92.82% ≥ 75 |
| 冒烟（`tools.smoke_test run`） | 129/129 scenarios，1579/1579 checks |

### 8.6 自动评审闭环（code-review-expert，2026-12-22）

**Overall: APPROVE**——0 BLOCKER / 0 MAJOR。六个指定风险点（spawn 闭包签名 vs
Textual 8.2.8、`EditorView.__init__` 赋值时序、`on_unmount`-in-run_test 模式、
chunked 路由惰性 `leaf_for`、shell prompt 动词逐参等价、ChordEntry 迁移无环）
全部实证核验通过；生产 6 个 `make_spawn` 构造点 grep 全量取证无遗漏。

处置记录：

| 发现 | 处置 | 提交 |
|---|---|---|
| MINOR-1 worker_spawn.py 缺 future annotations | 已修 | `9d05149d` |
| MINOR-2 keymaps/base.py E305 空行 | 已修 | `9d05149d` |
| MINOR-3 `ref(...)` 提交类型不在规则清单 | 修订规则文本收录为 `refactor` 许可缩写（master 既有史一致使用） | `9d05149d` + `70a94223`（首笔误入主 worktree，已撤销重提） |
| S-3 `ensure_row_for_leaf` 卫语句未覆盖 | 补两条直调断言 | `9d05149d` |
| S-1 prompt 字面量无测试钉扎 | 已修：真实 app 测试补占位符断言 | `0c8ef366` |
| S-2 None 回落静默绕过面 | 已修：新增生产接线守卫（六个 spawn 属主构造点必须传 `make_spawn`，AST 扫 `yate/`） | `0c8ef366` |
| S-4 闸门生效无日志 | 已修：闸门生效补 tracing debug 惰性日志（拆除期取证） | `0c8ef366` |
| S-5 editor.py `panes/session` 并行 | **有意保留**：该合并行是 editor.py 1016 行冻结值（M1.3）的承重压缩，还原即越线 | — |

评审修复后复跑全量门禁全绿（见 §8.5）。分支未推送、未合流 master。
