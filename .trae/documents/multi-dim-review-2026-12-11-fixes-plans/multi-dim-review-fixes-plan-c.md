# 子计划 c（wave-3）：消除会话持久化测试的真实睡眠

> 主计划：[`../multi-dim-review-2026-12-11-fixes-plan.md`](../multi-dim-review-2026-12-11-fixes-plan.md) ·
> 总纲：[`overview.md`](overview.md)
> 覆盖 finding：**3（MINOR，测试纪律 D11）**。
> 波次：wave-3。执行者文件与 wave-1 / wave-2 完全不重叠，可并行下发。

## 1. 输入

- 主代理分诊结论：`tests/test_session_persistence.py:1004` 的
  `await asyncio.sleep(1.05)` 违反 `python-coding-style.md` §4.7 / D11「禁止依赖真实睡眠时长做断言」。
- 取证事实（主计划 §三 #3–#3d）：
  - 节流字面量在 `yate/editor_components/view.py:799`：`now - self._welcome_at >= 1.0`；
  - `_welcome_snapshot` 在 `:788-802`，字段初始化在 `:145-147`（`_welcome_snap=None` / `_welcome_at=0.0`）；
  - `wait_until` 已在 `tests/test_session_persistence.py:48` 导入，定义在
    `tests/conftest.py:333-353`（`async wait_until(pilot, predicate, timeout=5.0, step=0.01)`）；
  - `view.py` 是体量豁免文件，实测 968 行，被
    `tests/test_architecture.py::test_size_exemption_line_counts_match_rule`（`:1037-1054`）钉死。

## 2. 独占文件清单（执行者）

产品代码：

1. `yate/editor_components/view.py`（L2 组件，引入具名常量并使用）

测试：

2. `tests/test_session_persistence.py`（改写既有用例 `test_welcome_page_lists_slots_and_recent_files`）

主代理协调文件（执行者**不得触碰**）：`tests/test_architecture.py`、
`.trae/rules/architecture-boundaries.md`（本波**必须**同步 `view.py` 行数，见 §7.3）。

## 3. 具体修改（定位到文件:行号）

### 3.1 产品：把 1 Hz 字面量提升为具名常量 — `yate/editor_components/view.py`

在模块级常量区（`:44-53`，`LEFT_BUTTON` 之后、per-cell overlay ids 之前）插入：

```python
#: Welcome snapshot re-probe interval in seconds; tests set this to 0.
_WELCOME_SNAPSHOT_INTERVAL: float = 1.0
```

- 使用 `#:` 模块级常量文档标记（`python-coding-style.md` §2.5），与 `:44-45` 的
  `LEFT_BUTTON` 说明同形态；英文 ASCII 注释（misc-rules §四）。
- 私有名 `_WELCOME_SNAPSHOT_INTERVAL` 不进包 `__init__`，不 re-export（§三.5 惰性包根）。
- 行数净变化严格为 `+3`：**1 行 `#:` 注释 + 1 行常量 + 1 行空行**（插入在 `:47` 原空行
  之后、`# per-cell overlay ids` 之前，用新增的空行保持两组常量分隔）——不多写第二行
  注释，以免变成 `+4` 破坏行数同步。文件 968 → **971**，需主代理同步两处数字。

在 `_welcome_snapshot`（`:788-802`）把 `:799` 的字面量替换为常量：

```python
# 改前（:799）
        if self._welcome_snap is None or now - self._welcome_at >= 1.0:
# 改后
        if self._welcome_snap is None or now - self._welcome_at >= _WELCOME_SNAPSHOT_INTERVAL:
```

求值逻辑不变：默认 1.0 秒节流；静态读取模块全局，因此测试可通过
`monkeypatch.setattr` 在运行时改写为 0.0，使每次渲染都重新探测 provider。
`_welcome_data` provider 注入链（`:145` / `:816`）与缓存字典身份语义均不动。

### 3.2 测试：用 `wait_until` 轮询渲染文本替代睡眠 — `tests/test_session_persistence.py`

目标用例：`test_welcome_page_lists_slots_and_recent_files`（`:971-1012`）。

1. 函数签名（`:971`）增加 `monkeypatch` fixture：

   ```python
   def test_welcome_page_lists_slots_and_recent_files(
       ws_root: Path, monkeypatch: pytest.MonkeyPatch
   ) -> None:
   ```

2. 在 `async def scenario()` 内、**创建 `app` 之前**钉住常量：

   ```python
   monkeypatch.setattr(
       "yate.editor_components.view._WELCOME_SNAPSHOT_INTERVAL", 0.0
   )
   ```

   用 pytest 的字符串点分路径写法，避免为一行 monkeypatch 新增 import；`monkeypatch`
   是函数作用域，测试结束自动还原，不影响同进程其它用例。

