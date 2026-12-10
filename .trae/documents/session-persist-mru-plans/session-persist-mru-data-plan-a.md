# 子计划 a：L1 数据层（快照模型 / RecentFiles / 选项登记）— wave-1

前置必读：[overview.md](overview.md)（总纲）、`.trae/rules/architecture-boundaries.md`（R4/层秩）、
`.trae/rules/python-coding-style.md`。

## 1. 输入与取证事实（worktree @ 67ec1b13 实读）

- [session.py](../../../yate/session.py)（实测 710 行，splitlines 口径）：
  `EditorSession` :274；`docs`/`index`/`search` :285-287；`MacroState` :46、
  `MarkBook` :87、`JumpList` :135（L1 状态类同列先例）；`ViewState` :562-569
  （`cursor`/`anchor`/`scroll_col`/`scroll_row`）；`Leaf` :572-594（`id`/`doc`/
  `states: dict[int, ViewState]` 按 `Document.uid` 键控）；`Split` :597-603
  （`axis`/`children`/`sizes`）；`Node = Leaf | Split` :606；`leaves` :612、
  `find_leaf` :622、`replace_node` :633、`remove_node` :643。
- [config.py](../../../yate/config.py)（615 行）：`YateConfig` 字段区 :139-217
  （`git_enable` :185、`git_poll_interval` :189 为 bool/int 新选项先例）；
  `OPTION_SPECS` :365-573（`git_enable` spec :525-535、`git_poll_interval` spec
  :536-547 为 bool/int settable 先例）；`KNOWN_OPTIONS` :578 由
  `rc_visible` 派生；`SET_OPTION_SPECS` :585 由 `settable` 派生。
- [yaterc_options.py](../../../yaterc_options.py) :471-489 `_extract_options`
  遍历 `OPTION_SPECS` 逐项 `setattr` —— 选项只登记 `OPTION_SPECS` 即自动获得
  yaterc 加载，无需改加载器。
- [data_store.py](../../../yate/services/data_store.py)：`read_text` :90-104、
  `write_text` :107-136（原子替换）、`remove` :139-151、`names` :154-163。
- [tests/test_architecture.py](../../../tests/test_architecture.py)：
  `_LAYER_RANKS` :142-162（**未登记模块按 L0 计**，见
  `test_no_unregistered_upward_imports` docstring :838-848 —— 新 L1 模块必须登记，
  否则 `session_snapshot.py -> yate.session` 会被误判向上）；`UI_FREE_FILES`
  :187-194（R4 单文件守卫面）；`UPWARD_EDGES_FROZEN` :169 为空集。
- 触发的架构条款：R4（session.py/session_snapshot.py 禁 import
  editor_components）、层秩登记（新增根级 L1 模块）、§三.5（`__init__` 惰性，
  本计划不新增包，不涉及）。守卫：`test_keymaps_services_and_models_stay_ui_free`、
  `test_no_unregistered_upward_imports`、`test_ui_free_layers_do_not_import_textual_app`。

## 2. 独占文件清单（wave-1 内只改这些）

| 文件 | 操作 |
|---|---|
| `yate/session_snapshot.py` | 新增（L1，约 300 行） |
| `yate/session.py` | 修改（新增 `RecentFiles`，约 +55 行） |
| `yate/config.py` | 修改（2 个字段 + 2 条 spec，约 +42 行） |
| `tests/test_session_persistence.py` | 新增（编解码用例） |
| `tests/test_recent_files.py` | 新增（模型用例） |
| `tests/test_architecture.py` | 修改（层秩 + UI_FREE 登记） |

## 3. 具体修改

### 3.1 新增 `yate/session_snapshot.py`（L1，只依赖 stdlib + `yate.session` + `yate.editor_core.document`）

模块 docstring 声明职责：会话快照的纯数据模型、JSON 编解码与校验、会话名合法
性、纯树装配。**不 import Textual / editor_components / data_store**（I/O 归 L3）。

类型与常量（全部 PEP 695 / `X | None` 风格，`from __future__ import annotations`）：

```python
#: Snapshot schema version; readers refuse anything above it.
SNAPSHOT_VERSION: int = 1

#: Legal session slot names for :mksession / :loadsession / :delsession.
SESSION_NAME_CHARS: str = "A-Za-z0-9_-"   # 用 re.fullmatch(r"[A-Za-z0-9_-]+", name) 实现

@dataclass(frozen=True)
class ViewStateSpec:
    cursor: tuple[int, int]
    anchor: tuple[int, int] | None
    scroll_col: int
    scroll_row: int

@dataclass(frozen=True)
class LeafSpec:
    doc: int                                  # docs 下标
    states: dict[int, ViewStateSpec]          # docs 下标 -> 视图状态

@dataclass(frozen=True)
class SplitSpec:
    axis: Axis                                # yate.session.Axis
    sizes: list[float]
    children: list[NodeSpec]

type NodeSpec = LeafSpec | SplitSpec

@dataclass(frozen=True)
class SessionSnapshot:
    version: int
    workspace_root: str | None
    docs: tuple[str, ...]                     # posix 分隔；workspace 相对优先
    active: int
    active_leaf: int                          # leaves() 序号
    tree: NodeSpec
```

