# yate Code Review（评审总纲索引）

> 本目录原名 `.trae/issues/`，本次整理后统一为 `.trae/reviews/`。
> 原 111 KB 巨型文件 `review.md` 已按「**一轮评审 = 一个带时间戳的文档**」逐章拆分为独立文件，
> 内容**逐字迁移**（含已修复条目的证据与处置记录，未删除任何评审内容）。
> 目录深度未变，文件内指向 `yate/**`、`tests/**`、`tools/**`、`.trae/documents/**`、
> `.trae/rules/**` 的相对链接全部保持有效，已逐条校验。

**命名规范**：`YYYY-MM-DD-<topic>.md`（topic 为英文小写连字符）。无日期可考的历史条目单独置于
`legacy-issues.md`（见文末「遗留问题」）。

---

## 一、速览：仍未闭环 / 尚未通过的项

下表为各轮评审的遗留条目总览（⏸＝暂缓/不修/挂起，🔧＝待修，👀＝待观察，
📌＝仅作记录，🟡＝部分闭环，✅ 已修＝已闭环销账）。共 44 条：
**未闭环 16 条**、已闭环 23 条（#1 / #3 / #5 / #6 / #12 / #13 / #15 / #17 / #19 /
#20 / #22 / #24 / #25 / #27 / #28 / #30 / #31 / #32 / #33 / #37 / #38 / #39）、部分闭环 1 条（#18：三轮评审中前两轮已修，
第三轮按用户决策登记不修）。
**2026-10-09 closure-sweep 增量**：未闭环 16 → 3 条（#4 / #10 / #33 O-1…O-2，
均为外部依赖或另案选型级）；本轮新闭环 #2 / #7 / #8 / #16 / #18（第三轮 #1）/
#21 / #23 / #26 / #30 / #34 / #40 及 legacy 权衡 #2（嵌套字符串化注解守卫）；
维持登记项见文末「2026-10-09 closure-sweep 批注」，处置明细见
[closure-sweep-reviews-plan-c.md](../documents/closure-sweep-plans/closure-sweep-reviews-plan-c.md)。已闭环条目保留行并标注处置；
#26 / #27 为 2026-10-05 全量清查轮补登记（此前索引漏记），
#28 为同轮的全量文档 review（文档治理，非代码缺陷），
#29 为 PR !56 的 AI 队友评审（0 阻断 / 4 改进，仅登记未处置），
#30 为 PR !57 的 AI 队友评审（1 阻断 + 2 改进，已全部销账），
#34 为 PR !59 的第二轮评审（0 阻断 + 3 改进，按用户指令只登记不修），
#40 为 PR !64 的第二轮评审（0 阻断 + 3 改进，按用户指令只登记不修）。
**2026-10-12 perf 分支评审增量**：新增 #41（`enh/perf-profiling` pre-review，
2 MINOR 当轮闭环，未闭环数不变）。
**2026-10-17 full-repo-audit 增量**：新增 #42 / #43（四技能联合审核两轮，已闭环）
与 #44（找茬优化报告，0 缺陷 / 5 条建议级）。
**2026-10-20 TRAE-code-review 增量**：新增 #45（全仓库 TRAE-code-review 审核，
3 BLOCKER / 9 MAJOR / 27 MINOR，待用户决策修复范围）。
**2026-10-22 全局审核增量**：新增 #46（5 个 `code-review-expert` 代理分域全仓审核，
0 CRITICAL / 18 WARNING / 20 SUGGESTION；全部 WARNING 经主代理回读复核，待处置）。
**2026-10-26 perf-audit 增量**：新增 #47（全仓库性能审计，9 major / 12 minor；
修复轮 code-review-expert 0 blocker / 2 major / 5 minor，迭代波 F1–F3 全部销账，
随 PR !104 并入 master）。
**2026-10-29 arch-sec-audit 增量**：新增 #48（全仓库架构 / 结构 / 安全性审查并迭代修复，
三轮评审 major 归零；F4–F7 等余项登记待办，分支 `enh/arch-sec-audit` 已推送）。
**2026-10-29 pr-review 增量**：新增 #49（arch-sec-audit 分支合并前 pr-review，
0 BLOCKER / 2 MAJOR / 7 MINOR；2 MAJOR + 2 MINOR 当轮修复，余项登记）。
**2026-11-01 :cd 增量**：新增 #52（`feat/file-manager` 的 `:cd` 命令单笔评审，
0 blocker / 1 major / 7 minor；记录并入 #51 文档末章 `## :cd command (2026-11-01)`）。
**2026-11-01 pr-review 增量**：新增 #53（`feat/file-manager` 合并前 PR 级预评审，
`630b7e6..HEAD` 23 提交 / 52 文件 +6549−198；1 blocker / 1 major / 11 minor，
五项门禁全绿——blocker 为 `copy_entry` 目录粘进自身子树的 `RecursionError`，
门禁不可达故须独立用例兜底）。
**2026-11-02 readme-screenshots 增量**：新增 #55（`feat/readme-screenshots`
分支评审，5 提交：截图工具 + 25 SVG + 画廊 + 双语 README 链接；
1 major 当轮修复——画廊子集渲染语义 `afcaf5f`；门禁五项全绿，
评审子代理零产出由主代理按剧本兜底）。
**2026-11-03 readme-screenshots 增量**：#55 追加第二轮独立评审
（code-review-expert 子代理，分相回报制重试成功）：2 major 当轮修复——
wait_until 返回值丢弃（A1）与已提交截图泄漏本机环境（A2，脱敏后全量扫描
归零）——+ 6 minor 全处置（`1867b9b`/`fc2875c`/`99edb8a`）；门禁五项全绿。
**2026-11-03 pr-review 增量**：新增 #56（`feat/readme-screenshots` 合并前
PR 级预评审，17 提交 / 41 文件 +7230−2；0 BLOCKER / 0 MAJOR / 3 MINOR，
全为登记性质；评审子代理判死后主代理接管执行；门禁五项全绿）。
**同日修复轮**：3 MINOR 全闭环——which-key 键名 C0 泄漏根因修复（`key_name`
补 FS/GS/RS 逆向 + alt 后缀复合命名，守护测试连带抓出 `<alt-backspace>`
漏 DEL）、panes 弦驱动断言 wait_until 加固、SVG 体量基线维持登记；
修复后门禁五项全绿。
**2026-11-05 multi-dim-review r2 增量**：新增 #57（全仓库 13 维度第二轮只读评审，
master `75bccfa`；5 只读审查员两波 fan-out + 主代理机械取证与逐条回读复核 +
主代理亲跑六道硬门禁）。基线 0 BLOCKER / 2 MAJOR / 13 MINOR（二进制嗅探误判、
terminal 静默吞异常为 major），全部当轮修复闭环；收尾复核者提出 4 条 MINOR
（冗余状态 / 索引断链 / 回填未完成 / 方案陈述不实）亦全闭环；修复后六道门禁全 exit 0。
**2026-11-06 pr-review 增量**：新增 #58（`enh/multi-dim-review-r2` 合并前 PR 级预评审，
6 提交 / 20 文件 +735−56；3 只读审查员并行 + 主代理逐条回读复核 + 六道硬门禁亲跑）。
基线 0 BLOCKER / 1 MAJOR（本地 pyright 命令漏 `pack/`，与规则 §二.7 及 pyproject
`include` 不一致）/ 12 MINOR；MAJOR 按四路径补跑闭环、MINOR 9 修 3 登记，修复后
APPROVE，六道门禁全 exit 0（覆盖率 92.82% / 3395 passed·10 skipped）。
**2026-11-06 enew-args-lsp-attach 增量**：新增 #59（`fix/enew-args-lsp-attach` 分支首轮评审，范围
`8e60598..383affe`：`:enew` 参数守卫 + 无路径 buffer 的 LSP 口径统一 +
`:saveas` 首路径 didOpen + 双语手册/冒烟）。0 blocker / 2 major（save-as 重绑到
已被另一 tab 占用的 URI、路径拼写不同但 URI 相同触发多余 didClose）/ 4 minor；
五道门禁全绿（pyright 0 / 3413 passed·10 skipped / 架构 37 / 覆盖率 92.86% /
冒烟 121/121·1464 checks，`-n 1` 复核一致）。两 major 经主代理裁定为方案设计
缺口而非实现偏离，已回到步骤 2 补设计并记录于
[enew-args-lsp-attach-review-plan-e.md](../documents/enew-args-lsp-attach-plans/enew-args-lsp-attach-review-plan-e.md)。
**2026-11-06 enew-args-lsp-attach 第 2 轮增量**：新增 #60（`fix/enew-args-lsp-attach` 迭代后复审，
范围 `383affe..HEAD` + 全量 `8e60598..HEAD`复核）。LOOKS GOOD：
0 blocker / 0 major / 2 minor；首轮 2 major 全部闭环（URI 归属重绑 + URI 级
路径等价，4/4 负向演练在旧实现全红）、4 minor 全部处置。
五道门禁全绿（pyright 0 / 3422 passed·10 skipped / 架构 37 / 覆盖率 92.97% /
冒烟 121/121·1464 checks，`-n 1` 一致；`manager.py` 797 行）。
minor#1（plan-e §6 回填义务）已由主代理在步骤 7 回填全部子计划执行记录解决；
minor#2（同 URI 且从未 shown 时静默不 attach，常规 UI 由 `_refresh_ui` 兜底）
按规则 §二.6 登记为主计划 §6 residual backlog，不在本 issue 修。
主代理步骤 7 亲自复跑五道门禁全 exit 0（覆盖率 92.86%，与评审 92.97% 的
差异为并行覆盖率正常波动，均 ≥75%）。
**2026-11-07 enew-args-lsp-attach 合并前 pr-review 增量**：新增 #61
（`fix/enew-args-lsp-attach` 合并前 PR 级预评审，范围 `8e60598...HEAD`，
主体 17 提交 / 24 文件 +3111−44；3 只读审查员并行 + 主代理逐条回读复核 +
六道硬门禁亲跑；P2 首轮零产出、按 §五.4 变更粒度重试一次后交付）。
基线 REQUEST_CHANGES：0 BLOCKER / 1 MAJOR（命名迁移方案 §1 断言与 6 条含
`IKSFS7` 的 commit subject 相悖）/ 4 MINOR；1 MAJOR（不实陈述）与 2 MINOR
（测试替身拼写、`§二.5` 引用来源）已修，另 1 MAJOR（盘符路径）沿用命名迁移
round-1/2/3 三轮在案裁决降级，2 MINOR 与 4 条审查员 MINOR 按理由登记，
P1 两条 MINOR 由代码 / 测试反证删除。修复后 APPROVE，六道门禁全 exit 0
（pyright 0 / 3422 passed·10 skipped / 架构 37 / 覆盖率 92.90% /
冒烟 121/121·1464 checks / changelog 0 / diffcheck 0）。评审记录见
[2026-11-07-pr-review-fix-enew-args-lsp-attach.md](2026-11-07-pr-review-fix-enew-args-lsp-attach.md)，
迭代设计见 [enew-args-lsp-attach-pr-review-plan.md](../documents/enew-args-lsp-attach-pr-review-plan.md)。
**2026-11-08 IKTF4Y 增量**：新增 #64（`feature/enh-extension-trust-hardening` 分支首轮
评审，范围 `af81d11..HEAD` / 6 提交；8 项发现 wave-1..3 已闭环；
`code-review-expert` 1 名 + 主代理机械取证与逐条回读复核）：BLOCKED
1 BLOCKER / 1 MAJOR / 4 MINOR。BLOCKER = Lua `yate.shell_argv({...})` 首调
`TypeError`（`list(_LuaTable)` 取到 `[1,2]` 键、6 处文档宣称 Lua 可调却无
运行时用例）；MAJOR = 符号链接 trust store 读写不对称（`:trust` 谎报成功、
后续启动静默拒绝）。两波并行修复 `24f3ba4` / `f526733` 后 BLOCKER/MAJOR 归零，
4 MINOR 修 2（docstring 漂移 / 返回类型过宽）、订正 1（提交数）、登记 1
（`ShellResult.command` 标签歧义）。迭代设计见
[extension-trust-hardening-review-fixes-plan.md](../documents/extension-trust-hardening-review-fixes-plan.md)。
**2026-11-08 IKTF4Y 复审增量**：新增 #65（迭代后复审，范围 `aa72147..HEAD`；
首轮复审 spawn 零产出，按 §五.4 变更配置重试为两路并行 `code-review-expert`
并收窄粒度）。F1（Lua argv 边界）与 F2（trust store 对称性）两路均
**APPROVE：0 blocker / 0 major**，首轮 blocker / major 归零；两路共报 5 MINOR，
主代理裁定当轮修 3（负向用例异常类型收紧、`:trust` 失败提示覆盖符号链接
store 并补用例、中文指南断行）、按理由登记 2（`dict` 按 values 读取属调用方
违约、同模块两种 Lua 表读取惯例属可维护性项）。六道全量门禁首轮全绿
（pyright 0 / 3468 passed·10 skipped / 架构 37 / 覆盖率 92.94% /
冒烟 121/121·1464 checks / changelog 0 / diffcheck 0），3 处 minor 修复后
`aa112a0` 重跑六道全绿：pyright 0 / 3479 collected（3469 passed·10 skipped）/
架构 37 / 覆盖率 92.96% / 冒烟 121/121·1464 / changelog 0 / diffcheck 0；
工作树干净、未推送、未合并 develop。**2026-11-08 分支命名偏离补登记**：【领会】
阶段实际以旧斜杠格式 `enh/extension-trust-hardening` 建分支，违反
`task-orchestration.md` §二.1 的 `feature/<fix|feat|enh|ref>-<task>`；收尾才
`git branch -m` 为 `feature/enh-extension-trust-hardening`（`e27c007`），且当时
未按重命名纪律补跑门禁、未登记偏离。`doc-conventions.md` §七 交叉引用
仍写旧格式只是**诱因**（按 #66 自审 §3.3 订正）；本轮已对齐该引用、在主计划
§九 与本记录登记，并按重命名纪律第三轮补跑六道全量门禁全绿（pyright 0 /
3469 passed·10 skipped / 架构 37 / 覆盖率 92.96% / 冒烟 121/121·1464 /
changelog 0 / diffcheck 0）。**2026-11-08 #66 纪律自审增量**：用户第二次反馈
「更新状态，完成自我批判和评审记录」后，新增 #66（主代理自审，非独立评审）：
**MAJOR（流程 / 纪律类）**，主责在主代理（规则冲突裁决失误 / 起点校验缺失 /
偏离登记滞后 13 笔提交 / 汇报失真与无人值守下抛问题给用户），核心错误是以
「最终状态合规」偷换「过程合规」；产品侧 0 blocker / 0 major，#64 / #65
结论不变。已落盘自审记录 + 独立修复方案、订正主计划 §九 归因与 2 处本机
绝对路径、同步主计划 / 总纲 / 修复方案 / 记忆状态。纯文档变更按
`misc-rules.md` §三 豁免测试门禁，第三轮六道门禁结果继续有效。
**2026-11-10 IKTRDV 增量**：新增 #73（`feature/feat-pack-dist-zip` 两轮
`code-review-expert` 评审：首轮 0 BLOCKER / 3 MAJOR / 7 MINOR（README / `.EXAMPLE`
的 `--dist` 示例在 PowerShell 命令模式不可执行、`_checksum_text` 遇非 ASCII
校验行硬失败），按 §二.6 迭代修复 `4f11dd1d` 后第二轮 **0 BLOCKER / 0 MAJOR /
5 MINOR**，major 归零；Windows 三次真实 PyInstaller 构建 + zip 内容 / hash /
`--version` 校验全通过，Linux 由助手 posix mode 单测 + 静态守卫 +
`python -m zipfile -t` 等价覆盖并如实登记偏离）。收尾六道门禁全绿：pyright 0 /
全量 pytest exit 0 / 架构 37 / 覆盖率 92.96%·3495 passed·10 skipped /
冒烟 121/121·1464 checks / changelog 0。评审记录
[2026-11-10-pack-dist-zip.md](2026-11-10-pack-dist-zip.md)，
修复方案 [pack-dist-zip-review-fixes-plan.md](../documents/pack-dist-zip-review-fixes-plan.md)，
主计划 [pack-dist-zip-plan.md](../documents/pack-dist-zip-plan.md)。
**2026-11-10 IKTRDV 合并前 pr-review 增量**：新增 #74（`pr-review` skill
`review` 模式，范围 `master...HEAD` / 25 文件 +2846−8；3 名只读分域审查员
并行，B/C `code=10003 aborted` 零产出，主代理按 skill 六维度兜底并逐条回读
复核）。**APPROVE**：0 BLOCKER / **2 MAJOR 当轮修复**（`--stage .` / `..`
导致 zip slip 与越界 rglob；评审索引 #70 与 master #70–#72 重复且产生唯一
合并冲突块）/ 7 MINOR 登记待办。修复波 `6f842d34`：stage 名净化 +
symlink/越界收口 + 3 个回归用例、索引顺延 #73 并移出冲突 hunk，提交态
`git merge-tree` 实测 `CONFLICT_MARKERS 0`。修复后七道门禁全绿：pyright 0 /
pytest `-n auto` 0 / 架构 37 / 覆盖率 92.95%·3498 passed·10 skipped /
冒烟 121/121·1464 / changelog 0 / diffcheck 0（首轮覆盖率红为本机
safe-delete 钩子，`-n 1` 复核 0，非产品缺陷）。合并时需在合并树上重跑
门禁（master 架构守卫已 38）并确认 changelog。评审记录
[2026-11-10-pr-review-feature-feat-pack-dist-zip.md](2026-11-10-pr-review-feature-feat-pack-dist-zip.md)，
修复方案 [pack-dist-zip-pr-review-fixes-plan.md](../documents/pack-dist-zip-pr-review-fixes-plan.md)。
**2026-11-11 IKTRDV 全量 minor 修复轮增量**：新增 #75（用户「更新记忆，
fix 所有的isuee」；16 条去重 issue 全部闭环，含 3 轮 `code-review-expert`
评审迭代 0/1/6 → 0/1/2 → **0/0/3**，M1 锁残留与 N1 `finally` 清理异常
两轮 major 修复；主代理收尾八项门禁全绿、覆盖率 92.93%·3514 passed、
冒烟 121/121·1464；合并模拟架构 38 与 changelog 处置路径实测）。评审记录
[2026-11-11-fix-all-minor-review.md](2026-11-11-fix-all-minor-review.md)，
主计划 [pack-dist-zip-minor-fixes-plan.md](../documents/pack-dist-zip-minor-fixes-plan.md)，
迭代方案 [pack-dist-zip-minor-fixes-review-iteration-plan.md](../documents/pack-dist-zip-minor-fixes-review-iteration-plan.md)。
> **编号分歧登记**（2026-11-11）：本分支 #75 与并行分支
> `feature/feat-which-key-auto-trigger` 的合并前 pr-review #75 重号；
> 两者均按各自分支顺序登记，合并时按日期统一重排，不互相覆盖事实。
**2026-11-12 IKUOAM 新任务轮增量**：新增 #76（`feature/feat-macro-record-replay-unified`
合并前只读评审，范围 `master..HEAD` / 21 笔提交；`code-review-expert`（Hy4）
**APPROVE**：0 BLOCKER / 0 MAJOR / 3 MINOR 登记待办，3 条已于 2026-11-15
全部修复，见进度文档 2026-11-15 修复记录）。评审亲跑门禁全绿：
pyright 0 / 全量 pytest exit 0 / 架构 41 / 覆盖率 92.99%（≥75）·3758 passed·
10 skipped / 冒烟 123/123·1493 checks；`git diff --check` 双 0、changelog check 0。
AC1–AC8 逐条实证、D1–D14 偏离裁决复核通过、D11 / D13 两处主代理修复经复核
未削弱守卫。3 条 MINOR：L3→L3 连线图补登（建议常量下沉 L0）、N4 范围外
「录制中经 `:` 命令触发回放」、`:macro-replay-last` 多参数 warn 缺用例；
真实 GUI 视觉验证未做（无人值守），登记遗留。主代理同源门禁数字 93.01% /
83.88s 与评审 92.99% / 80.00s 属正常负载波动。评审记录
[2026-11-12-pr-review-feat-macro-record-replay-unified.md](2026-11-12-pr-review-feat-macro-record-replay-unified.md)，
主计划 [macro-record-replay-unified-plan.md](../documents/macro-record-replay-unified-plan.md)，
进度 [macro-record-replay-unified-progress.md](../documents/macro-record-replay-unified-progress.md)。
> 编号沿用 #75 分歧口径：本分支按自身顺序登记，合并时按日期统一重排。

