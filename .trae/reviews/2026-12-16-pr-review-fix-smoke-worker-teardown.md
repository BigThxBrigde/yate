# 2026-12-16 · `feature/fix-smoke-worker-teardown` 合并前 pr-review

## 一、范围

- 分支：`feature/fix-smoke-worker-teardown`（worktree
  `D:/Programming/yate-smoke-worker-teardown`，parent master `4d82e05a`）。
- 评审口径：`62c5f425..c0a16a9e` 共 7 笔提交（方案 2 / 修复 1 / 测试 1 /
  守卫同步 1 / 依赖钉版 1 / 方案修订·回填 2）。
- 任务背景：CI Windows py3.12 腿冒烟本体 129/129 全绿，但
  "Assert no LSP worker teardown warnings" stderr 门禁检出
  `Task was destroyed but it is pending!` +
  `active_message_pump ... was created in a different Context`。
  方案文档：[fix-smoke-worker-teardown-plan.md](../documents/fix-smoke-worker-teardown-plan.md)
  （根因链六步逐条带 文件:行号 证据，Mermaid 时序图）。

## 二、评审方式

- `code-review-expert` 子代理（`.trae/agents` 定义，bypassPermissions，
  无人值守轮）只读评审；skill `python-code-review` 加载失败，回退内置流程
  （主代理在方案文档 §八 偏离已登记：规划与实现由主代理代笔）。
- 评审员通读方案、9 文件 diff 与 Textual 8.2.8 上游源码（dom.py /
  worker.py / worker_manager.py / message_pump.py），并对两项核心测试做了
  运行时负向实证（内存中回退门控 → `factory_calls = 1` /
  `armed_timers = 1`，证明用例判红能力）。

## 三、重点审查结论

| 项 | 结论 |
|---|---|
| `run_worker` override 兼容性 | 与 `DOMNode.run_worker` 逐参数一致；`cancel_group` 先于 `start` 判断（exclusive 语义保留）；`start=False` 无 task 即无 thread 执行；`WorkerManager.start_all` 全包零调用者，闸门无绕过面；drain 对 PENDING worker 的 `WorkerError` 被 `gather(return_exceptions=True)` 收集丢弃 |
| LSP 三处门控回归面 | `ensure_client=None` 的三个下游均安全；`shutdown_all` 本就不逐文档发 didClose；已武装句柄由 shutdown_all 取消；拆解期路径实际可达性极低，门控为纵深防御 |
| `editor._mounted` 提前回翻 | 38 处消费面逐一核查；on_unmount 链五步均不读取；`quit` 的 `if self.mounted` 只影响拆解后再调用的死路径；置旗与回翻之间无 await 窗口 |
| 测试钉缺陷而非实现 | 四项测试全部指向可观测行为（工厂零构造 / 无 task / 时序 spy）；负向红绿实证通过 |
| 行数守卫与钉版 | splitlines 实测 manager 1275 / editor 1013 与两处守卫一致；`pymarkdownlnt==0.9.41` 在 CI 的 `pip install -e ".[dev]"` + `cache-dependency-path: pyproject.toml` 下生效，无锁文件漂移 |

## 四、Findings 与处置

- **0 BLOCKER / 0 MAJOR / 1 MINOR**：
  - MINOR：提交 `04b289e1` 使用 `build` 类型，不在
    `.trae/rules/git-commit-message.md` §5 清单（历史亦无 `build` 先例）。
    **当轮闭环**：规则清单补录 `build`（Conventional Commits 标准 type），
    含日期注记；既有提交不改（改写历史收益为零）。
- 覆盖面说明（非 finding）：widget 级 `run_worker` 调用点（terminal /
  palette / manual / highlighting / find_replace / file_manager screen）
  不经 App override，由 widget 生命周期自管，与本次 CI 症状源无关；
  跨线程 spawn 的理论竞态无实证调用方。

## 五、结论

**APPROVE**（MINOR 已当轮闭环）。

## 六、门禁（主代理亲跑 + 评审员复核，worktree venv py3.13.2 / textual 8.2.8）

| 门禁 | 结果 |
|---|---|
| pyright（yate/ tests/ tools/ pack/） | 0 errors / 0 warnings / 0 informations |
| pytest 全量 `-n auto` | exit 0（无 F/E） |
| `tests/test_architecture.py` | 51 passed |
| 覆盖率 `--cov-fail-under=75` | 92.77% |
| 冒烟 `--jobs 4` | 129/129 场景、1579/1579 检查、exit 0、**stderr 0 字节**（双 needle 零命中，CI 门禁等价） |
| 冒烟串行采样 `--jobs 1` | 129/129、exit 0、stderr 0 字节 |
| changelog check | exit 0（Unreleased 滞后属生成器机制容忍） |
| 行数实测 | manager.py=1275 / editor.py=1013 |

> 注：本地 py3.13 无法负向复现 CI py3.12 原始症状（历史在案）；修复为
> 确定性门控，红绿证据由 5 个回归用例的施加/回退两侧提供。CI py3.12 腿
> 最终确认以推送后流水线为准。分支未推送，合并裁决待用户。

## 七、2026-12-17 增补：pymarkdownlnt 钉版撤销

评审当时认可的 `pymarkdownlnt==0.9.41` 钉版（§四/§六）已于 12-17 撤销
（`7052cd5f`）：兄弟分支 `feature/fix-ci-win-wiki-lint`（同日并行会话，
评审 APPROVE）对**同四个** wiki-lint 失败给出根因修复（0.9.42+ MD012
fix pass 对 CRLF 输入崩溃 → `LintEngine.fix()` 入口归一化 CRLF），其方案
明确否决钉版本（方案 A）。钉版属掩盖同一根因且与其裁决冲突，恢复开放
范围 `>=0.9.41,<1.0`。撤销后在 0.9.43（CI 解析结果）环境复跑：pyright 0 /
pytest 全量仅 4 个预存 wiki-lint 失败（归属兄弟分支，master 基线同败，零新增）/
覆盖率 93%（deselect 口径）/ 冒烟 `--jobs 4` stderr 0 字节 / changelog 0。
结论不变：**APPROVE**（修复本体不受影响）。

> 2026-12-17 终态补充：上述四个预存失败已随兄弟根因修复 ！163 并入 master
> （`bf27bf26`）而消除；本分支已推送并把 master 合入（`c516108b`），合入后
> 六道门禁复跑全绿——pytest 全量 exit 0 零失败 / 覆盖率 92.69%（≥75）/
> 冒烟 `--jobs 4` 129/129·1579/1579·stderr 0 字节 / changelog check 0。
> 结论维持 **APPROVE**。