函数（公共 API）：

- `is_valid_session_name(name: str) -> bool` —— `re.fullmatch(r"[A-Za-z0-9_-]+", name)`。
- `encode_snapshot(snapshot: SessionSnapshot) -> str` —— `json.dumps`（dict 形态：
  tree 递归 `{"type": "leaf"|"split", ...}`，cursor/anchor 用 `[row, col]` 数组）。
- `decode_snapshot(text: str) -> SessionSnapshot | None` —— 全程 try/except
  （`json.JSONDecodeError`、`KeyError`、`TypeError`、`ValueError`）；
  校验：`version` 存在且 `<= SNAPSHOT_VERSION`、`docs` 为 str 列表、`active`/
  `active_leaf` 为 int 且在界内（越界钳制到合法值而非拒绝）、tree 递归形状合法
  （leaf 的 doc 下标在界内、split 的 sizes 为正数列表且与 children 等长）；
  任一失败 `log.warning("session snapshot rejected: %s", reason)` 后返回 `None`。
  接受缺 `workspace_root`（按 None 处理）以容忍手工编辑的文件。
- `relative_path(path: Path, root: Path | None) -> str` —— root 下取相对 posix
  形态，否则绝对 posix 形态（保存侧用）。
- `resolve_path(raw: str, root: Path | None) -> Path | None` —— 绝对直接用；
  相对且 root 非 None 则 `root / raw`；相对且 root 为 None 返回 None（跳过）。
- `tree_to_spec(node: Node, doc_index: Callable[[Document], int | None],
  state_of: Callable[[Leaf, Document], ViewStateSpec]) -> NodeSpec | None`
  —— 纯递归：Leaf 经 `doc_index` 取下标（取不到返回 None，调用方剪枝）；
  Split 递归 children（任一 child 为 None 则整棵该子树按 None 上抛，由
  `PaneManager.snapshot` 剪枝处理）。
- `restore_tree(spec: NodeSpec, resolve_doc: Callable[[int], Document | None])
  -> tuple[Node, list[Leaf]] | None` —— 纯递归装配：Leaf 用
  `resolve_doc(spec.doc)` 建 `Leaf(id, doc)` 并把 spec.states 翻译为
  `leaf.states[doc.uid] = ViewState(...)`；Split 递归（child 为 None → 返回
  None）；复用 `yate.session._normalized` 语义校验 sizes（和为 0 时均分）。
  返回 `(根节点, leaves() 序列表)`；任何 doc 缺失 → None（调用方按 AC3 剪枝，
  见 plan-b 的「逐 leaf 降级」策略：先按 docs 列表过滤，树装配阶段 doc 缺失
  即整快照 None 是可接受的兜底，因为 resolve_doc 由 plan-b 保证「开不了的下标
  会被剔除后重排」）。

行数预估 ~300 行 < 800，单一职责，无需豁免。

### 3.2 `yate/session.py` 新增 `RecentFiles`（:295 `self.jumps = JumpList()` 之后加 `self.recent = RecentFiles()`）

```python
class RecentFiles:
    """Most-recently-used file paths with a dynamic capacity cap (L1).

    Paths are stored resolved-and-deduplicated, newest first.  The cap is
    read from the config on every mutation, so ``:set mru_size`` trims on
    the next record; ``trim`` applies a lowered cap immediately.
    """

    def __init__(self) -> None:
        self._paths: list[Path] = []

    def record(self, path: Path, *, cap: int) -> None:
        """Move *path* to the front (dedup by resolved path) and trim."""
        resolved = path.resolve()
        self._paths = [p for p in self._paths if p.resolve() != resolved]
        self._paths.insert(0, resolved)
        if cap <= 0:
            self._paths.clear()
            return
        del self._paths[cap:]

    def items(self) -> tuple[Path, ...]:
        """Snapshot of the MRU order (newest first)."""
        return tuple(self._paths)

    def rank_of(self, path: Path) -> int | None:
        """0-based recency rank of *path*, or ``None`` when absent."""
        resolved = path.resolve()
        for index, candidate in enumerate(self._paths):
            if candidate == resolved:
                return index
        return None

    def trim(self, cap: int) -> None:
        """Drop everything past *cap* (0 clears the list entirely)."""
        if cap <= 0:
            self._paths.clear()
        elif len(self._paths) > cap:
            del self._paths[cap:]

    def replace_all(self, paths: list[Path]) -> None:
        """Load a persisted MRU list (restore path; order as given)."""
        self._paths = list(dict.fromkeys(p.resolve() for p in paths))
```

