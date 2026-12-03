# git-integration plan-h：独立复查修复波（2026-12-02）

> **勘误（2026-12-03 pr-review）**：本波对 `u` porcelain v2 记录的判断
> （4 hash / `maxsplit=11` / `parts[11]`）是错误的。真实 git 为 4 mode + 3 hash，
> 路径在 `parts[10]`（`maxsplit=10`）。原因：当时探针以含空格路径
> `a b.txt` 做 `split(" ")` 计数，误将路径分词当成额外 hash 字段。
> 该错误已在 `git-integration-pr-review-fixes-plan.md` 的 wave-1 回退；
> rename 双路径与 file manager 重绘两项修复保留。

状态：APPROVED-UNATTENDED（用户 2026-12-02 明确「进入无人值守，继续执行」，按
`task-orchestration.md` §二.5 的用户显式预授权执行，不再等待逐项确认）。

规范来源：本目录 `overview.md` 与 `issue-IKZ3YP.md`。本波是存量任务的续作修复，
不新建 worktree / 分支，沿用 `yate-git-integration` / `feature/enh-git-integration`。

## 一、复查结论

按 `code-review-expert` 剧本派发的评审子代理零产出（工具返回 `code=10003`），依
`task-orchestration.md` §三由主代理兜底复查；复查读取现有 plans、真实 git 探针、
活跃代码与相关测试。结论：**REQUEST_CHANGES**，1 major / 2 minor，无越界改动。

| 级别 | 问题 | 证据 |
|---|---|---|
| MAJOR | `u` porcelain v2 记录把第 4 个 hash 当成路径 | 真实 git 2.x 探针（本波临时 `_probe_v2_format.py`）输出 `fields=12`，路径在 `fields[11]`；`services/git.py:259-263` 用 `split(" ", 10)` / `parts[10]` / `len==11`；`tests/test_git_service.py:98-105,152-160,430` 的 fixture 只给 3 个 hash，固化了错误格式 |
| MINOR | rename 记录只键旧路径，新路径无着色 / gutter | `services/git.py:265-271` 只写 `files[old]` 并 `index += 2`；overview §七.7 已登记 m5 |
| MINOR | git 快照变化时 file manager 屏幕不重绘 | `flows/git_flows.py:140-155` 仅 `refresh_status` / `refresh_views` / `refresh_explorer`；`editor_compose.py:161` 未接 file manager 回调；`screen.py:415-444` 的 `_rebuild_rows` 只在初次构建/主题切换/手动刷新时执行 |

影响：冲突文件在 explorer / file manager 中不着色，`kind_for` 目录聚合也拿不到冲突文件；
gutter 冲突行标记丢失。状态栏 dirty 仍为真，故现有测试未暴露该偏差。

## 二、目标与非目标

目标：修正 `u` 记录解析（含测试夹具与规范文案），让 rename 新旧路径同时着色，
让已打开的 file manager 在 git 快照变化时即时重绘，并同步豁免行数表。

非目标：不改 git 写操作、轮询频率、OPTION_SPECS、主题 token；不改历史评审/plans 原始结论
（仅在 overview 追加执行实录）；不新增架构守卫。

## 三、执行波次

| 波次 | 独占文件 | 依赖 |
|---|---|---|
| h1 解析修复 | `services/git.py`、`tests/test_git_service.py`、`.trae/documents/git-integration-plans/git-integration-review-fix-plan-h.md`（口径更正） | 无 |
| h2 着色与重绘 | `editor_components/file_manager/screen.py`、`flows/file_manager_flows.py`、`flows/git_flows.py`、`editor_compose.py`、`tests/test_git_file_manager.py`、`tests/test_git_flows.py`、`.trae/rules/architecture-boundaries.md`、`tests/test_architecture.py` | h1 验收通过 |

两波文件零重叠，严格串行。临时探针 `_probe_v2_format.py` 为未跟踪产物，收尾前删除，
不进入提交。

### h1 具体改动

1. `services/git.py` 模块 docstring（16-17 行）：`u` 记录改为
   `maxsplit=11`、路径 `parts[11]`，并明确「four mode fields + four hash fields」。
2. `services/git.py:258-263`：注释与常量同步为 11 / `parts[11]` / `len(parts)==12`。
3. `tests/test_git_service.py`：所有 `u` fixture 补第 4 个 hash（与真实 git 对齐）；
   修正 docstring 与用例名；新增「真实字段布局」回归用例，锁定 4 hash + 空格路径。
4. `services/git.py:265-271`：rename 记录同时键入新路径（`fields[9]`）与旧路径，
   两者 kind 均为折叠后的 XY；原 `index += 2` 不变。
5. `tests/test_git_service.py::test_parse_rename_record_keys_old_path` 改为断言新旧路径
   均键为 RENAMED；补一条新路径含空格的 rename 用例。
6. 规范文案核对：`issue-IKZ3YP.md` 是原始 Gitee issue 的逐字转录，不含字段布局描述，
   故无需修改；此前在聊天中生成的 issue 草稿文案（非仓库文件）已同步修正口径，
   本节按实际文件状态更正。

### h2 具体改动

1. `FileManagerScreen.refresh_git_colors()`：轻量重绘（`_rebuild_rows` +
   `_render_list(previous=self._cursor_path())` + `_refresh_status`），未挂载或无条目时直接返回；
   不重建目录缓存、不重新读盘。
2. `FileManagerFlows`：持有最近构建的 screen 引用，新增 `refresh_git_colors()` 委托方法；
   `_build_screen` 注入时记录引用，挂载态由 screen 自判，避免持有 App。
3. `GitFlows`：构造新增可选 `refresh_file_manager: Callable[[], None] | None = None`，
   `_refresh_and_apply` 在 `refresh_explorer()` 之后调用（缺省 None 无行为变化）。
4. `editor_compose.py::_build_git_flows`：接
   `refresh_file_manager=lambda: ed.file_manager_flows.refresh_git_colors()`，
   与既有 lambda 惰性解引用形态一致。
5. `tests/test_git_file_manager.py` 新增 screen 重绘用例（git_kind 返回值变更后 rows 颜色变化，
   光标路径保持）；`tests/test_git_flows.py` 新增 fan-out 调用用例（既有 harness 加性扩展）。
6. `.trae/rules/architecture-boundaries.md` §三.7 行数表与
   `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS` 同步 `file_manager/screen.py`
   的实测 `splitlines()` 值；复测守卫 #46 三方一致。

## 四、验收命令

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

通过判定：pyright 0；全量 pytest exit 0；架构 49 passed；覆盖率 ≥75%；
冒烟 exit 0；changelog exit 0；`never awaited` 计数不回退（plan-g 口径为 0）。

## 五、风险与回滚

| 风险 | 处置 |
|---|---|
| rename 新路径键入后目录聚合语义变化 | 新旧路径同 kind，聚合只增不减；测试逐键对照线性扫描 |
| file manager 重绘抢光标 / 丢失筛选 | 复用 `_render_list(previous=...)`，不动 `_entries` / filter / dir cache |
| screen 引用陈旧 | screen 自判 `is_mounted`，空操作；flows 不持有 App |
| 豁免行数漂移 | h2 结束后实测两处同步，#46 守卫兜底 |

回滚：逐波 `git revert <commit>`；无持久化 schema，revert 即净。

```mermaid
flowchart LR
    A["h1 解析修复<br/>u 4 hash + rename 双路径"] --> B["h2 重绘接线<br/>FM screen + flows + compose + 行数表"]
    B --> C["六道门禁 + never-awaited 复核"]
```
