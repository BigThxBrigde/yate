# 子计划 a（wave-1）：命令协程泄漏 + 5 处一致性 / 行宽项

> 主计划：[`../multi-dim-review-2026-12-11-fixes-plan.md`](../multi-dim-review-2026-12-11-fixes-plan.md) ·
> 总纲：[`overview.md`](overview.md)
> 覆盖 finding：**1（MAJOR）+ 4 / 5 / 6 / 7 / 8（MINOR）**。
> 波次：wave-1。执行者文件与 wave-2 / wave-3 完全不重叠；可与 plan-b / plan-c 并行下发。

## 1. 输入

- 主代理分诊结论（finding 1/4/5/6/7/8），基线六门禁全绿。
- 取证事实（详见主计划 §三）：`commands.py:499-506` 传已构造协程；
  `window_flows.py:178-182` 与 `git_flows.py:105-112` 确立 partial 惯例；
  `commands.py:11-13` 无 `functools`；`pack/_common.py:168` 缺 noqa 理由；
  `diagnostics.py:58-60` / `tools/release/cli.py:50-52` 用普通 `#`；
  `fonts.py:194` / `wiki/sources.py:98` 为 100 字符密集表达式（实测差异见主计划 §八.3）。

## 2. 独占文件清单（执行者）

产品代码：

1. `yate/commands.py`（finding 1）
2. `pack/_common.py`（finding 4）
3. `yate/diagnostics.py`（finding 5）
4. `tools/release/cli.py`（finding 6）
5. `yate/services/fonts.py`（finding 7）
6. `tools/pack/wiki/sources.py`（finding 8）

测试：

7. `tests/test_session_commands.py`（**新增**，finding 1 回归）

主代理协调文件（执行者**不得触碰**）：`tests/test_architecture.py`、
`.trae/rules/architecture-boundaries.md`（见 §7.3）。

## 3. 具体修改（定位到文件:行号）

### 3.1 finding 1 — `_loadsession` 传协程函数而非已构造协程

**改动文件**：`yate/commands.py`

1. 标准库导入组（`:11-13`）按字母序插入一行：

   ```python
   from collections.abc import Callable
   from functools import partial          # <-- 新增（collections 之后、pathlib 之前）
   from pathlib import Path
   from typing import cast
   ```

   符合 `python-coding-style.md` §1.3「每组内部按字母序」；`from __future__ import annotations`
   已在 `:9`，不动。

2. `_loadsession`（`:499-506`）把已构造协程改为 partial 绑定：

   ```python
   def _loadsession(args: str) -> None:
       # No name restores the default slot; pass a coroutine *function*
       # (partial), never an eager one -- window_flows / git_flows precedent.
       name = args.strip() or DEFAULT_SLOT
       editor.app.run_worker(
           partial(editor.session_flows.load_named_session, name),
           group="session-restore", exclusive=True, exit_on_error=False,
       )
   ```

   注释保持**原有 2 行**、全英文 ASCII（遵守 `misc-rules.md` §四与
   `test_comments_and_docstrings_stay_ascii`），不增加非 ASCII 字符；行数净变化：
   导入 `+1`，注释 `-2+2`，调用体行数不变 → 文件 869 → **870**。

**数据流向 / 依赖边**：`Editor.app.run_worker` 是 L3 已注入的外壳能力（动词注入，`architecture-boundaries.md` §四）；
本次只改变传入对象的形态（coroutine object → `functools.partial` 可调用对象），**不新增 import 边**、
不引入新协议、不持有 App 句柄。触发的架构条款：**无新增越线**；仅体量守卫 §三.7 需同步行数。

### 3.2 finding 4 — `noqa` 理由后缀

**改动文件**：`pack/_common.py:168`

```python
# 改前
yate_datas: list[Any] = list(hooks.copy_metadata("yate"))  # noqa: Any
# 改后（与 :114-117、:146-147、:184 的 7 个兄弟行同理由）
yate_datas: list[Any] = list(hooks.copy_metadata("yate"))  # noqa: Any - PyInstaller has no type stubs
```

`python-coding-style.md` §3.3 要求 `Any` 注释附 `# noqa: Any - <reason>`；此改动纯粹补齐理由，
`list[Any]` 类型与运行时行为不变。注：改后该行长度会超过 100；`# noqa` 理由行沿用仓库既定
惯例（兄弟行 `:114` 等同样超长），属 `test_comments_and_docstrings_stay_ascii` 与行宽规则的
既有折中——保持与兄弟行一字不差，不另造缩写理由。

