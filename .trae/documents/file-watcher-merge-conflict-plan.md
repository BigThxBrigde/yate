# `feature/enh-file-watcher` 合并冲突解决方案

## 1. 目标与非目标

- **目标**：完成 `feature/enh-file-watcher ← master` 进行中的 merge（`MERGE_HEAD` = `0f21bbaf`，`merge-base` = `bf27bf26`），消除 3 个文件的冲突标记，双向保留两侧合法变更，使架构行数守卫三方一致，并通过全量门禁。
- **非目标**：
  - 不改产品源码——`yate/app.py`、`yate/editor.py`、`yate/editor_lsp/manager.py` 等已由 git 自动合并且语义正确（已核对 `editor.py` 的 `_mounted` 提前回翻与 file-watch timer teardown 共存）；
  - 不推送、不合入 master；
  - 不重新设计 file-watcher 或 teardown 功能。

## 2. 调研事实（文件:行号）

| 事实 | 证据 |
|---|---|
| 进行中的 merge，master 端 HEAD `0f21bbaf`（`!164` teardown spawn 闸门） | `git status --branch` / `git rev-parse MERGE_HEAD` |
| 冲突文件 3 个：`.trae/reviews/README.md`、`.trae/rules/architecture-boundaries.md`、`tests/test_architecture.py` | `git diff --name-only --diff-filter=U` |
| 评审索引冲突：ours 插入 2 条 file-watcher 记录（`:558-561`），master 插入 1 条 smoke-worker-teardown 记录（`:563`），三条互不重叠 | `.trae/reviews/README.md:558-564` |
| 架构规则冲突：ours 行数表 `manager 1259 / editor 1055 / commands 889` + file-watcher 说明；master `manager 1275 / editor 1013 / commands 870` + teardown 说明 | `.trae/rules/architecture-boundaries.md:471-485` |
| 守卫表冲突：同一组三值 + 两侧 `#:` 说明 | `tests/test_architecture.py:430-465` |
| **合并后工作树实测 `splitlines()`：`editor.py` 1060、`manager.py` 1275、`commands.py` 889** | `.venv/Scripts/python.exe` 探针 |
| 自动合并语义已核对：`on_unmount` 先 `_mounted = False`（`:493`），再停 file-watch timer（`:503-506`）并 `close()`，开关方法完好（`:935+`） | `yate/editor.py` |
| 合并后 `editor.py` 1060 = 分支侧 1055 + master 侧 `_mounted` 提前回翻的 5 行；`manager.py` 1275 为 master 的 `_shutting_down` 门控完整结果 | `git diff --cached --stat`（editor +5 / manager +16） |

## 3. 备选方案与否决理由

| 方案 | 描述 | 裁决 |
|---|---|---|
| **A（采用）** | 冲突标记双向保留 + 行数按合并后工作树实测回填 | 唯一能同时保住两条特性历史且不破坏 `test_size_exemption_line_counts_match_rule` 的路线 |
| B 只取 ours | 丢弃 master 的评审记录与行数说明 | 否决：丢失已合入 master 的 teardown 修复审计链；行数与合并后文件不符，架构守卫必红 |
| C 只取 theirs | 丢弃 file-watcher 的评审记录与接线说明 | 否决：丢失本分支的闭环证据；同样造成行数失配 |
| D `git merge --abort` 后改为 cherry-pick | 绕过冲突 | 否决：cherry-pick 仍会在同一位置冲突，重复劳动且破坏已完成的大半 merge |

## 4. 分步实施

### Step 1 — 评审索引双向合并

- **输入**：`.trae/reviews/README.md:558-564` 冲突块。
- **改动文件**：`.trae/reviews/README.md`（唯一）。
- **输出**：三条 2026-12-16 记录按「file-watcher 执行记录 → file-watcher pr-review → smoke-worker-teardown pr-review」顺序全部保留，无冲突标记；相对链接目标文件存在。
- **验收命令**：
  ```powershell
  git diff --check
  git diff -- .trae/reviews/README.md
  ```

### Step 2 — 架构规则与守卫行数三方同步

