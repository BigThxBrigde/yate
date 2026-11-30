# plan-a：L0 git 状态服务（`yate/services/git.py`）— wave-1

- 所属波次：**wave-1**（与 plan-b 并行，文件互不重叠）
- 依赖：无（本计划是全任务的根）
- 触发条款：architecture-boundaries.md R4（services 不得 import editor_components）、
  §三.5（services/__init__.py 不 re-export）、R2/R6（零 Protocol/TYPE_CHECKING）、
  python-coding-style §3.5（PEP 695 `type` 别名）。守卫面：`tests/test_architecture.py`
  #8 `test_keymaps_services_and_models_stay_ui_free`（`UI_FREE_PACKAGES` 含 `services`，
  新文件自动纳入）、#33 `test_no_unregistered_upward_imports`（`_LAYER_RANKS` 未列 services/
  前缀 → 默认 L0，任何向上 import 即红）。

## 一、输入

- issue §二 硬约束 1/2/4（L0 叶子、runner 构造器注入、porcelain v2、允许 diff hunk）；
- 调研事实：idle_tracker.py:16-40（注入式纯数据服务范本）、events.py:35-39（`type` 别名）、
  shell.py:68-164（subprocess 超时/降级先例）、services/__init__.py:17-22（不 re-export）。

## 二、独占文件清单

| 文件 | 动作 |
|---|---|
| `yate/services/git.py` | 新增（预计 ≤ 320 行，远低于 800 阈值，无需豁免） |
| `yate/services/__init__.py` | 仅 docstring 成员列表追加 `yate.services.git` 一行（:12 附近，仿 idle_tracker 条目） |
| `tests/test_git_service.py` | 新增（fake runner 注入，不依赖真实 git） |

## 三、模块设计（定位到符号，实现者按此落地）

```python
"""Git repository status for the editor chrome (L0 leaf service, UI-free).

Parses ``git status --porcelain=v2 --branch -z`` into a frozen
:class:`RepoState` and ``git diff HEAD --unified=0`` hunks into
:class:`LineMarks`.  The process runner and the workspace root are
constructor-injected; the module performs no I/O at import time, owns no
thread, no timer and no Textual worker -- :class:`yate.flows.git_flows.GitFlows`
(L3) drives the polling lifecycle.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path

from yate.logs import tracing

log = tracing.get_logger(__name__)

#: argv + cwd -> (returncode, stdout).  Tests inject fakes; the default
#: implementation :func:`run_git` caps blocking at ``_GIT_TIMEOUT_SECONDS``.
type GitRunner = Callable[[list[str], Path], tuple[int, str]]

#: One subprocess call budget; a hung git never holds the worker thread longer.
_GIT_TIMEOUT_SECONDS: float = 5.0


class GitFileKind(Enum):
    """Coarse worktree/index status of one path (porcelain v2 XY collapse)."""

    ADDED = auto()
    MODIFIED = auto()
    RENAMED = auto()
    DELETED = auto()
    UNTRACKED = auto()
    UNMERGED = auto()


@dataclass(frozen=True)
class GitSegment:
    """Status-bar chip payload: branch label plus dirty flag."""

    label: str          # branch name, or "detached" / "HEAD@{...}" fallback
    dirty: bool


@dataclass(frozen=True)
class LineMarks:
    """0-based buffer rows carrying each change class for one file."""

    added: frozenset[int]
    modified: frozenset[int]
    deleted: frozenset[int]   # rows ADJACENT to a pure-deletion hunk (ruling 1)


@dataclass(frozen=True)
class RepoState:
    """One parsed ``git status --porcelain=v2`` snapshot, repo-relative."""

    root: Path
    branch: str | None        # None = detached HEAD or header missing
    detached: bool
    dirty: bool               # any status record (headers excluded)
    #: posix repo-relative path -> kind (rename records key the OLD path
    #: as RENAMED; untracked ``?`` records key their own path)
    files: dict[str, GitFileKind]

    def kind_for(self, path: Path) -> GitFileKind | None:
        """Status of *path* (files); a directory aggregates its children
        (heaviest wins, order UNMERGED > DELETED > MODIFIED > RENAMED >
        ADDED > UNTRACKED) so deleted files -- absent from listings --
        still surface on the parent directory row."""

    def segment(self) -> GitSegment:
        """Status-bar payload: ``branch or "(detached)"`` + dirty flag."""


class GitService:
    """Polling target for one editor session; caches the last snapshot.

    *workspace_root* is a provider (not a fixed Path) because the workspace
    root changes on ``:cd`` / open-target while the service instance lives
    for the whole session (LspManager workspace_root lambda precedent,
    editor_compose.py:110).  All methods are safe to call from a worker
    thread; none touch UI.
    """

    def __init__(
        self,
        workspace_root: Callable[[], Path | None],
        runner: GitRunner = run_git,
    ) -> None: ...

    @property
    def state(self) -> RepoState | None: ...

    def refresh(self) -> RepoState | None:
        """Run ``git status --porcelain=v2 --branch -z`` once; return and
        cache the snapshot.  Degradations all yield ``None`` (and clear the
        cache): no root, runner failure (returncode != 0 or (-1, "")),
        unparseable output.  A root change since last call clears caches."""

    def segment(self) -> GitSegment | None:
        """Status-bar chip from the cached state (``None`` before the first
        successful refresh or outside a repo)."""

    def kind_for(self, path: Path) -> GitFileKind | None:
        """Cached-state lookup for tree coloring (``None`` = clean/unknown)."""

    def line_marks(self, path: Path) -> LineMarks | None:
        """Row marks for one file, computed via ``git diff HEAD --unified=0
        --no-color -- <relpath>`` and cached per refresh (key: posix rel
        path).  ``None`` when: no state, path outside root, kind UNTRACKED
        (no baseline), or diff run failed.  Empty LineMarks for clean files."""
```

