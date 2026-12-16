# `feature/enh-file-watcher` 闭环执行记录（2026-12-16，issue IL1YIP）

> **性质**：执行事实记录（`.trae/rules/doc-conventions.md` §2.1）。
> **方案**：[file-watcher-plans/overview.md](../documents/file-watcher-plans/overview.md)（互链）
> **范围**：`feature/enh-file-watcher` vs `master`（起点 `4d82e05a`，已与 origin/master 同步）。
> **方式**：无人值守闭环（领会 → 方案 → 批准[用户预授权] → 执行 → 审核 → 迭代 → 收尾）。

## 一、提交序列（语义单元逐一提交）

| 提交 | 内容 |
|---|---|
| `ebe1427d` | docs(plans): 方案文档（总纲 + 5 子计划 4 波次） |
| `292df376` | feat(editor_core): Document stat 指纹基线 + `reload()`（wave-1 plan-a） |
| `0b8549a8` | feat(config): `file_watch` / `file_watch_interval` 进 OPTION_SPECS 单表（wave-1 plan-b） |
| `24c6d23d` | test(config): plan-b 清单外硬编码同步（主代理兜底，见偏差 1） |
| `16c9b712` | feat(flows): `FileWatchFlows` 轮询 flow + `DOCUMENT_RELOADED` 事件（wave-2 plan-c） |
| `c8f968fb` | feat(editor): timer 武装/停用 + `:reload` + SET_APPLY 接线（wave-3 plan-d） |
| `23293276` | test(guards): 工厂数守卫 8→9 与 `set file_watch*` 补全期望同步（wave-3 守卫后果） |
| `cf39e4d5` | docs(manual): yaterc 双语手册选项增量（wave-4 plan-e） |
| `f752db58` | chore(changelog): changelog 工具生成（含 bundle 副本，先例 18e96d2a 同型） |
| `524e043a` | docs(plan): wave-4 实测回填（**后被纠偏迁出**，见偏差 4） |

## 二、各波实测（子代理执行，主代理独立复核关键数字）

- wave-1 plan-a：pyright 0 诊断；新增 `tests/test_document_fingerprint.py` 13 passed；
  受影响面 194 passed + 1 skipped（既有环境性 skip）。主代理复核通过。
- wave-1 plan-b：pyright 0 诊断；新增 `tests/test_file_watch_config.py` 9 passed；
  config/yaterc 回归全绿。plan-b 主动上报 3 处清单外失败（见偏差 1、2）。
- wave-2 plan-c：pyright 0 诊断；`test_file_watch_flows` 18 + `test_events` 15 +
  `test_git_flows` 31 = 49 passed（`-n auto`）。主代理复核 64 passed 全绿。
- wave-3 plan-d：pyright 0 诊断；定向 155 passed；全量 `-n auto` 除 pack_wiki_lint
  4 失败外全绿（4 失败判定为环境漂移，见偏差 3）；editor.py 1008→1055 行、
  commands.py 870→889 行，`SIZE_EXEMPT_LINE_COUNTS` / 规则 §三.7 表 / 实测三方同步，
  `test_size_exemption_line_counts_match_rule` 绿。
- wave-4 plan-e：见下方门禁汇总。

## 三、门禁实测（wave-4 plan-e 执行）

