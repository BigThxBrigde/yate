# 2026-12-06 pr-review · `feature/fix-lsp-worker-teardown`

- 分支：`feature/fix-lsp-worker-teardown`（parent `master`，merge-base `8f4f8d64`）
- 评审时点 HEAD：`c48f7c58`；分支共 7 笔提交
- 范围：`git diff master...HEAD` — 6 文件 / +703−8
  （`.github/workflows/test.yml`、`.trae/documents/lsp-worker-teardown-plan.md`、
  `tests/test_git_file_manager.py`、`tests/test_lsp_worker_teardown.py`、
  `yate/app.py`、`yate/editor_components/file_manager/screen.py`）
- 模式：`pr-review` skill `review` 模式 + `python-code-review` 六维度框架
- 唯一规范来源：[`lsp-worker-teardown-plan.md`](../documents/lsp-worker-teardown-plan.md)；
  规则权威来源：[`.trae/rules/`](../rules/)
- 执行：`code-review-expert` 子代理独立评审（含强制自我批判）+ 主代理逐条回读复核、
  门禁亲跑。

**Overall: APPROVE** — 0 BLOCKER / 0 MAJOR / 1 MINOR（本轮已回填），可合并；合并决策由人工裁定。

## 一、发现与处置

### [MINOR] 计划文档未回填第 7 笔提交 `c48f7c58`

- 问题：计划 §0 声明产品代码改动仅 `yate/app.py`（+ 可选 harness），
  §9.2 偏离记录与 §9.4 提交序列均未提及用户指定借道本分支合入的
  `c48f7c58 fix(file-manager): guard deferred cursor restore with DOM attachment`。
  该提交实际改动 `screen.py` 与 `tests/test_git_file_manager.py`，与 LSP worker
  teardown 主题独立；文档作为“唯一规范来源”存在范围陈述不一致。
- 证据：`git log master..HEAD` 为 7 笔，计划 §9.4 原只列 6 笔；对计划全文检索
  `c48f7c58|is_attached|file-manager|is_mounted` 原命中 0。
- 处置：本轮在计划 §9.2 补登偏离理由、§9.4 补为 7 笔完整序列；代码本身正确
  （`is_attached` 判死已实证），无需修改产品代码。
- 降级说明：初版曾考虑按 MAJOR 报“超出计划范围的产品改动未评审”，但改动正确、
  有回归用例、门禁全绿且用户任务书已指定借道，故定为文档一致性 MINOR。

## 二、评审员强制自我批判（主代理复核后维持）

| 初版候选 | 反证结论 | 状态 |
|---|---|---|
| `_drain_workers` 超时残留 pending task（MAJOR） | `app.py` 超时 warning 是计划 R-2 明确登记的防挂死兜底 | 删除 |
| CI `text=True` / 空 stderr 解码失败（MAJOR） | 冒烟输出实测零非 ASCII；空文件零命中通过是正确行为 | 删除 |
| 零命中门禁在 smoke 失败时跳过（MAJOR） | smoke step 失败时 CI 已红，不影响拦截目的 | 删除 |
| 门禁 step 缺 `if: always()`（MINOR） | upload 步骤已 `if: always()` 且 `if-no-files-found: warn` | 删除 |
| 测试重复调用 `on_unmount`（MINOR） | `_drain_workers` / devtools bridge / `editor.on_unmount` 均幂等，无崩溃实证 | 删除 |
| 计划未回填 `c48f7c58`（MINOR） | 全文检索命中 0、git log 7 笔、diff 实证改动存在 | 确认保留并修复 |

## 三、门禁实测（退出码均为 0）

| 命令 | 评审员实测 | 主代理复核 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings | 0 errors / 0 warnings |
| `pytest tests/ -q -n auto` | 全绿 | 4269 passed · 10 skipped |
| `pytest tests/test_architecture.py -q` | 49 passed | 49 passed |
| `pytest tests --cov=yate --cov-branch --cov-report=term-missing --cov-fail-under=75 -n auto` | 4269 passed · 10 skipped · 92.81% | 4269 passed · 10 skipped · 92.88% |
| `tools.smoke_test run --jobs 4` | 129/129 场景 · 1579/1579 检查 · 告警零命中 | 129/129 场景 · 1579/1579 检查 |
| `git diff --check master...HEAD` | 无输出 | 无输出（exit 0） |

覆盖率 92.81% / 92.88% 为不同批次正常波动，均高于 75% 门槛；`yate/app.py` 未覆盖行
211 / 230 为既有代码，新增 `_drain_workers` 与 `is_attached` 守卫均有测试覆盖。

## 四、关键实证

1. **修复机理**：L4 `on_unmount` 先 `await editor.on_unmount()`，再 `cancel()` + `gather(wait(), return_exceptions=True)`
   遍历 `self.workers`，趁事件循环存活让 worker 的 `_context()` token 在正确 Context reset；
   `wait_for(2.0)` + `except TimeoutError` 防挂死并留 warning。全部 LSP worker 经注入的
   `app.run_worker` 挂在 `App.workers`，遍历无遗漏。
2. **判死演练**（纯内存注入，未改工作树）：基线两例 PASS；注入“不 drain”与“只 cancel 不 await”
   两种退化态，真实 worker 用例的 `task.done()` / worker 移除断言均 FAIL，证明守卫非恒真。
3. **file-manager 守卫**：Textual 8.2.8 实测 screen 弹出后 `is_mounted=True`、`is_attached=False`；
   `_restore_index` 改判 `is_attached` 后不再查询脱离 DOM；回归用例置 `_is_mounted=True`
   精准覆盖“mount 标志仍真但 DOM 已脱离”场景。

## 五、Strengths

- 修复落在资源 owner（L4 `app.py`），未改 harness 掩盖产品缺陷；异常 / 超时 / 空集合路径完备。
- 6 例回归测试含真实 `run_test` worker 与 `capsys` 零告警断言，具备判死能力。
- CI 以 subprocess 包装保留退出码 + stderr 落盘 + 零命中门禁闭合 3.12 腿的可观测性缺口，未降低场景检查数。
- 架构零越线：无新 Protocol / `TYPE_CHECKING` / `Any` / `type: ignore`，日志走 tracing。
- 分支未推送、无冲突面；工作树仅 4 个既有未跟踪产物（`.tmp-probe/`、`cov-result.xml`、
  `fullpytest2.err`、`pytest-result.xml`），按 noise 跳过，未纳入提交。

## 六、合并前剩余动作

- 合并后由新增 CI 门禁在 Python 3.12 腿复核告警零命中（计划 §9.4 已登记）。
- 本轮 MINOR 已回填，无遗留阻塞项。
