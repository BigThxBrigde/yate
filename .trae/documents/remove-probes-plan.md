# 移除 tools/probes 探针及其测试实施方案

状态：DRAFT（待用户批准；批准前不删除任何文件）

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
3. 不触碰主仓 `d:\Programming\yate` 中的未提交改动与未跟踪临时文件。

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

通过判定：六条命令退出码均为 0；架构用例数仍为 48；全仓活跃源码 / 配置 /
规则中 `tools/probes`、`tools.probes`、`pb6_real_input_harness`、`win32im_probe`、
`verify_matrix` 零命中（历史 `.trae/reviews/**` 与 `.trae/documents/**` 不计）。

## 七、偏离记录

按 `task-orchestration.md` §1.2 派发 `plan-architect-designer` 时，运行时报
`Model "qwen-3.8-flash" not found`；任务书已注明 §1.3 的目标模型但工具无模型参数，
重试无法改变该静态 frontmatter。依 §三兜底，改由主代理按
`.trae/agents/plan-architect-designer.md` 剧本完成调研与方案落盘，子代理产出为零。
本偏离不影响方案内容与后续门禁。