**2026-11-12 全仓库多维评审增量**：新增 #76（`feature/fix-repo-audit` 分支，
基线 `master` `7665814a`；用户指令「全仓库扫描，发现潜在问题给出建议并修复，
全程无人值守」；`multi-dim-review` 技能 13 维度，5 只读评审员两波 fan-out +
主代理逐条回读复核 + 主代理亲跑七道门禁基线全绿：pyright 0 / 架构 38 /
全量 pytest exit 0 / 覆盖率 92.96% / 冒烟 123/123·1493 checks / changelog 0）。
基线 **0 BLOCKER / 1 MAJOR / 15 MINOR**（project_search 全量物化截断为 major；
yxp 恶意包双封顶缺口、buffer commit 标脏契约漂移、didOpen 静默失败、
固定 sleep 断言 3 处、恒真负向断言、规则文本漂移 2 组、文档单行盘符路径 10 处等），
8 Suspects / 6 Suggestions；MAJOR 与全部 MINOR 当轮修复闭环
（方案 [multi-dim-review-r3-fixes-plan.md](../documents/multi-dim-review-r3-fixes-plan.md)；
收尾复测全绿：pyright 0 / 架构 38 / 全量 3647 tests exit 0 / 覆盖率 92.98% /
冒烟 123/123 / changelog 0，修复事实见评审记录 §十一）。
评审记录 [2026-11-12-multi-dim-review-r3.md](2026-11-12-multi-dim-review-r3.md)。
> 两个 2026-11-12 评审同号 #76（两侧各自顺序口径），按上方 #75 先例保留双方
> 事实、合并时按日期统一重排；本轮合并不互相覆盖。
**2026-11-20 全仓扫描增量**：新增 #77（本地 `master` `f7e34c34` 只读全仓扫描，
`multi-dim-review` 13 维度、5 只读分区审查员两波 fan-out + 主代理逐条回读与机械取证 +
主代理亲跑门禁）。基线 **0 BLOCKER / 1 MAJOR / 6 MINOR**（MAJOR = LSP 诊断热路径
`diagnostic_at` 弃用现成 per-row 索引做 O(D) 全表扫描；MINOR 含 `move_entry` 自嵌套
守卫缺失、yaterc 分数 Unicode 数字裸 `ValueError`、规则行数/守卫数漂移、
嵌套 pytest 并行覆盖率 flake、文档索引失真）+ 4 Suspects / 5 Suggestions；
审查员 2 条候选经实测反证撤回（行宽恰好 100、caplog propagate）。
并行覆盖率 `1 failed / 3961 passed`，`-n 1` 全量 `3962 passed / 10 skipped` exit 0；
其余门禁 pyright 0 / 全量 pytest 0 / 架构 45 / 冒烟 124/124·1511 / changelog 0。
issue 文本 [full-repo-sweep-issue-brief.md](../documents/full-repo-sweep-issue-brief.md)，
评审记录 [2026-11-20-full-repo-review.md](2026-11-20-full-repo-review.md)。
**2026-11-26 全仓 review 增量**：新增 #81（分支局部）（本地 `master` `b97a695c` = `origin/master`
只读全仓多维度评审，`multi-dim-review` 13 维度、12 个只读分区审查员四波 fan-out + 主代理逐条
回读与探针实测 + 主代理亲跑门禁 + 3 名独立审核员并行反证与 S6 修订）。基线
**0 BLOCKER / 5 MAJOR / 28 MINOR**（MAJOR = `buffer_completions` 每请求全文档并集、
`diff_words` 字符级 O(n·m) 占 UI 线程、vim count 无上限、发布回滚只对 `RuntimeError` 生效、
命令 / 动作 / 键位分派无异常边界（设计裁决项）；`support_mouse` 恒真守卫因另有行为测试兜底
降 MINOR）+ 6 Suspects / 25 Suggestions；审查员 24 条候选经回读或实测反证撤回（1 条经独立审核
重开）；已登记项现状复核无回归（#33 进程树终止维持另案，#77 yaterc 分数条目在分母分支有残留）。
门禁全绿：pyright 0 / 全量 pytest `-n auto` 4062 收集·0 failed·10 skipped / 架构 47 /
覆盖率 92.76% / 冒烟 128/128·1554 checks / changelog 0。本轮评审零产品代码改动；其修复已随本分支后续修复轮落地。**#81 销账**（2026-12-28 r4 全仓审计复核）：销账条件已满足——修复已合入 master，MAJOR 项（vim count 钳制 `yate/keymaps/vim.py`、`buffer_completions` 下沉 `yate/editor_core/completion.py`）在当前树（起点 master `a67b5810`）实测在位。
评审记录 [2026-11-26-full-repo-review.md](2026-11-26-full-repo-review.md)，
方案 [full-repo-review-plan.md](../documents/full-repo-review-plan.md)。
**2026-11-08 IKTR5Q 增量**：新增 #67（`feature/enh-unused-symbols-cleanup` 首轮
`code-review-expert` 评审，范围 `fb3c398..4b38989` / 4 提交；0 BLOCKER / 1 MAJOR /
1 MINOR，裁决 REQUEST_CHANGES；产品侧 8 项重点审查全 PASS，12 条删除项 14 处
调用点同步、契约类零误删、`pty_proc.py` 零 diff、对账 1243+12=1255 闭合）。
迭代波 F1 修 MAJOR（0 参数 resize 证据用例改 `wait_until` 轮询）与 MINOR
（顶层导入分组），并修收尾覆盖率门禁暴露的既有瞬态消息裸断言 flake；
两处计划事实校正（遗漏调用点 D7、PTY 占位类改判 D10）与对账 14/1241 → 12/1243
均已登记。评审记录
[2026-11-08-pr-review-iktr5q-unused-symbols-cleanup.md](2026-11-08-pr-review-iktr5q-unused-symbols-cleanup.md)。
**2026-11-08 IKTR5Q 复验增量**：新增 #68（迭代后第二轮复验，范围
`4b38989..179fdf6`；**APPROVE**：0 BLOCKER / 0 MAJOR / 2 MINOR，首轮 M-1 / m-1
均销账）。2 MINOR 中 m-2（docstring 与瞬态断言口径失配）当轮修复，m-1（冒烟
`stress.py:157 toggles_back` 在 `--jobs 4` 下负载敏感，属 `master` 基线内、
非本任务引入）登记待办。两轮共七道门禁全绿：pyright 0 / 3473 passed·10 skipped /
架构 37 / 覆盖率 92.94% / 冒烟 `--jobs 1` 121/121·1464 checks / changelog 0 /
diffcheck 0。复验记录
[2026-11-08-pr-review-iktr5q-unused-symbols-cleanup-r2.md](2026-11-08-pr-review-iktr5q-unused-symbols-cleanup-r2.md)，
方案总纲 [unused-symbols-cleanup-plans/overview.md](../documents/unused-symbols-cleanup-plans/overview.md)。
**2026-11-09 IKTR5Q 合并前 pr-review 增量**：新增 #69（`pr-review` skill
`review` 模式，范围整条分支 `master..HEAD` / 35 文件；**APPROVE**：0 BLOCKER /
0 MAJOR / 4 MINOR，2 项已修复、2 项登记待办）。已修复：累积
`git diff --check master...HEAD` 的 2 处 EOF 空行、主计划里的本机盘符路径
（`doc-conventions.md` §五）。登记待办：`179fdf6` 的 `test` 提交前缀不在
`git-commit-message.md` §5 允许集（规则层决定，不改历史）；`buffer.py` 的
`language` 前瞻扩展缝是否恢复（用户质疑，按 skill §五 重跑受影响维度后新增
1 条 MINOR 观察，不阻塞合并）。七道门禁全绿：pyright 0 / 全量 pytest exit 0 /
架构 37 / 覆盖率 93.02%·3473 passed·10 skipped / 冒烟 121/121·1464 checks /
changelog 0 / diffcheck 双 0。3 名只读审查员并行 spawn 零产出（`code=10003`），
按 `subagent-workflow.md` §五.4 由主代理按 skill 亲自执行并如实登记。评审记录
[2026-11-09-pr-review-iktr5q-unused-symbols-cleanup.md](2026-11-09-pr-review-iktr5q-unused-symbols-cleanup.md)，
主计划 [unused-symbols-pr-review-plan.md](../documents/unused-symbols-pr-review-plan.md)。
**2026-11-09 IKTPC2 首轮增量**：新增 #70（`feature/feat-lsp-hover-docs`
首轮 `code-review-expert` 评审，范围 `master..HEAD` / 15 提交 / 52 文件；
**REQUEST_CHANGES**：1 BLOCKER（`hover` 冒烟 tag 未登记 → 全量 pytest exit 1）/
3 MAJOR（基线过期致 v0.2.18 回退、`HoverFlows` 公共属性、空结果 close 语义不对称）/
4 MINOR）。AC1-AC8 逐条核对均 PASS（含 `<f7>` 替代 `<ctrl-k>` 的 `\x0b` 同码证据、
AC5 四项快照零 UI 输出、AC6 `_block_spawns` 硬证不启动 server）。修复轮全部销账：
TAGS 登记、`git merge master` 同步基线（15 笔提交未改写）、四协作者私有化、
`_worker` 空结果守卫对称 + 三个 silent 断言收紧为 `closes == 0`。评审记录
[2026-11-09-lsp-hover-docs-code-review.md](2026-11-09-lsp-hover-docs-code-review.md)，
主计划 [lsp-hover-docs-plan.md](../documents/lsp-hover-docs-plan.md)。
**2026-11-09 IKTPC2 复审增量**：新增 #71（迭代后复审，7 项核验全 PASS；
**APPROVE**：0 BLOCKER / 0 MAJOR / 2 新 MINOR + 3 存量待办）。五道门禁全绿：
pyright 0 / 全量 pytest exit 0 / 架构 38 / 覆盖率 93.03% / 冒烟 123/123·1493 checks。
另记录两项真实 flake 的根因修复（每键 `dismiss()` 重绘致 `stress_rapid_toggles`
收敛超时；嵌套 `subprocess.run(pytest)` 与 pytest-cov/xdist 冲突改进程内 R15 守卫）
与一项存量并行时序风险（`vim_advanced.py` 的 `escape` 后单次 `pause`，
`--jobs 1` 复核通过、与本分支无因果，另案登记）。复审记录
[2026-11-09-lsp-hover-docs-iteration-verification.md](2026-11-09-lsp-hover-docs-iteration-verification.md)。
**2026-11-10 IKTPC2 合并前 pr-review 增量**：新增 #72（`pr-review` skill
`review` 模式，范围 `master...HEAD` / 51 文件 +5053−20；3 名只读分域审查员
并行 + 主代理逐条回读复核 + 全部门禁亲跑）。**REQUEST_CHANGES**：1 BLOCKER
为分支级 `tools.changelog check` 红（master 同命令 exit 0、PR diff 不含
CHANGELOG，定性为 v0.2.18 发布后分支重算 released segment 的发布流程交互，
需人工在合并时处置，不擅自改 CHANGELOG）；本 PR 引入的 2 MAJOR 当轮修复
（鼠标换位置未使在途请求过期、空 `MarkedString` 生成空围栏破坏 AC5），
8 MINOR 当轮修复（守卫推进 token、language 围栏白名单、y clamp、client_key
校验、规则三处清单、10 份新建计划文档盘符路径脱敏、FEATURES 38 计数、
overview 清单），其余 MINOR 登记待办。门禁：pyright 0 / 全量 pytest exit 0 /
架构 38 / 覆盖率 93.05% / 冒烟 123/123·1493 / diffcheck 双 0 /
changelog 分支 1·master 0。评审记录
[2026-11-10-pr-review-feature-feat-lsp-hover-docs.md](2026-11-10-pr-review-feature-feat-lsp-hover-docs.md)。
**2026-11-10 IKU55P 首轮增量**：新增 #73（`feature/enh-which-key-auto-trigger` 分支首轮
`code-review-expert` 评审，范围 `master..HEAD` / 基线 `18e96d2a` / 首轮时点 7 笔提交；
**REQUEST_CHANGES**：0 BLOCKER / 1 MAJOR / 3 MINOR）。六道门禁亲跑全绿（pyright 0 /
pytest `-n auto` 全绿 / 架构 38 / 覆盖率 93.03%（`TOTAL 19838 1091 6326 582 93%`）/
冒烟 124/124·1511 checks / changelog 0，`[Unreleased]` 滞后 8 commits 属生成器机制）；
MAJOR（M-1 计划回填区为空）与 3 MINOR 走修复波 F1/F2 + 第二轮复审，终态见 #74（✅ 已闭环）。
评审记录 [2026-11-10-which-key-auto-trigger-code-review.md](2026-11-10-which-key-auto-trigger-code-review.md)，
修复方案 [which-key-auto-trigger-review-fixes-plan.md](../documents/which-key-auto-trigger-review-fixes-plan.md)。
**2026-11-10 IKU55P 复审增量**：新增 #74（迭代后第二轮 `code-review-expert` 复审，范围
`master..HEAD` / 复审时点 10 笔提交；分支终态 13 笔，见主计划 §12.3；**APPROVE**：0 BLOCKER / 0 MAJOR / 2 MINOR）。首轮 M-1 与
m-1/m-2/m-3 全部闭环，含负向演练（把 master-off 的 `toggle()` 改为错误清面板后 3 条
用例判红，证明收紧后的断言非恒真）；四行矩阵 / 钉住态 / `ctrl+w` / `:set` / 非 bool rc /
vsc / 默认值零回归。七道门禁全 exit 0（pyright 0 / 全量 pytest 0 / 架构 38 /
覆盖率 93.07% / 冒烟 124/124·1511 / changelog 0 / diffcheck 0）。2 项新 MINOR
（双语导语重复段 / 残留 `>` 弱断言）由主代理当轮修复，修复后主代理亲跑六道门禁仍
全绿（覆盖率 92.96%，`TOTAL 19838 1103 6326 580 93%`）。复审记录
[2026-11-10-which-key-auto-trigger-iteration-verification.md](2026-11-10-which-key-auto-trigger-iteration-verification.md)。
**2026-11-11 IKU55P 合并前 pr-review 增量**：新增 #75（`pr-review` skill `review` 模式，
范围 `git diff master...HEAD` / merge-base `18e96d2a` / 13 笔提交 / 30 文件 +1529−34；
3 名只读分域审查员并行（A 功能/安全/性能、B 架构/可维护性/纪律、C 测试/双语文档/记录/
合并就绪；B 首次返回被截断，按 `subagent-workflow.md` §五.4 变更任务粒度重试一次后
交付完整报告）+ 主代理逐条回读复核 + 主代理亲跑八条硬门禁）。**`Overall: APPROVE`**：
0 BLOCKER / 0 MAJOR / 5 MINOR 报告，其中 1 项（「双语裸 `which_key=False`」）经主代理
字符级复核撤回为误报（目标状态在 HEAD 已存在，双语文档零改动），其余 4 项当轮修复闭环
（docstring 分支枚举补 auto 闸门 / 矩阵 else 分支补 `panel.last == "clear"` 断言 /
#73 / #74 提交数补时点标注 / #73 状态双源消除）。八条门禁全 exit 0：pyright 0 /
全量 pytest `-n auto` 0 / 架构 38 / 覆盖率 92.99%（`3610 passed, 10 skipped`，
`TOTAL 19838 1099 6326 577 93%`）/ 冒烟 124/124·1511 checks / changelog released 段
最新（`[Unreleased]` 滞后 14 commits 属生成器机制）/ diffcheck 双 0。评审记录
[2026-11-11-pr-review-feature-enh-which-key-auto-trigger.md](2026-11-11-pr-review-feature-enh-which-key-auto-trigger.md)，
修复方案 [which-key-auto-trigger-pr-review-plan.md](../documents/which-key-auto-trigger-pr-review-plan.md)。
**2026-11-30 review-closure sweep 增量**：用户「查看 review 下还有多少没有修复
或者待修复的，计划一起修复」触发的遗留清账轮（纯文档，零产品代码改动；
经用户纠正后复用本分支与 worktree 执行，偏离登记见
[global-review-closure-spec.md](../documents/global-review-closure-spec.md) §6）。
**#46 销账**：2026-10-22 修复轮 `fix/global-review-fixes` 已将 18 WARNING /
20 SUGGESTION 全部落地，本轮逐条回读当前 master 复核 38/38 成立（含 S-08 的
worker 期标签计算，`find_replace.py` 内有明标注释），证据表见
[global-review-closure-spec.md](../documents/global-review-closure-spec.md) §2.1，
评审记录已追加「2026-11-30 复核销账」章；**#82 销账**：3 MAJOR 已由 post-merge
闭环轮（#83）`76d029be`/`c71348e8`/`f0da7316` 当轮闭环（master 侧对应
`00620497`/`5a69f43d`）；**#51 / #52 / #53 登记已失效**：`feat/file-manager`
分支本地与远端均已不存在、从未合入 master，缺陷代码不在仓库，功能另案重启时
按原评审单重新过审。未闭环项仅剩维持登记（⏸ 明确不修 / 另案）；#81 已销账
（2026-12-28 r4 全仓审计复核，销账注记见其 2026-11-26 增量段）。
> **编号分歧登记**（2026-11-11）：本分支 IKU55P 首轮 / 复审 / 合并前 pr-review 登记为
> #73 / #74 / #75；master 侧已用 #72（lsp-hover-docs 合并前 pr-review 同日），
> 合并回 master 时按日期统一重排。
> **编号分歧登记**（2026-10-06）：本分支比 master 多一条 #31
> （pack wiki skill 审查轮），故 master 的 #31（PR !58 bundle 布局）在本分支为
> #32；本分支新增条目自 #33 起顺延（已登记至 #40）。合并回 master 时需按日期重排一次编号。
> **编号分歧登记**（2026-11-07 pr-review）：master 侧已用 #59 / #60 / #61
> 登记 enew-args-lsp-attach 三轮评审；本分支 IKTBXC 首轮评审改登记为 #62、
> 合并前 pr-review 改登记为 #63，合并回 master 时按日期统一重排。
> 本分支两轮评审的「增量」叙述并入下方 #62 / #63 两行，不再在散文段重复登记，
> 以免与 master 的 #59–#61 增量段在同一位置产生三方合并冲突。
整改方案与提交号见 [reviews-open-issues-fixes-plan.md](../documents/reviews-open-issues-fixes-plan.md)
与 [reviews-plans-full-sweep-plan.md](../documents/reviews-plans-full-sweep-plan.md)（2026-10-01 全量清查轮）。

> **口径说明**：本表按 master 主线顺序编号；分支局部编号保留在各散文条目中，
> 合并回 master 时按日期重排（见上方「编号分歧登记」）。