- `EditorSession.__init__`（:284-295 区段尾部）加 `self.recent = RecentFiles()`。
- cap 策略：`record` 由调用方（plan-b `SessionFlows`）传
  `cap=self._session.config.mru_size`，L1 不反向读 config，保持纯模型。
- 预估 +55 行 → session.py ~765 行 < 800，无需豁免（在 plan-b/d 收尾时复核）。

### 3.3 `yate/config.py` 新增选项（单一来源）

- `YateConfig` 字段（:189 `git_poll_interval` 之后插入）：
  ```python
  #: Master switch for session persistence (``session_persist = False`` in
  #: yaterc).  On by default: exit saves the default slot and startup
  #: restores it; explicit :mksession / :loadsession keep working when off.
  session_persist: bool = True
  #: Capacity of the most-recently-used file list (``mru_size = 100``).
  #: Bounded 0..500; 0 disables MRU tracking and the Ctrl+P recent group.
  mru_size: int = 100
  ```
- `OPTION_SPECS`（:547 `git_poll_interval` spec 之后插入两条，风格照抄
  :525-547）：
  ```python
  OptionSpec(
      name="session_persist",
      aliases=(),
      rc_visible=True,
      settable=True,
      kind="bool",
      domain=None,
      invalid_message="session_persist must be on|off (true/false/1/0/yes/no accepted)",
      invalid_message_fmt="session_persist must be True or False, got {value!r}",
      summary="session_persist=on|off",
  ),
  OptionSpec(
      name="mru_size",
      aliases=(),
      rc_visible=True,
      settable=True,
      kind="int",
      domain=(0, 500),
      invalid_message="mru_size must be an integer between 0 and 500",
      invalid_message_fmt="mru_size must be an integer between 0 and 500, got {value!r}",
      summary="mru_size=100",
  ),
  ```
  注：本波 `SET_APPLY` 尚无 handler，`:set` 会走 `commands.py` :482-491 的
  「no handler」运行时守卫提示 —— 这是 wave 间中间态，wave-3 plan-d 补齐；
  yaterc 加载与本波即生效（AC10 单点定义由此保证）。

### 3.4 `tests/test_architecture.py` 登记

- `_LAYER_RANKS`（:142-162）`("cmdline_completions.py", 1)` 之后插入
  `("session_snapshot.py", 1),`（防「未登记按 L0 计」误判
  `session_snapshot -> yate.session` 为向上边）。
- `UI_FREE_FILES`（:187-194）追加 `"session_snapshot.py",`（R4 守卫面与
  `session.py` 同列）。

## 4. 新增测试与验证方案

### 4.1 `tests/test_session_persistence.py`（本波只落编解码部分）

| 用例名 | 前置 / 操作 / 断言 |
|---|---|
| `test_encode_decode_roundtrip_preserves_snapshot` | arrange：手构 3 docs、active=1、split(horizontal,[leaf0,split(vertical,[leaf1,leaf2])])、states 含 anchor=None 与 anchor=(3,5)、scroll 非 0 的 SessionSnapshot；act：`decode_snapshot(encode_snapshot(s))`；assert：逐字段相等（workspace_root、docs 元组、active、active_leaf、tree 递归结构、ViewStateSpec 四元组） |
| `test_decode_snapshot_corrupt_json_returns_none` | act：`decode_snapshot("{not json")`；assert：返回 None，`caplog` 捕获一条 WARNING（`session snapshot rejected`），无异常抛出 |
| `test_decode_snapshot_missing_fields_returns_none` | 参数化：缺 `docs`、缺 `tree`、缺 `active_leaf`、`docs` 元素非 str、`tree.type` 未知；assert：均返回 None 且有 warning |
| `test_decode_snapshot_newer_version_returns_none` | `version: 999` 合法 JSON；assert None + warning（旧版本向前拒绝） |
| `test_decode_snapshot_missing_workspace_root_tolerated` | 去掉 `workspace_root` 键的合法 JSON；assert 返回快照且 `workspace_root is None` |
| `test_decode_snapshot_out_of_range_active_clamped` | `active=9`（docs 只有 2 条）；assert 返回快照且 active 被钳制（具体钳制值见 plan-b 实现约定：`min(active, len(docs)-1)`），不返回 None |
| `test_decode_snapshot_negative_sizes_rejected` | split sizes 含 `-0.5`；assert None + warning |
| `test_is_valid_session_name_accepts_legal_names` | 参数化 `"demo"`、`"a-b_c9"`；assert True |
| `test_is_valid_session_name_rejects_illegal_names` | 参数化 `""`、`"../x"`、`"has space"`、`"中文"`、`"a.json"`；assert False |
| `test_resolve_path_relative_without_root_returns_none` | `resolve_path("a/b.py", None)`；assert None（AC3/AC9 降级路径） |
| `test_resolve_path_absolute_passthrough` | 绝对 posix 串；assert 返回同一路径 |