### 解析规则（写进模块 docstring 与实现）

1. `-z` 记录切分：`output.split("\x00")`，逐 token：
   - `# branch.head <name>` → branch；`(detached)` → `detached=True, branch=None`；
   - `1 <XY> ...` → `files[fields[8]] = kind(XY)`；
   - `2 <XY> ...` → 同上，且**下一个 token 是 newPath**（跳过，键记旧路径 RENAMED）；
   - `u <XY> ...` → `files[fields[9]] = UNMERGED`；
   - `? <path>` → `UNTRACKED`；
   - `! ...` / 未知前缀 → 跳过（版本漂移降级）。
2. XY 折叠优先级：任一字符 `U`，或 XY ∈ {`AA`,`DD`,`AU`,`UA`,`DU`,`UD`,`UU`} → UNMERGED；
   `D` → DELETED；`A` → ADDED；`R` → RENAMED；`C`/`M`/`T` → MODIFIED；其余 → MODIFIED。
3. hunk 分类（`@@ -x,y +a,b @@`，git 1-based 转 0-based）：
   - `y == 0 and b > 0` → added 行 `a-1 .. a-1+b-1`；
   - `b == 0 and y > 0` → deleted 标记行 `max(0, a-1+1)` 再由调用方钳到 `line_count-1`
     （服务内不感知 buffer 行数，返回原始行号；**钳位在 view 侧做**，见 plan-c）；
   - 其余（两侧均 >0）→ modified 行 `a-1 .. a-1+b-1`。
4. `run_git(argv, cwd)`：`subprocess.run(argv, cwd=str(cwd), capture_output=True,
   text=True, encoding="utf-8", errors="replace", timeout=_GIT_TIMEOUT_SECONDS)`；
   `FileNotFoundError`/`OSError`/`subprocess.TimeoutExpired` → `(-1, "")`（记 log.warning，
   惰性 `%s` 格式，R12）。argv 恒为列表（`shell=False`，杜绝注入；run_argv 先例 shell.py:140）。
5. 非 ASCII 路径：porcelain v2 默认 `core.quotePath` 会八进制转义非 ASCII——refresh 时追加
   `-c core.quotePath=false` 于 argv 头部（`git -c core.quotePath=false status ...`），
   配合 `-z` 保证空格/非 ASCII 路径原样可解。

### 编码红线（验收即查）

- 无 `Protocol` / `TYPE_CHECKING` / `Any` / `# type: ignore` / 相对导入；
- `from __future__ import annotations` 首行可执行语句；公共函数/类全签名注解 + docstring；
- 行宽 ≤ 100；注释/docstring 纯 ASCII（守卫 #34）——porcelain 示例行如含非 ASCII 一律
  `\uXXXX` 转义进**字符串字面量**（测试数据同理，守卫 #34 只拦注释不拦字面量）；
- 日志 `log = tracing.get_logger(__name__)` + 惰性 `%s`（守卫 #14/#15）。

## 四、测试用例（tests/test_git_service.py，全部 fake runner 注入）

fixture：`make_service(records, diff_output="") -> GitService`——闭包 fake runner，按
argv 分派（`status` → 预置 porcelain 文本，`diff` → 预置 diff 文本），记录 argv 供断言。