- **输入**：合并后实测值 `editor.py` 1060 / `manager.py` 1275 / `commands.py` 889。
- **改动文件**：`.trae/rules/architecture-boundaries.md`、`tests/test_architecture.py`。
- **输出**：
  - §三.7 行数表与 `SIZE_EXEMPT_LINE_COUNTS` 均填实测值；
  - 两侧说明文字（file-watcher wave-3 plan-d 与 fix-smoke-worker-teardown）均保留，并追加一条 merge 后复测注记，说明 `editor.py` 1060 的由来；
  - 无冲突标记，docstring 仍为 ASCII。
- **验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
  ```

### Step 3 — 全量门禁 + 完成 merge + 方案文档提交

- **输入**：Step 1、Step 2 均通过。
- **改动文件**：无（仅 `git add` / `git commit` 与文档回填）。
- **输出**：merge 提交完成；方案文档单独一笔 `docs` 提交。
- **验收命令**（主代理亲自跑，并行口径）：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/ -q -n auto
  .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
  .venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
  .venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
  ```

## 5. 风险清单与回滚路径

| 风险 | 处置 |
|---|---|
| 行数回填与实测漂移（架构守卫 `test_size_exemption_line_counts_match_rule` 红） | 以合并后工作树 `splitlines()` 为唯一口径，三方同步后跑守卫确认 |
| 自动合并的源码存在语义冲突（git 未报但逻辑相撞） | 已核对 `editor.py` 关键路径；全量 pytest + 冒烟兜底，发现即停下上报，不擅自改产品源码 |
| 评审索引相对链接失效 | 逐链接核对目标文件存在 |
| merge 提交粒度 | 冲突消解属于同一语义单元，一次 merge 提交；方案文档单独一笔提交，不混提 |

- **回滚**：提交前 `git merge --abort` 可完整回到 merge 前状态；提交后用 `git revert -m 1 <merge-commit>` 撤销 merge。

## 6. 结构示意

```mermaid
flowchart TD
    A["merge in progress<br/>MERGE_HEAD = master 0f21bbaf"] --> B["git 自动合并成功 7 文件<br/>产品源码语义已核对"]
    A --> C["3 文件冲突"]
    C --> C1["reviews/README.md<br/>三条索引全保留"]
    C --> C2["architecture-boundaries.md<br/>行数表回填 manager 1275 / editor 1060 / commands 889"]
    C --> C3["test_architecture.py<br/>SIZE_EXEMPT_LINE_COUNTS 同步"]
    C1 --> D["git add + commit 完成 merge"]
    C2 --> D
    C3 --> D
    D --> E["六门禁全绿"]
```

## 7. 偏离记录

- 本任务触及 3 个文件，但其中 `tests/test_architecture.py` 为测试文件、另两个冲突块的消解是同一次 merge 的原子操作（行数三方一致要求同时落盘），拆成独立子计划会制造不一致窗口，故采用单计划 + 3 个串行步骤；此处显式登记，不视为跳过拆分纪律。

## 8. 执行结果与实测门禁（2026-12-17）

| 门禁 | 实测 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings / 0 informations | 0 |
| `pytest tests/ -q -n auto` | 全绿（覆盖率轮同源实测 4453 passed · 10 skipped） | 0 |
| `pytest tests/test_architecture.py -q` | 51 passed | 0 |
| `pytest tests/ --cov=yate --cov-branch -n auto` | 总覆盖率 92.77%（门槛 75%） | 0 |
| `tools.smoke_test run --jobs 4` | 129/129 scenarios · 1579/1579 checks | 0 |

- 冲突消解逐行自查：评审索引三条 2026-12-16 记录全部保留；规则表与守卫表行数均为合并后工作树 `splitlines()` 实测值（`manager.py` 1275 / `editor.py` 1060 / `commands.py` 889）；两侧说明文字均保留并追加 merge 复测注记；`git diff --check` 通过，三个文件无残留冲突标记。
- 偏离：无新增偏离。`editor.py` 1060 = 分支侧 1055 + master 侧 `_mounted` 提前回翻 5 行，已在两处说明中注明。
- 提交：冲突消解作为同一语义单元随一次 merge 提交完成；本方案文档单独一笔 `docs` 提交。
