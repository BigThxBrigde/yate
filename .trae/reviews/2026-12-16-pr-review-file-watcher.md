# `feature/enh-file-watcher` 合并前评审（2026-12-16）

> **性质**：评审事实记录（`.trae/rules/doc-conventions.md` §2.1）。
> **方案**：[file-watcher-plans/overview.md](../documents/file-watcher-plans/overview.md)（互链）
> **执行事实**：[2026-12-16-file-watcher.md](2026-12-16-file-watcher.md)（互链）
> **修复方案**：[file-watcher-review-fixes-plan.md](../documents/file-watcher-review-fixes-plan.md)（互链）
> **范围**：`git diff master..HEAD`（起点 `4d82e05a`，11 笔提交，30 文件 +3964/-27）。
> **方式**：`code-review-expert` 剧本评审（python-code-review 六维度 + 架构边界 + 门禁亲跑），
> 主代理对全部发现逐条回读复核（major 的三段证据链与各 minor 的 file:line 均独立核实）。
> 执行记录已登记偏差（§四 1-6）未重复上报。

## 结论（评审时点）

**REQUEST_CHANGES**：0 blocker / **1 major** / 4 minor。六道门禁全绿
（pyright 0 / pytest 全量绿 / 架构 51 / 覆盖率 93% / 冒烟 129/129·1579/1579），
但 major 为功能正确性缺陷，修完才满足合并条件。

## MAJOR

**[major] `yate/flows/file_watch_flows.py` `_apply`（L164-184）——快照基线判决竞态**

- 三段证据：L100-104 poll 在 UI 线程快照 `(uid, path, baseline)`；
  L164 循环解包 `_path` 带下划线未使用（快照路径与 doc 当前路径从未比对）；
  L169 判决只对快照基线，而自动重载最终走 `Document.reload()`（document.py
  L321-326）重读的是当前 `self.path`。
- 场景 A：poll 快照后用户 `:w`（save 推进 fingerprint 并改 mtime）→ worker stat
  读到新指纹 ≠ 快照基线 → 假自动重载 + 假 `reloaded (changed on disk)` 消息 +
  假 `DOCUMENT_RELOADED` 事件 + 光标钳位 + 搜索清空。
- 场景 A'：save 后用户继续输入（modified 回升）→ 假冲突警告点名 `:reload`，
  用户信任提示执行会丢弃 save 之后的真实本地输入（误导触发的用户侧数据损失路径）。
- 场景 B：窗口内 `:saveas` 换路径 → worker stat 旧路径 → 用已改绑新路径的 doc
  判决并可能 reload 新路径文档（变更实际在旧路径）。
- 确定性复现：poll() 快照后、drive 前插入 `doc.save()`，断言消息记录为空——
  修复前该断言必红。
- 修复方向：判决前比对快照路径与 doc 当前路径；`current` 与快照基线和
  `doc.fingerprint`（live 基线）任一相等即视为无外部变更（外部变更永不改
  `doc.fingerprint`，不会吞真外部事件）。

## MINOR

| # | 位置 | 问题 | 处置 |
|---|---|---|---|
| 1 | `file_watch_flows.py` L222-227 | `except RuntimeError` 静默 `return False`（违反 python-coding-style §4.5），且两个 except 块实测零覆盖 | 修复轮补日志 + 失败路径用例 |
| 2 | `file_watch_flows.py` L231 | 后台文档自动重载无条件 `reset_search()`，会话级搜索状态殃及活动标签实时高亮 | 修复轮加活动文档卫语句 |
| 3 | 测试钉住缺口 | 缩进选项保留（document.py L328-329）实现无断言（grep 实证 0 处）；mtime-only 等长漂移无用例；同 tick 多文档聚合无用例；失败路径（pathless reload ValueError / stat 后未挂载 / stat 期间关闭）未覆盖 | 修复轮补齐 |
| 4 | `architecture-boundaries.md` R11 段 L163 | 登记注记写成 "wave-c"（该记号在本文件属 quickfix-nav 任务），跨任务记号撞车 | 修复轮勘误为 wave-3 |

## 强制自我批判与误报处置

评审子代理剔除 5 项候选（"(next mount)" 提示语沿 git_poll_interval 先例、
close() 引用清理与 git_flows 同形、mtime float 精度碰撞在设计量级外、
OSError 捕获语义符合设计意图、doc_by_uid 线性扫属预优化）；主代理回读
确认剔除合理。漏报自查六维反向扫通过（去重键 uid 单调不回收语义正确、
事件枚举末尾追加合规、二进制 hex 文档不建 Document 无误重载面、
in-flight 丢 tick 为状态比较不丢事件、R4/R5/R11/R12/R14 合规、
提交信息 11/11 合规）。