3. 删除 `:1002-1004` 的两行注释 + `await asyncio.sleep(1.05)`，替换为轮询：

   ```python
   # With the probe interval zeroed the next render re-reads the provider;
   # poll the rendered page instead of sleeping past the 1 Hz throttle.
   def welcome_ready() -> bool:
       rendered_text = " ".join(view.render_line(y).text for y in range(40))
       return (
           "recent sessions" in rendered_text
           and ":loadsession demo" in rendered_text
       )

   assert await wait_until(pilot, welcome_ready)
   rendered = " ".join(view.render_line(y).text for y in range(40))
   ```

   `:1005-1010` 的既有断言（`recent sessions` / `:loadsession demo` / `recent files` /
   `b.py` / `a.py`）逐字保留。`wait_until` 的 `pilot.pause(0.01)` 轮询让 worker 与渲染
   有机会推进，且不依赖墙钟时长；超时 5s 失败时给出明确红测而非假绿。

4. `import asyncio`（`:14`）**保留**：该文件其它用例仍用 `asyncio.run(...)`；不清理，
   避免无关改动。

### 3.3 架构边界核对

| 条款 | 状态 |
|---|---|
| R3（L2 不 import `yate.editor` / `yate.app`） | 未触碰 import；只新增私有常量 |
| §三.5 包根惰性 | 常量留在 `view.py` 模块内，不在 `editor_components/__init__.py` re-export |
| §三.7 体量阈值 | `view.py` 已登记豁免；本次 `+3` 行，主代理同步 §三.7 表与 `SIZE_EXEMPT_LINE_COUNTS` 至 971（见 §7.3） |
| 架构守卫 | 无需新增守卫；既有 `test_size_exemption_line_counts_match_rule` 覆盖行数三方一致 |

## 4. 备选方案与否决理由

| 备选 | 否决理由 |
|---|---|
| 保留 `asyncio.sleep(1.05)` | §4.7 / D11 明禁；并行负载下"睡够就行"会 flake |
| monkeypatch `yate.editor_components.view.monotonic` | 冻结/篡改全模块时间源，可能影响同模块其它时序逻辑；具名常量更精确 |
| 直接调用 provider 断言数据 | 绕过被测的渲染路径（`render_line` → `_welcome_lines` → `_welcome_snapshot`），弱化回归价值 |
| 把节流改成"数据变化时立即刷新" | 改变生产 1 Hz 性能契约（`view.py:789-794` 明写 1 Hz 理由），超出 finding 范围 |
| 不引入常量、只把测试 sleep 换成 `wait_until` | 1 Hz 节流未到时渲染仍读旧快照；`wait_until` 会一直超时，无法可靠通过 |

## 5. 新增 / 更新测试（三要素）

### 5.1 `test_welcome_page_lists_slots_and_recent_files`（更新，不改名）

- **验证目标**：证明把快照间隔 monkeypatch 为 0 后，欢迎页在 `:enew` + `:welcome`
  重入时立即从 provider 读到命名会话与 MRU；整条流程不依赖真实睡眠。
- **fixture / 前置**：`ws_root: Path`（两个文件 `a.py` / `b.py`）；`monkeypatch: pytest.MonkeyPatch`；
  `YateApp(target=ws_root)` + `async with app.run_test(size=(100, 40)) as pilot`。
- **arrange**：
  - `monkeypatch.setattr("yate.editor_components.view._WELCOME_SNAPSHOT_INTERVAL", 0.0)`；
  - `await pilot.pause()`；`flows = app.editor.session_flows`；
  - `_open(app, pilot, ws_root/"a.py")`、`_open(..., "b.py")`；`flows.save_named_session("demo")`；
  - 断言 provider 原始来源：`flows.list_sessions() == ["demo"]`、
    `app.editor.session.recent.items() == ((b.py).resolve(), (a.py).resolve())`（既有断言保留）；
  - `document_flows.new_buffer()` + `document_flows.show_welcome()` + `await pilot.pause()`；
  - `view = app.editor.panes.active_view` 且 `view is not None`。
- **act**：`assert await wait_until(pilot, welcome_ready)`；随后再取一次 `rendered`。
- **assert**：
  1. `wait_until` 返回 True（在默认 5s 内渲染文本含 `recent sessions` 与 `:loadsession demo`）；
  2. `rendered` 同时含 `"recent files"`、`"b.py"`、`"a.py"`（既有 5 条断言逐字保留）；
  3. 全程无 `asyncio.sleep` 调用（静态：源码 diff 中不出现 `asyncio.sleep`；动态：用例耗时
     应远小于 1s，但**不把耗时写成断言**，避免机器负载导致 flake）。
- **异常 / 边界**：
  - 若不 monkeypatch 常量而保留 1 Hz 节流，`welcome_ready` 只会在 1s 后才成立——这正是
    被消除的墙钟依赖（不另写用例，靠 3.1 的常量缝证明）。
  - `welcome_ready` 的谓词只做字符串包含判断，无副作用；超时返回 False 由 `wait_until`
    处理，断言失败信息明确。

