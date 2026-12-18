# arch-audit（IL3XKW）修复闭环执行记录 — 2026-12-18

- 来源 issue 转录：[2026-12-18-arch-audit-il3xkw.md](2026-12-18-arch-audit-il3xkw.md)（6 MAJOR + 10 MINOR）
- 方案集：[arch-audit-plans/overview.md](../documents/arch-audit-plans/overview.md) + plan-a..plan-i（提交 c4d8f106）
- 分支：`feature/ref-arch-audit`（worktree），基线 master `23290414`，收尾 HEAD `c47e6ae5`，共 16 提交
- 模式：无人值守闭环（领会→方案→批准→执行→审核→迭代→收尾），全程未 push、未合并（合并决定权在用户）

## 一、提交映射

| 子计划 | 发现 | 提交 |
|---|---|---|
| plan-a | M2 键位守卫 7 连复制 | `5b6ab83a` |
| plan-b | m1 OPTION_SPECS 表外逻辑 | `2a3c15fd` |
| plan-c | m3 sync 撞名 / m4 `_WelcomeRow` / m5 theme 门面 | `ca22f9e3` |
| plan-d | M5 单一事实源 / M6 规则去编年史 / M3 偿还语义 / M4 增量预算 | `e14d7763` + `a265c0cf`（门禁补修） |
| plan-e | m2 flows 异步基础设施 / m6 yxp 双 CLI 分工 | `2db60645` + `35fffc35`（hover 裁决补完） |
| plan-f | m7 `test_lsp.py` 拆分 | `92f8e697` |
| plan-g | M1 组装层膨胀 / m8 顺序注释 / m9 评估登记 | `5ace00a8` |
| plan-h | M3 flows UI 动词解耦（3 模块） | `b823024f` |
| plan-i | M4 `manager.py` 拆分 | `0cfa166e` |
| 评审迭代 | 首轮 1 major/2 minor/3 nit；终评 1 blocker/1 nit | `9889b7a6` + `c47e6ae5` |
| 文档 | issue 转录 / 计划集 / 改名 | `527cb680` `c4d8f106` `e94c2ae4` |

m10（worktree prune）在环境准备阶段完成，无代码改动。

## 二、收尾实测数字（splitlines 口径，HEAD c47e6ae5 亲测）

| 指标 | 基线 | 收尾 |
|---|---|---|
| `yate/editor.py` | 1060 | **1016**（plan-g 后冻结，§三.7 硬约束条款） |
| `yate/editor_compose.py` | 569 | 766（<800，不触发豁免） |
| `yate/editor_lsp/manager.py` | 1275 | **1008**（requests.py 迁出 452 行） |
| `tests/test_architecture.py` 守卫用例 | 51 | **56**（+#52 偿还守卫 / #53 演练 / #54 行数表防回潮 / #55 构造参数预算 / #56 装配序钉） |
| `UI_FROZEN_FILES` | 15 键 | **12 键**（session/document/lsp_navigation 三键偿还出名单，`UI_FROZEN_REPAYMENT` 12/12 镜像守卫执法） |
| `.trae/rules/architecture-boundaries.md` | 903→908 | **409**（plan-d 399 + 后续波次 +10；取证流水迁 ledger） |
| `.trae/documents/arch-boundary-ledger.md` | — | 669（新建，6 节 + 退出条款） |
| `flows/` import `editor_components` | 15/20 模块 | 12/20 |
| `test_lsp.py` | 3447 行单文件 | 拆 3 域文件 + `lsp_harness.py`，collect 集合 diff 为空 |
| `ANY_REGISTRY` / `UPWARD_EDGES_FROZEN` / `BANNED_SUFFIX_WHITELIST` | 7 键 / 空集 / {PaneHost} | 未扩、未动（守卫只收紧） |

## 三、收尾五条全量门禁（主代理亲跑，HEAD c47e6ae5）

| 门禁 | 结果 |
|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings，EXIT=0 |
| `pytest tests/ -q -n auto` | 全绿，EXIT=0（无 flake，无需 -n 1 复核） |
| `pytest --cov=yate --cov-branch -n auto` | **92.87%** ≥ 75.0%（阈值读 pyproject），EXIT=0 |
| `pytest tests/test_architecture.py -q` | 56 passed，EXIT=0 |
| `python -m tools.smoke_test run --jobs 4` | **129/129 场景**，EXIT=0 |

每波波次门禁（wave-1/2/4）均由主代理并行跑 pyright 全量 / pytest 全量 / 架构守卫 / smoke，全绿后方开下波。

## 四、两轮评审记录

- 首轮（python-code-review 口径，code-review-expert）：0 blocker / 1 major / 2 minor / 3 nit。
  major = ledger §3b 半活半史自破单一事实源红线；修复提交 `9889b7a6`（§3b 降级 2026-11-30 历史快照、六键偿还载体改指 follow-up wave、守卫模块惰性导入恢复、三条 nit、flows 注释引述订正）。
