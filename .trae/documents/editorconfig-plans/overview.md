# EditorConfig 支持子计划总纲

主计划：[`../editorconfig-plan.md`](../editorconfig-plan.md) · issue：
`IL6AT1`（https://gitee.com/jermaine/yate/issues/IL6AT1）。
所有命令在 worktree 根目录执行，解释器统一 `.venv\Scripts\python.exe`；
本文内仓库文件相对路径以本文件所在目录 `.trae/documents/editorconfig-plans/` 为基准。

## 1. 目标 / 非目标

见主计划 §1。一句话：新增 L0 UI-free 纯数据 `.editorconfig` 解析器（root 链 + 完整 glob + 目录缓存），
在 L1 `session.py` 打开 buffer 与 L0 `Document.save` 出口按 §3.3/§3.4 优先级契约套用覆盖，
在 L2 状态栏/参考列显示 `max_line_length`，在 L3 diagnostics 标注生效来源，并同步双语文档与 CHANGELOG。
不支持 IDE 扩展属性、无路径 buffer、保存时自动 reindent，不改 `wrap` 语义与 `:set` 语义。

## 2. 子计划索引

| 子计划 | 波次 | 标题 | 独占文件（相对仓库根） |
|---|---|---|---|
| a | wave-1 | L0 解析器与架构守卫登记 | `yate/editorconfig.py`、`tests/test_editorconfig.py`、`tests/test_architecture.py`、`.trae/rules/architecture-boundaries.md` |
| b | wave-2 | Document 保存策略与 Session 应用 | `yate/editor_core/document.py`、`yate/session.py`、`tests/test_editorconfig_application.py` |
| c | wave-3（并行） | 状态栏与参考列显示 | `yate/editor_components/statusbar.py`、`yate/editor_components/view.py`、`tests/test_editorconfig_display.py` |
| d | wave-3（并行） | diagnostics 来源标注 | `yate/diagnostics.py`、`yate/cli.py`、`tests/test_diagnostics.py` |
| e | wave-4 | 双语手册、yaterc 优先级与 CHANGELOG | `yate/docs/editorconfig.en.md`、`yate/docs/editorconfig.zh.md`、`yate/docs/README.md`、`yate/docs/yaterc.en.md`、`yate/docs/yaterc.zh.md`、`CHANGELOG.md`、`CHANGELOG.zh.md` |

## 3. 执行波次（严格定制；运行时不得重排）

```mermaid
flowchart TD
    W1["wave-1 / 子计划 a<br/>editorconfig.py + test_editorconfig.py + 架构守卫"] --> G1{"wave-1 门禁<br/>退出码 0"}
    G1 --> W2["wave-2 / 子计划 b<br/>document.py + session.py + test_editorconfig_application.py"]
    W2 --> G2{"wave-2 门禁<br/>退出码 0"}
    G2 --> W3C["wave-3 / 子计划 c ∥<br/>statusbar.py + view.py + test_editorconfig_display.py"]
    G2 --> W3D["wave-3 / 子计划 d ∥<br/>diagnostics.py + cli.py + test_diagnostics.py"]
    W3C --> G3{"wave-3 门禁<br/>两子计划均退出码 0"}
    W3D --> G3
    G3 --> W4["wave-4 / 子计划 e<br/>双语手册 + yaterc 文档 + CHANGELOG"]
    W4 --> G4{"wave-4 门禁<br/>文档 / changelog check 退出码 0"}
    G4 --> REVIEW["第 5 步 code-review-expert"]
    REVIEW --> GATE["第 7 步主代理全量门禁<br/>pyright + pytest + 架构 + 覆盖率 + 冒烟"]
```

| 波次 | 子计划（并行） | 启动条件 | 文件重叠 | 提交粒度（`git-commit-message.md`） |
|---|---|---|---|---|
| wave-1 | a（单） | 方案已批准（无人值守窗口按通过处理） | 无 | `feat(editorconfig): ...` + `test(arch): ...` 可分两笔 |
| wave-2 | b（单） | wave-1 验收命令退出码 0 | 无 | `feat(editorconfig): ...` |
| wave-3 | c ∥ d | wave-2 验收命令退出码 0 | 无：c 仅写 `statusbar.py` / `view.py` / `test_editorconfig_display.py`；d 仅写 `diagnostics.py` / `cli.py` / `test_diagnostics.py` | `feat(statusbar): ...` 与 `feat(diagnostics): ...` 各一笔 |
| wave-4 | e（单） | wave-3 两个子计划均退出码 0 | 无 | `docs(editorconfig): ...` 与 `docs(changelog): ...` |