### 3.3 finding 5 — `diagnostics.py` 常量文档标记

**改动文件**：`yate/diagnostics.py:58-59`

```python
# 改前
# Terminals probed for capability flags; first match wins.
# 改后（与 :74-75 的 _ANSI_RESET 等兄弟常量一致）
#: Terminals probed for capability flags; first match wins.
```

只改第二行的首个标记（若注释跨两行，仅首行改为 `#:` 并保持措辞）。`_TERMINAL_ENV` 值不变。

### 3.4 finding 6 — `tools/release/cli.py` 常量文档标记

**改动文件**：`tools/release/cli.py:50-51`

```python
# 改前
# MULTILINE: the package __init__ opens with a module docstring, so the
# __version__ line is never at position 0.
# 改后（与 :37 / :41 的兄弟常量一致）
#: MULTILINE: the package __init__ opens with a module docstring, so the
#: __version__ line is never at position 0.
```

两行均改 `#:`（多行 `#:` 块按仓库惯例逐行标记）；正则与 `re.MULTILINE` 行为不变。

### 3.5 finding 7 — `fonts.py:194` 折行（可读性，零行为变化）

**改动文件**：`yate/services/fonts.py:194`

```python
# 改前（实测 100 字符）
style = stem.split("-", 1)[1].replace("SemiBold", "Semi Bold") if "-" in stem else "Regular"
# 改后（括号隐式续行，符合 §1.1「长字符串：括号隐式拼接」的同源写法）
style = (
    stem.split("-", 1)[1].replace("SemiBold", "Semi Bold")
    if "-" in stem
    else "Regular"
)
```

保持 8 空格缩进层级；三元表达式求值顺序与结果完全一致。原 finding 描述 "104-char" 与本工作树
实测不符（见主计划 §八.3），此处按分诊决定保留折行，动机为 PEP 20 可读性，而非门禁违规修复。

### 3.6 finding 8 — `wiki/sources.py:98` 折行（可读性，零行为变化）

**改动文件**：`tools/pack/wiki/sources.py:98`

```python
# 改前（实测 100 字符）
raise WikiError(f"cannot write page {path.name}: {exc}", code=Code.WIKI_PAGE_WRITE) from exc
# 改后（首元素换行，尾逗号保留；raise ... from exc 语义不变）
raise WikiError(
    f"cannot write page {path.name}: {exc}", code=Code.WIKI_PAGE_WRITE
) from exc
```

错误消息文本、`code=Code.WIKI_PAGE_WRITE`、异常链 `from exc` 逐字保留。

## 4. 备选方案与否决理由（本波次）

| finding | 备选 | 否决理由 |
|---|---|---|
| 1 | 保留 eager coroutine，靠 `try/except RuntimeWarning` 吞掉 | `filterwarnings=["error::RuntimeWarning"]` 直接转错误；掩盖真实泄漏 |
| 1 | `asyncio.create_task(...)` 自己建任务 | 绕过 Textual worker 的 `group` / `exclusive` / `exit_on_error` 语义与卸载期取消链（`git_flows._worker`） |
| 1 | lambda 包裹协程再在 worker 内 await | 签名不自解释、pyright 对 `Callable[[], Coroutine]` 推断更绕；partial 是仓库既定惯例 |
| 4 | 删掉 `# noqa: Any` 让 pyright 报错 | 违反 strict 零诊断门槛；PyInstaller 无 stub 是客观事实 |
| 4 | 用简写理由如 `- stubs` | 与 7 个兄弟行措辞不一致，反而制造新漂移 |
| 5/6 | 不动标记 | `python-coding-style.md` §2.5 要求模块级常量用 `#:`；同文件兄弟行已是范例 |
| 7/8 | 因实测 100 字符合规而不改 | 分诊已决定保留折行（可读性）；改动零风险，且避免再次评审往返 |

## 5. 新增测试：`tests/test_session_commands.py`

沿用 `tests/test_marks_commands.py:20-71` 的 stub-editor + isolated registry 模式
（`register_commands(commands, cast(Editor, stub))`，只调用 `:loadsession` 入口）。

