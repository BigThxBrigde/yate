# 全仓 `Any` 消除——闭环执行记录（2026-12-15）

> **性质**：评审/执行事实记录（`.trae/rules/doc-conventions.md` §2.1，只读事实文档——
> 只记实测与结论，不放修复排期）。
> **方案**：[any-elimination-plan.md](../documents/any-elimination-plan.md)
> （保持批准时的方案原貌，本文是其全部执行事实的唯一载体，互链）
> **配套评审**：[2026-12-15-pr-review-any-elimination.md](2026-12-15-pr-review-any-elimination.md)
> **执行环境**：worktree `../yate-any-elimination` @ `feature/ref-any-elimination`，
> 基线 `bd6d256c`（本地 master），独立 `.venv`；主仓 master 工作树零改动、未推送。
> **去向说明（2026-12-15 用户纠正）**：逐波实测表、偏差注①–⑤与后记实测曾误回填进
> 方案文档头部/§5/§9，本记录为迁移后的唯一事实载体；方案文档已还原为方案原貌并互链本文。

## 1. 执行概况（Wave 0–6，无人值守闭环）

| 波次 | 内容 | 提交 |
|---|---|---|
| 0 | 登记表骨架（`ANY_REGISTRY` + census 报告用例） | `126d4047` |
| 1 | R2/R3/R7/R11/R15 机械替换 | `25a4edb5` |
| 2 | R6/R8 Json 递归别名 | `784bac65` |
| 3 | R1/R4/R5 LSP wire 主体 | `89a0fc3e` |
| 4 | R9/R10 组件签名与 palette 判别联合 | `f79e1d67` |
| 5 | R13/R12 可选依赖与 ConPTY | `f71f0ddb` |
| 6 | 守卫落地 + 规则订正 + 负向演练 | `834e6f5e` |
| 收尾 | 全量门禁 + 文档闭环 | `063ba041` |
| 后记 | types-lupa 消除 N1（用户追加指令，见 §5） | `8cdd6bbf` |

## 2. 逐波实测表

| 波次 | 类别 | 消除处数 | 改动文件数 | `yate/` 剩余类型位置 | pyright | pytest | 架构用例 | 冒烟 | 提交 |
|---|---|---:|---:|---:|---|---|---|---|---|
| 基线 | — | — | 0 | 185 | 0 error | 待实测 | 49 | 待实测 | — |
| 0 | 登记表 | 0 | 1 | 185 | 0 error | 全绿 | 50（+1 报告用例，实测打印 185） | — | `126d4047` |
| 1 | R2/R3/R7/R11/R15 | 41（计划 53，见偏差注 ①） | 11 | 144 | 0 error | 全绿（-n auto） | 50 全绿 | — | `25a4edb5` |
| 2 | R6/R8 | 22（计划 19，见偏差注 ②） | 9 | 122 | 0 error | 全绿（-n auto） | 50 全绿 | 129/129 | `784bac65` |
| 3 | R1/R4/R5 | 73（计划 65，见偏差注 ③） | 8 | 49 | 0 error | 全绿（-n auto） | 50 全绿 | 129/129 | `89a0fc3e` |
| 4 | R9/R10 | 20 | 12 | 29 | 0 error | 全绿（-n auto） | 50 全绿 | 129/129 | `f79e1d67` |
| 5 | R13/R12 | 14（计划 13，见偏差注 ⑤） | 5 | **15（下限达成）** | 0 error | 全绿（-n auto） | 50 全绿 | 129/129 | `f71f0ddb` |
| 6 | 守卫 + 规则 | 0（守卫 2 + 演练 2 + 规则订正） | 3 | 15 | 0 error | 全绿（-n auto） | 51 全绿 | exit 0 | `834e6f5e` |
| **合计** | | **170** | | **15（= 登记下限）** | 0 error | 4384 passed / 10 skipped | 51 全绿 | 129/129，exit 0 | — |

## 3. 偏差注①–⑤（逐波实测）