| 门禁 | 命令 | 实测结果 | 退出码 |
|---|---|---|---|
| 类型检查 | `python -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| 全量回归 | `python -m pytest tests/ -q -n auto` | 4435 passed, 10 skipped（137.07s，无 failed/error；两次复跑一致） | 0 |
| 架构测试 | `python -m pytest tests/test_architecture.py -q` | 51 passed（零新增守卫，既有守卫面覆盖新 flow） | 0 |
| 覆盖率 | `pytest tests --cov=yate --cov-branch` + `coverage report --fail-under=75` | TOTAL 93%（23680 stmts / 1352 miss / 7550 branch / 757 partial）；`file_watch_flows.py` 93%、`document.py` 93%（`reload()` 主体与指纹推进均覆盖） | 0 |
| 冒烟 | textual-pilot 三场景（间隔注入 `YateConfig(file_watch_interval=1)`） | 自动重载（消息行 info + buffer 变 v2 + 光标保留 + 二次 tick 无新消息）；冲突（一次性 warn 点名 `:reload`，buffer/modified 不动；`:reload` 后 buffer 等磁盘、modified 清零）；删除（一次性 warn，二次 tick 无新消息）——三场景全过 | 0 |

10 skipped 为既有环境性跳过，非本任务新增。

## 四、偏差与纠偏记录（逐条附依据）

1. **plan-b 清单外硬编码同步**（主代理兜底，`24c6d23d`）：`tests/test_option_specs.py`
   的 rc-visible 计数 19→21 与两个顺序元组补 `file_watch` / `file_watch_interval`
   属计划遗漏的机械同步；plan-b 按独占清单纪律未擅改、上报主代理，主代理复核失败
   现场（实测 2 处红）后亲自修复。同文件 `test_set_options.py` 的 SET_APPLY 覆盖
   断言红为波次间预期态，plan-d 接线后自然收敛（实测 exit 0）。
2. **plan-d 两笔守卫同步超出独占清单**：`test_editor_compose.py` 工厂守卫 8→9 是
   `editor_compose.__all__` 扩容的硬守卫必然同步；`test_app_find.py` 补全期望是
   wave-1 选项名派生的遗留红（plan-d 以 git stash 基线复核证实非本波引入）。
   均在任务书"修用例"授权面内。
3. **`tests/test_pack_wiki_lint.py` 4 失败为环境漂移，非本任务缺陷**：worktree venv
   装到 pymarkdownlnt 0.9.43（MD012 插件 `next_token` critical failure，lint 管道
   按设计降级），主仓 venv 为 0.9.41。master 在同版本下同样失败（与本次改动零相关
   ——traceback 全在 site-packages，yate 代码零帧）。worktree venv 对齐 0.9.41 后
   14/14 全绿。**登记待办**：pymarkdownlnt 未固定版本，CI 全新安装到 0.9.43+ 时
   该族测试会红，建议另案处理（pin 版本或适配新行为）。
4. **回填去向纠偏（主代理执行）**：plan-e 曾把实测记录块与偏离记录写进
   `file-watcher-docs-gates-plan-e.md` 与 `overview.md`（提交 `524e043a`），
   违反 2026-12-15 用户纠正的回填去向规则；本轮已把内容迁入本评审记录，
   计划文档恢复方案原貌、至多互链一行，随后以 docs(reviews) 单独提交。
5. **plan-e 覆盖率门自执法路径**：覆盖率命令后台运行至 `.coverage` 落盘，运行自身
   pytest 退出码未被前台捕获；以同一数据 `coverage report --fail-under=75` 复核
   退出码 0（TOTAL 93%）。门条件实质满足，口径差异如实登记。
6. **plan-c 三处计划示意微调**：外部内容改为尺寸可辨（mtime+size 双保险防 flake）；
   用例 18 按计划第一选项执行（空表时 `_apply` 清理不运行）；用例 17 沿
   test_git_flows 先例 poke 私有状态（头部已声明 reportPrivateUsage=false）。
   均为计划示意自相矛盾处的收敛，非设计偏离。

## 五、issue 验收标准覆盖核对

- stat 指纹基线单一来源（L0 `Document`）：open / open_chunked / promote_to_full /
  save（含 saveas 换路径）/ reload 全部推进或重置——`tests/test_document_fingerprint.py` 钉住。
- 无本地编辑自动重载 + 消息行报告；有本地编辑一次性冲突提示（两条出路：`:reload` /
  保留本地），未选择前 buffer 与 `modified` 不变——冒烟场景 1/2 与 flow 用例钉住。
- `read_only_pinned` 重载后保持 readonly、解锁后回归冲突分支——plan-a/plan-c 用例钉住。
- chunked locked：拒绝 reload（RuntimeError）、外部变更只提示不重填 placeholder——用例钉住。
- 自身 save/saveas 不误报（写后推进基线，`write_hex_edits` 契约同形）——用例钉住。
- 文件删除/重命名一次性提示，不崩溃不刷屏——冒烟场景 3 与去重键用例钉住。
- 新选项 OPTION_SPECS 单表、`:set` 与 yaterc 双侧派生、运行时置位即时生效——
  `tests/test_file_watch_config.py` + plan-d applier 用例钉住。
- timer 生死期 `on_mount` 武装、`on_unmount` 先停——plan-d 用例钉住。
- 双语手册成对增量——`yaterc.en.md` / `yaterc.zh.md` 同步落地。