- 终评（pr-review 口径，两轮制第二轮）：REQUEST_CHANGES——修复提交自引入 1 blocker（`__all__` 收缩后 `test_macro_wiring.py` 私有属性触碰触发 pyright strict 回归）+ 1 nit（docstring 叙述失同步）。
  修复提交 `c47e6ae5`（断言改钉公开 `ASSEMBLY_STEPS`、docstring 如实改写），复跑全量 pyright 归零。
- 终评其余四维（功能/安全/性能/可维护性）与行为保持红线核查全部通过；首轮清单 6+1 项全部兑现。
- 终评报告：[2026-12-18-arch-audit-closure-r2-progress.md](2026-12-18-arch-audit-closure-r2-progress.md)。

## 五、偏差与裁决登记

1. **调度偏差**：成员只跑 targeted 验收，全量门禁上移主代理波次门禁统一执行（避免同 worktree 并行互扰）；wave-3 为单成员波，成员自跑了全量四条。
2. **wave-4 串行化**：原计划 plan-h∥plan-i 并行，但两者均需写 `tests/test_architecture.py` 不同区段（UI_FROZEN 名单 vs SIZE_EXEMPT 回填），并行同文件有覆盖风险，改串行 h→i。
3. **plan-a 净减 -87 行**（计划阈值 ≤-250）：规划期算术误估（helper ~95 行 + 演练 ~67 行 + 数据表体量决定）；M2 核心目标（消除 7 份 AST 骨架复制、守卫函数名保留、演练判别力）达成，接受。
4. **plan-b**：`:set` 警告文案合并为 yaterc 措辞（issue 预告的可见变化）；commands.py 889→897 双处同步回填。
5. **plan-c**：改名与门面收敛 1:1 落地，两条新守卫均过负向演练；钉值文件未扰动。
6. **plan-d 三项**：基线实测 52 用例（非 53，plan-a 演练用例未入表）；三条新条款整体移至负面清单之后（避让名单互查守卫的反引号路径提取锚）；追加迁出 §六 散文条目与 R12 取证段以达成 <400 硬指标（规范红线压缩保留，无条款删除）。
7. **plan-e**：completion_flows 实测无代际计数位点（4 处命中为布尔标志/位置比较），staleness 维持现状；hover 首停报（既有测试 getattr 读私有 `_token` 断言 +1），主代理核实裁决为测试耦合实现细节非行为漂移，授权最小更新测试引用（`35fffc35`）。
8. **plan-g 七项**：`AssemblyStep.build` 取 `Callable[..., None]`（双参工厂，计划已否决 lambda 包装）；ASSEMBLY_STEPS 含 startup-target 共 8 项（加强钉序）；守卫按 `build.__name__` 比对；波及 5 个测试文件的构造点机械适配（断言零反向修改）；m9 评估结论登记于 plan-g 文档 §六（不拆 session.py），再评估触发条件写入规则 §三.7 注记。
9. **plan-h 十项**：五动词平铺→frozen `PaneVerbs`、`ExplorerUi` 打包（16/15 参 > 预算守卫 14，按 OverlayVerbs 先例）；`show_locations`→`show_chooser(list[NavRow],…)`（实测 3 种源类型不可单一 LspLocation 表达）；`reveal_doc_views` 按实际调用面命名；`popup_show` 吸收几何查询；其余为行号证据纠偏，均以实测为准。
10. **plan-i 四项**：manager 实测 8 个 `request_*`（计划枚举 5），8 个全迁委托体，唯 `request_completion` 委托体 36 行（pending-didChange flush 段按红线留 manager，§六 风险 1 出口条款）；规则理由句 `requests.py` 不带反引号（避让名单互查守卫误捕）。

## 六、过程事件登记

- **amend 冲突自纠**：plan-e 补完提交按指令 amend 时，plan-d 提交已叠入 HEAD 之上，误将 hover 改动并入 `docs(rules)` 提交；成员以 reflog 取证还原（`git reset --hard e14d7763`，plan-d 原始 hash 与内容零损失），改为独立补充提交 `35fffc35`。
- **主仓污染迁移**：终评成员将 r2 报告误写入主仓 `.trae/reviews/`（未跟踪文件），主代理已迁至本 worktree 同目录，主仓恢复干净。
- **smoke 入口口径**：闭环内统一使用 `python -m tools.smoke_test run --jobs 4`。

## 七、遗留观察项（不阻塞合并）

1. `UI_FROZEN_REPAYMENT` 余 12 键的后续偿还波次未排期（其中 6 键载体文案已注明 follow-up wave）；
2. m9 `session.py` 双职责：观察项，触发条件=越过 800 行阈值或出现第三个属主域（规则 §三.7 注记）；
3. M6 documents 存量归档：约定已立（doc-conventions §一，合入满 90 天可迁 `archive/`），存量批次另行闭环；
4. ledger §3b 已降级历史快照，若未来重开活表须按 M-1 评审建议增设 ledger×守卫表比对。

## 八、结论

16 项发现全部闭环（修复或裁决归属），两轮评审 blocker/major 清零，五条收尾门禁全绿。分支就绪，合并与推送待用户裁决。