| 用例名 | 三要素（前置/操作/断言） |
|---|---|
| `test_parse_modified_record_yields_modified_kind` | 输入 `1 M. N... 100644 100644 100644 abc def a.py`；refresh；断言 `files == {"a.py": MODIFIED}`、`dirty is True` |
| `test_parse_untracked_record_yields_untracked_kind` | 输入 `? new.txt`；断言 kind UNTRACKED |
| `test_parse_rename_record_keys_old_path` | 输入 `2 R. N... ... old.py\0new.py`；断言 `files["old.py"] is RENAMED` 且 `"new.py" not in files` |
| `test_parse_unmerged_record_yields_unmerged_kind` | 输入 `u UU N... ... both.py`；断言 UNMERGED |
| `test_parse_branch_header_sets_branch` | 头 `# branch.head main`；断言 `branch == "main"`、`detached is False` |
| `test_parse_detached_head_marks_detached` | `# branch.head (detached)`；断言 `branch is None`、`detached is True`、`segment().label == "(detached)"` |
| `test_parse_path_with_space_and_non_ascii` | `? dir name/\u4e2d\u6587.md`（-z 原样）；断言键含空格与 CJK 名、不崩溃 |
| `test_clean_repo_not_dirty` | 仅头行无记录；断言 `dirty is False`、`files == {}` |
| `test_non_repo_returns_none_and_clears_cache` | fake runner 返回 `(128, "")`；refresh 前已有缓存态；断言 refresh 返回 None 且 `state is None` |
| `test_runner_missing_git_degrades_to_none` | fake runner 返回 `(-1, "")`；断言 None、无异常 |
| `test_unknown_record_is_skipped` | 混入 `! ignored` 与 `9 weird`；断言其余记录照常解析 |
| `test_line_marks_added_hunk` | diff `@@ -0,0 +1,3 @@`；断言 `added == frozenset({0,1,2})`、modified/deleted 空 |
| `test_line_marks_modified_hunk` | `@@ -10,2 +10,2 @@`；断言 `modified == {9,10}` |
| `test_line_marks_pure_deletion_hunk_marks_adjacent_row` | `@@ -5,3 +7,0 @@`；断言 `deleted == {7}`（0-based 后继行，裁决 1） |
| `test_line_marks_mixed_hunk_classifies_both_sides` | `@@ -1,1 +1,2 @@\n@@ -9,2 +11,0 @@` 两段；断言 added/modified/deleted 各自命中 |
| `test_line_marks_untracked_file_returns_none` | 文件 kind UNTRACKED；断言 None 且 fake runner 未收到 diff 调用（argv 记录断言） |
| `test_line_marks_cache_cleared_on_refresh` | 两次 refresh 间改 fake 输出；断言第二次 marks 更新（缓存代际正确） |
| `test_root_change_clears_state` | workspace_root provider 可变闭包；换根后 refresh；断言旧 files 不残留 |
| `test_refresh_passes_porcelain_v2_branch_z_argv` | 断言 fake 收到的 status argv 恰为 `["git", "-c", "core.quotePath=false", "status", "--porcelain=v2", "--branch", "-z"]`、cwd 为根 |
| `test_kind_for_directory_aggregates_heaviest_child` | files 含 `pkg/a.py: DELETED` 与 `pkg/b.py: MODIFIED`；断言 `kind_for(root/"pkg") is DELETED`（聚合序） |
| `test_segment_dirty_flag_tracks_records` | 头 + 一条 `1 M.` 记录；断言 `segment() == GitSegment("main", True)` |

异常流/边界全覆盖（非仓库、git 缺失、detached、空格/非 ASCII、未知记录、缓存代际）。

## 五、验收命令（执行者运行）

```powershell
.venv\Scripts\python.exe -m pyright yate/services/git.py tests/test_git_service.py
.venv\Scripts\python.exe -m pytest tests/test_git_service.py -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q          # 49 passed（git.py 自动落 R4/层秩守卫面）
.venv\Scripts\python.exe -m pytest tests/ -q -n auto                      # 全量回归（本波仅新增文件，预期全绿）
```

通过判定：pyright 零诊断；新测试全绿；架构 49 条全绿；全量 pytest 退出码 0。

## 六、风险与回滚

- 风险：porcelain v2 字段位（`fields[8]`/`[9]`）随 git 版本增减 → 解析用"前缀 token 定长 +
  越界即跳过"策略，未知记录不抛；用例 `test_unknown_record_is_skipped` 锁行为。
- 风险：`-c core.quotePath=false` 在极老 git（<2.18 无 v2）不可用 → returncode!=0 即整体
  降级 None（不误报）。
- 回滚：`git revert` plan-a 提交（两文件 + 一测试），无下游依赖时零残留。

## 七、执行期偏差与主代理复核（2026-11-30，wave-1）

执行者以真实 git 2.37 探针实测后修正、主代理复核通过的偏差（意图与测试断言原文不变）：

1. `2`（rename）记录字段位：实测路径布局为 `R100 <newPath>\0<oldPath>\0`，落地为
   键 = 紧随 token（旧路径）→ RENAMED，`fields[9]` 新路径不入键（计划字面 `fields[8]`
   会把 `R100` 当路径）；
2. `u`（unmerged）记录路径在 `fields[10]`（四 mode 字段，计划写 `fields[9]` 会键入哈希）；
3. fixture `make_service` 返回 `(service, calls)` 二元组以支持 argv 记录断言（#15/#19）；
4. "unparseable output" 降级判定落地为 `code==0 且输出为空 → None`；
5. 用例 #14 断言按计划规则 3 口径（该两段 hunk 产生 modified+deleted，added 空）；
6. `line_marks` 用例先 `refresh()`（服务契约基于缓存态）；
7. `git.py` 实测 382 行（预估 ≤320，仍远低于 800 阈值，无需豁免）。

移交事实（plan-c 消费面）：无 `-uall` 时纯新目录的未跟踪内容折叠为 `? dir/` 单记录，
目录内文件行 `kind_for` 返回 None——树着色需按目录聚合口径处理。

主代理独立复核：pyright 零诊断；`test_git_service.py` 21 条全绿；架构 49 passed。
