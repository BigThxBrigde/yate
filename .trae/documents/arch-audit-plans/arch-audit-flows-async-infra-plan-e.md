# plan-e：m2 flows 共享异步基础设施 + m6 yxp 双 CLI 分工注记（wave-2）

- 发现来源：IL3XKW m2、m6（m6 裁决降级：overview §四.7）
- 波次：wave-2（与 plan-d ∥ plan-f 并行）
- 性质：L3 flows 层内部收敛；行为保持（debounce / staleness 语义逐点等价迁移）

## 一、目标与非目标

目标：
1. 在 `yate/flows/__init__.py`（实测 56 行，纯 `type` 别名词汇表）落两个共享 helper：`arm_debounce()` / `cancel_debounce()` 与 `StaleToken`，注入 loop、不持句柄，保持分层；
2. 迁移 3 个 flows 模块的同形 debounce（`flows/hover_flows.py:100-106`、`flows/prompt_flows.py:76-83`、`flows/completion_flows.py:149` 附近）与 staleness token 位点（实测 3 文件 22 处命中 / 约 13 个语义位点：hover 8、completion 4、lsp_navigation 10）；
3. 删除逐字复制 7 处的 `Bound ``App.run_worker``` 注释块（实测：`window_flows.py:110`、`shell_flows.py:44`、`lsp_sync.py:48`、`lsp_navigation_flows.py:125`、`hover_flows.py:46`、`document_flows.py:84`、`completion_flows.py:70`；issue 写 6 处），规范表述只留 `flows/__init__.py:35` `SpawnFn` 的 `#:` 文档；
4. 补 `flows/__init__.py` **零子模块 import** 守卫（实测 tests/ 现无此守卫）；
5. m6：`yate/cli.py` 与 `tools/yxp/cli.py` 各加一段分工边界 docstring（安装面 vs 制包面，共享 `yate.services.yxp` 原语）。

非目标（范围修正，取证依据 overview §2.4）：
- **不迁移** `editor_lsp/manager.py:578`（L0）与 `editor_components/highlighting.py`（L2，且用的是 Textual `set_timer` 另一机制）的 debounce——消费 L3 helper 构成向上 import，违反 `test_no_unregistered_upward_imports`；两处保持现状并在 `manager.py` 该处注释补一行"loop.call_later by design (L0; flows helpers are L3)"——**注意** `manager.py` 是行数钉值文件（1275），该行以替换现有注释行方式落地（0 净增）；
- 不改任何 debounce 时长常量与触发语义；
- 不动 `flows/__init__.py` 的 6 个既有 `type` 别名。

## 二、改动设计

### 2.1 `yate/flows/__init__.py`（56 → ~110 行）

模块 docstring 第 10-17 行段（"The one thing this module *does* declare…"）改写为"shared vocabulary **and helpers**"口径，保留"零子模块 import / 向下依赖 `yate.session`"两句承诺。新增（`import asyncio`、`from dataclasses import dataclass` 入 stdlib 组）：

```python
def arm_debounce(
    pending: asyncio.TimerHandle | None,
    delay: float,
    callback: Callable[[], object],
    *,
    loop: asyncio.AbstractEventLoop | None = None,
) -> asyncio.TimerHandle:
    """Cancel *pending* (if armed) and (re)arm one single-shot debounce timer.

    The flows' shared debounce shape (audit IL3XKW m2): every re-arm cancels
    the previous handle first, so a burst collapses into one late callback.
    *loop* is injectable for tests; ``None`` resolves the running loop, same
    as the call sites it replaces.
    """
    if pending is not None:
        pending.cancel()
    active = asyncio.get_running_loop() if loop is None else loop
    return active.call_later(delay, callback)


def cancel_debounce(pending: asyncio.TimerHandle | None) -> None:
    """Drop a pending debounce handle if armed; ``None`` is a no-op."""
    if pending is not None:
        pending.cancel()


@dataclass
class StaleToken:
    """Monotonic request-generation guard for injected-worker flows.

    Bump on invalidation (new target / dismissal), snapshot at dispatch,
    and let the worker check :meth:`is_stale` before applying its result --
    the shape the hover / completion / lsp-navigation flows hand-rolled
    (audit IL3XKW m2).  Stateful, hence a dataclass rather than functions
    (coding-style 3.6: classes only when state demands it).
    """

    value: int = 0

    def bump(self) -> int:
        """Invalidate outstanding results; return the new generation."""
        self.value += 1
        return self.value

    def snapshot(self) -> int:
        """The current generation, to capture alongside a dispatch."""
        return self.value

    def is_stale(self, token: int) -> bool:
        """Whether a captured *token* predates the latest bump."""
        return token != self.value
```

（`StaleToken` 命名不含禁用后缀；非 `*Ops/*Controller/*Feature/*Host/*Delegate`。）

### 2.2 迁移点（逐文件，行为等价）