批大小：wave-3 为 2（符合 `../../rules/subagent-workflow.md` §五.5 的 2~3 并发纪律），其余为串行单子计划。
依赖理由：b 依赖 a 的 `resolve_editorconfig_values`；c 与 d 都读取 b 新增的 `Document.max_line_length` 等字段；
e 需在前四波行为定稿后描述准确语义。波次一经批准不得临时重排，确需调整须回填本文件并附实测依据。

## 4. 独占文件矩阵（任务书唯一事实来源）

| 文件 | a | b | c | d | e |
|---|:---:|:---:|:---:|:---:|:---:|
| `yate/editorconfig.py`（新建） | W | — | — | — | — |
| `tests/test_editorconfig.py`（新建） | W | — | — | — | — |
| `tests/test_architecture.py` | W | — | — | — | — |
| `.trae/rules/architecture-boundaries.md` | W | — | — | — | — |
| `yate/editor_core/document.py` | — | W | — | — | — |
| `yate/session.py` | — | W | — | — | — |
| `tests/test_editorconfig_application.py`（新建） | — | W | — | — | — |
| `yate/editor_components/statusbar.py` | — | — | W | — | — |
| `yate/editor_components/view.py` | — | — | W | — | — |
| `tests/test_editorconfig_display.py`（新建） | — | — | W | — | — |
| `yate/diagnostics.py` | — | — | — | W | — |
| `yate/cli.py` | — | — | — | W | — |
| `tests/test_diagnostics.py` | — | — | — | W | — |
| `yate/docs/editorconfig.en.md`（新建） | — | — | — | — | W |
| `yate/docs/editorconfig.zh.md`（新建） | — | — | — | — | W |
| `yate/docs/README.md` | — | — | — | — | W |
| `yate/docs/yaterc.en.md` | — | — | — | — | W |
| `yate/docs/yaterc.zh.md` | — | — | — | — | W |
| `CHANGELOG.md` | — | — | — | — | W |
| `CHANGELOG.zh.md` | — | — | — | — | W |

未列出的任何文件对所有子计划均只读（尤其是 `pyproject.toml`、`yate/config.py`、`yate/editor.py`、
`yate/commands.py`、`yate/flows/document_flows.py`、`tools/**`）。子计划执行者若发现所需改动超出独占清单，
必须停下上报，不得越界修改。

## 5. 共用验收契约

每个子计划按自身「验收命令」小节执行并报告退出码；每个波次结束后主代理独立复核：

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
```

通过判定：退出码 0、pyright 零诊断、架构守卫全绿；局部覆盖率运行须加 `--cov-fail-under=0`
（见 `../../rules/task-orchestration.md` §二.7）。纯文档子计划 e 按
`../../rules/misc-rules.md` §三豁免测试，但仍须跑 `python -m tools.changelog check`。

## 6. 执行回填（2026-12-26）

| 波次 | 子计划 | 实测结果 | 提交 |
|---|---|---|---|
| wave-1 | a | `test_editorconfig.py` 20 passed、`test_architecture.py` 65 passed、pyright 0 | `d83a6f3c`、`d56a80fb` |
| wave-2 | b | `test_editorconfig_application.py` 16 passed、既有会话/编码 244 passed 1 skipped、pyright 0 | `10ebe3dd` |
| wave-3 | c | `test_editorconfig_display.py` 8 passed、状态栏/软换行 27 passed、pyright 0、架构 65 passed | `970eda2f` |
| wave-3 | d | `test_diagnostics.py` 40 passed、`test_cli.py` 55 passed、pyright 0、架构 65 passed | `c050e173` |
| wave-4 | e | `tools.changelog check` 0、`test_changelog_view.py` + `test_docs_index.py` 17 passed | `a95fe8f7`、`266819f9` |
| 评审迭代 | M-1 / m-1..m-6 / R2 2 MINOR | `code-review-expert`（`glm-5.3-flash`）R1 REQUEST_CHANGES → R2 APPROVE；全部 finding 修复 | `7bda677f`..`e9b2bb1f`（共 10 笔） |

主代理收尾全量门禁（均退出码 0）：pyright 0 诊断、`pytest tests/ -q -n auto` 全绿、架构 65 passed、覆盖率 92.87%（≥75）、冒烟 129/129 scenarios · 1579/1579 checks、`tools.changelog check` 0。详细偏离记录与存量债务见 [`../editorconfig-plan.md`](../editorconfig-plan.md) §9。