## 门禁实测（评审子代理亲跑，主代理复核结论与执行记录一致）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `python -m pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings / 0 informations | 0 |
| `python -m pytest tests/ -q -n auto` | 全绿（4435 passed / 10 skipped） | 0 |
| `python -m pytest tests/test_architecture.py -q` | 51 passed | 0 |
| `pytest tests/ --cov=yate --cov-branch --cov-fail-under=75 -n auto` | TOTAL 93%（file_watch_flows.py 93%、document.py 93%） | 0 |
| `python -m tools.smoke_test run --jobs 4` | 129/129 scenarios，1579/1579 checks（记忆登记的 5 项 master 既有漂移本次均未复现） | 0 |

## 修复与复审

修复方案：[file-watcher-review-fixes-plan.md](../documents/file-watcher-review-fixes-plan.md)。

## 修复后结果（2026-12-16，两轮制复审）

修复提交序列：`c4c30a66` F1 major 判决双守卫 + 2 确定性用例 → `589d2fd5`
F2/F3 日志与搜索卫语句 + 2 用例 → `0be613fb` F4 六个钉住用例 →
`cde02032` F5 wave 记号勘误。

- **第一轮（修复核验）**：F1-F5 全部闭合。F1 负向演练由复审代理亲做
  （还原守卫 → 两用例先红、失败模式与首轮场景 A/B 逐一对应 → git restore
  还原零残留 → 复跑后绿），实证用例真实钉住守卫。
- **第二轮（完整终评）**：**APPROVE**，0 blocker / 0 major / **1 minor**
  （非阻塞遗留：`file_watch_flows.py` L229-240 flow 层 reload 失败路径
  （except OSError / except RuntimeError）测试覆盖缺口——代码行为正确，
  首轮 minor 1 的"失败路径用例"处置意图部分未落实；登记待办，随下次
  触碰该文件时补齐）。
- 复审剔除 5 项候选（next-mount 消息沿先例、False 不取消 in-flight 与
  set_git_enabled 同型、手册措辞无实质分歧、teardown 顺序同步链无穿插窗口、
  复审结论回填属流程预期态）。

## 复审门禁实测（复审代理亲跑）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `python -m pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings / 0 informations | 0 |
| `python -m pytest tests/ -q -n auto` | 4455 tests / 0 failures / 10 skipped（149.4s） | 0 |
| `python -m pytest tests/test_architecture.py -q` | 51 passed | 0 |
| `pytest tests/ --cov=yate --cov-branch -n auto` | TOTAL 93%（file_watch_flows.py 95%、document.py 94%） | 0 |
| `python -m tools.smoke_test run --jobs 4` | 129/129 scenarios，1579/1579 checks（记忆登记的 5 项 master 既有漂移均未复现） | 0 |

## 收尾门禁实测（主代理亲跑，2026-12-16）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `python -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| `python -m pytest tests/ -q -n auto` | 4445 passed, 10 skipped（149.73s） | 0 |
| `python -m pytest tests/test_architecture.py -q` | 51 passed | 0 |
| `python -m pytest tests/ --cov=yate --cov-branch -n auto` + `coverage report --fail-under=75` | TOTAL 93%（门 75 达成） | 0 |
| `python -m tools.smoke_test run --jobs 4` | 129/129 scenarios，1579/1579 checks（92.81s） | 0 |
| `python -m tools.changelog check` | released sections up to date（Unreleased 滞后 9 笔为发布期刷新惯例，门放行） | 0 |

**收尾结论**：六道门禁全部退出码 0，合并硬门槛（pyright 零诊断 + pytest 全绿 +
架构全绿 + 覆盖率 ≥75 + 冒烟全过 + changelog 门通过）全部满足；分支
`feature/enh-file-watcher` 16 笔提交，未推送（闭环纪律：推送须用户显式要求）。

## 遗留 minor 修复（2026-12-17）

用户指令「修复minor」后，flow 层 `_reload` 失败路径覆盖缺口按复审建议补齐：
提交 `4232f8ea`（`test(flows): cover file-watch reload failure paths`）
两个 flow 层用例——OSError 路径（外部删除与 reload 竞态 → 单条 warn、
零事件零刷新零缓冲区变动）与 RuntimeError 兜底路径（logged no-op、
零用户侧噪声）；`monkeypatch.setattr(doc, "reload", ...)` 沿仓库先例。

| 验收 | 结果 | 退出码 |
|---|---|---|
| `pyright tests/test_file_watch_flows.py` | 0 errors / 0 warnings / 0 informations | 0 |
| `pytest tests/test_file_watch_flows.py -q -n auto` | 28 passed（含 2 新用例） | 0 |
| `pytest tests/test_file_watch_flows.py --cov=yate.flows.file_watch_flows --cov-branch` | 99%（原 miss 段 229-240 清零，仅余 261->exit 部分） | 0 |
| `pytest tests/ -q -n auto`（合并 master `bf27bf26` 后） | 4447 passed, 10 skipped | 0 |
| `pytest tests/test_architecture.py -q` | 51 passed | 0 |
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings / 0 informations | 0 |

至此前轮复审全部发现（1 major + 5 minor）清零。期间用户将 master
（新增 `bf27bf26`，!163 mdlint CRLF 修复）合入分支（`d789c165`），
合并后全量回归经上述门禁验证绿。