| 文件 | 现状 | 改后 |
|---|---|---|
| `flows/hover_flows.py` | `:100-106` cancel+`loop.call_later`；`:115-118` dismiss cancel；`self._token` int + `self._stale(token)` 谓词（8 处命中） | `self._timer = arm_debounce(self._timer, HOVER_DEBOUNCE_S, lambda: self._schedule_mouse(pos))`；dismiss 用 `cancel_debounce` + `self._stale.bump()`；`_stale(token)` 薄方法保留为 `return self._stale_token.is_stale(token)`（调用点零改动）或全量替换（执行者择一，同一提交内一致） |
| `flows/prompt_flows.py` | `:76-83` `_live_timer = loop.call_later(...)`；`:104-107` cancel | `arm_debounce` / `cancel_debounce` |
| `flows/completion_flows.py` | `:149` 同形 + `:159-161` cancel；`_token` 4 处 | 同上 |
| `flows/lsp_navigation_flows.py` | 无 debounce；staleness 10 处命中 | 仅 `StaleToken` 迁移 |
| `flows/{window,shell,lsp_sync,document}_flows.py` + 上述 3 文件 | `Bound ``App.run_worker``` 注释块（2-3 行/处） | 整块删除（`spawn: SpawnFn` 注解自明） |

`asyncio` import 若迁移后模块内无直接使用则同步移除（pyright/F401 卫生）。

### 2.3 m6 docstring

- `yate/cli.py::_manage_extensions`（`:316-321`）docstring 追加：install / uninstall / list 属**产品安装面**；authoring（create/pack/verify）属 `python -m tools.yxp`（dev 工具面）；两侧共用 `yate.services.yxp` 原语，校验语义不得分叉；
- `tools/yxp/cli.py` 模块 docstring（`:1-30`）末尾追加对称一段（指向 `yate --install-extension`）。

## 三、新增测试（`tests/test_flows_infra.py`，新文件）

pytest function 风格；conftest autouse 已重定向 home；时序用例遵守 §4.7（禁真实睡眠断言，用 fake loop / monkeypatch 常量）。

| 用例 | 前置/操作 | 断言 |
|---|---|---|
| `test_flows_root_imports_no_flow_submodules` | AST 解析 `yate/flows/__init__.py` | 无 `Import`/`ImportFrom` 的模块名以 `yate.flows` 开头（惰性承诺守卫，IL3XKW m2） |
| `test_flows_root_only_downward_imports` | 同上 | `yate.*` import 仅 `yate.session`（向下边白名单，防 helper 引入新边） |
| `test_arm_debounce_cancels_previous_handle` | fake loop（记录 `call_later(delay, cb)` 返回哨兵 handle）；pending=旧哨兵 | 旧 handle.cancel 被调用 1 次；返回新哨兵；delay/callback 透传 |
| `test_arm_debounce_none_pending_just_arms` | pending=None | 无 cancel 调用；返回新 handle |
| `test_cancel_debounce_none_is_noop` | pending=None | 不抛异常（正/异常路径） |
| `test_stale_token_bump_invalidates_snapshot` | `t=StaleToken()`；`snap=t.snapshot()`；`t.bump()` | `t.is_stale(snap) is True`；`t.is_stale(t.snapshot()) is False`；连续 bump 返回 2、3（单调） |
| `test_hover_debounce_rearms_through_shared_helper` | `monkeypatch` `hover_flows.HOVER_DEBOUNCE_S` 至大值 + fake loop 注入（或直接 patch `asyncio.get_running_loop`）；act：两次 `on_mouse_move` 不同位置 | 第一次 timer 被 cancel；`_timer` 为第二次 handle；无真实等待 |
| `test_prompt_live_search_debounce_uses_helper` | 同法驱动 `PromptFlows._live_search("a")` ×2 | `_live_timer` 重挂且旧 handle cancel；`cancel_live_search()` 后为 `None` |

既有回归（行为保持证据）：`tests/test_hover_flows.py`、`tests/test_prompt_flows.py`（如有）、`tests/test_completion_flows.py`、`tests/test_app_lsp.py`、`tests/test_lsp_hover.py` 全量原样通过——**迁移不得反向修改这些用例的断言**（若必须改，说明行为漂移，停下上报）。

## 四、触发的架构条款

- R2/R6/R8：无新协议；helper 参数全具体类型；`loop` 注入避免隐式全局；
- §3.5 包根惰性：`flows/__init__.py` 新增的是**函数与状态类**（词汇表职责扩展），非子模块 re-export——docstring 同批改写自证；
- §3.6：`StaleToken` 有状态故成类，docstring 内注明依据；
- 层秩：无新边（flows→flows/__init__ 同包；删除注释不改边）。

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -m pytest tests/test_flows_infra.py tests/test_hover_flows.py tests/test_completion_flows.py tests/test_lsp_hover.py -q -n 1
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

判定：全退出码 0；`grep -rn "Bound .App.run_worker." yate/flows/` 仅剩 `flows/__init__.py` 定义处 1 命中；`grep -c "call_later" yate/flows/*.py` 仅 `flows/__init__.py` 1 处。

## 六、风险与回滚

- 风险 1：hover 的 `_stale()` 谓词与 timer 清理时序耦合（`:90-99` 注释链），机械替换破坏"in-flight 立即失效"语义 → 迁移前后跑同组既有用例（§三 回归清单）+ 新增 `test_hover_debounce_rearms_through_shared_helper` 钉重挂序；
- 风险 2：fake loop 注入与 `asyncio.get_running_loop()` 真实路径分叉 → helper 默认路径由既有 pilot 用例覆盖（`tests/test_hover_integration.py`）；
- 回滚：`git revert <plan-e commit>`（flows + 两 CLI docstring + 新测试单提交）。