```python
"""Registrations for :loadsession keep the worker payload lazy (finding 1)."""

# tests legitimately poke at stub collaborators:
# pyright: reportPrivateUsage=false

from __future__ import annotations

import asyncio
import inspect
from functools import partial
from typing import cast

from yate.commands import register_commands
from yate.editor import Editor
from yate.flows.session_flows import DEFAULT_SLOT
from yate.registries import CommandRegistry


class _StubApp:
    def __init__(self) -> None:
        self.calls: list[tuple[object, dict[str, object]]] = []

    def run_worker(self, work: object, **kwargs: object) -> None:
        self.calls.append((work, kwargs))


class _StubSessionFlows:
    def __init__(self) -> None:
        self.names: list[str] = []

    async def load_named_session(self, name: str) -> None:
        self.names.append(name)


class _StubEditor:
    def __init__(self) -> None:
        self.app = _StubApp()
        self.session_flows = _StubSessionFlows()

    def message(self, text: str, kind: str = "info") -> None:  # pragma: no cover
        pass


def _env() -> tuple[CommandRegistry, _StubEditor]:
    editor = _StubEditor()
    registry = CommandRegistry()
    register_commands(registry, cast(Editor, editor))
    return registry, editor
```

> 注：`register_commands` 在注册期不触碰 editor 方法（`commands.py:339-341` 仅取
> `registry.register`），stub 只需覆盖被调命令用到的面；`message` 是防御性占位。
> 若 pyright 对 `CommandRegistry.register` 的回调签名有额外要求，按
> `tests/test_marks_commands.py` 的 `cast(Editor, editor)` 同法处理，不加 `# type: ignore`。

### 5.1 `test_loadsession_passes_partial_callable_not_eager_coroutine`

- **验证目标**：证明 `:loadsession <name>` 交给 `run_worker` 的是**可调用对象**而非已构造协程；
  worker 参数如实携带 name，且调用后确实驱动 `load_named_session`；同时钉住
  `group` / `exclusive` / `exit_on_error` 关键字未变。
- **fixture / 前置**：`registry, editor = _env()`；无 pytest fixture，纯内存 stub。
- **arrange**：`entry = registry.get("loadsession")`，断言 `entry is not None`。
- **act**：`entry.func("  demo  ")`。
- **assert**：
  1. `len(editor.app.calls) == 1`；取 `work, kwargs = editor.app.calls[0]`。
  2. `callable(work) is True` 且 `inspect.iscoroutine(work) is False`（核心回归断言）。
  3. `isinstance(work, partial) is True`；`work.func == editor.session_flows.load_named_session`；
     `work.args == ("demo",)`（名字已 strip）。
  4. `kwargs == {"group": "session-restore", "exclusive": True, "exit_on_error": False}`。
  5. `asyncio.run(work())` 后 `editor.session_flows.names == ["demo"]`（证明 partial 真能驱动异步流程）。
- **异常 / 边界补充**：若实现回退为 eager coroutine，断言 2 立即失败；测试自身不构造多余协程，
  不会引入新的 never-awaited 告警。

### 5.2 `test_loadsession_empty_args_uses_default_slot_in_partial`

- **验证目标**：空参走默认槽的既有语义（`commands.py:502`）在改为 partial 后不丢失。
- **fixture / 前置**：同上，`_env()`。
- **arrange / act**：`registry.get("loadsession").func("   ")`。
- **assert**：`work, _ = editor.app.calls[0]`；`isinstance(work, partial)`；
  `work.args == (DEFAULT_SLOT,)`；`asyncio.run(work())` 后 `names == [DEFAULT_SLOT]`。

### 5.3 验证方案

| 项 | 内容 |
|---|---|
| 验证目标 | finding 1 的 worker 载荷形态 + 默认槽边界；顺带证明 `commands.py` 注册链未断 |
| 执行者验收命令 | `python -m pytest tests/test_session_commands.py -q -n 1`<br>`python -m pytest tests/test_marks_commands.py tests/test_set_options.py -q -n 1`（既有命令表回归）<br>`python -m pyright tests/test_session_commands.py` |
| 需一并回归 | `tests/test_architecture.py::test_size_exemption_line_counts_match_rule`（**主代理同步行数后**方可绿；见 §7.3） |
| 通过判定 | 2 个新用例全绿；既有命令表用例 0 失败；pyright 零诊断；退出码 0 |
| 手工验证 | 无（纯内存 stub；真实 `:loadsession` 的首帧行为由既有 `test_session_persistence.py` 覆盖，本波不改它） |