> **偏差注 ①（Wave 1，实测）**：`parsing.py` 的 `list/Sequence` 行（:141/:150/:302）与 R1 的
> `dict[str, Any]` cast **同行共存**，按 §2.1 行计数口径只有在 Wave 3 清掉同行的 dict cast
> 后才会从计数中消失——实际本波仅 :302 一行清零。计划把"53 处"按类别预分配到行，
> 低估了行级重叠；净差 12 处顺延到 Wave 3，总下限 15 不变。

> **偏差注 ②（Wave 2，实测）**：R8 的行级清零数高于计划——`fonts.py` 7 行（计划 6）、
> `manifest.py` 6 行（计划 5）、`records.py` 3 行（计划 2）。计划按"边界一次 cast"抽象计数，
> 行计数把 `-> dict[str, Any]` 签名行与 `json.loads` 行分开计。另：`Json` 别名落点实测为
> `editor_lsp.protocol`，`config.py`(L0) → `protocol`(L0) 同层边合法（`_LAYER_RANKS` 均为 0，
> 守卫未拦截）；连带收益：`fonts.py`/`manifest.py` 的下游 isinstance 窄化后 cast 全部消失，
> 仅剩 json.loads 边界各一次 cast，与 R8"恰好一次"要求一致。

> **偏差注 ③（Wave 3，实测）**：净消除 73 行 > 计划 65——Wave 1 顺延的 parsing.py 共行
> `list/Sequence` 行与计划未拆分的 `LspError.data`、`NotificationFn` 参数一并清零；
> manager.py 超 size-exempt 记录 1 行（`_unwrap_completion` 签名换行），按 2 行悬挂式
> 格式收回，未改豁免记录。R4 实测比计划更优：测试桩经 loopback TCP 注入的是
> **真实 asyncio 流**，仅 `proc` 是 fake——故 ConnectFn 可直接精确化为
> `(StreamReader | None, StreamWriter | None, Process)`（测试函数标注 `tuple[Any, ...]`
> 经 Any 兼容，无需退化为 object + N2 登记）；`read_message` 的 reader 参数为测试注入缝，
> 取 `object` + 内部一次 cast（同 §5-R4 注入缝处置，语义同 N2 但未新增登记项）。
> strict 下 `reportUnnecessaryIsInstance` 生效，`_start_stderr_drain` 中
> `isinstance(raw, bytes)` 死分支被删除（`StreamReader.readline()` 恒返回 bytes，
> 行为等价）。

> **偏差注 ④（Wave 4，实测）**：① R9 具名签名**不含 `*children: Widget`**——计划探针
> 已证实全部构造点只传 `id=`，`*children` 形同虚设；实测 strict 对省略父类 `*children`
> 形参的 override 不报错，省略更贴合"只透 id"现状，也杜绝未来调用方误传 children。
> 各基类按实际父签名取形：Static 子类 4 参、Screen 子类仅 name/id/classes（无 disabled）、
> Widget/Vertical/Horizontal/ScrollView 子类 4 参；Tree 子类沿用 label 固定 `Text("")`。
> ② R10 判别联合为 **4 成员**——计划"两态"漏计了参数模式 `("arg", full)` 第三种元组形态，
> 联合补 `ArgPayload` 成员。③ `view.py` 超 size-exempt +6 行（具名签名展开），按两向同步
> 守卫流程重记录 968 → 974（规则表 + `SIZE_EXEMPT_LINE_COUNTS` 同步更新）。
> 剩余 29 = 15 登记 + Wave 5 的 14（pty_proc 7 + ts_backend 7；计划 13 未含 `pty_proc.py:449`）。

> **偏差注 ⑤（Wave 5，实测）**：净消除 14 行 > 计划 13——计划未分类的 `pty_proc.py:449
> _load_functions -> dict[str, Any]` 按 R12 精神一并落地为 `dict[str, Callable[..., object]]`
> （ctypes 函数指针表），两处 HRESULT 消费点补边界 `cast(int, …)`；`reportPrivateUsage`
> 使 `ctypes._FuncPtr` 不可用（strict 含该检查），故取 `Callable[..., object]`。
> R13 落点与计划一致（try/except ImportError + 注解位精确名 + 构造调用走 `ts` 句柄）。

