# 2026-11-30 `tools/probes` 移除合并前评审

范围：分支 `feature/ref-remove-probes` 相对 `master` 的 3 笔提交
（`7daefe04` → `20b9449f` → `c78cbc2f`；评审时 `fbe557e4` 尚未产生）。
规范来源：`.trae/documents/remove-probes-plan.md` 与
`.trae/documents/remove-probes-plans/overview.md`。
评审方式：按 `.trae/agents/code-review-expert.md` 剧本执行；`python-code-review` skill
在运行时不可用，按剧本内建流程回退，未阻塞。评审为只读，未修改仓库文件。

## 结论

**APPROVE**。0 blocker / 0 major；3 minor 已修复（见下），1 项基线存量漂移登记另案。

## 发现

### [minor] `.editorconfig:52` 活跃配置注释指向已删目录

原文 `# PowerShell scripts (pack/, tools/probes/).`；实测跟踪的 `.ps1` 只剩
`pack/pack.ps1`，属活跃配置中的悬空引用。该文本在 master 基线已存在，且不影响门禁，
初版按 major 上报后在强制自我批判中降为 minor。

### [minor] `.trae/documents/remove-probes-plans/remove-probes-config-plan-b.md:39,50` 判据不可达

文档写「48 passed」，实测架构测试为 49 passed。该数字是本分支新增方案文档引入的
判据缺陷，与基线漂移分开计。

### [minor] `tests/test_architecture.py:437` 豁免集合注释仍写 6 sites

`NON_ASCII_COMMENT_EXEMPT` 删除探针条目后实测 5 条，规则文档两处已同步为「5 处」，
同文件注释遗漏。守卫只做成员查询、不断言数量，无功能影响。

### [minor] 登记项：架构守卫表计数漂移

master 与 HEAD 的 `tests/test_architecture.py` 均有 49 个 `def test_`，差异用例
`test_support_mouse_gate_after_forward_would_fail_the_guard` 来自基线提交
`e06e99b3`；`.trae/rules/architecture-boundaries.md` 守卫表仅 48 行。本分支对
`tests/test_architecture.py` 只删除 2 行豁免条目，零测试函数增删，故判定为基线
存量漂移，不在本任务范围修正。初版拟报 major，自我批判后降为登记项。

## 强制自我批判摘要

- 删除误报 4 项：`_PROBE_FRAMES` 帧数据未改（来源语义保留）、pyright 排除项去除后
  仍零诊断、非 ASCII 守卫删豁免后仍成立、无越界改动或误删。
- 降级 2 项：`.editorconfig` 悬空注释由 major 降 minor（基线已存在、无功能影响）；
  架构计数由 major 降为登记项（本分支零测试增删）。
- 合并 1 项：`.editorconfig` 验收搜索面缺漏并入同一发现，不重复计数。

## 任务核对项

| 核对项 | 结论 |
|---|---|
| 活跃源码 / 配置 / 规则无悬空引用 | 评审时 `.editorconfig` 命中 1 处（已列为 minor），其余面零命中 |
| pyright 去排除后零诊断 | 通过，0 errors / 0 warnings / 0 informations |
| 非 ASCII 守卫与规则条目数 | 守卫通过；规则文档两处为 5，代码注释一处仍为 6（已列为 minor） |
| 键位注释改写保语义 | 通过，六个帧字面量逐字未变 |
| 越界 / 误删 / 行为回归 | 未发现，改动全集与方案声明逐项吻合 |
| 49 vs 48 归属 | 基线存量漂移，非本分支引起，不在本任务修正 |

## 门禁实测（退出码）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| `pytest tests/ -q -n auto` | 无失败 | 0 |
| `pytest tests/test_architecture.py -v` | 49 passed | 0 |
| `pytest tests --cov=yate --cov-branch --cov-fail-under=75 -n auto` | 92.89% | 0 |
| `tools.smoke_test run --jobs 4` | 129/129 场景，1580/1580 checks | 0 |
| `tools.changelog check` | OK | 0 |

（评审运行在 cmd.exe 环境，PowerShell 命令经显式调用执行，语义一致。）
