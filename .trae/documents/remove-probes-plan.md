# 移除 tools/probes 探针及其测试实施方案

状态：DONE（用户 2026-11-30 批准并按方案执行完毕；本节为执行后回填）

来源：用户 2026-11-30 指令「把这 `tools/probes` 和相关的 test 都移除掉」。

执行位置：独立 worktree `yate-remove-probes`，分支 `feature/ref-remove-probes`，
parent `master`（基线 `805b8b19`）。主仓保留原有未提交状态，不受本方案影响。

## 一、目标与非目标

目标：

1. 从版本库与工作树中彻底移除 `tools/probes/` 及其三个一次性探针脚本。
2. 移除仅服务于这些探针的两个测试文件。
3. 清理活代码 / 配置 / 规则中指向被删文件的引用，使门禁与静态搜索无悬空路径。

非目标：

1. 不改写 `.trae/reviews/**`、`.trae/documents/**` 中的历史评审与计划记录；
   它们作为历史证据保留，PB5/PB6/IKH1RA 的既有结论不因此失效。
2. 不修改产品源码（`yate/`）行为，不新增功能，不更新 CHANGELOG
   （changelog 门禁只校验已发布段落，Unreleased 允许滞后）。
3. 不触碰主仓工作区中的未提交改动与未跟踪临时文件。

## 二、已取证事实

| 事实 | 位置 | 证据 |
|---|---|---|
| 三个探针脚本均被跟踪 | `tools/probes/pb6_real_input_harness.py`、`tools/probes/verify_matrix.ps1`、`tools/probes/win32im_probe.py` | `git ls-files` 均列出 |
| 两个测试直接 import 探针 | `tests/test_pb6_probe.py:19`、`tests/test_win32im_probe.py:13` | `from tools.probes import ...` |
| 架构测试登记了探针 docstring 的非 ASCII 豁免 | `tests/test_architecture.py:459` | `("tools/probes/pb6_real_input_harness.py", "ensure_english_layout")` |
| pyright 显式排除探针目录 | `pyproject.toml:125-127` | `exclude` 项与两行注释 |
| 规则文档写死豁免条目数 | `.trae/rules/architecture-boundaries.md:663,736` | 「存量 6 处」两处 |
| 键位测试注释引用探针路径 | `tests/test_keyproto.py:135-137` | `_PROBE_FRAMES` 是测试内常量，不 import 探针 |
| 虚拟环境已在新 worktree 重建 | 命令自证 | `import yate` 指向 worktree 内 `yate/__init__.py` |

## 三、备选方案与否决理由

| 方案 | 结论 | 理由 |
|---|---|---|
| A：整体删除脚本 + 专用测试 + 同步清理活引用 | **采用** | 与用户「都移除掉」一致；删除后无悬空 import / 配置 / 守卫条目 |
| B：只删测试、保留探针脚本 | 否决 | 留下无测试覆盖的一次性脚本与 pyright 排除项，死代码继续污染工具树 |
| C：把探针移到归档目录保留 | 否决 | 用户要求移除而非归档；历史评审文档已经记录了探针产出，无需另留副本 |

## 四、分步实施

见子计划总纲 `remove-probes-plans/overview.md`。两步严格串行：

1. **wave-1（`remove-probes-plans/remove-probes-cleanup-plan-a.md`）**：删除 3 个探针脚本、
   2 个专用测试，并移除物理空目录。
2. **wave-2（`remove-probes-plans/remove-probes-config-plan-b.md`）**：清理 `pyproject.toml`、
   `tests/test_architecture.py`、`tests/test_keyproto.py` 与规则文档中的悬空引用。

每步产物单独提交（英文 Conventional Commits），只提交不推送。

```mermaid
flowchart LR
    U["用户指令：移除 probes 与测试"] --> W1["wave-1 删除脚本与专用测试"]
    W1 --> W2["wave-2 清理配置 / 守卫 / 注释引用"]
    W2 --> G["全量门禁：pyright · pytest · 架构 · 覆盖率 · 冒烟 · changelog"]
    G --> D["回填方案真实结果 → 提交"]
```

## 五、风险与回滚

| 风险 | 处置 |
|---|---|
| 存在未发现的探针 import | 实施前已全仓搜索确认仅两个测试 import；wave-1 后 pyright / pytest 会兜底暴露 |
| 删除 `NON_ASCII_COMMENT_EXEMPT` 条目后守卫误报 | 该集合按实际扫描命中的文件匹配；文件已删，条目必须同步移除，否则留下失效配置 |
| 规则文档条目数与实际不符 | wave-2 同步两处「6 处」为「5 处」，并以架构测试复核 |
| worktree 误操作影响主仓 | 所有写操作限定在 `yate-remove-probes`；主仓状态前后对比 |