## 4. 收尾实测（2026-12-14）

全量门禁并行口径全绿——pyright（Windows 平台钉定）`0 errors`；
`pytest tests/ --cov=yate --cov-branch -n auto` → `4384 passed, 10 skipped`，
覆盖率 `92.76% ≥ 75%`；架构测试 `51 passed`；`tools.smoke_test run --jobs 4` → exit 0（129/129）；
`tools.changelog check` → exit 0（未发布段按设计在 release 刷新，无需手编）。
census：`yate/` 类型位置 **185 → 15**（6 个 import 行、15 个注解位全部落在
`ANY_REGISTRY` 的 10 个符号键内）；全仓 744 → 660 行。

## 5. 后记实测：types-lupa 消除 N1（2026-12-15，用户指令）

dev extra 引入 `types-lupa>=2.8`（实测安装版本 `2.8.0.20260827`，装出
`site-packages/lupa-stubs/` 平铺 PEP 561 stub-only 布局）。`runtime.py` 8 处注解位
`Any` 全部精确化：`LuaRuntime` / `object` / `Callable[..., object]`，动态取回值在边界
`cast`；注解位导入走 `try: from lupa import LuaRuntime / except ImportError: pass`
（同 R13 模式，无 lupa 安装时模块仍零成本导入，运行时继续
`importlib.import_module("lupa")`）。提交 `8cdd6bbf`。

门禁复跑全绿：`pyright yate/ tests/ tools/ pack/` → `0 errors`；
`pytest tests/ -q -n auto` → exit 0；架构守卫 + lua 扩展测试
（test_architecture + test_lua_engine + test_lua_extensions，128 用例）→ exit 0。

## 6. census 终态

- Wave 0–6：`yate/` 注解位 Any 行 **185 → 15**（登记下限）；
- types-lupa 后记：**15 → 7**（`runtime.py` 8 行清零；另 5 行为
  `from typing import Any` import 行，单列不占登记）；
- `ANY_REGISTRY`：10 → **7 个符号键**（删除 3 个 lupa 键）；
- 合计修正：**185 = 178 消除 + 7 保留**。

## 7. 合并 master 后集成复核（2026-12-16）

分支将 master 的 7 笔 multi-dim-review 修复合入（`800834ee`，merge-base 由
`bd6d256c` 前进至 `0e1a74e5`）后，主代理亲自复跑全量门禁，实测全绿：
pyright `0 errors`；架构 `51 passed`；`pytest tests/ --cov=yate --cov-branch
-n auto` → `4387 passed / 10 skipped`、覆盖率 `92.75%`；冒烟 `129/129`
场景、`1579/1579` checks、exit 0；`tools.changelog check` exit 0。

复跑期间 `tests/test_manual.py::test_search_within_debounce_window_runs_when_screen_stays_mounted`
出现一次并行负载 flake（单次 `pilot.pause()` 后立刻断言 timer 已 arm，
高负载下消息泵未处理完 `Input.Changed`）。该用例为存量（2026-10-18 引入，
本任务与合入的 7 笔均未触碰），`-n 1` 复核通过。按 `task-orchestration.md` §二.7
不得记为偶发，改用同文件既有的「拉长窗口 + `wait_until` 轮询」范式修复，提交
`3c798a9d`（`test(manual)`，纯测试稳定性、不改产品行为）：`-n 1` 与 5 次
`-n auto` 全过，修复后全量门禁重跑仍全绿。

同日按用户指令修复 pr-review 的 3 个 MINOR（M1 `771ab1fd` / M2 `03d4f432` /
M3 `42460986`，详见 [pr-review 记录](2026-12-15-pr-review-any-elimination.md)），
每笔独立提交、修复后跑受影响面用例，最终全量门禁重跑全绿：pyright `0 errors`、
`4387 passed / 10 skipped`、架构 `51`、覆盖率 `92.68%`、冒烟 `129/129`、
changelog exit 0。M1 使 `manager.py` 1258→1259 行，规则表与守卫映射两处同步。