| # | 日期 | 未闭环项 | 标记 | 出处 |
|---|---|---|---|---|
| 1 | 2026-09-16 | `ctrl+digit` 绑定使用 kitty 协议，多数终端不支持 | ✅ 已修（2026-10-01 回填：keybinding-fix-wt Phase B win32-input-mode 落地覆盖 WT（PB6 探针实证 ctrl+1 帧）；legacy 终端限制由 PB4 双语 manual 标注；conhost / VS Code 残留并入 #10 PB5 人工矩阵） | [2026-09-16-full-review.md](2026-09-16-full-review.md) |
| 2 | 2026-09-24 | Windows `os.replace` 对外部占用句柄的兼容面变窄 | ✅ 闭环销项（2026-10-09 复核：document.py docstring 已文档化 Windows 失败路径，临时文件清理与原子性有保障） | [2026-09-24-appprotocol-refactoring-review.md](2026-09-24-appprotocol-refactoring-review.md) |
| 3 | 2026-09-25 | `HighlightProbe.doc` 应使用精确类型 `Document` | ✅ 已修（2026-10-01，`68ad332`：实为 `Document \| None`，首遍前可被调用；偏离记录见方案文档） | [2026-09-25-recheck-supplement.md](2026-09-25-recheck-supplement.md) |
| 4 | 2026-09-26 | Gitee Go 3.12 流水线从未实际运行，镜像可用性未验证 | ⏸ 无法本地修复（Gitee 基础设施触发，2026-10-09 closure 登记维持观察） | [2026-09-26-py312-upgrade.md](2026-09-26-py312-upgrade.md) |
| 5 | 2026-09-26 | 全项目评审 6 条建议级问题（ConPTY 句柄竞态 / 补全 worker 静默异常 / 高亮降级零日志 / 扩展 setup 半注册 / `editor.py` 组装过载 / 失败路径断言偏弱） | ✅ 已全修（2026-10-01 整改：4 项代码修复 `55e1055` / `9c8bd3a` / `aece343` / `962666c` + 2 项销项，见该文档 §八） | [2026-09-26-full-project-review.md](2026-09-26-full-project-review.md) |
| 6 | 2026-09-26 | WT 下 `ctrl+1` 物理层丢键（conhost 不编 C0 码、WT 无 kitty CSI-u） | ✅ 已修（2026-10-01 回填：Phase B 主体完成——chord 驱动启用 win32-input-mode（CSI ?9001h），WT 下 ctrl+1 可达，应用层 pilot 断言在位；conhost / VS Code 人工复测归 #10 PB5 矩阵） | [2026-09-26-wt-keybinding-ikh1ra.md](2026-09-26-wt-keybinding-ikh1ra.md) |
| 7 | 2026-09-27 | 输入线程宽泛 `except Exception` 的残余建议（`exc_info` / 重置驱动 / UI 通知） | ✅ 闭环登记（2026-10-09 复核：log.exception 已落堆栈满足 exc_info 诉求；UI 通知 / 重置驱动与 stock 复刻基线的张力维持，见 closure-sweep-reviews-plan-c §三） | [2026-09-27-pr26-keybinding.md](2026-09-27-pr26-keybinding.md) |
| 8 | 2026-09-27 | `explorer._apply_theme` 每次切主题全量 `refresh_tree()` | ✅ 已修（2026-10-09，03613ff：_apply_theme 改 _retheme 就地重标签 + 重绘，切主题不再全量重建树/重扫目录） | [2026-09-27-ui-refine.md](2026-09-27-ui-refine.md) |
| 9 | 2026-09-27 | `scrollbars.py::render_bar` 复刻上游 1/8 粒度算法 | 📌 记录保留（Textual 升级需回归 `tests/test_scrollbars.py`） | [2026-09-27-ui-refine.md](2026-09-27-ui-refine.md) |
| 10 | 2026-09-27 | PB5 三终端矩阵：conhost / VS Code 待人工复测（WT 已由真机 harness 覆盖） | ⏸ 无法无人值守修复（PB5 三终端真机人工矩阵，2026-10-09 closure 登记维持） | [2026-09-27-keybinding-branch-review.md](2026-09-27-keybinding-branch-review.md) |
| 11 | 2026-09-29 | 配对/标签扫描无搜索半径上限（AI 建议 `max_lines` 兜底） | ⏸ 明确不修（与已批准偏离记录 #8「无界扫描」语义冲突，截断会让深层嵌套配对静默失配） | [2026-09-29-pr35-vim-keymap.md](2026-09-29-pr35-vim-keymap.md) |
| 12 | 2026-09-29 | `_submit_save_as` 临时解除的 `read_only` 标志仅 OSError/UnicodeError 分支恢复，未预期异常无兜底 | ✅ 已修（2026-10-01，`17e2804`：saved 标志 + finally 兜底 + 回归用例） | [2026-09-29-pr37-editor-split.md](2026-09-29-pr37-editor-split.md) |
| 13 | 2026-09-29 | `test_vsc_has_no_duplicate_raw_keys` 断言仅报数量不匹配，未列出重复的 raw key（`Keymap._index` 静默覆盖守护测试的失败输出应点名重复键） | ✅ 已修（2026-10-01，`3c1cee2`：Counter 形态，失败输出点名重复键） | [2026-09-29-pr38-vscode-keymap.md](2026-09-29-pr38-vscode-keymap.md) |
| 14 | 2026-09-30 | `_TracingGatedTextualHandler` 定义在 `create_devtools_bridge` 工厂内部，每次调用重新创建类对象（审查者自评"保持现状即可，仅作记录"） | ⏸ 明确不修（textual 懒加载约束下无法模块顶层继承；桥仅单点构造，出现复用需求再评估） | [2026-09-30-pr40-logs-tcss-shell-refactor.md](2026-09-30-pr40-logs-tcss-shell-refactor.md) |
| 15 | 2026-10-01 | `_collect_bilingual` TOCTOU：收集阶段 `exists()` 判定的 `en_source` 在 `run()` 读取时可能已被删除，未捕获 `FileNotFoundError` 致全流程崩溃 | ✅ 已修（2026-10-01，`714183b`：OSError 降级为缺失页走翻译路径 + 回归用例） | [2026-10-01-pack-wiki-round3-review.md](2026-10-01-pack-wiki-round3-review.md) |
| 16 | 2026-10-02 | PR #43 AI 评审 3 项改进：`_submit_save_as` 的 `saved = True` 位置致部分成功场景语义混淆（Low，功能）；`_rebuild_tokens_on_edit` 极端 multiline 场景全量遍历（Low，性能，评审自评现状合理仅记录）；`_warn_degraded_once` 占位符 `%r`/`%s` 风格不一（Nit，可维护） | ✅ 已处置（2026-10-09：#1 ac70997 saved 标志紧随写盘；#3 b368f1c 统一 %r；#2 经复核维持现状——stale 复用 + 版本 fastpath + debounce 三重缓解已在位，评审自评合理） | [2026-10-02-pr43-reviews-sweep-review.md](2026-10-02-pr43-reviews-sweep-review.md) |
| 17 | 2026-10-02 | PR #44 AI 评审 1 项改进：`tools/__init__.py` 模块 docstring 的 RST 内联标记被误插（"hatchling" 前多一对反引号，inline-literal 永不闭合） | ✅ 已修（2026-10-02，`56815e0`） | [2026-10-02-pr44-py-style-audit-review.md](2026-10-02-pr44-py-style-audit-review.md) |
| 18 | 2026-10-02 | PR #45 AI 评审（三轮）：首轮 vsc paste 只读缓冲覆写 unnamed 寄存器；第二轮 pending_register 生命周期过宽、空串镜像守卫缺失、只读 paste 多余剪贴板读取、缺后端不可用钉用例；第三轮 vsc cut 原子性（先写寄存器后删除）、只读 paste 建议静默返回 | ✅ 第三轮 #1 已修（2026-10-09，9f8cb42：cut 先删除后写寄存器 + 只读回归用例）；#2 维持显式抛错契约（回归用例锚定）；首轮/第二轮已修（2026-10-02，`64f5eeb` + 3 修 1 钉） | [2026-10-02-pr45-system-clipboard-review.md](2026-10-02-pr45-system-clipboard-review.md) |
| 19 | 2026-10-02 | PR #46 AI 评审 1 项改进：`test_app_css.py` 的 `_default_css_violations` 只扫 `ast.Assign`，`DEFAULT_CSS: str = "inline"`（`ast.AnnAssign`）静默放行 | ✅ 已修（分支 commit `5fca69b`：全模块扫 Assign + AnnAssign + 负向演练；评审时点未推送故 PR 可见提交不含修复，推送后随 PR 闭环）；本次 ⏸ 登记不另修（2026-10-02 用户决策） | [2026-10-02-pr46-remove-inline-default-css-review.md](2026-10-02-pr46-remove-inline-default-css-review.md) |
| 20 | 2026-10-03 | PR #47 AI 评审 2 项改进：`_section_packages()` 列宽按规范名（键）计算、渲染却用展示名（值），展示名更长时 `[packages]` 列对齐错乱；两 spec 硬编码 core 依赖名，与"单一事实来源"目标张力 | ✅ 已修（2026-10-03：`2696aa1` 抽取 stdlib-only `yate/dist_meta.py` + `c9c8348` 列宽按 `.values()` + `736c637` spec 构建期派生，见该文档） | [2026-10-03-pr47-ai-review.md](2026-10-03-pr47-ai-review.md) |
| 21 | 2026-10-03 | PR #49 AI 评审 3 项改进：含 tab 行 inline diff 高亮偏移（渲染正确性，未复核）；超长行全量 `expand_char` 展开浪费（性能，未复核）；两处 `on_unmount` 缺 `@override`（一致性，已核实属实） | ✅ 已处置（2026-10-09：#2 bb278fd 超长行预截断；#1 复核已被字符索引映射重构消除；#3 复核为评审误判——基类无同名 on_mount/on_unmount，@override 非法，维持现状） | [2026-10-03-pr49-diff-tool-ai-review.md](2026-10-03-pr49-diff-tool-ai-review.md) |
| 22 | 2026-10-03 | 全量 python-code-review 评审 83 项（0 CRITICAL / 15 WARNING / 68 SUGGESTION，覆盖 yate/ tools/ tests/ pack/）：R-19（on_key 无条件吞键）与架构规则 R10 冲突依规则不修，其余 82 项全部修复并回填 | ✅ 已全修（2026-10-03，`90ad524`…`867acea` 十笔修复/用例提交；方案与处置表见 [python-code-review-fixes-plan.md](../documents/python-code-review-fixes-plan.md)，门禁实测 pyright 0 errors + pytest 全绿 + 覆盖率 91.26%） | [2026-10-03-python-code-review.md](2026-10-03-python-code-review.md) |
| 23 | 2026-10-03 | PR #52 AI 队友评审 3 项改进（无阻断，风险 low）：① `session.py` split 不变量用 `assert`（`-O` 下被剥离）；② `pack/_common.py` `_pkg_path` 与 `SpecInputs.pkg_path` 重复；③ `gitdata.py` `read_tags` 空格分隔无法容忍含空格 tag 名 | ✅ 已全修（2026-10-09：c88074f split 不变量 ValueError、c7503b7 _pkg_path 去重、577a26a read_tags NUL 分隔） | [2026-10-03-pr52-ai-review.md](2026-10-03-pr52-ai-review.md) |
| 24 | 2026-10-04 | syntax-langs 分支评审 + 计划实施核对（[PR !53](https://gitee.com/jermaine/yate/pulls/53#note_51442774_conversation_191380732) note 51442774；issue IKJLTB 内置语法高亮扩展，7 提交 / 51 文件）：W3 验收未执行（`tree-sitter-fsharp` 未装，fsharp 查询节点名全未实测）；`markdown.scm:17` 的 `@builtin` 未登记进 `DEFAULT_CAPTURE_MAP` 静默失效；文档 4 处承诺超出实现（batch `%VAR%` / 手册"两个扩展示例"实为 7 / README 把 Perl 算进 ts 覆盖 / `.gitignore` 后缀推导）；scss/less 被路由到 CSS grammar；缺 scm 捕获名与三份清单一致性两道静态守护 | ✅ 已修（2026-10-04，用户批准全部范围；G1–G8 + H1–H10 逐条处置见 [syntax-langs-review-fixes-plan.md](../documents/syntax-langs-review-fixes-plan.md)；W3 验收由新增 `tests/test_extension_examples.py` 补做；门禁 pyright 0 + 1747 passed + 22 架构 + 覆盖率 91.19%） | [2026-10-04-syntax-langs.md](2026-10-04-syntax-langs.md) |
| 25 | 2026-10-05 | Gitee PR !54 AI 队友评审**两轮**（[note 51443873](https://gitee.com/jermaine/yate/pulls/54#note_51443873_conversation_191386654) conversation 191386654 + [note 51445224](https://gitee.com/jermaine/yate/pulls/54#note_51445224_conversation_191392268) conversation 191392268；`enh/input-assist` 输入辅助）：第二轮 ⛔ 1 阻断（`vim.py::_shift_row` 多计数语义为"当前行 ×N 级"，与 vim 的"`3>` 向下 3 行各 1 级"不一致）+ 2 改进（`delete_backward` 绕过 `set_cursor`；G9 基准取均值）；第三轮 ⚠️ 0 阻断 + 2 改进（PR 混入无关 ai-specs 文档；`closes_block` 未接线） | ✅ 第二轮阻断与改进 1 已修（2026-10-05，采纳**对齐 vim 语义**路线：`3>` 改向下 3 行各 1 级、文件末尾截断，帮助文案 `Indent [count] lines` 由此转为正确；连带改 `delete_backward`、3 条 pin 旧语义的用例 + 中英手册 3 处措辞；门禁 pyright 0 + 22 架构 + 1788 passed + 覆盖率 91.27%）；第三轮改进 1 已由用户手动处置（`6937900` 删除三个 ai-specs 文档，不登记为待办）；⏸ 第二轮改进 2 按评审者自评仅作登记；👀 第三轮改进 2 登记 G9-3（`closes_block` 长期未接线，评审认可保留裁决）；VISUAL 模式 count 差异登记不修（评审范围外）。处置见 [input-assist-review-fixes-plan.md](../documents/input-assist-review-fixes-plan.md) §五 | [2026-10-05-pr54-input-assist-ai-review.md](2026-10-05-pr54-input-assist-ai-review.md) |
| 26 | 2026-10-03 | Gitee PR #51 AI 队友评审（[note 51435445](https://gitee.com/jermaine/yate/pulls/51#note_51435445_conversation_191349311) conversation 191349311；`fix/path-space-handling`，issue IKJK0B，含空格路径解析 `_split_paths` / `_strip_quotes`）：1 改进 —— `_saveas` / `_split` / `_vsplit` 的 `_strip_quotes` 调用缺前置 `.strip()` | ✅ 已修（2026-10-09，0882770：_split / _vsplit 补前置 .strip()，防御性一致性落地） | [2026-10-03-pr51-path-space-ai-review.md](2026-10-03-pr51-path-space-ai-review.md) |
| 27 | 2026-10-03 | wiki 翻译进度改动评审（PR !50，`feat/wiki-translate-progress`，`tools/pack/wiki.py` 预扫描 + rich Progress）：2 major + 3 minor 已修（`19f44f0`），1 NTH 未采纳 | ✅ 已修（2026-10-03，`19f44f0`；本条为 2026-10-05 全量清查轮补登记，此前索引漏记） | [2026-10-03-wiki-translate-progress.md](2026-10-03-wiki-translate-progress.md) |
| 28 | 2026-10-05 | **全量文档 review**（207 篇受控 Markdown，排除 rules/agents；机械体检 + 12 篇用户可见文档语义深审 + 147 篇计划状态取证）：命名违规 26→0、真实机器路径 51→0、失效链接 22→6 篇（仅剩真正失效目标）、`yate/docs` 双语始终成对；发现并修正 README 9 类、`yate/docs` 8 类、wikis 12 类语义偏离 | ✅ 已处置（2026-10-05，分支 `ref/doc-review-sweep`；未实施 2 篇 / 部分实施 4 篇 / 已被取代 7 篇已统一标注状态块并汇总至 [`.trae/documents/overview.md`](../documents/overview.md)；门禁 pyright 0 + 1818 tests 0 failures + 22 架构 + 覆盖率 91.27%。本条为文档治理轮，非代码缺陷） | [2026-10-05-doc-review-sweep.md](2026-10-05-doc-review-sweep.md) |
| 29 | 2026-10-05 | Gitee PR !56 AI 队友评审（[note 51450173](https://gitee.com/jermaine/yate/pulls/56#note_51450173_conversation_191412615) conversation 191412615；`enh/pack-wiki-parallel`，issue IKJPEK，风险自评 low）：4 改进 —— ① `store_manifest` 经 `_write_page_text` 固定用 `WIKI_PAGE_WRITE`，已定义的 `WIKI_MANIFEST_WRITE`（`WIKI-0105`）无任何引用；② `_read_source_bytes` 把通用 `OSError` 也报成 `WIKI_ZH_SOURCE_MISSING`，`WIKI_SOURCE_UNREADABLE`（`WIKI-0103`）未使用；③ `_emit_mode` / `_COLLECTED_FAILURES` 模块级全局在 `finally` 早清空，`run()` 不可重入；④ `needs_translation` 与 `_prepare_pages` 判定逻辑重复 | ✅ 已修（2026-10-06，`python-code-review` skill 审查轮落地为 R-03/R-04/R-05/R-06/R-10；证据与状态见评审记录，方案处置见 [pack-wiki-progress-refresh-plan.md](../documents/pack-wiki-progress-refresh-plan.md) §6.9/§6.11） | [2026-10-05-pr56-pack-wiki-parallel-ai-review.md](2026-10-05-pr56-pack-wiki-parallel-ai-review.md) |
| 30 | 2026-10-05 | Gitee PR !57 AI 队友评审（**两轮**：[note 51450178](https://gitee.com/jermaine/yate/pulls/57#note_51450178_conversation_191412657) conversation 191412657 + [note 51450575](https://gitee.com/jermaine/yate/pulls/57#note_51450575_conversation_191414938) conversation 191414938；`enh/smoke-test-scenarios` 冒烟扩充，场景 89 → 104）：第一轮 ⛔ 1 阻断（`screensaver.py` 两 app 共用 `rows`，第一个 app 的 SVG 快照成死存储，且因不变量只扫最后一个 app 而从未被覆盖）+ 2 改进（`guards.py` 主题候选数 `8` 与两处派生主题名硬编码；`workspace_nav.py` 循环上限 `12` 为魔法数字）；第二轮 ⚠️ 0 阻断 + 1 改进（`tests/test_smoke_cli.py` 无任何 fixture，与 `test_smoke_harness.py` 的全局状态隔离不对称） | ✅ 第一轮阻断与 2 改进已全修（2026-10-05，`c7099d0` 拆为两个单 app 场景 / `77475d8` 三处期望值改由 `theme.available()` 派生 / `6a95fd8` 上限改由 `MIN_FRACTION`+`RESIZE_STEP` 推导；评审建议的 `theme.names()` 不存在已替换；门禁 pyright 0 + 1875 passed / 8 skipped + 22 架构 + 冒烟 104/104（1252 checks，覆盖 45/45 与 66/66）+ `compare` 全 MATCH + 覆盖率 91.27%）；✅ 第二轮 M3 已修（2026-10-09，daf7183：test_smoke_cli 补 autouse restore_theme）（2026-10-05 用户指令只登记不修；核实为**潜在**风险非现症——唯一真跑场景 `keymap_toggle` 自复原键位、未传 `--seed` 故不改全局种子、主题由 harness 收尾复原；评审称两个 fixture 均 autouse 有误，`restore_theme` 是按需 fixture）。处置见 [smoke-review-fixes-plan.md](../documents/smoke-review-fixes-plan.md) | [2026-10-05-pr57-smoke-expansion-ai-review.md](2026-10-05-pr57-smoke-expansion-ai-review.md) |
| 31 | 2026-10-06 | **pack wiki 进度刷新 + Ctrl+C 治理的 skill 审查轮**（`fix/pack-wiki-progress-refresh`，issue IKJPEK 评论 `note_51450440` + 用户 Ctrl+C 堆栈报告；`python-code-review` skill 六维度 × 6 轮：主代理 4 轮 + 只读评审子代理 2 轮，变异测试与一次性探针取证）：累计 0 CRITICAL / 15 WARNING / 16 SUGGESTION；其中 R-01（总体行文案落后进度条一页，探针 `delta=1`）为本轮修复自身引入，第 3 轮查出 R-16（R-05 只修一半：晚到消息滞留丢失）与 R-17（用例恒真），第 4 轮补上**四轮皆遗漏**的结构性缺陷 R-21（collect 策略在 `try` 外安装 → setup 异常后静默报错，已加 AST 结构性守护）；第 5 轮复审上一会话**未提交**的 R-15 草稿，查出其本身站不住（4 red + 恒真断言 + 引用不存在的符号）并定位 R-28（取消信号是进程级全局且 AND 了 emit 策略 → 收尾窗口外的 worker 永远看不到信号，这才是退出延迟的成因）；`needs_translation` 判定重构经全组合核对**行为等价** | ✅ 代码收敛（第 4 轮 0 条新增 WARNING；第 5/6 轮修完 R-28/R-29/R-30/R-32，并新增端到端守护"stage 收尾 → worker 亲手 kill 自己的子进程"，变异 M1 变红；4 项接受为风险并附理由：R-09/R-10/R-13/R-31；M2/M3 预期不变红已如实记账）；⚠️ 遗留：真实 TTY 目验缺位、管道交接只算加固 | [2026-10-06-pack-wiki-progress-skill-review.md](2026-10-06-pack-wiki-progress-skill-review.md) |
| 32 | 2026-10-06 | PR !58 `enh/pack-bundle-layout` python-code-review（issue IKJPVB 打包瘦身 + 单目录扁平布局；`pack/_common.py` / 两个 spec / 新增 `tests/test_pack_spec.py`）：首轮 4 WARNING + 5 SUGGESTION，另在评审阶段发现并修掉 1 项构建期阻断（POSIX 上 `contents_directory="."` 使 exe 与 `yate/` 包数据目录同名、COLLECT 必失败） | ✅ 已闭环（共 6 轮：4 + 2 + 2 + 4 + 1 + 0 项发现，全部代码级已修；轮次记录与跟踪表见该文档；人工余留：R-04 在 issue 回执平台限定、R-12/R-13/R-15 为覆盖边界登记） | [2026-10-06-pack-bundle-layout-review.md](2026-10-06-pack-bundle-layout-review.md) |
| 33 | 2026-10-06 | Gitee PR !59 AI 队友评审（[note 51456136](https://gitee.com/jermaine/yate/pulls/59#note_51456136_conversation_191435254) conversation 191435254；`fix/pack-wiki-progress-refresh` 合并 master 后的评审，issue IKJPEK）：⛔ 1 阻断（`_run_translate` 轮询复用 `communicate()` 致输出丢失）+ 3 改进（`_terminate` 的 `wait()` 无超时兜底 / 入口排空漏 `highlight=False` / `feeder.join` 注释与行为不符） | ✅ 3 改进已修（2026-10-06，`6f036cd` + `23f536a`：`_terminate` 改为有界等待并把"kill 未生效"并入该页失败消息（worker 不直写终端）、入口排空补 `highlight=False` 并加 AST 守护、`feeder.join` 注释如实化；变异 M1/M2 均变红）；⛔ 阻断经实测判为**误报**（CPython 3.13.2 `communicate` 无短路分支；1 s 慢速子进程 × 200 KB 输出 × 4 次超时探针：输出完整），按"采纳其测试建议"新增慢速真实子进程钉桩用例；⚠️ 另登记 3 项存量限制（`shell=True` 杀不到孙进程等，见该文档 §五 O-1…O-3）；门禁 pyright 0 + 1950 passed / 9 skipped + 22 架构 + 覆盖率 91.25% | [2026-10-06-pr59-pack-wiki-refresh-ai-review.md](2026-10-06-pr59-pack-wiki-refresh-ai-review.md) |
| 34 | 2026-10-06 | Gitee PR !59 AI 队友评审**第二轮**（[note 51457690](https://gitee.com/jermaine/yate/pulls/59#note_51457690_conversation_191441088) conversation 191441088；同一分支 `fix/pack-wiki-progress-refresh`，issue IKJPEK，正文经 Gitee API 取回）：⚠️ 0 阻断 + 3 改进（`KeyboardInterrupt` 路径丢弃 `_terminate` 抗杀注记 / 两条 AST 结构性守护对重构敏感 / 两个测试文件 `import io` 与 `from io import StringIO` 并存），风险 low；评审未再提出第一轮的阻断，也未对第一轮三项修复提出异议 | ✅ 已修（2026-10-09：M3 cef2fdb io 导入统一；M2 cef2fdb AST 守护补重构同步告警；M1 d0e6cc6 中断路径注记省略 docstring 声明）；原登记（2026-10-06，按用户指令只登记不修）：M1 现象属实但两条建议修法分别与 `raise` 语义、R-05 队列语义冲突，安全落点为 docstring 声明；M2 "加注释" 部分已被现有 docstring 部分覆盖，"改行为测试" 与用例自身论证相左；M3 经全仓扫描确认**仅此两处并存**，Nit 级零行为影响） | [2026-10-06-pr59-round2-ai-review.md](2026-10-06-pr59-round2-ai-review.md) |
| 35 | 2026-10-07 | **仓库架构与结构全量评审**（master，用户指定五维：整体架构 / 结构清晰性 / 扩展性 / 合理性 / 规范性；3 只读探索子代理并行分区深审 + 主代理对全部 major 逐条独立复核）：总评 8.5/10 通过（0 Critical / 8 Major / 9 Minor / 3 Suggestion，编号 A1–A20）。Major：A1 五个子包 `__init__` re-export 与惰性规则两套做法并存；A2 keyproto 层级声明失真（import `yate.logs` + textual 私有 API）；A3 registries/session 层级 docstring 失真（L1 实依赖 keymaps.base）；A4 pyright strict 门禁无 CI 步骤；A5 `CHANGELOG.zh.md` 40+ 条 `[缺中文]`；A6 dev/ts 依赖组 26 行手工重复；A7 `test_app_textual.py` 5222 行巨型文件；A8 `:set` 选项双份硬编码。另含该文档 §六 flows/ 子包迁移建议（8 个流程模块收进 `yate/flows/`，改动面 16 处 import 已全量核查） | ✅ 已处置（2026-10-07，worktree 分支 `ref/repo-audit-fixes` 16 提交：A1–A11、A13–A18、A20 全部落地，A12/A19 登记不修；门禁 pyright 0 + 全量 0 failures + 覆盖率 91.42% + 冒烟正常；`--require-zh` 依用户决策不入 CI 门禁（`36728aa`）；方案与偏离记录见 [repo-audit-fixes-plan.md](../documents/repo-audit-fixes-plan.md) §十一。A3 的 session.py 半条经核实为评审误报、A13 原指向的 `55e1055` 实为 ConPTY 修复——两处校准见该文档补注） | [2026-10-07-repo-architecture-audit.md](2026-10-07-repo-architecture-audit.md) |
| 36 | 2026-10-07 | Gitee PR !61 AI 队友评审（[note 51464779](https://gitee.com/jermaine/yate/pulls/61#note_51464779_conversation_191468771) conversation 191468771；`ref/repo-audit-fixes` 审计修复分支全量 94 文件，正文经 Gitee API 取回）：⚠️ 0 阻断 + 1 改进（low）—— `SET_APPLY[spec.name]` 直接索引缺运行时兜底，新增 option 忘补 apply 时 `:set` 抛裸 `KeyError`（不变量仅靠测试守护）；正面认定表驱动 / 私有 API 网关 / 模块拆分 / 测试覆盖使可维护性整体提升 | ✅ 已修（2026-10-07，采纳方案二：分发改 `SET_APPLY.get()` + `log.error` + `internal error` warn 消息，新增 `test_set_dispatch_survives_a_missing_apply` 回归；未采纳 import 期断言——`assert` 被 `-O` 剥离（速览 #23 同类先例）且显式 fail-fast 会把测试可拦截的表不一致升级为启动失败；门禁 pyright 0 + 相关测试全绿） | [2026-10-07-pr61-audit-fixes-ai-review.md](2026-10-07-pr61-audit-fixes-ai-review.md) |
| 37 | 2026-10-07 | **冒烟存量失败**（issue IKJUWP 回调别名化分支审核的副产物；`set_options_matrix / keymap_warned`，自 `8b529d4` 表驱动 `:set` 起恒定失败）：断言钉死字符串 `"unknown keymap"`，而该提示语已改为选项表 `invalid_message`（`"keymap must be vsc or vim"`）；基线仍记 `ok: true`，纯对照不参与判定，长期掩盖了该失败 | ✅ 已修（2026-10-07，分支 `ref/callable-aliases`：断言改为从 `SET_OPTION_INDEX["keymap"].invalid_message` 取文案、跟随选项表，产品行为不动；门禁 pyright 0 + 冒烟全量 **102/102 scenarios、1236/1236 checks**（修复前 101/102）+ 全量 pytest 绿；见 [callable-aliases-plan.md](../documents/callable-aliases-plan.md) §十） | [2026-10-07-smoke-set-options-matrix.md](2026-10-07-smoke-set-options-matrix.md) |
| 38 | 2026-10-07 | Gitee PR !62 AI 队友评审（[note 51465923](https://gitee.com/jermaine/yate/pulls/62#note_51465923_conversation_191474743) conversation 191474743；`ref/callable-aliases` 回调别名化全量 6 提交，issue IKJUWP，风险自评 low，正文经 Gitee API 取回）：⚠️ 0 阻断 + 2 改进（均可维护性，**均经核实成立**）——M1 守护用例对 `ast.Assign` 值的字符串子串匹配会误报模块级字符串常量；M2 未覆盖元组解包别名 `X, Y = Callable[...], Callable[...]`（`ast.Tuple` 直接落 `return False`）；正面认定纯注解重构不改运行时行为、PEP 695 统一了回调类型写法、AST 扫描增强防回归 | ✅ 2 改进已修（2026-10-07：M1 把字符串启发式限定在注解分支（延迟注解下只有注解可能是带引号前向引用），`Assign` 分支排除字符串常量；M2 在 `_is_callable_annotation` 增加 `ast.Tuple` / `ast.List` 元素递归而非登记豁免；负向演练 7 类违规全拦 + 4 类放行零误伤；门禁 pyright 0 + 1996 passed / 9 skipped + 25 架构 + 覆盖率 91.44% + 冒烟 102/102） | [2026-10-07-pr62-alias-types-ai-review.md](2026-10-07-pr62-alias-types-ai-review.md) |
| 39 | 2026-10-08 | Gitee PR !64 AI 队友评审（[note 51468217](https://gitee.com/jermaine/yate/pulls/64#note_51468217_conversation_191486229) conversation 191486229；`enh/test-perf` 测试性能优化三提交，issue IKJVL6，正文经 Gitee API 取回）：⛔ 1 阻断（`run_shell` 超时兜底的第二次 `communicate()` 无 timeout，`_kill_tree` 未杀净管道持有者时无限阻塞）+ 2 改进（`test_manual_command_selects_language` 固定 `return_value` 丢语言路由守卫；1500 级链 walk 用例全局 patch `Path.stat/read_text` 侵入面过大） | ✅ 已全修（2026-10-08，`6578714` 两段排水均有界 + 降级 `proc.kill()` + `log.error` 取证 + 钉桩用例（负向演练变红）；`c733fcb` 语言路由改 `side_effect` 捕获断言、seam 收窄到 `Workspace._dir_ignores`；门禁 pyright 0 + 1998 passed / 9 skipped + 25 架构 + 覆盖率 91.35%；fix 性能经 A/B 实测零回退） | [2026-10-08-pr64-test-perf-ai-review.md](2026-10-08-pr64-test-perf-ai-review.md) |
| 40 | 2026-10-08 | Gitee PR !64 AI 队友评审**第二轮**（[note 51468439](https://gitee.com/jermaine/yate/pulls/64#note_51468439_conversation_191486965) conversation 191486965；同分支 `enh/test-perf`，issue IKJVL6，正文经 Gitee API 取回）：⚠️ 0 阻断 + 3 改进（均可维护性，风险 low）——M1 排水 timeout 魔法数字 `5.0` 抽常量；M2 `test_shell.py` 的 `0x1000` 命名；M3 `test_app_manual.py` 的 `pause(0.15)` 与 `_SEARCH_DEBOUNCE_S` 耦合。评审未再提第一轮阻断，也未对两项修复提出异议 | ✅ 已修（2026-10-09：M1 a2b4f16 _DRAIN_TIMEOUT_S 常量；M2 d9d8422 0x1000 常量命名；M3 d9d8422 防抖暂停由常量推导）；原登记（2026-10-08，按用户指令只登记不修）：M1 经全文件 grep 实测字面量 2 处（评审称三次，校准）；M2 属实孤例；M3 实际 5 处且 0.15 > 0.12 余量当前成立，属可选加固非现症） | [2026-10-08-pr64-test-perf-ai-review.md](2026-10-08-pr64-test-perf-ai-review.md) §五 |
| 41 | 2026-10-12 | perf 分支 pre-review 2 项 MINOR：M1 `cells._WIDTH_CACHE` 无上界模块字典（信息级——纯函数记忆化、实际有界于会话字符集，已文档化）；M2 `palette.refilter` 命中分支 elif→early-continue 读感变化（行为等价，parity 测试锁定） | ✅ 已修（2026-10-12，`534b53d` M1 改 `lru_cache(4096)`——探针三候选实测 C 实现比手写字典更快（72 vs 76 ns/char）且有界；`899407e` M2 恢复 elif 平铺链；门禁 pyright 0 + 全量绿 + 真实模块探针零回退；见 [perf-review-fixes-plan.md](../documents/perf-review-fixes-plan.md) §五） | [2026-10-12-perf-profiling.md](2026-10-12-perf-profiling.md) |
| 42 | 2026-10-17 | 分支 `enh/full-repo-audit` 四技能联合审核（TRAE-code-review / TRAE-security-review / python-code-review / pr-review 依次评审同一 diff 后去重）：净发现 1 MAJOR（`keys.py::key_name` 解码 kitty CSI-u 修饰位未减基偏移，round-trip 错标 `<ctrl-1>` 为 `<shift-ctrl-1>`，`vsc.py:113` 默认绑定可达）+ 1 MINOR（修复计划文档「旧实现得 4」表述失准）；安全审计 clean；四道门禁全绿（pyright 0/0/0 + 架构 32 + 全量 2485 passed/9 skipped + 覆盖率 91% exit 0）。实施期验收追加发现 FS-3 MAJOR（冒烟替换场景未同步 `ad237e5` per-match confirm loop 契约，master 既有，A/B + master 复跑实证） | ✅ 已修（2026-10-17，`0f54f17` FS-1 解码减基偏移 + 无修饰早退 + 8 组合用例；`4fcb8df` FS-3 场景补 `replace_confirm` 锚点 + `a` 兜底；FS-2 勘误段随 docs 提交；收尾门禁 pyright 0 + 全量 2485p/9s + 架构 32 + 覆盖率 91.97% + 冒烟 107/107、1304/1304 全 exit 0；见 [full-repo-audit-four-review-fixes-plan.md](../documents/full-repo-audit-four-review-fixes-plan.md) §六） | [2026-10-17-four-skill-review.md](2026-10-17-four-skill-review.md) |
| 43 | 2026-10-17 | 任务第 6 步 pr-review **复审**（范围 = 累计 diff `master...HEAD` 含修复三提交）：增量六维逐项核对零新发现；核销 checks 计数守恒疑点（`saved_matches_disk` 条件不变量，harness.py:391-399）；五道门禁全绿（pyright 0/0/0 + 2485p/9s + 架构 32 + 覆盖率 91.97% + 冒烟 107/107，全 exit 0） | ✅ **APPROVE，零遗留 issue**——迭代闭环（结论见 [2026-10-17-four-skill-review.md](2026-10-17-four-skill-review.md) §六） | [2026-10-17-four-skill-review.md](2026-10-17-four-skill-review.md) |
| 44 | 2026-10-17 | 找茬优化报告（分支 `enh/full-repo-audit` @ `cd2ca00` 全仓找茬；**0 缺陷，5 条建议级**）：① `current_screen` 查询链 `Screen[Any]` 可精化为 `Screen[object]`（上游 `App.screen` 即该类型）；② `handle_key` nul_keys 嵌套 if 可合并（评审自评现状更易读）；③ `on_unmount` 三段 teardown try/except 可提取辅助（评审自评现状可接受；且首段为同步调用，报告示意代码会把同步调用交给 await）；④ `cli.main` ~220 行可拆 `--diff` 校验与扩展管理辅助；⑤ `_set_theme` 适配闭包（评审自评无需修改） | ✅ 已处置（2026-10-17：① `7834da3` 查询链 `Screen[Any]`→`Screen[object]`（与上游 `App.screen` 同型，editor.py 的 `Any` 归零）+ ④ `d8d0248` cli.main 拆 `_validate_diff_args` / `_manage_extensions`；②③⑤ 评审自评维持现状（③ 报告示意代码会把同步调用交给 await，勘误见方案 §二）；门禁 pyright 0 + 全量 0 failures + 架构 32 + 覆盖率 91.95% + 冒烟 107/107·1304/1304 全 exit 0；pr-review 复审 **APPROVE 零 issue**（0 BLOCKER / 0 MAJOR / 0 MINOR），见 [full-repo-audit-optimization-fixes-plan.md](../documents/full-repo-audit-optimization-fixes-plan.md) §八） | [2026-10-17-full-repo-audit.md](2026-10-17-full-repo-audit.md) |
| 45 | 2026-10-20 | **全仓库 TRAE-code-review 审核**（`enh/full-repo-trae-review` @ master `d8c1dee`；5 只读分区子代理 + 2 交叉验证子代理，20 条候选 2/2 确认；覆盖 `yate/` 144 + `tools/` 60 个 `.py`） | ⚠️ 不通过（3 BLOCKER 正常使用即触发） | 3 BLOCKER / 9 MAJOR / 27 MINOR | ✅ 已修（W-A `148fa4a` / W-B `29a79d2` / W-C `b32bd5d` / W-D `41ae9fc` / W-E 收口；39 条已修 + m-21 登记不修 + m-28 追加已修） | [2026-10-20-full-repo-trae-code-review.md](2026-10-20-full-repo-trae-code-review.md) |
| 46 | 2026-10-22 | **全仓全局代码评审**（master `f7adf9d`；5 个 `code-review-expert` 代理分域（4 主域 + 1 补审盲区），双 skill 框架 + 强制自我批判；覆盖 `yate/` 约 140 + `tools/` 约 70 个 `.py`） | ✅ 已修（2026-10-22 修复轮 `fix/global-review-fixes` 18 WARNING / 20 SUGGESTION 全部落地，总纲 [overview.md](../documents/global-review-fixes-plans/overview.md) §六/§八；2026-11-30 review-closure sweep 逐条回读当前 master 复核 38/38 成立，证据表见 [global-review-closure-spec.md](../documents/global-review-closure-spec.md) §2.1） | [2026-10-22-global-review.md](2026-10-22-global-review.md) |
| 47 | 2026-10-26 | 全仓库性能审计 21 条（9 major / 12 minor，P1–P21：每击键 O(文档) 工作与无节流全应用刷新链两类） | ✅ 已修（2026-10-26，PR !104 `cdb4e0b` 并入 master：四波修复 + code-review-expert 0 blocker / 2 major / 5 minor 迭代销账；门禁 pyright 0 + 3093 passed/9 skipped + 架构 37 + 覆盖率 92.03% + 冒烟 117/117；方案见 [perf-audit-fixes-plans/overview.md](../documents/perf-audit-fixes-plans/overview.md)） | [2026-10-26-perf-audit.md](2026-10-26-perf-audit.md) |
| 48 | 2026-10-29 | arch-sec-audit wave-3 修复评审（主题信任门控 / yxp 符号链接端到端 / yate_home 单源）：初版 1 major（yxp 父目录符号链接写穿）+ 8 minor，三轮迭代后 major 归零 | ✅ 已修（F1/F2/F3/F8、N1–N5、M1/M2 全部销账；F4–F7 与 uninstall OSError 存量、yxp.py:398-399 既有缺口登记待办；yxp.py 830 行登记尺寸豁免；门禁 pyright 0 + 架构 37 + 覆盖率 92.22% + 冒烟 117/117·1407 checks） | [2026-10-29-arch-sec-audit.md](2026-10-29-arch-sec-audit.md) |
| 49 | 2026-10-29 | arch-sec-audit 分支合并前 pr-review（35 文件 +1367−64）2 MAJOR：`:help` 手册未同步主题信任门控（计划范围漏项）；yxp manifest 大小写变体成员在大小写不敏感文件系统互相覆盖，record↔disk 不变量破坏（探针实证） | ✅ 已修（2 MAJOR + 2 MINOR 当轮修：`eebc5f8` 手册双语同步 / `181f179` casefold 去重 + 回滚跳过用例 / `6f58ee2` 主题路径 resolved 统一；空目录噪声提示、F6 新证据、logs mkdir mode 窗口、cli.py:413 排版登记；收尾门禁 pyright 0 + 3173 passed/10 skipped + 架构 37 + 覆盖率 92.22% + 冒烟 117/117，全 exit 0） | [2026-10-29-pr-review-enh-arch-sec-audit.md](2026-10-29-pr-review-enh-arch-sec-audit.md) |
| 50 | 2026-10-31 | **全仓库多维度评审**（multi-dim-review 13 维度；master `0ae1a64`；5 只读分区审查员两波 fan-out + 主代理逐条复核 + 主代理亲跑六道门禁）。唯一红灯为 lua lint 抓出 worktree 陈旧 CRLF 落盘态（`.gitattributes` eol=lf 于 `99f8158` 加入而检出早于它，clean-filter 判 clean 掩盖陈旧；linter 守卫行为正确），就地规范 10 个 `.lua` 为 LF 后全绿；CI 该用例因 lupa 缺装 skip 使守卫在 Linux 腿失效，登记为可立项建议 | ✅ 已修（3 MINOR 全修：pty 四处静默 pass 改一次性 debug 可观测 + exactly-once 单测 `05ec31f`；test_app_find.py:1151 冻结窗口 + 显式 flush 替代真实睡眠 `0dded3a`；豁免行数登记同步 1239/841/841 `c41a9e4`；修复方案与记录互链 `.trae/documents/multi-dim-review-fixes-plan.md`；收尾门禁 pyright 0 + 全量 exit 0 + 架构 37 + 冒烟 117/117，全 exit 0） | [2026-10-31-multi-dim-review.md](2026-10-31-multi-dim-review.md) |
| 51 | 2026-10-31 | `feat/file-manager` 合并前评审（IKRZ41，`630b7e6..HEAD` 10 提交 / 36 文件 +4538−64）：1 blocker + 4 major + 6 minor。blocker = 全屏启动形态 `FileManagerScreen.on_mount` 在 compose 子节点未挂载时 `query_one` 抛 `NoMatches`（`-n auto` 带覆盖率 3 次运行 2 次失败、`-n 1` 6/6 通过，属负载触发的产品竞态）；major = 盘符虚拟层不可进入（Q4 裁决未落地）/ 屏幕内 rename·delete 不做 `session.retarget`·`close_under`（与 `explorer.py:518,535` 不一致）/ 每击键全量 stat+scandir+重建列表 / paste 段零用例 | ⏸ 已失效（2026-11-30 review-closure sweep 登记：`feat/file-manager` 分支本地与远端均已删除、从未合入 master，缺陷代码不在仓库；功能另案重启时按本评审单重新过审。原状：门禁 pyright 0 + 全量 exit 0 + 架构 37 + 覆盖率 92.45% + 冒烟 120/120·1446 checks；blocker 已实测复现并附修法） | [2026-10-31-file-manager.md](2026-10-31-file-manager.md) |
| 52 | 2026-11-01 | `:cd` 命令单笔评审（`feat/file-manager` @ `aeedd05`，6 文件 +343）：1 major = `:cd` 未走 `_strip_quotes`，`:cd "C:\Program Files"` 被判「不是目录」（`:e` / `:saveas` / `:split` 等 6 处同类调用点均剥引号）；7 minor = 补全含文件候选 / `is_dir` 探测三份副本 / 新增 `OSError` 分支零覆盖 / 无根时打印 `None` / 盘符形态与分隔符不归一 / 死 monkeypatch / 方案文档两处与实现不符 | ⏸ 已失效（2026-11-30 review-closure sweep 登记：同 #51，分支已删除未合入，功能另案。原状：门禁六项 pyright 0 + 全量 exit 0 + 架构 37 + 覆盖率 92.69% + 冒烟 121/121·1463 checks，全 exit 0） | [2026-10-31-file-manager.md](2026-10-31-file-manager.md)（末章 `## :cd command`） |
| 53 | 2026-11-01 | **`feat/file-manager` 合并前 PR 级预评审**（`630b7e6..HEAD` 23 提交 / 52 文件 +6549−198；分支级一致性 + 跨提交回归 + CHANGELOG/双语指南一致性 + 合并冲突面）：⛔ 1 blocker = `Workspace.copy_entry` 无自嵌套守卫，`y`→`l`→`l`→`p` 把目录粘进自身子树 → 500 层嵌套 + `RecursionError`（不属 `OSError`）→ 应用以 rc 1 退出且残留 489 条垃圾路径（探针 + pilot 双证）；1 major = POSIX 文件系统根 `h` / `--file-manager /` 进入空盘符层且 `h`/`l`/`j`/`r` 全部无效（pilot 实证，CI Linux 腿可达）；11 minor = `:cd` 目录过滤字面量写成双引号 / 该修复的回归用例空转（文件在候选求值后才创建）/ Q4 改造残留死分支与死假设用例 / 双语指南把盘符层写在左栏 / 预览文本装配两处逐字重复 / `--file-manager` 非目录静默空屏且与 `--diff`·`--hex` 未互斥 / 手册缺 `:file-manager` 与 `Alt+Shift+F` / `alt+shift+f` 绕过 action 注册 / `is_mounted` 守卫为空操作 / nav 重映射零用例 / 目录预览每次光标移动全量 `list_dir` | ⏸ 已失效（2026-11-30 review-closure sweep 登记：同 #51，分支已删除未合入，功能另案。原状：⛔ 未通过；五项门禁全绿：pyright 0 + 3304 passed/10 skipped + 架构 37 + 覆盖率 92.71% + 冒烟 121/121·1463 checks，全 exit 0；blocker 与 major 均非门禁可拦截类） | [2026-11-01-pr-review-feat-file-manager.md](2026-11-01-pr-review-feat-file-manager.md) |
| 54 | 2026-11-02 | filemgr-wrapup 闭环评审（issue IKS4CT，`4a4f900..HEAD` 9 提交；分支 `ref/filemgr-wrapup`）：第一轮 python-code-review = MINOR ISSUES（3 WARNING：R15 守卫扫描面被包迁移击穿 / coarse-mtime 同刻度残余窗口 / docstring 修正游离未提交 + 3 SUGGESTION）；第二轮 pr-review = **APPROVE**（1 MINOR：豁免行数登记落后）。全部当轮修复 | ✅ 已修（W1 glob→rglob 恢复递归扫描面 + 规则文档同步 `7bdad83`/`a7bf55c`；W2/S1/S2 docstring 边界登记；S3 测试注释归因修正；行数 963 同步；门禁 pyright 0 + 全量 exit 0 + 架构 37 + 覆盖率 92.81% + 冒烟 121/121·1463 checks + filemanager 基线 MATCH；方案与执行记录 [filemgr-wrapup-plans/](../documents/filemgr-wrapup-plans/overview.md)） | [2026-11-02-filemgr-wrapup.md](2026-11-02-filemgr-wrapup.md) |
| 55 | 2026-11-02 | `feat/readme-screenshots` 分支评审（`2e311e8..afcaf5f` 5 提交：tools/screenshots 无头截图工具 / 25 SVG + 画廊 / 双语 README 链接）：1 major = 画廊按「本次成功子集」渲染，`--only` 部分再生把 `screenshots/README.md` 缩水（且 wave-2 提交的画廊已被旧代码的确定性抽查覆写成 1 节，提交前未复检） | ✅ 已修（画廊改全量注册表 × SVG 存在性过滤 `afcaf5f`，部分再生字节一致实测 SHA256 相等，回归用例 `test_partial_regen_preserves_full_gallery` 在位；门禁五项全绿：pyright 0 + 全量 exit 0 + 架构 37 + 覆盖率 92.81% + 冒烟 121/121·1463 checks；评审子代理零产出，主代理按剧本兜底） | [2026-11-02-readme-screenshots.md](2026-11-02-readme-screenshots.md) |
| 56 | 2026-11-03 | `feat/readme-screenshots` 合并前 pr-review（17 提交 / 41 文件 +7230−2，含用户反馈修复轮：XML 转义 / WOFF2 图标字体嵌入 / pytest 报告帧移除；两次 master 合并适配 `editor_components` 与 `file_manager_dir` 重命名）：0 blocker / 0 major / 3 minor（panes `-n auto` 负载 flake 属上游 `dbe28c7` 存量，`-n 1` 26/26 + 全量复跑双证；which-key 控制字符渲染为已登记另案；SVG 产物 2037 KB 为画廊刚需体量基线） | ✅ **APPROVE**（3 MINOR 同轮全闭环：键名 C0 泄漏根因修复 / panes 等待加固 / 体量基线维持；修复后门禁五项全绿：pyright 0 + 全量 exit 0 + 架构 37 + 覆盖率 92.82% + 冒烟 121/121·1463 checks，全 exit 0） | [2026-11-03-pr-review-feat-readme-screenshots.md](2026-11-03-pr-review-feat-readme-screenshots.md) |
| 57 | 2026-11-05 | **全仓库多维度评审第二轮**（multi-dim-review 13 维度；master `75bccfa`，距上轮基线 174 提交 / 366 文件 +32492−4469；5 只读审查员两波 fan-out + 主代理机械取证与逐条回读复核 + 主代理亲跑六道硬门禁）：0 BLOCKER / **2 MAJOR**（`Workspace.is_text_file` 把非法 UTF-8 但无 NUL 的二进制判为文本，PNG 等文件可被当文本打开；`terminal.shutdown` 静默吞 `wait_closed` 异常）/ 13 MINOR（5 处 noqa 形式缺失、pty 六处内层静默 pass、3 处跨层失败无 tracing、5 处有标准低复杂度替代的朴素算法、缓存共享列表、新建文档本机路径、规则文本行数/目录登记漂移）；D3/D5/D8/D9/D11/D13 判 clean，Suspects 与既往登记项复核清单见记录 | ✅ 已修（F1–F10 全部闭环，2 MAJOR 归零；收尾复核 4 MINOR 亦全闭环；修复方案与记录互链；六道门禁 pyright 0 / 全量 pytest 0 / 架构 37 / 覆盖率 >75 阈值 / 冒烟 121/121·1463 / changelog 0，全 exit 0；覆盖率门禁首次触发本机 safe-delete 钩子，分轮次复跑后归零） | [2026-11-05-multi-dim-review-r2.md](2026-11-05-multi-dim-review-r2.md) |
| 58 | 2026-11-06 | **`enh/multi-dim-review-r2` 合并前 pr-review**（master `75bccfa` → `b80505a`，6 提交 / 20 文件 +735−56，无分叉无冲突面；3 只读审查员并行覆盖六维度 + 主代理逐条回读复核 + 六道硬门禁亲跑）：0 BLOCKER / **1 MAJOR**（本地 pyright 命令 `-m pyright yate/ tests/ tools/` 漏 `pack/`，与 `task-orchestration.md` §二.7 及 `pyproject.toml` `include` 不一致；CI bare pyright 受 include 管辖未漏扫，按四路径补跑 `0 errors`）/ 12 MINOR（尾随空格、loader docstring 失真、方案双写描述不实、`is_text_file` 短文件 `final=False` 放行截断尾、bisect 用例「覆盖空集」措辞不实、teardown 日志无堆栈、report 4 层嵌套、纯文档提交豁免未标注、提交顺序偏离与中间态互链断链、豁免账本计数 3→5、覆盖率阈值口径误引、`.trae/...` 行内路径） | ✅ **APPROVE**（MAJOR 按 §二.7 四路径补跑 + 主计划/上一轮记录口径订正；9 MINOR 当轮销账、3 条按理由登记 Deferred；修复后门禁 pyright 4 路径 0 / 全量 pytest 0 / 架构 37 / 覆盖率 92.82%（3395 passed·10 skipped）/ 冒烟 121/121·1463 / changelog 0，全 exit 0） | [2026-11-06-pr-review-enh-multi-dim-review-r2.md](2026-11-06-pr-review-enh-multi-dim-review-r2.md) |
| 62 | 2026-11-07 | IKTBXC 命名自查修复分支 `ref/naming-hygiene` 首轮评审（范围 `3e92532..f3299a1` / 3 笔独立实现提交 / 44 文件 +1139−65）：0 BLOCKER / 1 MAJOR（7 个一次性临时脚本未清理）/ 3 MINOR（提交 body 空、R4 名单分歧未说明、§三.6 措辞不齐）；评审阶段 smoke `stress_rapid_toggles` 时序 flake 按 §二.7 串行复核并修用例 | ✅ 已修（MAJOR 删脚本 + 3 MINOR 当轮处置 + flake 收敛断言；收尾六道门禁全绿，见 [naming-refactor-review-fixes-plan.md](../documents/naming-refactor-review-fixes-plan.md)） | [2026-11-07-iktbxc-naming-refactor.md](2026-11-07-iktbxc-naming-refactor.md) |
| 63 | 2026-11-07 | `ref/naming-hygiene` 合并前 PR 级预评审（master `d53d238` 领先 47 提交；起始范围 `3e92532..38a918b` / 48 文件 +1641−65；3 只读审查员并行 + 主代理逐条回读复核 + 六道硬门禁亲跑）：基线 A APPROVE / B BLOCKED / C REQUEST_CHANGES，主代理裁定 **0 BLOCKER / 3 MAJOR**（评审索引 #59 与 master #59–#61 撞号且真冲突、新增文档 3 处盘符路径、首轮评审记录范围/结论失真）/ 9 MINOR（改名后 import 字母序回归 5 处、stress 收敛谓词 3 项、探针残留、EOF 空行、子计划断链、分支规范与文档词根漂移） | ✅ **APPROVE**（3 MAJOR 全闭环：索引重排 #62/#63 + `git merge-tree` 冲突标记归零、路径脱敏、记录事实订正；MINOR 修 6 登记 3；六道门禁全 exit 0：pyright 0 / 全量 pytest 0 / 架构 37 / 覆盖率 92.88%（3395 passed·10 skipped）/ 冒烟 121/121·1463 checks / changelog 0） | [2026-11-07-pr-review-naming-hygiene.md](2026-11-07-pr-review-naming-hygiene.md) |
| 64 | 2026-11-08 | **IKTF4Y 扩展执行边界与信任模型加固分支首轮评审**（`feature/enh-extension-trust-hardening`，范围 `af81d11..HEAD` / 6 提交 / 8 项发现 S-01..S-08，wave-1..3 已闭环；`code-review-expert` 1 名 + 主代理机械取证与逐条回读复核）：**1 BLOCKER** = Lua `yate.shell_argv({...})` 首调 `TypeError`（`list(_LuaTable)` 取到整数键 `[1,2]` 而非字符串值，6 处文档宣称 Lua 可调却只有文本比对守卫）；**1 MAJOR** = 符号链接 trust store 读侧拒绝而写侧仍追加并返回 `True`（`:trust` 谎报成功、后续启动静默拒绝）；4 MINOR = `DataExtensionBridge` docstring 漂移 / `ShellResult \| None` 返回类型过宽 / `ShellResult.command` 标签对含空格参数有歧义 / 提交数记载不实 | ✅ 已修（BLOCKER `24f3ba4` 在 L3 边界新增 `_argv_values` 读 `values()` + 收紧返回类型 + lupa 真往返用例；MAJOR `f526733` 写侧对称拒绝并补零副作用用例、同步 docstring 与 4 份双语文档；MINOR 修 2 / 勘误 1 / 按理由登记 1；主代理复跑 pyright 0 / 合并回归 297 passed·1 skipped / mdlint 归一化差异 0；复审 #65 两路 APPROVE 判定 blocker/major 归零，终轮六道全量门禁全绿：pyright 0 / 3469 passed·10 skipped / 架构 37 / 覆盖率 92.96% / 冒烟 121/121·1464 / changelog 0 / diffcheck 0） | [2026-11-08-extension-trust-hardening.md](2026-11-08-extension-trust-hardening.md) |
| 65 | 2026-11-08 | **IKTF4Y 迭代后复审**（`feature/enh-extension-trust-hardening`，范围 `aa72147..HEAD` / 3 提交；首轮复审零产出后按 §五.4 变更配置重试为两路并行 `code-review-expert`，任务粒度拆为 F1 Lua 边界 / F2 trust 对称性）：两路均 **APPROVE：0 BLOCKER / 0 MAJOR**，首轮 blocker #1 与 major #2 判定归零（真实 lupa 往返返回 `ShellResult`、写侧符号链接 store 零副作用且与读侧对称）；共 5 MINOR = `_argv_values` 会把 `dict` 按 values 读取（调用方违约、登记）/ 负向用例只锁 `Exception`（当轮收紧为 `TypeError`）/ 同模块两种 Lua 表读取惯例（可维护性、登记）/ `:trust` 失败提示固定归因 cwd（当轮改为覆盖 trust store 并补用例）/ 中文指南「同一信任级别」断行（当轮重排） | ✅ **APPROVE**（3 MINOR 当轮修复 `aa112a0`、2 MINOR 按理由登记；minor 修复后重跑六道全量门禁全绿：pyright 0 / 3479 collected（3469 passed·10 skipped）/ 架构 37 / 覆盖率 92.96% / 冒烟 121/121·1464 / changelog 0 / diffcheck 0；工作树干净、未推送） | [2026-11-08-extension-trust-hardening-r2-lua.md](2026-11-08-extension-trust-hardening-r2-lua.md)、[2026-11-08-extension-trust-hardening-r2-trust.md](2026-11-08-extension-trust-hardening-r2-trust.md) |
| 66 | 2026-11-08 | **IKTF4Y 分支命名纪律偏差 — 主代理自我批判与核对记录**（用户两次反馈触发；非独立评审，自审局限已声明）：**MAJOR（流程 / 纪律类）**。事实链 = 【领会】以旧斜杠格式 `enh/extension-trust-hardening` 建分支（违反 `task-orchestration.md` §二.1 的 `feature/<fix\|feat\|enh\|ref>-<task>`）→ 收尾才 `git branch -m`（`e27c007`）且只跑 diffcheck、未复跑门禁未登记偏离 → 首轮汇报把事后补救写成合规交付项 → 用户第 ① 次反馈后 `2df81aa` 对齐交叉引用但归因失衡、且把纪律项抛回用户确认（违反「所有问题无须过问」）→ 本轮取证发现纠正动作自身在主计划 §九 引入 2 处本机绝对路径（违反 `doc-conventions.md` §五）。**主责在主代理**：D1 规则冲突裁决失误（信息齐备却采信指针而非自称唯一权威的 §二.1 正文）/ D2 起点校验缺失（违规贯穿 13 笔提交）/ D3 偏离登记滞后 / D4 汇报与交互失当；核心错误是以「最终状态合规」偷换「过程合规」，交叉引用过时只是诱因不是免责理由。产品侧 0 blocker / 0 major，#64 / #65 APPROVE 与门禁数值不变 | ✅ 已闭环（自审记录 + 独立修复方案双向互链；主计划 §九 归因订正为「主代理主责」并脱敏 2 处路径；#66 结论回填主计划 §六/§九、总纲 §六、修复方案 §十、本索引与机器记忆；纯文档变更按 `misc-rules.md` §三 豁免测试门禁，第三轮六道门禁结果继续有效；分支/worktree/parent/类型前缀逐条核对合规，未推送未合并） | [2026-11-08-branch-naming-discipline.md](2026-11-08-branch-naming-discipline.md)，方案见 [branch-naming-discipline-review-plan.md](../documents/branch-naming-discipline-review-plan.md) |
| 73 | 2026-11-10 | IKU55P which-key 自动触发开关分支首轮 `code-review-expert` 评审（`feature/enh-which-key-auto-trigger`，范围 `master..HEAD` / 基线 `18e96d2a` / 首轮时点 7 笔提交）：**REQUEST_CHANGES**，0 BLOCKER / **1 MAJOR**（M-1 计划文档回填区与偏离记录为空，流程硬性要求）+ 3 MINOR（双语分支计数失准 / `EnabledPredicate` 注释语义错误 / 两条 `>=` 恒真断言）；行为核对全 PASS（四行矩阵、钉住态、`ctrl+w` 链、`:set` 即时生效、非 bool rc、vsc、总开关优先），六道门禁全绿：pyright 0 / 全量 pytest 0 / 架构 38 / 覆盖率 93.03%（TOTAL 19838 1091 6326 582 93%）/ 冒烟 124/124·1511 checks / changelog 0 | ✅ 已闭环（M-1 由修复波 F1 回填、3 MINOR 由 F2 修复；第二轮复审 #74 APPROVE 确认 blocker/major 归零） | [2026-11-10-which-key-auto-trigger-code-review.md](2026-11-10-which-key-auto-trigger-code-review.md)，方案见 [which-key-auto-trigger-review-fixes-plan.md](../documents/which-key-auto-trigger-review-fixes-plan.md) |
| 74 | 2026-11-10 | **IKU55P 迭代后第二轮复审**（`feature/enh-which-key-auto-trigger`，范围 `master..HEAD` / 复审时点 10 笔提交；分支终态 13 笔，见主计划 §12.3；1 名 `code-review-expert` + 强制自我批判）：**APPROVE：0 BLOCKER / 0 MAJOR / 2 MINOR**。七项强制核验逐条 PASS（M-1 回填 / 3 MINOR 闭环 / 负向演练把 master-off `toggle()` 改为错误清面板后 3 用例判红 / 四行矩阵零回归 / 双语配对 / CHANGELOG 未手改 / 未推送）；七道验证命令全 exit 0：pyright 0 / 全量 pytest 0 / 架构 38 / 覆盖率 93.07%（3610 passed·10 skipped）/ 冒烟 124/124·1511 / changelog 0 / diffcheck 0。2 MINOR = 双语导语重复段（F2 引入）/ 残留 `panel.clears > clears_before` 弱断言 | ✅ **APPROVE**（2 MINOR 由主代理当轮修复：删除 en/zh 前置重复段 + 收紧等值断言；修复后主代理亲跑六道全量门禁全绿：pyright 0 / 3610 passed·10 skipped / 架构 38 / 覆盖率 92.96%（TOTAL 19838 1103 6326 580 93%）/ 冒烟 124/124·1511 / changelog 0 / diffcheck 双 0；工作树干净、未推送、未合并） | [2026-11-10-which-key-auto-trigger-iteration-verification.md](2026-11-10-which-key-auto-trigger-iteration-verification.md) |
| 75 | 2026-11-11 | **IKU55P 合并前 pr-review**（`feature/enh-which-key-auto-trigger`，范围 `master...HEAD` / merge-base `18e96d2a` / 13 笔提交 / 30 文件 +1529−34；3 只读分域审查员并行（A 功能/安全/性能 / B 架构/可维护性/纪律 / C 测试/双语文档/记录/合并就绪；B 首次返回被截断，按 `subagent-workflow.md` §五.4 变更任务粒度重试一次后交付完整报告）+ 主代理逐条回读复核 + 八条硬门禁亲跑）：**`Overall: APPROVE`**：0 BLOCKER / 0 MAJOR / 5 MINOR 报告（1 项「双语裸 `which_key=False`」经字符级复核撤回为误报；4 项有效 = docstring 分支枚举漏 auto 闸门 / 矩阵 else 分支缺 `panel.last == "clear"` 断言 / #73·#74 提交数未标时点 / #73 状态双源） | ✅ **APPROVE**（4 项有效 MINOR 当轮修复闭环、1 项误报撤回；八条门禁全 exit 0：pyright 0 / 全量 pytest `-n auto` 0 / 架构 38 / 覆盖率 92.99%（`3610 passed, 10 skipped`，`TOTAL 19838 1099 6326 577 93%`）/ 冒烟 124/124·1511 checks / changelog released 段最新（`[Unreleased]` 滞后 14 commits 属生成器机制）/ diffcheck 双 0） | [2026-11-11-pr-review-feature-enh-which-key-auto-trigger.md](2026-11-11-pr-review-feature-enh-which-key-auto-trigger.md)，方案见 [which-key-auto-trigger-pr-review-plan.md](../documents/which-key-auto-trigger-pr-review-plan.md) |
| 78（分支局部） | 2026-11-20 | **全仓扫描修复闭环自审**（`feature/fix-full-repo-sweep`，基线 `master` `ebe8fee6`；14 项 finding 全闭环，`code-review-expert` 零产出由主代理论自审） | ✅ **APPROVE**（0 blocker / 0 major；自审 2 项 = CLI `--diag` 测试替身未建模快照契约 [major] + `DiagnosticsInput.lsp_states` 可变 [minor]，两轮修复全闭合；七道门禁全 exit 0：pyright 0 / pytest `-n auto` 0 / 架构 46 / 覆盖率双口径 3981 passed·10 skipped·93.15% / 冒烟 124/124·1511 checks / changelog 0） | [2026-11-20-full-repo-sweep-fixes.md](2026-11-20-full-repo-sweep-fixes.md)，方案见 [full-repo-sweep-plan.md](../documents/full-repo-sweep-plan.md) |
| 79（分支局部） | 2026-11-21 | **全仓扫描修复闭环评审重试兜底**（`feature/fix-full-repo-sweep` 收尾提交 `8a247d98..ad505bf0`；`code-review-expert` 变更配置重试后首个探活即 `Recipient not found`，主代理按纪律兜底） | ✅ **APPROVE**（0 blocker / 0 major / 0 minor；七道门禁全 exit 0：pyright 0 / pytest `-n auto` 0 / 架构 46 / 覆盖率双口径 3981 passed·10 skipped·93.14%·93.12% / 冒烟 124/124·1511 checks / changelog 0） | [2026-11-21-full-repo-sweep-independent-review.md](2026-11-21-full-repo-sweep-independent-review.md)，方案见 [full-repo-sweep-plan.md](../documents/full-repo-sweep-plan.md) |
| 80（分支局部） | 2026-11-23 | **`feature/enh-lsp-navigation` 合并前 pr-review**（merge-base `c6d6e89a` / 12 提交 / 38 文件 +5011−21；2 名 `code-review-expert` 只读分域审查 + 主代理逐条回读实证）。基线 REQUEST_CHANGES：3 MAJOR = locked/read-only buffer rename 假成功 / `parse_locations` 缺 range 产出 (0,0) 幽灵跳转 / 双语 lsp 文档 K 键仅写 vim 而 vsc 同绑定；另 3 MAJOR 属文档登记（§一 L3 清单漏登 / plan-e R11 偏离悬空 / 评审记录 scope 过期）+ 8 MINOR | ✅ **APPROVE**（全部当轮修复：rename 改两阶段预校验并拒 locked/read-only、畸形 location 跳过、四份文档 K 键对齐、本机路径脱敏、架构 §一/plan-e/索引/scope 回填；signature activeParameter 取 signature 级并钳负；带 9 条回归用例先红后绿；复审 2 MAJOR 当轮修复（partial range 幽灵跳转 / 门禁数字漂移）；门禁全绿：pyright 0 / 全量 pytest `-n auto` 0（4046 tests·4036 passed·10 skipped）/ 架构 47 / 覆盖率 92.74% / 冒烟 128/128·1554 / changelog 0 / diffcheck 0；并行覆盖率 1 flake 串行复核 0） | [2026-11-23-pr-review-enh-lsp-navigation.md](2026-11-23-pr-review-enh-lsp-navigation.md)，方案见 [lsp-navigation-plan.md](../documents/lsp-navigation-plan.md) |
| 81（分支局部） | 2026-11-26 | **全仓库多维度评审（只读）**（本地 `master` `b97a695c` = `origin/master`；`multi-dim-review` 13 维度 / 12 个只读分区审查员四波 fan-out + 主代理逐条回读与探针实测；规划子代理零产出，方案由主代理代笔）。基线 REQUEST_CHANGES：5 MAJOR = `buffer_completions` 每请求全文档并集 / `diff_words` 字符级 O(n·m) 占 UI 线程 / vim count 无上限 / 发布回滚只对 `RuntimeError` 生效 / 命令·动作·键位分派无异常边界（设计裁决项）+ 28 MINOR（`support_mouse` 恒真守卫降 MINOR）；另由 3 名独立审核员复核修订 | ✅ 修复已落地（评审轮自身零产品代码改动；其修复已随本分支后续修复轮落地，合并回 master 时销账，见本索引 2026-11-30 复核登记）；评审轮门禁全绿：pyright 0 / 全量 pytest `-n auto` 0（4062 收集·0 failed·10 skipped）/ 架构 47 / 覆盖率 92.76% / 冒烟 128/128·1554 checks / changelog 0 | [2026-11-26-full-repo-review.md](2026-11-26-full-repo-review.md)，方案见 [full-repo-review-plan.md](../documents/full-repo-review-plan.md) |
| 82（分支局部） | 2026-11-28 | **`feature/enh-full-repo-review` 合并前 pr-review**（HEAD `2f3d1b4d`，基线 `master`，merge-base `54a65168`，24 提交 / 74 文件 +3143−227，3 次 master 合流；3 名同步只读审核员覆盖产品代码 / 工具测试 / 合并就绪，主代理逐条反证并亲跑六门禁）。结论 REQUEST_CHANGES：0 BLOCKER / **3 MAJOR**（回滚体无异常隔离致半发布、`tag -d` 分支零覆盖、D-6 四笔提交归因失实）+ 19 MINOR；产品审核员 2 MAJOR 经反证撤回（`_note_dirty` 并集/存量缓存，`NotifyError` 路径不存在） | ✅ 已修（3 MAJOR 已由 post-merge 闭环轮（#83）以 `76d029be`/`c71348e8`/`f0da7316` 当轮闭环，master 侧对应 `00620497`/`5a69f43d`；2026-11-30 review-closure sweep 销账。分支合并裁决另行处置。当时六门禁全绿：pyright 0 / pytest 4127 收集·0 failed / 架构 48 / 覆盖率 92.81% / 冒烟 128·1559 / changelog 0；`merge-tree` 无冲突、`diff --check` 0） | [2026-11-28-pr-review-enh-full-repo-review.md](2026-11-28-pr-review-enh-full-repo-review.md) |
| 83（分支局部） | 2026-11-30 | **`feature/enh-full-repo-review` 合并后多维评审闭环**（master→分支合并 `8af42acc`：§三.7 行数表与镜像冲突按合并后实测 1737/881 取 master 侧，合并后分支树 == master 树；评审口径合并增量 `f504aef4..HEAD` 53 文件，主体 quickfix-nav 特性；`multi-dim-review` 13 维度 / 5 只读审查员两波 fan-out + 主代理逐条回读复核 + 亲跑六道门禁；`code-review-expert` 复轮回炉）。首轮 0 BLOCKER / 2 MAJOR / 15 MINOR；复轮 1 MAJOR（M9 修复引入主题竞态）/ 4 MINOR | ✅ APPROVE（修复后） | ✅ 3 MAJOR + 19 MINOR 全当轮闭环（`76d029be`/`c71348e8`/`f0da7316`）；2026-11-28 pr-review 遗留 M1–M19 归零（M18 前轮已闭）；D-15/D-16 闭合；D-11 已定案（Ctrl+C 回滚后原样 `raise`，退出码 130）；4 SUSPECT + 13 SUGGESTION 已于后续修复轮全部闭环（`6dc894e3`/`c96bd5f8`/`e016f197`，门禁见记录 §⑧） | ✅ 修复后六道门禁全 exit 0（pyright 0 / pytest 4172 passed·10 skipped / 架构 49 / 覆盖率 92.88% / 冒烟 129/129 / changelog 0）；分支未推送 | [2026-11-30-post-merge-review.md](2026-11-30-post-merge-review.md)，方案见 [post-merge-review-plan.md](../documents/post-merge-review-plan.md) |
| 84（分支局部） | 2026-12-06 | **`feature/fix-lsp-worker-teardown` 合并前 pr-review**（merge-base `8f4f8d64` / HEAD `c48f7c58`，7 提交 / 6 文件 +703−8；`pr-review` review 模式 + `python-code-review` 六维度，`code-review-expert` 子代理独立评审 + 主代理逐条回读与门禁亲跑） | ✅ APPROVE（0 BLOCKER / 0 MAJOR / 1 MINOR，本轮回填） | MINOR = 计划文档未回填第 7 笔 `c48f7c58` file-manager 守卫修复；已在计划 §9.2/§9.4 补齐，代码无需改动 | 六门禁全 exit 0：pyright 0 / pytest 4269 passed·10 skipped / 架构 49 / 覆盖率 92.81%·92.88% / 冒烟 129/129·1579/1579（告警零命中）/ diffcheck 0；判死演练三态翻转实证；分支未推送 | [2026-12-06-pr-review-fix-lsp-worker-teardown.md](2026-12-06-pr-review-fix-lsp-worker-teardown.md)，方案见 [lsp-worker-teardown-plan.md](../documents/lsp-worker-teardown-plan.md) |
| 85（分支局部） | 2026-12-14/15 | **全仓 `Any` 消除闭环执行记录**（`feature/ref-any-elimination`，基线 `bd6d256c`；Wave 0–6 无人值守闭环 + 2026-12-15 types-lupa 后记消除 N1；主代理亲跑门禁） | ✅ 全绿（census 185 → 7：Wave 0–6 达 15 登记下限，types-lupa 后记再消 8 处、`ANY_REGISTRY` 10 → 7 键；pyright 0 / 全量 pytest 4384 passed·10 skipped / 架构 51 / 覆盖率 92.76% / 冒烟 129/129 / changelog 0；逐波实测表与偏差注①–⑤见评审记录） | [2026-12-15-any-elimination.md](2026-12-15-any-elimination.md)，方案见 [any-elimination-plan.md](../documents/any-elimination-plan.md) |
| 86（分支局部） | 2026-12-15 | **`feature/ref-any-elimination` 合并前 pr-review**（`pr-review` review 模式，merge-base `bd6d256c`，评审时点 HEAD `063ba041`；主代理逐条回读复核并亲跑门禁） | ✅ **APPROVE**（0 BLOCKER / 0 MAJOR / 3 MINOR；3 MINOR 按用户指令登记不修可延后：manager.py 悬挂式签名 / parsing.py 字符串式 cast / read_message 注入缝，明细见评审记录） | [2026-12-15-pr-review-any-elimination.md](2026-12-15-pr-review-any-elimination.md)，方案见 [any-elimination-plan.md](../documents/any-elimination-plan.md) |

---

### 2026-10-09 closure-sweep 批注（维持登记项）

以下条目经本轮复核**维持不修**，理由闭环登记（全表见
[closure-sweep-reviews-plan-c.md](../documents/closure-sweep-plans/closure-sweep-reviews-plan-c.md) §三）：

- #9 scrollbars 复刻上游：有意复刻 + `tests/test_scrollbars.py` 回归守卫，非缺陷；
- #11 textobjects 无界扫描：与已批准偏离绑定，截断上限会让深层配对静默失配（正确性 > 性能）；
- #14 logs.py 桥 handler 工厂内定义：textual 懒加载硬约束，唯一实现形态；
- #16.2 / #25 G9-2：评审自评维持现状（缓解已在位 / 阈值余量 500×）；
- #18 第三轮 #2（paste 只读静默返回）：与显式抛错契约冲突，回归用例锚定；
- #21.3（@override）：复核为评审误判——`Screen` / `Tree` 基类无同名 hook 可覆写；
- #25 G9-3 `closes_block`：实验性接缝已标记（docstring 声明未接线），接线属产品决策；
- #31 R-09 / R-10 / R-13：修法与已定案语义冲突（R-05 排空不变式 / `translate_via_cmd` 公开签名），原接受理由成立；
- #33 O-1 / O-2：进程组 / Job Object 属选型变更级，另案（O-3 已于 d0e6cc6 文档精确化）；
- #35 A12 / A19：新功能开发 / 角色数未达评估线，原登记有效；
- #4 / #10：外部基础设施 / 真机人工项，无人值守会话不可执行。

---

## 二、评审轮次总表

结论取自各文档自身记载（四维度表、⛔/✅ 结论行、条目勾选状态）；「当前处置状态」为照实标注，
本次仅为文档整理，未对任何未修条目做代码修改。

| 日期 | 评审范围 / 对象 | 结论（通过与否） | 阻断项 / 改进项数量 | 当前处置状态 | 文档 |
|---|---|---|---|---|---|
| （早期，无日期） | 历史问题登记：输入闪烁、不存在文件名卡住 | 通过 | 0 阻断 / 2 项 | ✅ 已全修 | [legacy-issues.md](legacy-issues.md) |
| 2026-09-16 | **全量代码审查（首次全量，`yate/` 全仓）** | ❌ 未通过（Critical 10 条必须修复） | 10 Critical / 29 Suggestion / 15 Nice-to-have | ✅ 已全修（2026-10-01 回填：末项 kitty `ctrl+digit` 由 Phase B win32-input-mode 覆盖，见速览 #1） | [2026-09-16-full-review.md](2026-09-16-full-review.md) |
| 2026-09-23 | 全量代码审查（第二轮：原子写 / undo 上限 / `modified` O(n) / 期望列 / 扩展自动加载 / 静默 except / symlink 环） | ✅ 通过 | 0 阻断 / 7 项 | ✅ 已全修（`05106d5` / `5190225` / `b0d154d` / `a89a720`） | [2026-09-23-full-review.md](2026-09-23-full-review.md) |
| 2026-09-23 | 已失效条目归档（复核基准 2026-09-23 当前代码） | ➖ 不适用（已失效，仅存档） | 0 / 0（3 条表格） | ⬜ 已失效：Python 3.9 兼容、中文 docstring、未使用导入 | [2026-09-23-invalidated-items.md](2026-09-23-invalidated-items.md) |
| 2026-09-23 | 冒烟补场景调查（`run --coverage` 缺口，`0984361`） | ✅ 通过 | 0 阻断 / 2 项 | ✅ 已全修（P2 决策门 G2 + 波次二 SP6，含冒烟 `terminal_focus_editor`） | [2026-09-23-smoke-scenarios.md](2026-09-23-smoke-scenarios.md) |
| 2026-09-23 | 补全弹窗按键放行修复的附带发现（Esc 后在途 worker 重开弹窗） | ✅ 通过 | 0 阻断 / 1 项 | ✅ 已全修（三状态标记 + 3 条守卫） | [2026-09-23-completion-popup-race.md](2026-09-23-completion-popup-race.md) |
| 2026-09-23 | 测试 mock 目标核对（22 处 / 15 个不同目标，分层重构后） | ✅ 通过（无需改动） | 0 阻断 / 0 缺陷 | ✅ 结论：无静默失效，`tests/` 无需改动 | [2026-09-23-test-mock-audit.md](2026-09-23-test-mock-audit.md) |
| 2026-09-24 | **PR #13 审查修复**（Gitee AI 审查，两轮触发） | ❌ 初评未通过 → ✅ 复评通过 | 2 阻断 / 4 改进（+1 附带发现） | ✅ 已全修（9/9），门禁实测全绿 | [2026-09-24-pr13-review.md](2026-09-24-pr13-review.md) |
| 2026-09-24 | **全量代码审查**（分支 `issues/appprotocol-refactoring`，54 commits / 132 files / +16655−4469） | ❌ 未通过（4 处可复现 Major 回归 M1–M4 + 2 处存量功能缺陷） | 0 Critical / 4 Major / 27 Minor / 12 Suggestion | 🟡 部分待修：42/43 已修，1 项 ⏸ 明确不修（Windows `os.replace`） | [2026-09-24-appprotocol-refactoring-review.md](2026-09-24-appprotocol-refactoring-review.md) |
| 2026-09-24 | 复审补充 `yate/logs.py`（外部审查工具 2 项） | ✅ 通过（均 Low） | 0 阻断 / 2 项 | ✅ 已全修（`warn()` stderr 为 None 静默丢弃；崩溃/trace 文件名加 pid） | [2026-09-24-logs-review.md](2026-09-24-logs-review.md) |
| 2026-09-25 | 复审补充（外部审查工具 2 项，`issues/nice-to-have-enh`） | 🟡 部分通过（1 误报 + 1 成立） | 0 阻断 / 2 项 | ✅ 已全修（2026-10-01 整改：EOL 写回＝⛔ 误报已归档；`HighlightProbe.doc` 已修 `68ad332`） | [2026-09-25-recheck-supplement.md](2026-09-25-recheck-supplement.md) |
| 2026-09-26 | Python 3.12 升级迁移审查（分支 `py-upgrade-3.12`，4 commits） | ✅ 通过（无 critical / major） | 0 阻断 / 2 minor | 🟡 部分待修：1 已修（`harness.py` 导入扁平化）；Gitee Go 3.12 镜像 👀 待观察 | [2026-09-26-py312-upgrade.md](2026-09-26-py312-upgrade.md) |
| 2026-09-26 | readonly feature 评审（两轮：本地自查 + Gitee PR #24） | ⛔ PR 初评未通过 → ✅ 修复后通过 | 1 阻断 / 13 改进（6 自查 + 8 PR，去重 1） | ✅ 已全修（`8b6b1b4` / `d960a08` / `1f82fae` / `dd47be0`） | [2026-09-26-readonly-feature.md](2026-09-26-readonly-feature.md) |
| 2026-09-26 | **全项目评审报告**（master `faa6d75`，5 只读子代理 + 主代理复核） | ✅ 通过（总评 8.5/10，无致命 / 严重） | 0 阻断 / 6 建议级 | ✅ 已全修（2026-10-01 整改轮：4 项代码修复 + 2 项销项，见该文档 §八） | [2026-09-26-full-project-review.md](2026-09-26-full-project-review.md) |
| 2026-09-26 | Windows Terminal 键位失效（Gitee Issue IKH1RA） | 🟡 部分通过 | 0 阻断 / 1 项（含 3 个子根因） | ✅ 已修（2026-10-01 回填：`ctrl+p` / `ctrl+/` 已修，`ctrl+1` 由 Phase B win32-input-mode 覆盖；残留人工复测归 PB5，见速览 #6 / #10） | [2026-09-26-wt-keybinding-ikh1ra.md](2026-09-26-wt-keybinding-ikh1ra.md) |
| 2026-09-27 | 日志/devtools 桥接评审（分支 `fix/logging-tracing-wt`，3 commits，2 名验证子代理交叉复核） | ✅ 通过（无致命 / 严重，全建议级） | 0 阻断 / 4 项 | ✅ 已全修（`44972c9` / `5d3399d` / `e754b27` / `905385f`） | [2026-09-27-devtools-bridge.md](2026-09-27-devtools-bridge.md) |
| 2026-09-27 | 日志/devtools 桥接评审（**PR #28** Gitee AI 审查） | ⚠️ 无阻断项，可优化后合并 | 0 阻断 / 3 改进 | ✅ 已全修（`c13f407`，3 项建议全部采纳） | [2026-09-27-pr28-devtools-bridge.md](2026-09-27-pr28-devtools-bridge.md) |
| 2026-09-27 | 分支评审 `issues/keybinding-fix-wt`（keyproto + 分层 trace 日志） | ✅ 通过（总评 9/10，分支可合并质量） | 0 阻断 / 2 项（1 严重 + 1 建议） | ✅ 已全修（`b21ff37`）；遗留 PB5 三终端矩阵 🔧 人工复测 | [2026-09-27-keybinding-branch-review.md](2026-09-27-keybinding-branch-review.md) |
| 2026-09-27 | **Gitee PR #26** 评审（键位修复分支，AI 队友审查） | ⚠️ 无阻断项，可优化后合并 | 0 阻断 / 3 改进 | 🟡 部分待修：3 项已处置，1 条残余建议 👀 登记待评估 | [2026-09-27-pr26-keybinding.md](2026-09-27-pr26-keybinding.md) |
| 2026-09-27 | tcss 拆分实现评审（分支 `enh/tcss-enh`，Issue IKINFT） | ✅ 通过（总评 93/100） | 0 阻断 / 3 建议 | ✅ 已全修（全部当场修复于 `7e51d6b`） | [2026-09-27-tcss-split.md](2026-09-27-tcss-split.md) |
| 2026-09-27 | UI refine 评审（分支 `enh/ui-refine`，Issue IKINF3）+ **PR #29** AI 审查 | ❌ PR #29 功能性未通过（1 阻断）→ ✅ 已修复 | 1 阻断 / 3 改进（PR #29）+ 2 架构张力 | 🟡 部分待修：阻断与改进已修 + T1/T2 已治理；1 性能项 ⏸ 挂起、1 项 📌 记录保留 | [2026-09-27-ui-refine.md](2026-09-27-ui-refine.md) |
| 2026-09-29 | **Gitee PR #35** 评审（vim 键位保真分支，AI 队友审查） | ⛔ 1 阻断（operator 排他端点未钳制）→ ✅ 修复后通过 | 1 阻断 / 3 改进 | ✅ 阻断与 2 项改进已修（`c7c7f69`）；1 项 ⏸ 明确不修（见速览 #11） | [2026-09-29-pr35-vim-keymap.md](2026-09-29-pr35-vim-keymap.md) |
| 2026-09-29 | editor-split 系列评审（分支 `ref/editor-refactoring`，5 提交，editor.py 1425→882 行） | ✅ 通过（0 阻断 / 0 major） | 0 阻断 / 3 minor | ✅ 3 项均修复（`a4990c2` + 同日 TRAE-code-review 复核 `8d1fb42`） | [2026-09-29-editor-split.md](2026-09-29-editor-split.md) |
| 2026-09-29 | **Gitee PR #37** 评审（editor-split 分支，AI 队友审查） | ⚠️ 无阻断项，可优化后合并 | 0 阻断 / 1 改进 | ✅ 已修（2026-10-01，`17e2804`：`read_only` 异常恢复兜底 + 回归用例） | [2026-09-29-pr37-editor-split.md](2026-09-29-pr37-editor-split.md) |
| 2026-09-29 | **Gitee PR #38** 评审（vscode keymap review 分支，AI 队友审查） | ⚠️ 无阻断项，可优化后合并 | 0 阻断 / 1 改进 | ✅ 已修（2026-10-01，`3c1cee2`：Counter 断言形态，见速览 #13） | [2026-09-29-pr38-vscode-keymap.md](2026-09-29-pr38-vscode-keymap.md) |
| 2026-09-30 | **Gitee PR #40** 评审（logs/tcss 外壳重构分支，AI 队友审查） | ⚠️ 无阻断项，可优化后合并 | 0 阻断 / 1 改进 | ✅ 无需改动（唯一改进项审查者自评"保持现状"，仅作记录，见速览 #14） | [2026-09-30-pr40-logs-tcss-shell-refactor.md](2026-09-30-pr40-logs-tcss-shell-refactor.md) |
| 2026-10-01 | **Gitee PR #39** 第三轮评审（wiki 生成器 + translate 模块，AI 队友审查） | ✅ 无阻断项，可优化后合并 | 0 阻断 / 1 改进 | ✅ 已修（2026-10-01，`714183b`：TOCTOU OSError 降级 + 回归用例，见速览 #15） | [2026-10-01-pack-wiki-round3-review.md](2026-10-01-pack-wiki-round3-review.md) |
| 2026-10-02 | **Gitee PR #43** 评审（reviews-open-issues-fixes 分支全量 22 提交，AI 队友审查） | ⚠️ 无阻断项，可优化后合并 | 0 阻断 / 3 改进（Low×2 + Nit×1）+ 2 正面 | 👀 登记待决策（改进项 2 评审自评现状合理仅记录，见速览 #16） | [2026-10-02-pr43-reviews-sweep-review.md](2026-10-02-pr43-reviews-sweep-review.md) |
| 2026-10-02 | **Gitee PR #44** 评审（py-style-audit 风格规范化分支全量，AI 队友审查，两轮） | ⚠️ 无阻断项，可优化后合并（首轮 1 阻断 → 复审降为 1 改进） | 首轮 1 阻断 / 1 改进 → 复审 0 阻断 / 1 改进 | ✅ 已修（2026-10-02，`56815e0`：还原 docstring 成对 RST 标记，见速览 #17） | [2026-10-02-pr44-py-style-audit-review.md](2026-10-02-pr44-py-style-audit-review.md) |
| 2026-10-02 | **Gitee PR #45** 评审（system-clipboard 系统剪贴板集成分支，AI 队友审查，三轮） | ⚠️ 无阻断项（三轮均无阻断；第三轮 2 项按用户决策登记不修） | 首轮 1 改进 → 第二轮 4 改进（low）→ 第三轮 2 改进（medium） | 🟡 首轮/第二轮已修（`64f5eeb`：只读守卫；`ec2606e`：pending 前缀生命周期 + 空串守卫 + paste 零读取对称）；⏸ 第三轮不修（只读契约保持显式抛错，见速览 #18） | [2026-10-02-pr45-system-clipboard-review.md](2026-10-02-pr45-system-clipboard-review.md) |
| 2026-10-02 | **Gitee PR #46** 评审（remove-inline-default-css 分支，issue IKJHPH，AI 队友审查） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 1 改进 | ✅ 改进项已在分支修复（`5fca69b`，AnnAssign 入扫；评审时点未推送）；⏸ 本次登记不另修（用户决策，见速览 #19） | [2026-10-02-pr46-remove-inline-default-css-review.md](2026-10-02-pr46-remove-inline-default-css-review.md) |
| 2026-10-03 | **Gitee PR #47** 评审（diag-package-sync 分支，issue IKJJFI，AI 队友审查） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 2 改进 | ✅ 已全修（2026-10-03，`2696aa1` / `c9c8348` / `736c637`，见速览 #20） | [2026-10-03-pr47-ai-review.md](2026-10-03-pr47-ai-review.md) |
| 2026-10-03 | **Gitee PR #49** 评审（diff-tool 分支，issue IKJC88，AI 队友审查） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 3 改进 | ⏸ 本次登记不另修（2026-10-03 用户决策，见速览 #21） | [2026-10-03-pr49-diff-tool-ai-review.md](2026-10-03-pr49-diff-tool-ai-review.md) |
| 2026-10-03 | **全量 python-code-review**（master `2c124a7` 全仓 Python，技能六维度框架，7 只读评审子代理并行 + 主代理核实修复） | ⚠️ MINOR ISSUES（0 CRITICAL，无阻断；R-19 与 R10 冲突依规则不修） | 0 CRITICAL / 15 WARNING / 68 SUGGESTION | ✅ 已全修（82/83，`90ad524`…`867acea`；处置表见 [python-code-review-fixes-plan.md](../documents/python-code-review-fixes-plan.md)） | [2026-10-03-python-code-review.md](2026-10-03-python-code-review.md) |
| 2026-10-03 | **Gitee PR #52 AI 队友评审**（python-code-review 修复分支，note 51438554，AI 队友"PR观察者"） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 3 改进 | 👀 登记待处置（2026-10-04 登记，见速览 #23） | [2026-10-03-pr52-ai-review.md](2026-10-03-pr52-ai-review.md) |
| 2026-10-03 | **Gitee PR #51 评审**（path-space-handling 分支，含空格路径解析，AI 队友审查） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 1 改进 | ⏸ 登记不另修（2026-10-03 用户决策；核对结论：场景不可达，属防御性一致性） | [2026-10-03-pr51-path-space-ai-review.md](2026-10-03-pr51-path-space-ai-review.md) |
| 2026-10-03 | **PR !50 评审**（wiki 翻译进度改动，`tools/pack/wiki.py` 预扫描 + rich Progress） | ⚠️ MINOR ISSUES（无阻断） | 2 major / 3 minor / 1 NTH | ✅ 2 major + 3 minor 已修（`19f44f0`）；1 NTH 未采纳 | [2026-10-03-wiki-translate-progress.md](2026-10-03-wiki-translate-progress.md) |
| 2026-10-04 | **syntax-langs 分支评审 + 计划实施核对 + 三轮修复**（[PR !53](https://gitee.com/jermaine/yate/pulls/53#note_51442774_conversation_191380732) note 51442774；`enh/syntax-langs`，issue IKJLTB，评审时点 7 提交 / 51 文件 / +2182 −223；3 只读评审子代理 + 2 轮 `code-review-expert` 复核 + 主代理逐条复核） | ⚠️ MINOR ISSUES（0 CRITICAL；W1/W2/W4/W5 通过，W3 验收未执行） | 0 CRITICAL / 5 WARNING（计划核对阶段 G1–G5）/ 若干 SUGGESTION（逐条共 18 条：G1–G8 + H1–H10） | ✅ 已全修（全部处置：G1–G8 + H1–H10，2026-10-04，三轮：评审 6 WARNING → 复核 5 条已修实 + W2' 过度着色 → 注释残留与断言加固；门禁 pyright 0 + 1747 passed + 22 架构 + 覆盖率 91.19%；见 [syntax-langs-review-fixes-plan.md](../documents/syntax-langs-review-fixes-plan.md)） | [2026-10-04-syntax-langs.md](2026-10-04-syntax-langs.md) |
| 2026-10-05 | **Gitee PR !54 AI 队友评审**（两轮：[note 51443873](https://gitee.com/jermaine/yate/pulls/54#note_51443873_conversation_191386654) conversation 191386654 + [note 51445224](https://gitee.com/jermaine/yate/pulls/54#note_51445224_conversation_191392268) conversation 191392268；`enh/input-assist` 输入辅助，issue IKJMQ2，风险自评均 low） | ⛔ 第二轮未通过（1 阻断 + 2 改进）→ ⚠️ 第三轮无阻断（2 改进，阻断项未再出现） | 第二轮 1 阻断 / 2 改进；第三轮 0 阻断 / 2 改进 | ✅ 第二轮阻断与改进 1 已修（2026-10-05，对齐 vim 多行语义 + `delete_backward` 走 `set_cursor`；连带 3 条用例与中英手册 3 处措辞）；第三轮改进 1 已由用户手动处置（`6937900`）；⏸ 第二轮改进 2（G9 均值基准）登记不修；👀 第三轮改进 2 登记 G9-3；VISUAL count 差异登记不修（见速览 #25） | [2026-10-05-pr54-input-assist-ai-review.md](2026-10-05-pr54-input-assist-ai-review.md) |
| 2026-10-05 | **Gitee PR !57 AI 队友评审**（两轮：[note 51450178](https://gitee.com/jermaine/yate/pulls/57#note_51450178_conversation_191412657) conversation 191412657 + [note 51450575](https://gitee.com/jermaine/yate/pulls/57#note_51450575_conversation_191414938) conversation 191414938；`enh/smoke-test-scenarios` 冒烟扩充，场景 89 → 104；正文经 Gitee API 取回，页面不展开评论） | ⛔ 第一轮未通过（1 阻断 + 2 改进）→ ⚠️ 第二轮无阻断（1 改进） | 第一轮 1 阻断 / 2 改进；第二轮 0 阻断 / 1 改进 | ✅ 第一轮阻断与 2 改进已全修（`c7099d0` 拆场景消除死存储并让第一个 app 重回不变量覆盖 / `77475d8` 主题期望值改由注册表派生 / `6a95fd8` 循环上限改由产品常量推导）；👀 第二轮 M3（CLI 测试全局状态隔离不对称）登记待处置，核实为潜在风险非现症；见速览 #30 与 [smoke-review-fixes-plan.md](../documents/smoke-review-fixes-plan.md) | [2026-10-05-pr57-smoke-expansion-ai-review.md](2026-10-05-pr57-smoke-expansion-ai-review.md) |
| 2026-10-05 | **全量文档 review（doc-review-sweep）**（207 篇受控 Markdown，排除 `.trae/rules` 与 `.trae/agents`；3 名只读子代理分文件并行 + 主代理逐条复核 + 机械体检脚本） | ✅ 通过（无阻断） | 命名 26 / 真实路径 51 / 断链 22 文件；语义偏离 29 类（README 9 + `yate/docs` 8 + wikis 12）；计划状态 147 篇逐篇取证 | ✅ 已处置（命名违规→0、真实路径→0、断链→6 篇仅剩真正失效目标；147 篇统一状态块 + `.trae/documents/overview.md` 汇总；门禁 pyright 0 + 1818 tests + 22 架构 + 覆盖率 91.27%） | [2026-10-05-doc-review-sweep.md](2026-10-05-doc-review-sweep.md) |
| 2026-10-05 | **Gitee PR !56 AI 队友评审**（[note 51450173](https://gitee.com/jermaine/yate/pulls/56#note_51450173_conversation_191412615) conversation 191412615；`enh/pack-wiki-parallel`，issue IKJPEK 的 pack wiki 增强：每批 ≤10 篇 + 并发上限 CPU×2 的线程池、`error[CODE]: message` 错误码体系、`--jobs`/`--debug`） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 4 改进（功能性 2 + 可维护性 2） | 👀 登记未处置（2026-10-05；P1 manifest 错误码 / P2 `_read_source_bytes` OSError 码 / P3 emitter 全局收尾竞态 / P4 `needs_translation` 与 `_prepare_pages` 判定重复） | [2026-10-05-pr56-pack-wiki-parallel-ai-review.md](2026-10-05-pr56-pack-wiki-parallel-ai-review.md) |
| 2026-10-06 | **Gitee PR !59 AI 队友评审**（[note 51456136](https://gitee.com/jermaine/yate/pulls/59#note_51456136_conversation_191435254) conversation 191435254；`fix/pack-wiki-progress-refresh` 合并 master 后的评审，issue IKJPEK；正文经 Gitee API 取回，页面不展开评论） | ❌ 机器人自评未通过（功能性 1 阻断 + 可维护性 3 改进）→ ✅ 主代理复核：0 阻断（误报）+ 3 改进已修 | 1 阻断 / 3 改进 | ✅ 3 改进已修（`6f036cd` + `23f536a`：`_terminate` 有界等待、注记并入失败消息 / 入口排空补 `highlight=False` 并加 AST 守护 / `feeder.join` 注释如实化；首版因并行套件的桩未同步签名而静默抛 `TypeError`，全量套件仍绿，已由 `23f536a` 补断言）；⛔ 阻断经 stdlib 源码 + 慢速真实子进程探针判为误报，改以新增钉桩用例锁定行为；见速览 #33 与 [pr59-pack-wiki-refresh-review-fixes-plan.md](../documents/pr59-pack-wiki-refresh-review-fixes-plan.md) | [2026-10-06-pr59-pack-wiki-refresh-ai-review.md](2026-10-06-pr59-pack-wiki-refresh-ai-review.md) |
| 2026-10-06 | **Gitee PR !59 AI 队友评审（第二轮）**（[note 51457690](https://gitee.com/jermaine/yate/pulls/59#note_51457690_conversation_191441088) conversation 191441088；同分支，issue IKJPEK；触发评论 note 51457689，正文经 Gitee API 取回） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 3 改进（功能性 1 + 可维护性 2） | 👀 登记未处置（2026-10-06；按用户指令只登记不修。M1 现象属实（`wiki.py:672-674` 丢弃 `_terminate` 返回值，而超时路径 `:665-667` 有），但"附加到异常信息"与"走队列"两条建议分别与 `raise` 传播中断的语义、R-05 的"排空后必须直写"不变式冲突；M2 属实（守护钉死函数名/变量名/字面量/方法名/出现次数），"改行为测试"与该用例自身论证相左，且配套行为用例同样按名字取属性；M3 属实且经全仓扫描为孤例，Nit 级） | [2026-10-06-pr59-round2-ai-review.md](2026-10-06-pr59-round2-ai-review.md) |
| 2026-10-07 | **仓库架构与结构全量评审**（master；用户指定五维：整体架构 / 结构清晰性 / 扩展性 / 合理性 / 规范性；3 只读探索子代理并行分区深审 + 主代理对全部 major 逐条独立复核） | ✅ 通过（总评 8.5/10） | 0 Critical / 8 Major / 9 Minor / 3 Suggestion（A1–A20） | ✅ 已处置（2026-10-07，分支 `ref/repo-audit-fixes`：方案 + 12 子计划 + 16 提交，A1–A11、A13–A18、A20 落地 / A12、A19 登记；门禁 pyright 0 + 全量 0 failures + 覆盖率 91.42%；执行记录与偏离见 [repo-audit-fixes-plan.md](../documents/repo-audit-fixes-plan.md) §十一） | [2026-10-07-repo-architecture-audit.md](2026-10-07-repo-architecture-audit.md) |
| 2026-10-07 | **Gitee PR !61 AI 队友评审**（[note 51464779](https://gitee.com/jermaine/yate/pulls/61#note_51464779_conversation_191468771) conversation 191468771；`ref/repo-audit-fixes` 审计修复分支全量 94 文件，正文经 Gitee API 取回） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 1 改进（可维护性） | ✅ 已修（采纳方案二：`SET_APPLY.get()` 运行时兜底 + `internal error` warn + 回归用例；未采纳 import 期断言，`assert` 被 `-O` 剥离且 fail-fast 过度，见速览 #36） | [2026-10-07-pr61-audit-fixes-ai-review.md](2026-10-07-pr61-audit-fixes-ai-review.md) |
| 2026-10-07 | **冒烟存量失败修复**（issue IKJUWP 回调别名化分支 `ref/callable-aliases` 审核副产物；`set_options_matrix / keymap_warned`，`8b529d4` 起恒定失败） | ✅ 已修（产品行为正确，测试断言过期） | 1 项过期断言 | ✅ 已修（断言跟随 `SET_OPTION_INDEX["keymap"].invalid_message`，不再钉字面量；门禁 pyright 0 + 冒烟 102/102 scenarios、1236/1236 checks + 全量 pytest 绿；根因与举一反三见记录） | [2026-10-07-smoke-set-options-matrix.md](2026-10-07-smoke-set-options-matrix.md) |
| 2026-10-07 | **Gitee PR !62 AI 队友评审**（[note 51465923](https://gitee.com/jermaine/yate/pulls/62#note_51465923_conversation_191474743) conversation 191474743；`ref/callable-aliases` 回调别名化 6 提交，issue IKJUWP，正文经 Gitee API 取回） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 2 改进（均可维护性） | ✅ 2 改进已修（M1 字符串启发式限定在注解分支，M2 增加 `ast.Tuple` / `ast.List` 递归；负向演练 7 类违规全拦 + 4 类放行零误伤；门禁 pyright 0 + 1996 passed / 9 skipped + 25 架构 + 覆盖率 91.44% + 冒烟 102/102；见速览 #38） | [2026-10-07-pr62-alias-types-ai-review.md](2026-10-07-pr62-alias-types-ai-review.md) |
| 2026-10-08 | **Gitee PR !64 AI 队友评审**（[note 51468217](https://gitee.com/jermaine/yate/pulls/64#note_51468217_conversation_191486229)；`enh/test-perf` 测试性能优化三提交，issue IKJVL6，正文经 Gitee API 取回） | ⛔ 未通过（1 阻断 + 2 改进，风险 medium） | 1 阻断 / 2 改进 | ✅ 已全修（`6578714` 有界排水 + 钉桩用例；`c733fcb` 语言路由捕获 + seam 收窄；门禁 pyright 0 + 1998 passed / 9 skipped + 25 架构 + 覆盖率 91.35%；见速览 #39） | [2026-10-08-pr64-test-perf-ai-review.md](2026-10-08-pr64-test-perf-ai-review.md) |
| 2026-10-08 | **Gitee PR !64 AI 队友评审（第二轮）**（[note 51468439](https://gitee.com/jermaine/yate/pulls/64#note_51468439_conversation_191486965) conversation 191486965；同分支 `enh/test-perf`，issue IKJVL6；正文经 Gitee API 取回） | ⚠️ 无阻断项，可优化后合并（风险 low） | 0 阻断 / 3 改进（均可维护性） | 👀 登记未处置（2026-10-08；按用户指令只登记不修，三项核实见速览 #40。登记并入原文档 §五，不单独成文件） | [2026-10-08-pr64-test-perf-ai-review.md](2026-10-08-pr64-test-perf-ai-review.md) |
| 2026-10-10 | **scrollbar-theme 合并分支评审**（`enh/preview-scrollbar-slim` 合并 `enh/manual-scrollbar-theme` 后的 `master..HEAD` 全量：PreviewLog（issue IKJUU2）与新增 DocScroll 两组件的自持滚动条修复 + 合并态；第一轮 code-review-expert + 主代理复核，第二轮 TRAE-code-review（2 并行验证代理交叉确认）） | ✅ 通过（0 阻断 / 0 major） | 0 阻断 / 3 项（1 suggestion + 2 nit）+ 第二轮 1 nit（导入分组） | ✅ 已全修（第一轮 suggestion `2345100` DocScroll 注释；第二轮：卸载断言 nit 经用户选定由「不改」转已修——`original` 推导切换目标与还原值，另修 test_app_render 导入分组 nit；super 双执行 nit 维持不改；门禁 pyright 0 + 两文件 24 passed） | [2026-10-10-scrollbar-theme.md](2026-10-10-scrollbar-theme.md) |
| 2026-10-12 | **全仓库代码评审**（master `59eb7fc`；3 只读子代理并行：架构文档 / 核心源码 / 测试工具 + 主代理汇总复核；覆盖 yate/ 10 包、tests/、tools/、pack/） | ✅ 通过（总评 9/10，无致命/严重） | 0 阻断 / 3 高优 / 5 中优 / 7 低优 | 👀 登记待处置（H1 teardown_all 异常保护 / H2 ctrl-/ 绑定 / H3 register_server 状态通知 / H4 completion 缓存 weakref / H5 _delete_range 位置校验 / M1-M5 中优 / L1-L7 低优） | [2026-10-12-full-review.md](2026-10-12-full-review.md) |
| 2026-10-12 | **enh/perf-profiling 分支 pre-review**（issue IKKSHY 性能修复分支，merge-base `4342b2c`，7 文件 +427−44；pr-review skill 六维框架，门禁全实测：pyright 0 + pytest 全绿 + 覆盖率 92% + pilot 应用级冒烟） | ✅ APPROVE（0 阻断 / 2 MINOR） | 0 阻断 / 2 MINOR | ✅ 2 MINOR 当轮已修（`534b53d` M1 缓存有界化 + `899407e` M2 refilter 读感，见速览 #41 与 [perf-review-fixes-plan.md](../documents/perf-review-fixes-plan.md)） | [2026-10-12-perf-profiling.md](2026-10-12-perf-profiling.md) |
| 2026-10-17 | **仓库结构 / 分层 / 模块组织审计**（`enh/full-repo-audit` @ `bdb74eb`；AST 导入图 + Tarjan SCC + 体量/命名/文档引用核对，主代理亲跑只读探针） | ✅ 通过（0 BLOCKER；结构面合规，仅口径与登记缺口） | 2 MAJOR / 7 MINOR / 2 INFO | 👀 登记待处置（S-1 `keymaps` 分层登记不符 / S-2 L2→L3 门面未登记 / S-3 `editor_view` 平铺 / S-4 `services` 异构 / S-5 双 `pack` 名 / S-6 `tests/README` 失效路径 / S-7 `theme.py` 门面例外 / S-8 `dist_meta` 层级 / S-9 `editor.py` 拆分为既有候选）；本次零代码改动 | [2026-10-17-repo-structure-layering-audit.md](2026-10-17-repo-structure-layering-audit.md) |
| 2026-10-17 | **tab 点击切换文档回归**（用户报告；`fix/tab-click-switch`，自 master `050f16f`；pilot 渲染级对照实验复现 + 路径差异定位，主代理亲测） | ✅ 已修（根因：`activate_doc` 缺 `cycle_tab` 的切换收尾，tab 点击是唯一缺收尾的切换路径） | 1 MAJOR / 0 MINOR | ✅ 当轮已修（收尾提炼 `document_flows._after_activate()` 双路径复用 + 渲染级回归用例（负向演练通过）；门禁 pyright 0/0/0 + 全量 91.95% exit 0） | [2026-10-17-tab-click-regression.md](2026-10-17-tab-click-regression.md) |
| 2026-10-17 | **全仓找茬优化报告**（`enh/full-repo-audit` @ `cd2ca00`；0 缺陷 / 5 条建议级：`Screen[Any]` 查询链精化 / nul_keys 合并 / on_unmount 辅助提取 / `cli.main` 拆分 / `_set_theme` 闭包注解） | ✅ 通过（无缺陷，纯优化建议） | 0 阻断 / 5 建议 | ✅ 已处置（①④ 修复 `7834da3` / `d8d0248`，②③⑤ 评审自评维持现状；pr-review 复审 APPROVE 零 issue；见速览 #44） | [2026-10-17-full-repo-audit.md](2026-10-17-full-repo-audit.md) |
| 2026-10-18 | **全仓库多维度审核（续作增量轮）**（`enh/full-repo-audit` 续作，只读；交叉引用 2026-10-16 / 2026-10-17 两轮） | 见文档自身记载 | 见文档自身记载 | ✅ 已登记（修复动作归 [full-repo-audit-continue-fixes-plan.md](../documents/full-repo-audit-continue-fixes-plan.md)） | [2026-10-18-full-repo-audit.md](2026-10-18-full-repo-audit.md) |
| 2026-10-18 | **全仓库多维度审核（第三轮，新 worktree 重跑）**（`enh/repo-audit-r3`，12 维度全新只读审计 + 确证缺陷修复） | 见文档自身记载 | 见文档自身记载 | ✅ 已登记（修复动作归 [full-repo-audit-r3-fixes-plan.md](../documents/full-repo-audit-r3-fixes-plan.md)） | [2026-10-18-full-repo-audit-r3.md](2026-10-18-full-repo-audit-r3.md) |
| 2026-10-18 | **repo-audit-r2 · plan_d 执行记录（架构守卫缺口收口）**（`ref/repo-audit-r2`；+3 条架构守卫用例（32→35）+ 规则同步；含终局收口与合并记录） | ✅ 通过（门禁全实测：pyright 0 + 2508 passed / 9 skipped + 35 架构 + 91.99% + 冒烟 112/112） | 0 阻断 / 0 major（A-3 文档面守卫按偏离登记未落地） | ✅ 已收口（遗留：文档面 42 处历史路径按「随下次修改迁移」登记待办） | [2026-10-18-repo-audit-r2.md](2026-10-18-repo-audit-r2.md) |
| 2026-10-18 | **pr-review · `ref/repo-audit-r2` 分支审查**（pr-review 技能六维框架，base = master `9e84e97`，44 文件 +3621−51；主代理亲跑全部门禁） | ⚠️ REQUEST_CHANGES（1 MAJOR：`poll_idle` 空屏幕栈竞态在覆盖率负载下 3/3 次全量运行致未改动文件的 pilot 用例失败） | 1 MAJOR / 5 MINOR | ✅ 已修复（当轮：poll_idle 卫语句 + 回归用例 / CI 注释与 smoke ubuntu 腿临时降级 / 规则补局部 `--cov-fail-under=0` 口径 / 3 个计划文档路径脱敏 / 本索引补录；修复方案见 [repo-audit-r2-review-fixes-plan.md](../documents/repo-audit-r2-review-fixes-plan.md)） | [2026-10-18-pr-review-ref-repo-audit-r2.md](2026-10-18-pr-review-ref-repo-audit-r2.md) |
| 2026-10-20 | **全仓库 TRAE-code-review 审核**（`enh/full-repo-trae-review` @ master `d8c1dee`；5 只读分区子代理 + 2 交叉验证子代理；主代理亲跑门禁 + 运行时探针） | ⚠️ 不通过（3 BLOCKER 正常使用即触发：三方合并单侧插入崩溃、vim `5G` 越界、wiki prune 误删源文档） | 3 BLOCKER / 9 MAJOR / 27 MINOR（20 条 2/2 确认，19 条 MINOR 单验证） | ✅ 已处置（五波修复 + 两轮 code-review-expert 复核 APPROVE；m-21 登记不修，m-28 追加修复；方案见 [trae-review-fixes-plan.md](../documents/trae-review-fixes-plan.md)） | [2026-10-20-full-repo-trae-code-review.md](2026-10-20-full-repo-trae-code-review.md) |
| 2026-10-22 | **全仓库全局代码评审**（master `f7adf9d`，v0.2.12；5 个 `code-review-expert` 代理分域（4 主域 + 1 补审盲区），`python-code-review` + `TRAE-code-review` 双框架 + 强制自我批判） | ✅ 通过（0 CRITICAL，无阻断；门禁 pyright 0/0/0 + 架构 36 + 2858 passed/9 skipped + 覆盖率 91.96% + 冒烟 112/112，全 exit 0） | 0 CRITICAL / 18 WARNING / 20 SUGGESTION | 👀 登记待处置（只读事实文档，修复另立计划） | [2026-10-22-global-review.md](2026-10-22-global-review.md) |
| 2026-10-26 | **全仓库性能审计**（`enh/perf-audit` @ master `f8c1b73`；3 只读并行审计分区（editor_core+editor_syntax / editor_view+flows+editor+app+session / editor_lsp+services+keyproto+editor_term+keymaps+启动路径）+ 主代理逐条读码复核） | ✅ 通过（分块加载原语 / regex 预编译 / 高亮后台 worker / cells 缓存 / 启动懒导入实现正确；问题集中于每击键 O(文档) 工作与无节流全应用刷新链两类） | 9 major / 12 minor（P1–P21） | ✅ 已全修（修复轮 code-review-expert 0 blocker / 2 major / 5 minor → Wave f F1–F3 迭代销账；PR !104 `cdb4e0b` 21 条全部并入 master；门禁 pyright 0 + 3093 passed/9 skipped + 架构 37 + 覆盖率 92.03% + 冒烟 117/117；方案与执行记录见 [perf-audit-fixes-plans/overview.md](../documents/perf-audit-fixes-plans/overview.md) §六） | [2026-10-26-perf-audit.md](2026-10-26-perf-audit.md) |
| 2026-10-29 | **全仓库架构 / 结构 / 安全性审查并迭代修复**（`enh/arch-sec-audit` @ master `98963be`；总纲 + 子计划 a–e：主题信任门控 / yxp 符号链接端到端加固 / yate_home 单源；wave-3 `code-review-expert` 三轮评审） | ✅ 通过（三轮迭代后 0 major，探针实证：F1 写穿场景被拒、N1 多成员 stale 状态自洽） | 初版 1 major + 8 minor → 第 2 轮 1 major（N1，修复引入）+ 4 minor → 第 3 轮 0 major（余 M1/M2 minor，均已修） | ✅ 已闭环（F1/F2/F3/F8、N1–N5、M1/M2 已修；F4–F7 与 uninstall 中途 OSError 存量、yxp.py:398-399 既有缺口登记待办；yxp.py 830 行经 `SIZE_EXEMPT_FILES` 登记豁免（`8d7d5eb`）；收尾门禁 pyright 0 + pytest 全量 exit 0 + 架构 37 + 覆盖率 92.22% + 冒烟 117/117（1407 checks）+ changelog 0；方案见 [arch-sec-audit-plans/overview.md](../documents/arch-sec-audit-plans/overview.md)） | [2026-10-29-arch-sec-audit.md](2026-10-29-arch-sec-audit.md) |
| 2026-10-29 | **pr-review · `enh/arch-sec-audit` 分支审查**（合并前预评审 @ `5beb95a`，19 笔 / 35 文件 +1367−64；pr-review 技能 review 模式六维度 + 硬门禁；`code-review-expert` 只读 + 主代理复核迭代） | ✅ 通过（0 BLOCKER；2 MAJOR 属文档同步/归档校验面缺口，无安全提权；评审者门禁六项全绿） | 0 BLOCKER / 2 MAJOR / 7 MINOR | ✅ 已修（2 MAJOR + 2 MINOR 当轮修复 `181f179` / `6f58ee2` / `eebc5f8` / `2ed0cbc`；余项登记待办；主代理收尾门禁 pyright 0 + 3173 passed/10 skipped + 架构 37 + 覆盖率 92.22% + 冒烟 117/117 + changelog check，全 exit 0） | [2026-10-29-pr-review-enh-arch-sec-audit.md](2026-10-29-pr-review-enh-arch-sec-audit.md) |
| 2026-11-16 | **软换行 IKVRXT 分支评审**（`feature/feat-soft-wrap`；`code-review-expert` spawn 后探活 >30 分钟零回信零落盘，判死为零产出，主代理按 §三 兜底自审；偏离如实登记） | ✅ APPROVE（0 blocker 遗留；3 MAJOR 自审发现并当轮修复） | 3 MAJOR（WrapLayout 缓存键缺文档身份 / visual gj-gk 丢选区 / wrap-off 默认态每击键 O(文档) 重建恒等表）/ 0 blocker | ✅ 已修（`0e25ca48` / `003432e6` / `ed74926f` 带回归用例先红后绿；主代理门禁 pyright 0 + pytest 全绿 + 架构 42 + 覆盖率 92.90% + 冒烟 124/124·1511 checks，全 exit 0） | [2026-11-16-soft-wrap.md](2026-11-16-soft-wrap.md) |
| 2026-11-17 | **pr-review · `feature/feat-soft-wrap` 合并前评审**（18 笔 / 42 文件 +2787−50；pr-review 技能 review 模式六维度 + 6 项硬门禁；2 名分维度评审员零交付，主代理按 §三 兜底实测；并发门禁两处环境伪影串行重跑转绿） | ✅ APPROVE（0 blocker / 0 major；复查上轮 3 MAJOR 修复全部保留、identity 哨兵在 wrap-off 全消费点安全） | 0 blocker / 0 major / 3 minor（CHANGELOG 链接待合流补齐 / 评审员零产出兜底 / 精确行数守卫脆弱） | ➖ 建议处理 3 minor 后合流；门禁 pyright 0 + pytest 全绿（10 skipped）+ 架构 42 + 覆盖率 92.90% + 冒烟 124/124·1511 checks（83s）+ diffcheck 0 + changelog 0，全 exit 0；分支未推送未合入 master | [2026-11-17-pr-review-feature-feat-soft-wrap.md](2026-11-17-pr-review-feature-feat-soft-wrap.md) |
| 2026-11-18 | **pr-review · `feature/feat-soft-wrap` 第二轮合并前评审**（评审起点 `b1e56325`，ahead 23 / 43 文件 +2919−51；含 !139/!140 合流交互；2 名分维度评审员报告投递延迟——主代理约 55 分钟判死零产出属误判、先兜底自审并宣告完成后报告送达，遂逐条复核重写本轮） | ✅ APPROVE（REQUEST_CHANGES → 两轮累计 6 MAJOR + 1 语义偏差 + 7 minor 全闭环后转绿；复查上轮 3 MAJOR + 3 minor 处置仍成立、!139/!140 交互无回归） | 主代理自审 1 MAJOR（wrap-on 宽字符/tab 行尾 block cursor 消失）+ 评审员送达 4 MAJOR（弹窗锚点逻辑/显示行混用、wrap-on 每次编辑全量重建、render_line 每行重扫、gj/gk 真实映射零覆盖）/ 1 语义偏差（gj 落点未保留续行 cell 偏移）/ 0 blocker / 7 minor | ✅ 全修（`end == offsets[-1]` + 新增 `screen_anchor`（两弹窗改调）+ span 按行复用（50k 编辑 528→14 ms）+ `_line_expand_cache` 跨续行复用 + gj/gk 偏移保留 + 二分 `logical_to_display` + `tab_width` 入缓存键 + 架构文档 42→44/vim.py→1595；多项回归用例含负向 red→绿；六门禁 pyright 0 + pytest 全绿（10 skipped）+ 架构 44 + 覆盖率 93.14%（3920 passed） + 冒烟 124/124·1511·exit0（stress_rapid_toggles 时序伪影复核转绿）+ diffcheck 0 + changelog 0，全 exit 0；分支未推送未合入 master） | [2026-11-18-pr-review-feature-feat-soft-wrap.md](2026-11-18-pr-review-feature-feat-soft-wrap.md) |
| 2026-11-19 | **pr-review · `feature/feat-toggle-comment` 合并前评审 + 遗留 MINOR 闭环修复**（IKWNOG；`50702ec7..431ab4f3` 8 笔 / 34 文件 +1338−55；`Ctrl+/` 改注释、`Ctrl+Shift+/` 走 name-level 切键位；子代理模型一致性约束无法在 spawn 参数满足，主代理亲自评审） | ✅ APPROVE（REQUEST_CHANGES → 2 MAJOR 当轮修复转绿；遗留 2 MINOR 后续无人值守波次全闭环） | 2 MAJOR（`# `/`// ` 仅 marker 行首次 toggle 塌成空行不可逆；`/*  x */` 内侧多余空格剥层丢空白不可逆）/ 0 blocker / 2 minor（别名硬编码、命令忽略参数）+ 1 非缺陷（gcc 光标落点） | ✅ 全修（`680c3780` 严格形态判定 + 尾随空白外置，TDD 先红后绿 + 18 组边界矩阵 `BROKEN: []`；`47b12c09` 别名提升共享常量、`fa1fdd37` `:toggle-comment` 拒绝参数；门禁 pyright 0 + pytest 全绿 + 架构 45 + 覆盖率 93.15% + 冒烟复跑 124/124·1511·exit0（前几轮 sidebar flake）+ changelog 0，全 exit 0；分支未推送未合入 master） | [2026-11-19-pr-review-toggle-comment.md](2026-11-19-pr-review-toggle-comment.md) |
| 2026-11-20 | **全仓库多维扫描（只出 issue 文本，不改产品代码）**（本地 `master` `f7e34c34`；`multi-dim-review` 13 维度 / 5 只读分区审查员两波 fan-out + 主代理逐条回读与门禁亲跑） | ⚠️ REQUEST_CHANGES（0 BLOCKER / 1 MAJOR / 6 MINOR；4 Suspects / 5 Suggestions） | MAJOR = LSP 诊断热路径 `diagnostic_at` 全表扫描；MINOR = `move_entry` 自嵌套守卫、yaterc Unicode 分数、规则行数/守卫数漂移、嵌套 pytest 并行覆盖率 flake、文档索引/状态块失真 | 👀 仅生成 [issue 文本](../documents/full-repo-sweep-issue-brief.md)，修复另立计划；门禁 pyright 0 / 全量 pytest 0 / 架构 45 / 覆盖率 `-n 1` 93.09%·3962 passed（`-n auto` 1 flake）/ 冒烟 124/124·1511 / changelog 0 | [2026-11-20-full-repo-review.md](2026-11-20-full-repo-review.md) |
| 2026-11-26 | **全仓库多维度评审（只读，出评审记录不改产品代码）**（本地 `master` `b97a695c`；`multi-dim-review` 13 维度 / 12 个只读分区审查员四波 fan-out + 主代理逐条回读与探针实测 + 主代理亲跑门禁 + 3 名独立审核员反证） | ⚠️ REQUEST_CHANGES（0 BLOCKER / 5 MAJOR / 28 MINOR；6 Suspects / 25 Suggestions） | MAJOR = `buffer_completions` 每请求全文档并集 / `diff_words` 字符级 O(n·m) 占 UI 线程 / vim count 无上限 / 发布回滚只对 `RuntimeError` 生效 / 命令·动作·键位分派无异常边界（设计裁决项） | ✅ 修复已落地（评审轮自身零产品代码改动；其修复已随本分支后续修复轮落地，合并回 master 时销账，见本索引 2026-11-30 复核登记）；评审轮门禁 pyright 0 / 全量 pytest `-n auto` 0（4062 收集·0 failed·10 skipped）/ 架构 47 / 覆盖率 92.76% / 冒烟 128/128·1554 / changelog 0 | [2026-11-26-full-repo-review.md](2026-11-26-full-repo-review.md) |
| 2026-11-28 | **`feature/enh-full-repo-review` 合并前 pr-review（只读）**（HEAD `2f3d1b4d` / 基线 `master` / merge-base `54a65168`；24 提交、74 文件 +3143−227、3 次 master 合流；3 名同步只读审核员 + 主代理逐条反证 + 六门禁亲跑） | ⚠️ REQUEST_CHANGES（0 BLOCKER / 3 MAJOR / 19 MINOR） | 回滚体无异常隔离致半发布（`tools/release/cli.py:360-368`）/ `tag -d` 回滚分支零覆盖（`tests/test_release_cli.py:110`）/ 四笔越界提交归因失实（修复方案 D-6）；产品审核 2 MAJOR 反证撤回 | ⚠️ 暂不合并、待用户裁决；六门禁全绿：pyright 0 / pytest 4127 收集·0 failed / 架构 48 / 覆盖率 92.81% / 冒烟 128·1559 / changelog 0，`merge-tree` 无冲突 | [2026-11-28-pr-review-enh-full-repo-review.md](2026-11-28-pr-review-enh-full-repo-review.md) |
| 2026-11-30 | **`feature/enh-full-repo-review` 合并后多维评审闭环（13 维度，含当轮修复）**（HEAD `8af42acc` 合并后，口径 `f504aef4..HEAD` 53 文件；5 只读审查员两波 fan-out + 主代理逐条回读 + 六门禁亲跑 + `code-review-expert` 复轮回炉） | ✅ APPROVE（首轮 0 BLOCKER / 2 MAJOR / 15 MINOR，复轮 1 MAJOR / 4 MINOR，全当轮闭环；4 SUSPECT / 13 SUGGESTION 登记） | MAJOR = 面板 open 重绘时序缺口 / label 换行击穿一条目一行不变式 / 复轮主题×新鲜度守卫竞态 | ✅ 全修（`76d029be`/`c71348e8`/`f0da7316`）；pr-review M1–M19 遗留归零、D-15/D-16 闭合、D-11 维持待裁决 | ✅ 修复后六门禁全 exit 0（pyright 0 / 4172 passed·10 skipped / 架构 49 / 覆盖率 92.88% / 冒烟 129/129 / changelog 0）；分支未推送 | [2026-11-30-post-merge-review.md](2026-11-30-post-merge-review.md)，方案见 [post-merge-review-plan.md](../documents/post-merge-review-plan.md) |
| 2026-11-25 | **pr-review · `feature/enh-lsp-incremental-sync` 合并前评审**（IKXQFK；merge-base `1f0ee5a0`，起点 7 文件 +905−5；`pr-a` 零产出、`pr-b` 迟到交付 8 MINOR，主代理按 skill 六维度兜底并逐条复核） | ✅ APPROVE（0 blocker / 0 major） | 主代理自审 1 MINOR + `pr-b` 8 MINOR **全闭环**（参数化重试、抽重放助手、补 `test` 提交类型等） | ✅ 唯一合并前动作完成：`1098c28e` 合入 master `b97a695c`；终态六门禁全 exit 0（pyright 0 / pytest 4060 passed·10 skipped / 架构 47 / 覆盖率 92.75% / 冒烟 128/128 / changelog 0）；分支未推送未合入 master | [2026-11-25-pr-review-incremental-sync-acceptance.md](2026-11-25-pr-review-incremental-sync-acceptance.md) |
| 2026-11-25 | **code-review · `feature/enh-lsp-incremental-sync` 通用代码审查轮**（TRAE-code-review skill；merge-base `b97a695c` 对 master 无落后；主审查对照生产实现手工推演 + 2 独立验证员共识计分，0/2 剔除 1 候选） | ✅ APPROVE（0 blocker / 0 major） | 1 MINOR（wire 缝 `noqa: Any` 注释独立成行偏离行内约定，master 同病 1 处）**当轮闭环** | ✅ 已修（`94174a6f` 两处一并行内化；全量门禁见主计划 §10.6）；分支未推送未合入 master | [2026-11-25-code-review-incremental-sync-acceptance.md](2026-11-25-code-review-incremental-sync-acceptance.md) |
| 2026-11-26（分支局部） | **IKY0E8 quickfix 结果导航闭环评审**（`feature/enh-quickfix-nav`，基线 `b97a695c`（功能分支起点历史事实），范围至 `6808e062`；后续合并前 pr-review 范围口径为 `81170b8b..HEAD`；`code-review-expert` 交付完整报告 + 主代理逐条回读复核） | ✅ APPROVE（初评 REQUEST_CHANGES：3 BLOCKER / 6 MAJOR / 5 MINOR，其中 1 MINOR 误报撤回；修复后 blocker/major 归零） | BLOCKER = `:diagnostics` 旧断言未同步 / 新 action 未登记测试白名单 / 覆盖率门禁红；MAJOR = 六工厂契约漂移 / 搜索空批次语义矛盾 / `set_quickfix` 可选注入偏离 | ✅ 已闭环（`6808e062` 全修 blocker/major；`983b1e77` 闭环最后 1 MINOR，负向演练先红后绿；修复后重跑门禁全 exit 0：pyright 0 / pytest `-n auto` 4084 passed·10 skipped / 架构 48 / 覆盖率 92.83% / 冒烟 129/129·1575 checks / changelog 0） | [2026-11-26-quickfix-nav.md](2026-11-26-quickfix-nav.md)，方案见 [quickfix-nav-plan.md](../documents/quickfix-nav-plan.md) |
| 2026-11-26（分支局部） | **IKY0E8 合并前 pr-review**（`feature/enh-quickfix-nav`，基线 `81170b8b`，评审时点 HEAD `e242d38c`，门禁时点 HEAD `24fb1068`（其后仅纯文档回填）；3 名只读分域评审员 + 主代理逐条回读与门禁亲跑） | ✅ APPROVE（初评 REQUEST_CHANGES：0 BLOCKER / 6 MAJOR / 16 MINOR；修复后 blocker/major 归零） | 6 MAJOR = reveal 失败通道失效 / 空批次跨 provider 误隐藏 / 长行滚动单位错位 / references 先压栈后失败检查 / 双语手册 `:diagnostics` 输出屏过时 / 评审事实链基线漂移 | ✅ 全修（`2a67fe4b`/`9ca81da8`/`1bb955e0`/`5ee31927`/`24fb1068`；4 条设计/性能提示登记不修；门禁 pyright 0 / 全量 pytest `-n 1` exit 0 / 架构 48 / 覆盖率 92.82% / 冒烟 129·1575 / changelog 0） | [2026-11-26-pr-review-quickfix-nav.md](2026-11-26-pr-review-quickfix-nav.md)，方案见 [quickfix-nav-pr-review-plan.md](../documents/quickfix-nav-pr-review-plan.md) |
| 2026-12-06（分支局部） | **pr-review · `feature/fix-lsp-worker-teardown` 合并前评审**（merge-base `8f4f8d64` / HEAD `c48f7c58`，7 提交 / 6 文件 +703−8；`pr-review` review 模式 + `python-code-review` 六维度 + `code-review-expert` 强制自我批判，主代理逐条回读复核并亲跑门禁） | ✅ APPROVE（0 BLOCKER / 0 MAJOR / 1 MINOR，本轮回填） | 计划文档未回填第 7 笔 `c48f7c58` file-manager 守卫修复（范围陈述不一致） | ✅ 计划 §9.2/§9.4 已补齐提交序列与偏离理由；修复机理（`_drain_workers` 在 loop 存活期 cancel+await）、判死演练、CI stderr 零命中门禁均实证 | 六门禁全 exit 0：pyright 0 / pytest 4269 passed·10 skipped / 架构 49 / 覆盖率 92.81%·92.88% / 冒烟 129/129·1579/1579 / diffcheck 0；分支未推送 | [2026-12-06-pr-review-fix-lsp-worker-teardown.md](2026-12-06-pr-review-fix-lsp-worker-teardown.md)，方案见 [lsp-worker-teardown-plan.md](../documents/lsp-worker-teardown-plan.md) |
| 2026-12-15（分支局部） | **全仓 `Any` 消除闭环执行记录**（`feature/ref-any-elimination`，基线 `bd6d256c`；Wave 0–6 无人值守闭环 14 文件级提交 + 2026-12-15 types-lupa 后记；主代理亲跑门禁；执行事实按用户纠正落评审记录而非方案文档） | ✅ 门禁全绿（census 185 → 7，`ANY_REGISTRY` 10 → 7 键；pyright 0 / pytest 4384 passed·10 skipped / 架构 51 / 覆盖率 92.76% / 冒烟 129/129 / changelog 0） | 偏差注①–⑤：行级计数与计划类别预分配的重叠顺延（①③）、R9 省略 `*children`、R10 联合 4 成员、R12 覆盖 `pty_proc.py:449`（④⑤）等，逐条附实测依据 | ✅ 已闭环（合计 185 = 178 消除 + 7 保留；分支未推送） | [2026-12-15-any-elimination.md](2026-12-15-any-elimination.md)，方案见 [any-elimination-plan.md](../documents/any-elimination-plan.md) |
| 2026-12-15（分支局部） | **pr-review · `feature/ref-any-elimination` 合并前评审**（merge-base `bd6d256c`，评审时点 HEAD `063ba041`；`pr-review` review 模式，主代理逐条回读复核并亲跑门禁） | ✅ APPROVE（0 BLOCKER / 0 MAJOR / 3 MINOR） | 3 MINOR = manager.py 悬挂式签名 / parsing.py 字符串式 cast / read_message 注入缝 | 📌 按用户指令登记不修（可延后）；types-lupa 后记 `8cdd6bbf` 落地后门禁复跑全绿，未改变结论 | pyright 0 / 全量 pytest 全绿 / 架构测试全绿；分支未推送 | [2026-12-15-pr-review-any-elimination.md](2026-12-15-pr-review-any-elimination.md)，方案见 [any-elimination-plan.md](../documents/any-elimination-plan.md) |
| 2026-12-16（分支局部） | **IL1YIP file-watcher 闭环执行记录**（`feature/enh-file-watcher`，起点 `4d82e05a`；无人值守闭环 wave-1..4 执行事实：指纹基线 / OPTION_SPECS 选项 / `FileWatchFlows` + `DOCUMENT_RELOADED` / editor 接线 + `:reload` / 双语手册；回填去向纠偏随记录落地） | ✅ 门禁全绿（pyright 0 / pytest 4435 passed·10 skipped / 架构 51 / 覆盖率 93% / textual-pilot 冒烟三场景全过） | 偏差注 1–6：plan-b 清单外硬编码主代理兜底、plan-d 守卫同步、pymarkdownlnt 0.9.43 环境漂移（登记待办）、回填去向纠偏、覆盖率门自执法口径、plan-c 三处示意收敛，逐条附实测依据 | ✅ 已闭环（分支未推送；合并前评审见 [2026-12-16-pr-review-file-watcher.md](2026-12-16-pr-review-file-watcher.md)） | [2026-12-16-file-watcher.md](2026-12-16-file-watcher.md)，方案见 [file-watcher-plans/overview.md](../documents/file-watcher-plans/overview.md) |
| 2026-12-16（分支局部） | **pr-review · `feature/enh-file-watcher` 合并前两轮制复审**（起点 `4d82e05a`，评审时点 16 提交；首轮 `code-review-expert` REQUEST_CHANGES 1 major + 4 minor，主代理逐条回读复核；修复轮 4 笔提交后同一剧本两轮复审） | ✅ APPROVE（首轮 REQUEST_CHANGES → 修复后 0 blocker / 0 major / 1 minor 非阻塞登记：flow 层 reload 失败路径覆盖随下次触碰补齐） | MAJOR = `_apply` 快照基线判决竞态（自身 save 假阳性 / saveas 错对象，F1 双守卫修复 + 负向演练先红后绿）；4 minor = 静默 except / 会话级搜索误清 / 测试钉住缺口 / wave 记号撞车，全修 | ✅ 已闭环（修复提交 c4c30a66 / 589d2fd5 / 0be613fb / cde02032；复审门禁 pyright 0 / pytest 4455 tests·10 skipped / 架构 51 / 覆盖率 93% / 冒烟 129·1579；用户指令后遗留 minor 补齐 `4232f8ea`——flow 层 reload 失败路径覆盖 99%，全部发现清零；期间用户合并 master `bf27bf26` 进分支 `d789c165`，合并后全量回归绿；分支未推送） | [2026-12-16-pr-review-file-watcher.md](2026-12-16-pr-review-file-watcher.md)，修复方案见 [file-watcher-review-fixes-plan.md](../documents/file-watcher-review-fixes-plan.md) |
| 2026-12-16（分支局部） | **pr-review · `feature/fix-smoke-worker-teardown` 合并前评审**（parent master `4d82e05a`，口径 `62c5f425..c0a16a9e` 7 提交 / 9 文件；CI py3.12 冒烟 stderr 门禁双 needle 红的修复；`code-review-expert` 只读评审 + 运行时负向红绿实证 + Textual 8.2.8 上游源码逐点核对） | ✅ APPROVE（0 BLOCKER / 0 MAJOR / 1 MINOR 当轮闭环：git-commit-message §5 补录 `build` 类型） | 根因链：补全防抖裸 `call_later` 句柄在拆解窗口触发 → spawn 落 drain 快照后 → `ensure_client` 无视 `_shutting_down` 新建客户端裸任务 → 循环关闭 pending 销毁；修复 = App 级 spawn 闸门（`_shutdown_started` + `run_worker` `start=False`）+ LSP 三处旗标门控 + `editor._mounted` 提前回翻 | ✅ 全当轮闭环；门禁 pyright 0 / pytest `-n auto` 0 / 架构 51 / 覆盖率 92.77% / 冒烟 `--jobs 4` 与串行均 129/129·1579/1579 且 **stderr 0 字节** / changelog 0；计划外发现 = pymarkdownlnt 0.9.43 MD012 上游回归（钉 `==0.9.41`）+ 行数守卫两处同步（1275/1013） | [2026-12-16-pr-review-fix-smoke-worker-teardown.md](2026-12-16-pr-review-fix-smoke-worker-teardown.md)，方案见 [fix-smoke-worker-teardown-plan.md](../documents/fix-smoke-worker-teardown-plan.md) |
| 2026-12-18（全仓） | **IL3XKW 全仓库架构审核（issue 原文转录）**（基线 master `23290414`；两并行取证面 + 规则文档三方核对；6 MAJOR + 10 MINOR + 5 正面确认项，含优先级建议） | 📌 审核发现登记（转录只读，修复排期不放入本记录） | M1 组装层膨胀 / M2 键位守卫 7 连复制 / M3 UI_FROZEN 冻结退化 / M4 体量豁免失效 / M5 三方同步漂移 / M6 规则编年史化；m1–m10 小项与实测偏差见转录文 | ✅ 修复闭环完成：`feature/ref-arch-audit` HEAD `c47e6ae5`（未合并未推送），方案见 [arch-audit-plans/overview.md](../documents/arch-audit-plans/overview.md)，执行记录见下行 | [2026-12-18-arch-audit-il3xkw.md](2026-12-18-arch-audit-il3xkw.md) |
| 2026-12-18（全仓） | **IL3XKW 修复闭环执行记录**（`feature/ref-arch-audit`，基线 `23290414`，收尾 HEAD `c47e6ae5` 共 16 提交；wave-1..4 九子计划 + 两轮评审迭代；无人值守，未合并未推送） | ✅ 门禁全绿（pyright 全量 0 / pytest 全量 / 覆盖率 92.87%≥75 / 架构守卫 56 / smoke 129/129；两轮评审 blocker/major 清零） | 16 项全闭环：editor 1060→1016（冻结）/ manager 1275→1008 / 规则 908→409 / UI_FROZEN 15→12 / 守卫 51→56 / test_lsp 拆分守恒；偏差与裁决登记见记录 §五 | [2026-12-18-arch-audit-fixes.md](2026-12-18-arch-audit-fixes.md) |
| 2026-12-20（分支局部） | **pr-review · `feature/ref-arch-audit` 合并前评审**（基线 `23290414`，评审时点 HEAD `0544fcb2` 共 16 提交 / 73 文件 +9177−5292；`pr-review` review 模式，两并行取证面 + 主代理逐项回读复核并亲跑五道门禁） | ✅ APPROVE（0 BLOCKER / 0 MAJOR / 4 MINOR / 1 nit + 1 观察项，均不阻塞合并） | MINOR = compose docstring 失真（`editor_compose.py:9-12` "tests never reach" 与 test_editor_assembly 实际触碰矛盾）/ #55 预算守卫不数 `**kwargs` / keymap·theme·shell `:set` 新文案无直接断言 / completion_flows theme 允许键遗留；nit = highlighting 缺机制注记；观察 = #52 偿还镜像不验兑现（设计边界） | 📌 登记不修（随下次触碰偿还）；门禁 pyright 0 / pytest 4501 tests·10 skipped / 架构 56 / 覆盖率 92.79% / 冒烟 129/129·1579；分支未推送未合并 | [2026-12-20-pr-review-arch-audit.md](2026-12-20-pr-review-arch-audit.md)，方案见 [arch-audit-plans/overview.md](../documents/arch-audit-plans/overview.md) |
| 2026-12-18（全仓） | **全仓架构评审（修复合入后的现状复核，arch-review）**（基线 `master` @ `0198f0ba`；A1–A4 / B1–B4 / C1–C6 / D1–D4 / E1–E5 分域 + P0/P1/P2 建议分级；评审记录只读，修复排期不入记录） | 📌 评审记录（附 2026-12-20 现状附记 §8） | P0 = worker 生命周期无执法 / R8·R9·R10 零守卫 / 文档改动免 CI；P1 = 守卫计数漂移六连 / `session_snapshot.py` 规则 0 提及 / wiki 行号锚漂移 / 索引失能 / `type: ignore` 无登记面；C4 账本 21 未销 / C5 索引断言二手未实证 | ✅ 修复闭环：`feature/ref-arch-review-closure`（方案见 [arch-review-closure-plan.md](../documents/arch-review-closure-plan.md)，执行记录见下行） | [2026-12-18-arch-review.md](2026-12-18-arch-review.md) |
| 2026-12-21（分支局部） | **arch-review 闭环执行记录 + pr-review · `feature/ref-arch-review-closure` 合并前评审**（基线 `0198f0ba`，16 笔闭环提交（e8b3194d）+ 2 笔评审修复（f95473cc / f26817f4）+ 2 笔 MINOR 收口（c070edfb 起）；无人值守，守卫 51→64） | ✅ APPROVE（初评 REQUEST_CHANGES：1 BLOCKER = docs-consistency job 装 `-e .` 却跑 pytest，干净 runner 必挂；修复后 0 BLOCKER / 0 MAJOR） | BLOCKER 经干净 venv 实测坐实并修（`.[dev]` + `test_gate_config` 守卫防回退）；MINOR = `LINE_SUFFIX_RE` 逗号行锚不剥离（注释与实现不符）/ 评审 README 索引漏登本文件与 2026-12-18 记录；nit = `resolve_target` `.trae` 前缀未按路径段锚定，全修 | ✅ 门禁全绿（pyright 0 / pytest 4508 passed·10 skipped / 架构 64 / 覆盖率 92.8% / 冒烟 129/129；`tools.docs.index` 实测 670 篇·已登记死链 179 处按存量裁定保留）；分支未推送未合入 | [2026-12-21-pr-review-ref-arch-review-closure.md](2026-12-21-pr-review-ref-arch-review-closure.md)，方案见 [arch-review-closure-plan.md](../documents/arch-review-closure-plan.md) |
| 2026-12-26（分支局部） | **IL678W 文件编码与换行符支持闭环评审**（`feature/feat-file-encoding-eol`，起点 `0d284d69`；wave-1..4 最小波次提交 + `code-review-expert` 13 维只读评审 + 迭代波；无人值守，未推送未合并） | ✅ 初评 REQUEST_CHANGES（0 BLOCKER / 1 MAJOR / 4 MINOR）→ 迭代全闭环 | MAJOR = `chunked.py` 长行分块逐字节 O(n²)（`6e41bdf6` 线性化，1 MiB 实测 8.836s→0.0035s）；MINOR = `line_endings` 双份副本 / `_dominant_eol` 死代码 / 4 组覆盖缺口 / 方案执行记录回填，全修 | ✅ 门禁全绿（pyright 0 / pytest 4589 passed·10 skipped / 架构 64 / 覆盖率 92.86% / 冒烟 129/129·1579/1579 / changelog 0） | [2026-12-26-file-encoding-eol.md](2026-12-26-file-encoding-eol.md)，方案见 [file-encoding-eol-plans/overview.md](../documents/file-encoding-eol-plans/overview.md) |
| 2026-12-27（分支局部） | **pr-review · `feature/feat-editorconfig` 合并前评审**（merge-base `c4ec53c9`，29 文件 +3464−51；L0 解析器 / 保存策略 / 应用 / diagnostics 来源 / 参考列 / 5 新测试文件 +1078 行 / 双语文档与架构守卫 #65） | ⚠️ REQUEST_CHANGES（0 BLOCKER / 1 MAJOR / 3 MINOR）→ 修复全闭环 | MAJOR = `[]]` / `[]-]` POSIX 字符类首 `]` 被当结束符导致 `re.PatternError` 崩打开文件路径；MINOR = `root` 在节内仍生效 / `[!]` 退化 `[^/]` / 参考列按单元格而非字符计数 | ✅ 全处置（负向演练 4 用例先红后绿：首 `]` 作字面成员 + `re.error` 兜底 + `root` 仅前导段生效；cell 口径按原计划保持并在双语手册登记近似说明；复审新出 2 MINOR（类内 `[`/`&`/`--` 触发 `re` FutureWarning、900 层花括号递归 `RecursionError`）亦当轮先红后绿闭环，66429 组模糊模式零告警零异常；终态门禁 pyright 0 / pytest `-n auto` exit 0 / 架构 65 / 覆盖率 92.92% / 冒烟 129/129 / changelog 0） | [2026-12-27-pr-review-editorconfig.md](2026-12-27-pr-review-editorconfig.md)，方案见 [editorconfig-plan.md](../documents/editorconfig-plan.md) |
| 2026-12-28 | **multi-dim-review · r4 全仓 13 维审计**（`master` @ `a67b5810`；`yate/` 188 文件 / 48k 行；五路只读读者扇出 + 主代理逐条复证 + 六门禁亲测；r3 后首次全仓扫尾，重点覆盖 encoding/chunked/editorconfig/file-manager/soft-wrap 新增面；同日 `!170` EditorConfig 合并后复核〔基线 `c4ec53c9..a67b5810`，31 文件 +3704−51，0 BLOCKER / 4 MINOR 其中 1 项登记不修，前轮 4 项闭环实测有效〕已并入其附录） | ⚠️ REQUEST_CHANGES（0 BLOCKER / 1 MAJOR / 7 MINOR） | MAJOR = `decode_probe` 64KiB 探测截断在多字节序列中间 → UTF-8 大文件整体误判 GBK/gb18030（活探针坐实，违反 IL678W"全量与分块结论一致"目标，非已登记权衡）；MINOR = 多点删除 O(k²) 与插入侧优化不对称 / `UI_FROZEN_FILES` 10 处陈旧超登记 / 规则 §二 L2"不直连 LSP"与 R3 白名单矛盾 / 9 处 `# pyright: ignore` 违 §4.2 禁令且无登记面 / save 双 split / replace_all 全行表扫描 / completion 越界键物化扫描；附录 MINOR = `insert_final_newline=true` 折叠尾部换行串（登记不修）/ view.py `in_pad` 死条件 / `_CACHE.pop` 竞态 / 用例名与回放相反 | 六门禁全绿实测（pyright 0 / pytest exit 0 / 架构 65 / 覆盖率 92.97% / 冒烟 129/129·1579/1579 / changelog 0）；README §一 未闭环项 13 行逐条复核（#32 标记陈旧、#81 可销账）；四登记表双向活体零死键；11+4 条候选反证排除留痕 | [2026-12-28-full-repo-audit-r4.md](2026-12-28-full-repo-audit-r4.md) |
| 2026-12-30（分支局部） | **dead-code-sweep 全仓死代码清扫执行记录**（`feature/ref-dead-code-sweep`，基线 master `61aee759`；无人值守闭环：AST 探针 516 文件 / 126 候选 → 12 组 28 符号删除 + 98 项契约保留 → wave-1/2 执行 + `code-review-expert` 评审迭代） | ⚠️ REQUEST_CHANGES（1 BLOCKER / 0 MAJOR / 2 MINOR / 2 SUGGESTION）→ 迭代全闭环 | BLOCKER = `SpecInputs.pkg_path` 误删活码（`.spec` 消费面在 `.py` 探针盲区，两 PyInstaller 构建入口必崩），全额撤回 `609dd940` + 双向成员守卫与负向演练 `8a0c7d50`；MINOR = 评审 README 索引漏登（本行）+ 计划路径基准，全修；SUGGESTION = 记录口径表述（修）/ 提交 scope 命名（登记不修） | ✅ 门禁全绿（pyright 0 / pytest 4671 passed·10 skipped / 架构 65 / 覆盖率 92.90% / 冒烟 129/129·1579/1579；评审修复与收尾后用户指令撤回 icons/chords 两组 `2645e6bd`〔实删 9 组〕后均复跑全绿；分支未推送未合并） | [2026-12-30-dead-code-sweep.md](2026-12-30-dead-code-sweep.md)，方案见 [dead-code-sweep-plan.md](../documents/dead-code-sweep-plan.md) |
| 2026-12-31（全仓） | **架构与文件结构评审**（`master` @ `15af93a5`，v0.2.20；`yate/` 188 模块 54,875 行 + `tests/` 233 文件 96,420 行 + `tools/` 94 模块 + `pack/` + 双套 CI + `.trae/` 治理语料 + 根级双语文档；文件扫描 / AST / `git` 取证 / 守卫套件局部实跑；只读评审，未动仓库文件；修复排期不入记录） | ✅ 分层通过（65 守卫全绿、`UPWARD_EDGES_FROZEN` 空集、`flows/` 零 Editor/App 句柄、`.trae/rules` 192 处路径引用仅 3 处刻意反例、21 个 `.tcss` 全有字面 loader） | 4 P1 + 8 P2：P1-1 `tools.pack icon` 默认源 `yate/yate.jpg` 不存在且 `yate/yate.png` 全仓 0 引用（实跑坐实）；P1-2 README/FEATURES 结构段 10 处失真 + 随包死链 `editor_components/theme.py`；P1-3 widget 冻结只扫 `flows/`（名单外 35 条）；P1-4 `.trae` 占 52.4% 受控文件、索引 582 vs 实测 686、状态块覆盖 25%、归档约定裁定"存量不迁"；P2-5 800 行阈值被当目标（16 文件贴线，`session.py` 797）；P2-6 函数级零预算（`register_commands` 536 行）；P2-7 `tests/` 平铺 233 文件且 `test_app_*` 表达 harness；P2-8 分层/子包判据不统一；P2-9 24% 源文件含内部编号；P2-10 架构契约寄放 IDE 目录、`.qwen` 靠用户全局忽略兜底；P2-11 README-only 提交零检查 + `docs/**` 死条目；P2-12 规范行号锚点漂移（`client.py:76` 实为 `:104`） | ⬜ 待用户批准修复范围（方案见 [architecture-review-fixes-plan.md](../documents/architecture-review-fixes-plan.md)，分 wave-a/b/c 三波）；上一轮 2026-12-18 的 P0/P1 已逐条实测确认闭环，本轮为新一轮 | [2026-12-31-architecture-review.md](2026-12-31-architecture-review.md) |

**状态图例**：✅ 已全修 ｜ 🟡 部分待修 ｜ ⬜ 已失效 ｜ ➖ 不适用

---

## 三、附录 A：原 `review.md` 章节 → 新文件映射表

| 原 `review.md` 章节（顶层 `##`） | 原行号区间 | 新文件 |
|---|---|---|
| `# yate Code Review`（文件标题） | 1 | 本文件（索引标题） |
| `## 历史问题` | 3–6 | `legacy-issues.md` |
| `## 日志/devtools 桥接评审（fix/logging-tracing-wt）— 2026-09-27`（首次，分支评审） | 8–57 | `2026-09-27-devtools-bridge.md` |
| `## 日志/devtools 桥接评审（fix/logging-tracing-wt）— 2026-09-27`（第二节，PR #28 AI 审查） | 61–97 | `2026-09-27-pr28-devtools-bridge.md` |
| `## Windows Terminal 键位失效（IKH1RA）— 2026-09-26` | 101–123 | `2026-09-26-wt-keybinding-ikh1ra.md` |
| `## 全量代码审查 — 2026-09-16`（含 Critical / Suggestion / Nice-to-have 三个子节） | 126–426 | `2026-09-16-full-review.md` |
| `## 全量代码审查 — 2026-09-23` | 428–448 | `2026-09-23-full-review.md` |
| `## 已失效条目` | 451–461 | `2026-09-23-invalidated-items.md` |
| `## 冒烟补场景调查 — 2026-09-23` | 464–483 | `2026-09-23-smoke-scenarios.md` |
| `## 补全弹窗按键放行修复的附带发现 — 2026-09-23` | 487–503 | `2026-09-23-completion-popup-race.md` |
| `## 测试 mock 目标核对 — 2026-09-23` | 507–532 | `2026-09-23-test-mock-audit.md` |
| `## PR #13 审查修复 — 2026-09-24` | 536–601 | `2026-09-24-pr13-review.md` |
| `## 全量代码审查 — 2026-09-24（issues/appprotocol-refactoring 分支）` | 605–984 | `2026-09-24-appprotocol-refactoring-review.md` |
| `## 复审补充（logs.py）— 2026-09-24` | 988–1010 | `2026-09-24-logs-review.md` |
| `## 复审补充 — 2026-09-25` | 1014–1058 | `2026-09-25-recheck-supplement.md` |
| `## Python 3.12 升级迁移审查 — 2026-09-26` | 1062–1123 | `2026-09-26-py312-upgrade.md` |
| `## readonly feature 评审（两轮）— 2026-09-26` | 1127–1235 | `2026-09-26-readonly-feature.md` |
| `## Gitee PR #26 评审（键位修复分支）— 2026-09-27` | 1237–1283 | `2026-09-27-pr26-keybinding.md` |

**原独立文件改名：**

| 原文件（`.trae/issues/`） | 新文件（`.trae/reviews/`） |
|---|---|
| `review_20260926.md` | `2026-09-26-full-project-review.md` |
| `review_20260927.md` | `2026-09-27-tcss-split.md` |
| `review_keybinding_20260927.md` | `2026-09-27-keybinding-branch-review.md` |
| `review_ui_refine_20260927.md` | `2026-09-27-ui-refine.md` |

---

## 四、附录 B：遗留问题（需主代理决策）

1. **`legacy-issues.md` 无日期**：原 `## 历史问题` 章节未记载任何日期（两条早期 UX 问题，
   早于 2026-09-16 首次全量审查），故未按 `YYYY-MM-DD-` 前缀命名。
   **（2026-09-29 决策：保持现状**——文件名保留 `legacy-issues.md` 不加日期前缀**）**。
2. ~~仓库内仍有 3 处指向旧路径 `.trae/issues/review.md` 的引用~~
   **（2026-09-29 已修复**：三处均已改为指向 `.trae/reviews/2026-09-24-pr13-review.md`，
   以 `tools/changelog/zh_overrides.json` 为源修改并重新生成全部四个 changelog 目标，
   `python -m tools.changelog check` 通过；同时按 d66ace9 惯例回填合并后新出现的
   8 个提交的中文摘要，缺译 112 → 104，剩余均为 v0.2.6 之前积压**）**：
   - `CHANGELOG.zh.md`（已重新生成）
   - `yate/resources/changelog.zh.md`（已重新生成）
   - `tools/changelog/zh_overrides.json`（源）
3. **同日同名章节**：原 `review.md` 中「日志/devtools 桥接评审（fix/logging-tracing-wt）— 2026-09-27」
   出现两次且标题完全相同（前者为分支评审，后者为 PR #28 AI 审查），拆分时按内容区分为
   `-devtools-bridge` 与 `-pr28-devtools-bridge` 两个文件，未合并。
