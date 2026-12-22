# Code Review: 全仓多维度评审（13 维度，只读）

- 日期：2026-12-11
- 基线：`master` `0754764c`（与 `origin/master` 0/0 同步）
- 分支：`feature/fix-multi-dim-review`（worktree，独立 `.venv`）
- 技能：`multi-dim-review` v1.1.0（13 维度）
- 结构：5 名只读分区审查员两波 fan-out（批大小 3+2，硬上限 6）+
  主代理逐条回读与机械取证 + 主代理亲跑六道门禁
- 结论：**REQUEST_CHANGES → 已闭环 APPROVE**（0 BLOCKER / **2 MAJOR** / 6 MINOR 全部修复，
  另 2 条 MINOR 实测撤回、1 条 MAJOR 经反证撤回；5 Suspects / 1 Suggestion 登记）。
  修复提交：`de8fea42`（wave 1+2）、`bcc58fb5`（wave 3+4）、`de7ff9ae`（预评审 2 MINOR）。
  最终六门禁：pyright 0 / pytest `-n auto` 0（4385 passed·10 skipped）/ 架构 49 /
  覆盖率 **92.70%** / 冒烟 129/129·1579/1579 / changelog 0。`code-review-expert` 两轮
  分别报告 2 MINOR（已修）与 APPROVE。

## 一、门禁基线（主代理亲跑，真实退出码）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` | `0 errors, 0 warnings, 0 informations` | 0 |
| `.venv\Scripts\python.exe -m pytest tests/ -q -n auto` | 全绿（10 skipped） | 0 |
| `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` | 49 passed | 0 |
| `.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto` | 4382 passed·10 skipped，覆盖率 **92.69%**（≥75） | 0 |
| `.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4` | **129/129 scenarios**，**1579/1579 checks** | 0 |
| `.venv\Scripts\python.exe -m tools.changelog check` | released 段 up-to-date（unreleased lag 195 commits 属生成器机制） | 0 |

## 二、逐维度结论

| 维度 | 结论 | 关键证据 / 候选 |
|---|---|---|
| D1 Correctness | clean | 4 候选逐条 kill（buffer `rows_loaded` 区间合并 / 多点 bisect 映射 / session 树不变量 / LSP 畸形数据 try-except） |
| D2 Robustness | **1 MAJOR** | `commands.py:504` eager coroutine → `run_worker` |
| D3 Security | clean | 三处 exec 均有 `is_trusted` 门控；yxp casefold / symlink 防御在位；无字符串拼命令 |
| D4 Algorithm & Complexity | clean | 5 项历史 MAJOR 复杂度项均已修（completion / diff_words / diagnostic_at / highlight / search）；1 SUSPECT（diff screen） |
| D5 Performance | clean | 2 SUSPECT（每击键 chrome 重绘 / 补全全文双拷贝，均需 profiler） |
| D6 Architecture Boundaries | clean | R1–R15 逐项取证合规；UI_FROZEN_FILES 15 键完整；无新增向上连线 |
| D7 Project Structure | clean | 8 个体量豁免文件三方一致（§三.7 表 / `SIZE_EXEMPT_LINE_COUNTS` / `splitlines()`） |
| D8 Typing & Static | clean | 1 MINOR 补理由（`pack/_common.py:168`）；其余 `noqa` 均有理由 |
| D9 Style & Idiom | clean | 2 MINOR `#:` 标记不一致；2 条行宽候选实测不成立 |
| D10 Concurrency & Observability | **1 MAJOR** | `file_manager_flows.py:159` + `screen.py:461` 陈旧屏守卫失效 |
| D11 Tests & Verification | 1 MINOR | `test_session_persistence.py:1004` 真实睡眠断言 |
| D12 Docs / Bilingual / Commit | 2 MINOR | 评审记录本机路径；#81 索引状态漂移 |
| D13 Hard Gates | clean | 六门禁配置正确且实测全绿；1 条 changelog 手改 MAJOR 经反证撤回 |

## 三、Findings

### [MAJOR] `yate/commands.py:503-505` — `:loadsession` 传已构造协程给 `run_worker`

**Problem**：`editor.session_flows.load_named_session(name)` 在调用点立即构造协程对象，交给
`editor.app.run_worker(...)`。仓库惯例（`yate/flows/window_flows.py:178-182`、`git_flows.py:105-112`）
明确"只传协程函数，不传 eager coroutine"，因为 worker 在退出期 `exclusive` 组被取消时可能永远不启动，
`filterwarnings = ["error::RuntimeWarning"]`（`pyproject.toml:133`）会把 never-awaited 告警升级为硬失败。
`git_flows.py` 是唯一受控例外，带显式 `close()`；本调用点没有。

**Fix**：`partial(editor.session_flows.load_named_session, name)`，并补回归用例断言 worker 载荷
是 callable 而非 coroutine 对象。

### [MAJOR] `yate/flows/file_manager_flows.py:158-160` + `yate/editor_components/file_manager/screen.py:461` — 陈旧屏守卫失效

**Problem**：两处用 `screen.is_mounted` / `self.is_mounted` 作为 stale guard。
`screen.py:258-260` 自己写明 `is_mounted` 在 unmount 后不复位；文件管理器 pop 后 git 轮询仍会通过
L3→L2 注入回调命中 detached DOM（`_render_list` 的 `query_one`、`_refresh_status`），触发 `NoMatches`。
同文件 `:593` 已对同类场景改用 `is_attached`。