findings 4–8 无新增测试：改动均为注释标记 / 折行 / 理由后缀，行为与类型签名不变，
由定点导入探针与 pyright 覆盖（见 §6）。

## 6. 执行者定点验收命令（wave-1）

```powershell
python -m pytest tests/test_session_commands.py -q -n 1
python -m pytest tests/test_marks_commands.py tests/test_set_options.py tests/test_session_persistence.py -q -n 1
python -m pyright yate/commands.py yate/diagnostics.py yate/services/fonts.py tools/release/cli.py tools/pack/wiki/sources.py pack/_common.py tests/test_session_commands.py
python -c "from pathlib import Path; print(len(Path('yate/commands.py').read_text(encoding='utf-8').splitlines()))"
```

通过判定：新增 2 用例与既有相关用例全绿；pyright 零诊断；最后一条打印 `870`
（若不符，检查导入是否恰好 `+1` 行、注释是否净 0 行）。findings 4–8 的注释/折行不改任何断言。

全量六门禁由主代理在本波收口后运行（见总纲 §三），执行者不跑。

## 7. 风险与回滚

### 7.1 风险清单

| 风险 | 触发条件 | 影响 | 缓解 |
|---|---|---|---|
| worker 参数形态变化引入行为回归 | Textual 该版本 `run_worker` 不接受 callable | session 恢复不执行 | 新测试 `asyncio.run(work())` 正向证明；对照 `window_flows.only_pane` 同形态已上线 |
| 体量守卫转红 | `commands.py` 行数变 870 但镜像未同步 | 阻塞合并 | §7.3 主代理同步 |
| `noqa` 理由行超 100 字符 | finding 4 补齐理由 | 与行宽规则张力 | 沿用 7 个兄弟行逐字相同文本，属既有折中；pyright / 架构守卫均不判行宽 |
| ASCII 注释守卫转红 | 新注释含非 ASCII | `test_comments_and_docstrings_stay_ascii` 失败 | 新注释全英文 ASCII；不写 `§` / 全角标点 |
| stub editor 触发注册期 AttributeError | `register_commands` 触到未 stub 的面 | 新测试收集失败 | 按 `test_marks_commands.py` 模式补齐最小面；不改产品代码来迁就测试 |

### 7.2 回滚路径

```powershell
git checkout -- yate/commands.py pack/_common.py yate/diagnostics.py tools/release/cli.py yate/services/fonts.py tools/pack/wiki/sources.py
Remove-Item tests/test_session_commands.py
```

协调文件数字回退见 §7.3；回滚后主代理重跑六门禁，确认回到基线
（pyright 0 / pytest 0 / 架构 49 / 覆盖率 92.69% / 冒烟 129·1579 / changelog 0）。

### 7.3 主代理协调动作（本波收口必做，执行者勿动）

在应用 wave-1 产品改动、执行者定点验收通过后，主代理同步两处：

1. `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS`（`:449-456`）：
   `"yate/commands.py": 869` → `870`（键名按该文件实际写法 `commands.py`）。
2. `.trae/rules/architecture-boundaries.md` §三.7 行数表（`:459-468`）：
   `| commands.py | 869 |` → `| commands.py | 870 |`，并在表下追加一条
   `2026-12-11 multi-dim-review-fixes wave-1 re-measure 870 lines`
   注记（说明 `from functools import partial` 导入）。

同步后再跑 `python -m pytest tests/test_architecture.py -q` 应为 49 passed。

## 8. Mermaid：finding 1 的 worker 载荷形态

```mermaid
flowchart LR
    CMD[":loadsession <name><br/>_loadsession @ commands.py:499"] --> OLD["改前 eager coroutine<br/>load_named_session(name)<br/>worker 未启动即 GC -> RuntimeWarning"]
    CMD --> NEW["改后 functools.partial<br/>partial(load_named_session, name)"]
    NEW --> W["editor.app.run_worker<br/>group=session-restore, exclusive=True"]
    W --> FLOW["SessionFlows.load_named_session<br/>await 后重建窗格"]
    OLD -.->|"被仓库惯例否决<br/>window_flows:178-182 / git_flows:105-112"| X["禁止形态"]
```