### 5.2 验证方案

| 项 | 内容 |
|---|---|
| 验证目标 | finding 3 的行为等价性（渲染内容不变）+ 测试不再依赖真实睡眠；`view.py` 体量行数同步 |
| 执行者验收命令 | `python -m pytest tests/test_session_persistence.py -q -n 1`<br>`python -m pyright tests/test_session_persistence.py yate/editor_components/view.py`<br>`python -c "from pathlib import Path; print(len(Path('yate/editor_components/view.py').read_text(encoding='utf-8').splitlines()))"`<br>`python -c "from pathlib import Path; t=Path('tests/test_session_persistence.py').read_text(encoding='utf-8'); assert 'asyncio.sleep' not in t"`，退出码 0 |
| 需一并回归 | `tests/test_welcome.py`、`tests/test_app_render.py`（欢迎页缓存断言的既有守护面）；`tests/test_architecture.py` 由主代理在同步行数后跑 |
| 通过判定 | 用例全绿；pyright 零诊断；打印 `971`；静态断言 `asyncio.sleep` 零命中；退出码 0 |
| 手工验证 | 无（纯渲染路径；如需观察，运行该用例 `-s` 可见无论机器负载都不再等待 1.05s） |

## 6. 执行者定点验收命令（wave-3）

```powershell
python -m pytest tests/test_session_persistence.py tests/test_welcome.py tests/test_app_render.py -q -n 1
python -m pyright yate/editor_components/view.py tests/test_session_persistence.py
python -c "from pathlib import Path; print(len(Path('yate/editor_components/view.py').read_text(encoding='utf-8').splitlines()))"
python -c "from pathlib import Path; t=Path('tests/test_session_persistence.py').read_text(encoding='utf-8'); assert 'asyncio.sleep' not in t"
```

通过判定：全绿 / 零诊断 / `971` / 静态断言通过。全量六门禁由主代理在本波收口后运行。

## 7. 风险与回滚

| 风险 | 触发条件 | 影响 | 缓解 |
|---|---|---|---|
| `wait_until` 超时 | provider 注入链未按预期刷新 | 用例红 | 常量置 0 后每次渲染必重新探测；`welcome_ready` 谓词覆盖既有断言文本 |
| monkeypatch 字符串路径失效 | 模块路径写错 | `AttributeError` | 路径与 `view.py:788` 所在模块一致；pyright / 用例会立即暴露 |
| 体量守卫转红 | 行数变 971 但镜像未同步 | 阻塞合并 | §7.3 主代理同步两处 |
| 其它欢迎页测试受影响 | monkeypatch 作用域泄漏 | 串扰 | `monkeypatch` 函数作用域自动还原；同批跑 `test_welcome.py` / `test_app_render.py` 旁证 |
| 常量被当作开放 API | 误加 re-export | 破坏包根惰性 | 保持 `_` 私有前缀、不加 `__all__` |

回滚：

```powershell
git checkout -- yate/editor_components/view.py tests/test_session_persistence.py
```

协调文件数字回退见 §7.3；回滚后主代理重跑六门禁确认恢复基线。

### 7.3 主代理协调动作（本波收口必做，执行者勿动）

1. `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS`（`:449-456`）：
   `"editor_components/view.py": 968` → `971`。
2. `.trae/rules/architecture-boundaries.md` §三.7 行数表（`:459-468`）：
   `| editor_components/view.py | 968 |` → `| editor_components/view.py | 971 |`，
   并在表下追加注记：
   `2026-12-11 multi-dim-review-fixes wave-3 re-measure 971 lines`
   （说明新增 `_WELCOME_SNAPSHOT_INTERVAL` 具名常量 + `#:` 文档）。
3. 同步后跑 `python -m pytest tests/test_architecture.py -q` 应为 49 passed。

## 8. Mermaid：测试时钟路径改造

```mermaid
flowchart LR
    RENDER["view.render_line<br/>_welcome_lines -> _welcome_snapshot"] --> CONST["_WELCOME_SNAPSHOT_INTERVAL @ view.py module constants<br/>prod 1.0s"]
    CONST --> GATE{"now - _welcome_at >= interval"}
    GATE -->|True| PROBE["provider() -> fresh WelcomeData"]
    GATE -->|False| STALE["reuse cached _welcome_snap"]
    TEST["pytest monkeypatch<br/>interval = 0.0"] -.-> CONST
    TEST --> WAIT["wait_until(pilot, welcome_ready)<br/>poll rendered text @ 10ms"]
    WAIT --> ASSERT["assert recent sessions / :loadsession demo / recent files / b.py / a.py"]
    SLEEP["旧写法 asyncio.sleep(1.05)<br/>违反 §4.7"] -.->|"已删除"| X["禁止"]
```