**Fix**：两处守卫改 `is_attached`；补 headless + 真实 app pop 两条回归。

### [MINOR] `tests/test_session_persistence.py:1004` — 真实睡眠断言

`await asyncio.sleep(1.05)` 依赖墙钟跨过 `view.py:799` 的 1 Hz 节流（`>= 1.0` 字面量），
违反 `python-coding-style.md` §4.7 / D11。修法：提升为具名常量并在用例中 monkeypatch 为 0，
改用 `conftest.wait_until` 轮询渲染文本。

### [MINOR] `pack/_common.py:168` — `noqa` 缺理由

裸 `# noqa: Any`，同文件 7 处兄弟行均为 `# noqa: Any - PyInstaller has no type stubs`。补齐理由。

### [MINOR] `yate/diagnostics.py:58` / `tools/release/cli.py:50` — 模块常量注释标记

两处模块级常量用普通 `#` 而非 `#:`，与同文件兄弟常量不一致。只改标记，不改措辞。

### [MINOR] `.trae/reviews/2026-12-08-file-manager-first-frame.md:5` — 本机路径未脱敏

暴露本机盘符 worktree 路径，违反 `doc-conventions.md` §五。改为可移植的"独立 worktree（分支名）"措辞。

### [MINOR] `.trae/reviews/README.md:235,434,538` — #81 状态漂移

#81 的叙述段与两处索引行仍写"修复方案待用户批准"，而同文件 `:343-344` 已写明修复随后续轮落地。
三处同改为销账措辞，不编造 commit hash 或合并声明。

## 四、撤回 / 降级记录（adversarial triage）

- **[原 MAJOR → 撤回]** `CHANGELOG.md:10` / `CHANGELOG.zh.md:10` 手改生成文件（审查员 E）：
  `tools/changelog/cli.py:10-12` 明写 `[Unreleased] may lag freely`；`git log -- CHANGELOG.md`
  显示 `:1fa21773` / `:302ccf78` 等多次同类手改属既有实践；`tools.changelog check` exit 0。
  非缺陷，不做修复。
- **[MINOR 撤回 ×2]** `yate/services/fonts.py:194` / `tools/pack/wiki/sources.py:98` "104/103 字符超长"：
  主代理 `splitlines()` 实测均 **100 字符**，恰在上限内（`pack/_common.py:168` 实测 74）。
- 其余审查员候选经逐条回读 kill：buffer 区间合并 / undo delta / pane 树不变量 / LSP 畸形数据 /
  shell 命令拼接 / exec 信任门控 / yxp casefold / symlink / 层秩 / 命名 / 滚动条 / 主题门面 /
  caplog / 主题复原 / support_mouse 门 / 按键 fall-through 等，证据见各审查员报告与本记录 §二。

## 五、Suspects（需 profiler 或设计裁决，不影响 verdict）

> 2026-12-22 清零复核：本节 5 条与 §六 1 条均维持登记（constant-factor / 非热路径 /
> 纯读，需 profiler 或设计裁决，无实测不优化），逐项依据见
> `../documents/open-issues-closure-plan.md` §七 W2。

- [SUSPECT] `yate/editor.py:592` `_refresh_chrome` 每击键全量重绘（constant-factor）；
- [SUSPECT] `yate/editor_lsp/manager.py:641` 补全请求两次全文 `list()` 拷贝（worker + 0.12s 防抖）；
- [SUSPECT] `yate/editor_components/diff/screen.py:356` `_nearest_region` O(R) 扫描 + 每次分配（非热路径）；
- [SUSPECT] `yate/editor_compose.py:174` worker 线程读 `ed.session.doc.path`（纯读，无 UI mutation）；
- [SUSPECT] `yate/flows/git_flows.py:178-183` 四个跨层 repaint 回调失败无 yate tracing
  （Textual worker `exit_on_error=False` 有 devtools 记录；与 MAJOR 2 叠加时静默）。

## 六、Suggestions（不影响 verdict）

- [SUGGESTION] `yate/editor_components/theme/__init__.py:13` 门面 re-export docstring 可补规则编号注明。

## 七、Deferred（登记项现状复核，无新证据维持登记）

- #4 Gitee Go 3.12 镜像（外部基础设施）、#10 PB5 三终端真机矩阵（人工）、
  #11 textobject 无界扫描（明确不修）、#14 logs 桥 handler（懒加载硬约束）、
  #33 进程树终止 O-1/O-2（另案选型）、#48 yxp uninstall 中途 OSError（存量登记）。
- #77 `diagnostic_at`（`manager.py:1139` per-row 索引）、#49 yxp casefold（`manifest.py:279-289`）、
  #81 五项 MAJOR（后续修复轮已落地）均已核实修复在位。

## 八、Strengths

- 信任门控集中在 rc / theme / extensions 三条 RCE 面且按 resolved 路径锚定；
- 所有具名复杂度基准（buffer / 渲染 / completion / highlight / diagnostics）已用增量 / bisect /
  top-k / 有界缓存实现；
- 架构守卫 49 条覆盖 R1–R15 与 A11 体量豁免，8 个豁免文件行数三方一致；
- 六道门禁全绿且覆盖率 92.69%，冒烟 129/129·1579 checks 全通过。

## 九、后续

修复方案：[`../documents/multi-dim-review-2026-12-11-fixes-plan.md`](../documents/multi-dim-review-2026-12-11-fixes-plan.md)
（总纲 + 4 个子计划，4 波执行）。本记录是只读事实文档，不含修复排期；排期以方案文档为准。
