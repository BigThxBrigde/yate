# 2026-12-30 dead-code-sweep 执行记录

无人值守全仓死代码清扫的执行与复测事实记录。方案与判定口径见
[dead-code-sweep-plan.md](../documents/dead-code-sweep-plan.md)（`feature/ref-dead-code-sweep`
分支，parent `master`）；本记录只登记执行结果、实测门禁数字与偏离项，不排期。

## 一、执行结果

- 删除总量：计划 12 组 / 28 个符号 / 13 个文件改动；#10 组（`SpecInputs.pkg_path`）经评审
  轮判 blocker 撤回（§四），#2（icons.py 11 glyph）与 #4（chords.py 6 VK）按用户指令撤回
  （§五），实删 9 组；另有 1 笔守卫强制要求的登记表回填。
  明细见计划 §4.1 删除清单，逐组死亡证据（AST + 全仓词边界 grep 双口径）在方案落盘前已复核。
- 文档面 / 注释面 / 死模块 / 归档资格的扫描结论与计划 §3.2、§4.2、§4.3 一致：
  死模块 0、死文件面 0、注释掉的代码块 0、本轮可归档目录 0；98 项契约类误报全数保留。
- 临时探针（`probe_dead_defs.py` 等 5 个 worktree 根文件）已删除。
- 提交序列（单笔单语义）：`07f9c487` 计划落盘 → `ca248e45` wave-1（yate/ 6 组）→
  `ab009a38` wave-2（tools/pack/tests 6 组）→ `f1240537` 行数登记回填 → 本记录。

## 二、全量门禁实测（worktree 独立 `.venv`；门禁逐项串行执行，pytest 内部 `-n auto` 并行）

| 门禁 | 命令 | 实测 |
| --- | --- | --- |
| 静态类型 | `python -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations |
| 全量测试 | `python -m pytest tests/ -q -n auto` | 退出码 0（4671 passed, 10 skipped，覆盖率高镜口径） |
| 架构守卫 | `python -m pytest tests/test_architecture.py -q` | 65 项守卫全绿（评审轮另在 `test_pack_spec.py` 补 3 项 spec 成员守卫，含负向演练） |
| 分支覆盖率 | `python -m pytest tests/ --cov=yate --cov-branch -n auto` | 92.88%（门槛 75） |
| 冒烟 | `python -m tools.smoke_test run --jobs 4` | 129/129 场景，1579/1579 checks，退出码 0 |

## 三、偏离登记

1. **验收命令中的测试文件名与实际不符**（计划 §五 wave 表，撰写时未逐一核对存在性）：
   `test_lsp_manager.py` 实为 `test_lsp_manager_lifecycle.py`；`test_keymaps.py` 不存在，
   以 `test_keyproto.py` 等替代；`test_mdlint_batch.py` / `test_mdlint_cli.py` 实为
   `test_mdlint*.py` 三件套。执行时按实际文件名重跑，覆盖率与结论不受影响。
2. **wave-1 连带登记回填**：`editor_lsp/manager.py` 在体量豁免名单内，删除
   `TRIGGER_CHARACTER` 后实测 1007 行，`SIZE_EXEMPT_LINE_COUNTS` 由 1008 回填为 1007
   （守卫 `test_size_exemption_line_counts_match_source` 强制）。计划 §六「纯删除不触碰
   行数豁免面」的判断对该文件不成立，属计划遗漏，非范围夹带。
3. **门禁并行负载下的一次冒烟抖动**：首轮三路并发（pyright + 全量 pytest + 冒烟）时
   `vim_registers_text_objects::ciw_back_to_normal` 红一次（expected `NORMAL`，actual
   `INSERT`）。串行单场景 `--repeat 5` 全过，独占负载全量冒烟复跑 129/129，判定为
   资源竞争时序抖动，与本轮删除无关联（本轮未触碰 vim 状态机路径）。

## 四、评审轮（code-review-expert）

分支级 13 维评审（`git diff master...HEAD`，评审时点 5 提交 / 16 文件 +241−101）结论：
REQUEST_CHANGES（1 BLOCKER / 0 MAJOR / 2 MINOR / 2 SUGGESTION），迭代后全部闭环。

- **BLOCKER（已修复）**：`SpecInputs.pkg_path` 误删活码——`pack/yate.spec:74` 与
  `pack/yate-onefile.spec:63` 经 `inputs.pkg_path("__main__.py")` 消费该方法，`.spec`
  不在 `.py` 探针扫描面（pyright 只扫 `.py`、pytest 不执行 spec、既有守卫只查字段不查
  方法，三重盲区叠加，292 项定向测试全绿而构建入口已坏）。处置：全额撤回（`609dd940`，
  `pack/_common.py` 与 `tests/test_pack_spec.py` 恢复至与 master 逐字节一致）+ 补双向
  AST 守卫与负向演练（`8a0c7d50`）。计划 §4.1 #10 行与 §八 D2 已同步登记撤回。
- **MINOR（已修复）**：评审 README 索引漏登本记录（本轮补行）；计划文档 2 处行内路径
  基准不符 doc-conventions §五（本轮改为文档位置相对路径）。
- **SUGGESTION（1 修 1 登记）**：本记录 §二 表头口径表述已改写为「门禁逐项串行执行，
  pytest 内部 `-n auto` 并行」；`refactor(tools)` 提交 scope 与 tools/pack/tests 三域
  改动面不完全一致属命名精度问题，历史提交不改写，登记留档。
- 其余 11 组删除（评审时点）经评审全仓 grep（`.py` + `.spec`/`.md`/`.lua`/`.tcss`/
  `.example`）+ `getattr`/裸值扫描反证排除，无误删；`manager.py` 行数回填实测一致（1007）。
  其后 #2/#4 两组经用户指令撤回（§五）。
- **终态门禁**（评审修复后重跑）：pyright 全量 0 / 全量 pytest 4671 passed·10 skipped /
  架构 65 + pack_spec 35 全绿 / 覆盖率 92.88%（门槛 75）/ 冒烟 129/129·1579/1579。

提交序列（补充）：`609dd940` blocker 修复、`8a0c7d50` spec 成员守卫、`50dc80f1` 评审轮文档同步。

## 五、用户指令撤回（收尾后）

2026-12-30 收尾汇报后，用户指示恢复 icons.py 与 chords.py 两组删除（「revert icons 和
chords」）：11 个 glyph 常量与 6 个 VK 常量原样恢复至 master 内容（`2645e6bd`），实删
降为 9 组。全量门禁复跑全绿：pyright 0 / pytest 4671 passed·10 skipped / 架构 65 +
pack_spec 35 / 覆盖率 92.90% / 冒烟 129/129·1579/1579。计划 §4.1 #2/#4 行与 §八 D3
已同步登记。