验证目标：AC9（损坏/旧版本/非法名不致崩溃与路径逃逸）+ 编解码契约。
命令：`.venv\Scripts\python.exe -m pytest tests/test_session_persistence.py -q`
（退出码 0）。

### 4.2 `tests/test_recent_files.py`（本波落模型部分）

| 用例名 | 前置 / 操作 / 断言 |
|---|---|
| `test_record_dedupes_by_resolved_path` | tmp_path 下建 `a.py` 与其符号等价路径不可靠 → 改用同一路径两种大小写不可靠（Windows）→ 直接 record 两次同一 Path；assert `items()` 长度 1 |
| `test_record_moves_existing_path_to_front` | record p1、p2、p3；再 record p1；assert `items() == (p1, p3, p2)` |
| `test_record_trim_to_cap` | cap=2 时 record 3 条；assert `items()` 长度 2 且最新在前 |
| `test_record_cap_zero_clears` | cap=0；assert `items() == ()` |
| `test_rank_of_returns_recency_index` | record p1、p2；assert `rank_of(p1) == 1`、`rank_of(p2) == 0`、`rank_of(p3) is None` |
| `test_trim_lower_cap_drops_tail` | 3 条后 `trim(1)`；assert 只剩最新 1 条 |
| `test_trim_zero_clears_all` | `trim(0)`；assert 空 |
| `test_replace_all_dedupes_keeping_first_position` | `replace_all([p1, p2, p1])`；assert `items() == (p1.resolve(), p2.resolve())` |

验证目标：MRU 模型行为（AC6/AC7 的模型侧根基）。
命令：`.venv\Scripts\python.exe -m pytest tests/test_recent_files.py -q`（退出码 0）。

### 4.3 既有测试回归

- `.venv\Scripts\python.exe -m pytest tests/test_config.py tests/test_option_specs.py tests/test_architecture.py -q`
  —— 新 spec 进入 `KNOWN_OPTIONS`/`SET_OPTION_SPECS` 派生面 +
  `test_option_definitions_have_single_source` 继续通过（新选项只写在
  `OPTION_SPECS`，未在 `yaterc_options.py` 内联）。
- `.venv\Scripts\python.exe -m pytest tests/test_session.py tests/test_data_store.py -q`
  —— session.py / config.py 改动回归。
- `.venv\Scripts\python.exe -m pyright yate/ tests/` —— 零诊断。

## 5. 输出

- L1 快照模型 + 编解码 + 会话名校验 + 纯树装配可独立单测；
- `EditorSession.recent` 就位；
- `session_persist` / `mru_size` 完成 yaterc 侧加载（`:set` 运行时副作用归 plan-d）；
- 架构守卫面登记完成。

## 6. 风险与回滚（本计划局部）

- 风险：`_LAYER_RANKS`/`UI_FREE_FILES` 漏登记 → 架构测试红（已在本计划内完成登记）；
  `decode_snapshot` 校验过严拒绝手工编辑的合法文件 → `workspace_root` 允许缺失、
  active 越界钳制而非拒绝。
- 回滚：三个 yate/ 文件独立还原即回原状；新数据文件（测试用 tmp_path）无残留。

## 7. 执行记录（wave-1，主代理回填）

- 实施完成（2026-12-07，plan-executor 子代理执行，主代理独立复跑确认）。
- **偏离记录**：新增改动文件 `tests/test_option_specs.py`（计划 §4.3 未列入独占清单，属计划缺口）：
  新增 2 个 OPTION_SPECS 条目后钉死断言失效——`len(rc_names) == 16` 更新为 `== 18`；
  SET / rc_visible 顺序元组在 `git_poll_interval` 后插入 `session_persist`、`mru_size`。
  测试文件补改经主代理授权，产品源码零偏离。
- **实现偏离**：测试告警断言用仓库既有 `_LogCapture` handler 替代 `caplog`
  （`yate` 根 logger `propagate=False`，caplog 捕不到 yate logger 记录），断言语义不变。
- **实测**：`tests/test_session_persistence.py` 20 passed、`tests/test_recent_files.py`
  8 passed、回归批 215 passed（含 test_option_specs / test_config / test_architecture），
  pyright 0 errors，全部退出码 0。`session_snapshot.py` 实测 460 行（< 800 无需豁免）。