回滚路径：任一步失败即 `git restore --source=HEAD -- <该步文件清单>`；
若已提交则 `git revert <commit>`，不使用硬重置。

## 六、验收门禁（主代理亲自执行）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

通过判定：六条命令退出码均为 0；架构测试退出码 0（实测 49 passed，规则文档
写 48 属基线存量漂移，见第八节登记）；全仓活跃源码 / 配置 / 规则中
`tools/probes`、`tools.probes`、`pb6_real_input_harness`、`win32im_probe`、
`verify_matrix` 零命中（历史 `.trae/reviews/**` 与 `.trae/documents/**` 不计）。

## 七、偏离记录

1. 规划子代理零产出：按 `task-orchestration.md` §1.2 派发 `plan-architect-designer`
   时，运行时报 `Model "qwen-3.8-flash" not found`；任务书已注明 §1.3 的目标模型
   但工具无模型参数，重试无法改变该静态 frontmatter。依 §三兜底，改由主代理按
   `.trae/agents/plan-architect-designer.md` 剧本完成调研与方案落盘，子代理产出为零。
2. 架构测试计数：方案与子计划原写「48 passed」，实测为 49。复核确认 master 基线
   已有 49 个测试函数，差异用例 `test_support_mouse_gate_after_forward_would_fail_the_guard`
   由基线提交 `e06e99b3` 引入，本分支零测试函数增删。属基线存量漂移（规则文档守卫表
   仍列 48 行），不在本任务范围修正，另案补登；方案判据已改为实测口径。
3. 评审 minor 三项：`.editorconfig:52` 的悬空注释、`tests/test_architecture.py:437`
   的 `6 sites` 注释、plan-b 的不可达判据，评审后同批修复并提交 `fbe557e4`；
   `.editorconfig` 已并入悬空引用验收搜索面。
4. 评审 skill `python-code-review` 在运行时不可用，评审员按角色剧本内建流程回退，
   评审未阻塞。

## 八、执行与验收回填

### 提交序列

| 提交 | 内容 |
|---|---|
| `7daefe04` | 方案文档（主计划 + 子计划总纲与两波子计划） |
| `20b9449f` | wave-1：删除 3 个探针脚本、2 个专用测试与物理目录 |
| `c78cbc2f` | wave-2：清理 pyright 排除项、守卫豁免、注释路径与规则条目数 |
| `fbe557e4` | 评审 minor 修复：活跃配置与注释一致性 |
| 本文件所在提交 | 执行结果、偏离记录与评审结论回填 |

### 门禁实测（主代理亲自执行）

| 门禁 | 实测结果 | 退出码 |
|---|---|---|
| pyright | `0 errors, 0 warnings, 0 informations` | 0 |
| pytest 全量（并行） | 无失败；覆盖率轮给出 4142 passed, 10 skipped in 166.04s | 0 |
| 架构测试 | 49 passed | 0 |
| 覆盖率（`--cov=yate --cov-branch -n auto`） | TOTAL 22190 语句 / 1235 miss / 682 分支 miss，**92.88%**（阈值 75%） | 0 |
| 冒烟（`--jobs 4`） | 129/129 场景、1580/1580 checks，93.62s | 0 |
| changelog check | `released changelog sections are up to date`；Unreleased 滞后属允许 | 0 |

### 评审结论

按 `code-review-expert` 剧本完成合并前评审：**APPROVE，0 blocker / 0 major**。
三项 minor 已全部修复；一项基线存量漂移（架构守卫表 48 vs 实测 49）登记为另案，
不在本任务扩大范围。评审记录归档于 `../reviews/2026-11-30-remove-probes.md`。

### 活跃面悬空引用复验

对 `.editorconfig`、`pyproject.toml`、`tests/test_architecture.py`、
`tests/test_keyproto.py`、`.trae/rules/architecture-boundaries.md` 执行
`tools/probes|tools\.probes|pb6_real_input_harness|win32im_probe|verify_matrix`
搜索，零命中；`Test-Path tools/probes` 为 `False`。历史 `.trae/reviews/**` 与
`.trae/documents/**` 中的 PB5/PB6/IKH1RA 记录按非目标保留。
