# 2026-12-30 dead-code-sweep 执行记录

无人值守全仓死代码清扫的执行与复测事实记录。方案与判定口径见
[dead-code-sweep-plan.md](../documents/dead-code-sweep-plan.md)（`feature/ref-dead-code-sweep`
分支，parent `master`）；本记录只登记执行结果、实测门禁数字与偏离项，不排期。

## 一、执行结果

- 删除总量：12 组 / 28 个符号 / 13 个文件改动（wave-1 `yate/` 20 符号、wave-2
  `tools/pack/tests` 8 符号），另有 1 笔守卫强制要求的登记表回填。
  明细见计划 §4.1 删除清单，逐组死亡证据（AST + 全仓词边界 grep 双口径）在方案落盘前已复核。
- 文档面 / 注释面 / 死模块 / 归档资格的扫描结论与计划 §3.2、§4.2、§4.3 一致：
  死模块 0、死文件面 0、注释掉的代码块 0、本轮可归档目录 0；98 项契约类误报全数保留。
- 临时探针（`probe_dead_defs.py` 等 5 个 worktree 根文件）已删除。
- 提交序列（单笔单语义）：`07f9c487` 计划落盘 → `ca248e45` wave-1（yate/ 6 组）→
  `ab009a38` wave-2（tools/pack/tests 6 组）→ `f1240537` 行数登记回填 → 本记录。

## 二、全量门禁实测（worktree 独立 `.venv`，串行复跑口径）

| 门禁 | 命令 | 实测 |
| --- | --- | --- |
| 静态类型 | `python -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations |
| 全量测试 | `python -m pytest tests/ -q -n auto` | 退出码 0；总数以覆盖率高镜为准（4668 passed, 10 skipped） |
| 架构守卫 | `python -m pytest tests/test_architecture.py -q` | 65 项守卫全绿 |
| 分支覆盖率 | `python -m pytest tests/ --cov=yate --cov-branch -n auto` | 92.90%（门槛 75；纯删除后较前上升） |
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
