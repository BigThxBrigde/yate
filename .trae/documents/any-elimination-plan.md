# 全仓 `Any` 消除方案（any-elimination-plan）

> **状态**：✅ 已执行完毕（2026-12-14，无人值守闭环；worktree `../yate-any-elimination`
> @ `feature/ref-any-elimination`，§9 执行结果表与偏差注①–⑤为实测记录；master 工作树
> 零改动、未推送）
> **取证环境**：Python 3.12 基线，`.venv` 内 textual 8.2.8 / tree-sitter 0.25.x / lupa 2.x
> **取证基线**：`.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/`
> 实测 **486 files analyzed / 0 error / 0 warning**
> **规则来源**：`.trae/rules/python-coding-style.md` §3.3、
> `.trae/rules/architecture-boundaries.md` §三.3 / §五 / R2 / R4 / R6 / R14
> **实施状态**：已完成。Wave 0–6 全部落地，终态 census 15（= 登记下限），全量门禁全绿。
>
> **后记（2026-12-15，用户追加指令）**：N1 不再走"登记保留"路线，改为安装 PEP 561
> stub-only 分发 `types-lupa>=2.8`（dev 依赖，装出 `lupa-stubs/` 平铺布局），
> `runtime.py` 的 8 处 `Any` 全部精确化、3 个 lupa 登记键删除。终态 census 修正为
> **7（= 剩余 7 个登记符号键）**，pyright 仍 0 error。详见 §9 后记实测。

---

## 0. 结论（先回答"能否全部移除"）

**不能全部移除。但可把 `yate/` 从 185 个类型位置压到 15 处下限 —— 消除 170 处（−92%）。
`tests/` 不建议纳入。**

归属由 `.qwen/tmp/any_census.py` 按 **`file:line` 逐行定档**：
**170 消除 + 15 保留 = 185**，无重复计数。下限由三条硬约束决定，每条都有探针实测支撑：

1. **`lupa` 完全没有类型面** —— 实测其安装目录内无 `py.typed`；`from lupa import LuaObject`
   在 strict 下报 `"LuaObject" is unknown import symbol`，`runtime.eval()` 报
   `Type of "eval" is unknown`（探针 `.qwen/tmp/any_probe3.py`，24 error）。
   因此 `services/extensions/lua/runtime.py` 的 **8 处** `Any` 是**把 `Unknown` 收敛为 `Any`、
   从而维持 strict 全绿的机制本身**，不是偷懒 —— 永久保留。
2. **Textual 基类 `__init__` 没有 `**kwargs`** —— 实测
   `Widget.__init__(self, *children: Widget, name: str|None, id: str|None, classes: str|None,
   disabled: bool, markup: bool)`；`Static` / `Vertical` / `Horizontal` / `ScrollView` /
   `ListView` / `Tree` 同样无 `**kwargs`。所以 `**kwargs: object` 透传**必然报错**
   （探针 #3 报 8 条 `Argument of type "object" cannot be assigned to parameter
   "content"/"expand"/"shrink"/"markup"/"name"/"id"/"classes"/"disabled"`），
   而**枚举具名参数**实测 0 error（探针 #4 / #10）→ 这 **12 处可以消除**。
3. **可选依赖的类名只能出现在注解位** —— 实测 `try: from tree_sitter import ...`
   / `except ImportError: pass` 形态下，`Language` / `Query` / `Tree` / `Node` / `Parser`
   用在**注解位**是 0 error，一旦**运行时调用**类名即报 `"Parser" is possibly unbound`
   （探针 `.qwen/tmp/any_probe4.py`）。附带证伪一个"看似更稳"的写法：
   `except ImportError: Language = object` 会触发 `Variable not allowed in type expression`
   并连锁 Unknown 风暴（探针 v3）—— 所以 `except` 分支**必须为空操作**。

**必须一并修的现状缺陷**：`python-coding-style.md` §3.3 要求每处 `Any` 附
`# noqa: Any - <理由>`。实测 `yate/` 185 个类型位置中只有 **41 处（22%）** 带理由，
**144 处（78%）无理由**。更关键的是 `# noqa:` 在本仓库**没有任何工具会读**：
`pyproject.toml` 无 `[tool.ruff]`，仓库根无 `.flake8` / `ruff.toml` /
`.pre-commit-config.yaml`（四项均实测不存在），而 pyright 只识别 `# type: ignore` 与
`# pyright: ignore`。**§3.3 目前是纯文档约定、零执法面** —— 这正是下面这些注释已经失真的原因。

---

## 1. 目标与非目标

### 目标

- **G1**：`yate/` 生产码的 `Any` 类型位置 **185 → ≤15**，且每一处都在守卫的冻结登记表里带英文理由。
- **G2**：把 §3.3 从"无人执行的注释约定"升级为**架构守卫**（`tests/test_architecture.py` 新增用例 + 棘轮），杜绝回涨。
- **G3**：订正 `python-coding-style.md` §3.3 与 `architecture-boundaries.md` §五 清单中与实测不符的表述
  （"py-tree-sitter 无 stub"已过期；"`Any` 不得新增"无守卫面）。
- **G4**：`pyright` strict 全程保持 **0 诊断**；`pytest` / 架构守卫 / 覆盖率 / 冒烟 / changelog 全绿。

### 非目标

- **不改运行时行为**。这是纯类型面重构：除必须补 `@override` 的方法外，
  任何 diff 都不得改变控制流、异常路径或数据。行为等价性由既有 4200+ 用例与 129 个冒烟场景取证。
- **不新建 `Protocol`**（R2 白名单 4 个类不动）、**不新建 `TYPE_CHECKING` 块**（R6 全仓 0 处不动）。
- **不引入新工具**（无 ruff / mypy / 新 pyright 开关）：判定一律走既有 AST 守卫面。
- **`tests/` 不做专项清扫**（521 个类型位置）—— 理由见 §6-B7。
- 不触碰 `# type: ignore` 存量（`yate/` 内 16 处：`theme/themes.py` 5、`editor_term/pty_proc.py` 7、
  `services/yxp/install.py` 1、`services/yxp/records.py` 3）；那批在 `py-style-audit-plan.md` #10
  已逐处裁决"保留 + 确认理由"，另案处理。

---

## 2. 现状取证

### 2.1 计数口径（以及一处必须记录的踩坑）

脚本（一次性，实施完删除）：`.qwen/tmp/any_census.py`（逐行定档）、
`.qwen/tmp/any_matrix2.py`（区域×类别）、`.qwen/tmp/any_reason.py`（理由合规度）。

**正确口径**：用 `tokenize` 把每行的 **STRING 与 COMMENT token 区间抹成空格**，
再在剩余文本里匹配 `\bAny\b`。这样既排除了 docstring / 注释里的散文 `Any`
（`yate/` 有 83 行，如 `"""Any key exits; ..."""`），又不会误伤代码。

> **踩坑记录**：首版脚本按"该行是否落在某个 STRING token 的行范围内"判散文，
> 结果把 `services/extensions/lua/runtime.py:201  api: Any = runtime.eval("api")`
> 这类**同一行既有注解又有字符串字面量**的代码行整行丢弃，`yate/` 少算 10 行
> （175 vs 实测 185）。任何"按行判注释/字符串"的统计都会犯这个错，
> 必须按 **token 区间**抹除。守卫实现（§10）因此必须走 AST/token，不得用行匹配。

其他口径：剔除标识符 `AnyCallback`（扩展门面 14 个冻结公共名之一，
登记于 `tests/test_architecture.py:324`）；**按行计数**，一行含多个 `Any` 记 1
（如 `backend.py:100` 含 4 个）。

### 2.2 `yate/` 区域 × 类别矩阵（218 行 = 33 处 `from typing import Any` + 185 个类型位置）

| 区域 | import | `dict[str, Any]` | 裸 `x: Any` | `**kwargs` | `list/Seq[Any]` | `tuple[..Any..]` | `-> Any` | `Future[Any]` | `Callable` | `*args` | 类型位置 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `editor_lsp/`（L0 wire） | 7 | 55 | 16 | — | 2 | 2 | 1 | 3 | — | — | **79** |
| `services/`（json/lua/ext） | 7 | 13 | 12 | 2 | 1 | — | 2 | — | 1 | — | **31** |
| `yaterc_options.py` | 1 | 15 | 3 | — | 7 | — | — | — | — | — | **25** |
| `editor_components/`（L2） | 11 | 1 | 2 | 12 | — | 8 | 1 | — | — | — | **24** |
| `editor_syntax/`（tree-sitter） | 2 | 1 | 7 | — | 1 | — | 2 | — | — | — | **11** |
| `editor_term/`（ConPTY） | 1 | 1 | 6 | — | — | — | — | — | — | 2 | **9** |
| `config.py` / `yaterc.py` / `diagnostics.py` / `logs.py` | 4 | 1 | 3 | — | — | — | — | — | 2 | — | **6** |
| **合计** | **33** | **87** | **49** | **14** | **11** | **10** | **6** | **3** | **3** | **2** | **185** |

其余目录（本次不动，仅登记事实）：`tools/` 41 行（13 import + **28** 类型位置）、
`tests/` 587 行（66 import + **521** 类型位置）、`pack/` 11 行（1 import + **10** 类型位置）。
**全仓类型位置 = 744。**

### 2.3 热点文件 Top 10（`yate/`，含 import 行）

| 行数 | 文件 | 主因 |
|---:|---|---|
| 36 | `yate/editor_lsp/client.py` | JSON-RPC 线格式 + asyncio 句柄 |
| 26 | `yate/yaterc_options.py` | `exec()` 出来的 yaterc 命名空间 |
| 24 | `yate/editor_lsp/parsing.py` | 线格式宽容解析（已大量 `cast`） |
| 13 | `yate/editor_lsp/protocol.py` | 同上（wire 出入口） |
| 10 | `yate/editor_components/palette.py`、`yate/editor_term/pty_proc.py` | 条目 payload / ConPTY 句柄 |
| 9 | `yate/services/extensions/lua/runtime.py` | lupa 无类型面（**不可消除**） |
| 8 | `yate/services/fonts.py` | 已存在 JSON 文件 |
| 7 | `yate/editor_lsp/manager.py`、`yate/editor_syntax/ts_backend/backend.py`、`yate/services/yxp/manifest.py` | 混合 |
| 6 | `yate/editor_components/terminal.py`、`yate/editor_syntax/ts_backend/languages.py` | 混合 |

### 2.4 理由注释合规度（§3.3 现状）

| 范围 | 类型位置 | 带 `# noqa: Any` 理由 | 无理由 |
|---|---:|---:|---:|
| `yate/` | 185 | 41（22%） | **144（78%）** |
| `tools/` | 28 | 6（21%） | 22 |
| `tests/` | 521 | 24（4%） | 497 |
| `pack/` | 10 | 10（100%） | 0 |

`yate/` 无理由重灾区即 §2.3 热点（`client.py` 29、`parsing.py` 17、`yaterc_options.py` 14、
`protocol.py` 10、`palette.py` 9、`pty_proc.py` 9、`fonts.py` 7）。
`pack/` 是唯一 100% 合规的范围。

### 2.5 现有 `Any` 执法面（实测）

`tests/test_architecture.py` 共 **49 个用例**，其中只有两处触碰 `Any`，且都是特例禁令：

- `test_app_annotations_are_precise`（:1338）禁 `App[Any]` / `App[object]`；
- `test_screen_annotations_are_precise`（:1409）禁 `Screen[Any]` / `Screen[object]`。

两处的 AST 骨架（`_imprecise_app_annotations` :1302 + `_stringified_imprecise` :1286）
**可直接复用**为通用守卫，且已实证不误报 docstring 里的散文。
**通用 `Any` 守卫当前不存在。**

---

## 3. 规则冲突点（本方案必须回答的真问题）

`Any` 在现行规则里出现在四处，彼此并不完全自洽：

| 条款 | 原文要旨 | 与本方案的关系 |
|---|---|---|
| `python-coding-style.md` §3.3 | 仅三种场景允许 `Any`：外部库无 stub、动态分发无法静态确定、待校验的用户原始值；且必须附 `# noqa: Any - <理由>` | 给出**许可清单** —— §5 的 N 类全部落在这三条内 |
| `architecture-boundaries.md` §三.3 | **禁止**用 `Any` / `# type: ignore` 掩盖类型不匹配 | 与 §3.3 不矛盾：禁的是"掩盖不匹配"，不是"表达未知"。判据见 §4.1 |
| `architecture-boundaries.md` §五 自检清单 | "没有新增 `Protocol`、`TYPE_CHECKING`、`Any`、`# type: ignore`？" | **零守卫落地**（§2.5）→ G2 补此面 |
| `py-style-audit-plan.md` #7（既有裁决） | "`Any` 缺理由注释 42 处 → 修：补 `# noqa: Any - <理由>`（LSP JSON-RPC、rc `exec()` 命名空间、测试桩，**均为 §3.3 许可场景**）" | **先例与本方案相反**：上次是"补注释认可"，本次须论证为何可再动 —— §3.1 |

### 3.1 为什么要推翻 `py-style-audit-plan.md` #7 的先例

该裁决的隐含前提是"这些位置**只能**是 `Any`"。本次实测证伪了它对三类的描述：

1. **`editor_syntax/ts_backend/languages.py:171-172` 注释写着
   `tree_sitter.Language (untyped C binding)` / `tree_sitter.Query` —— 已过期。**
   本机 `tree_sitter` 包目录内存在 `py.typed` 与 `__init__.pyi`，
   `class Language` / `Query` / `Tree` / `Node` / `Parser` 全部有类型定义（实测 `dir()` + 直读 `.pyi`）。
   障碍从来不是"库没 stub"，而是没试注解位导入。
2. **`editor_components/terminal.py:152-156` 注释写着 `fake PTY factory for tests; no stub`，
   但同文件 `:534` 已把同一个东西写成精确类型**
   `self.view_factory: Callable[..., object] | None`。即 `factory: Any | None`
   只是与自家字段不同步，无任何外部障碍。
3. **`services/fonts.py:385` 注释说 "narrow it step by step to `dict[str, Any]`"** ——
   递归 `Json` 别名同样能一步收敛，且**拒非 JSON 值**，比 `dict[str, Any]` 更强（探针 #7 / #14）。

加上 §0 缺陷（`# noqa:` 零执法面），"补注释"这条路线本身不可持续：注释会随代码漂移而失真，
上面三条就是已发生的失真样本。因此本次改为 **能消则消 + 消不掉者进守卫登记表**，
登记表由测试用例逐项比对，失真即红。

> 若认定 #7 先例不可推翻，本方案退化为"纯补 144 处注释 + 守卫棘轮"（约 1/10 工作量，
> 但 `yate/` 仍留 170 处 `Any`）。该取舍列为 §11 待裁决项 **D1**。

---

## 4. 判别标准与替换原则

### 4.1 一处 `Any` 是"掩盖"还是"表达未知"

```mermaid
flowchart TD
    Q1{"该位置的真实类型<br/>在 strict 下写得出来吗？"}
    Q1 -->|写得出来：标准库 / 已装依赖有 stub| BAD["掩盖 —— 必须消除（R 类）"]
    Q1 -->|写不出来| Q2{"原因是什么？"}
    Q2 -->|"库无类型面 (lupa)"| K1["保留 + 登记 N1<br/>§3.3 第 1 条"]
    Q2 -->|"动态模块句柄 / 跨层不可 import"| K2["保留 + 登记 N2<br/>§3.3 第 2 条"]
    Q2 -->|"插件 API 透传壳，字段表会漂移"| K3["保留 + 登记 N3"]
    Q2 -->|"外部进程或用户给的 JSON<br/>(LSP / yaterc / .yxp / 主题)"| F1["消除：dict[str, object]<br/>或 Json 递归别名"]
    Q2 -->|"Textual Widget 基类参数"| F2["消除：枚举具名参数<br/>（实测构造点只传 id=）"]
    Q2 -->|"标准库对象 (asyncio / ctypes)"| F3["消除：换成真实类型"]
```

判据一句话：**"pyright 能否在这一行告诉我下一次成员访问是否合法"**。
能（`dict[str, object]` 之后仍需 `isinstance` 收敛，但写错的键类型会红）就不算"表达未知"，应消；
不能（`lupa.LuaObject` 连符号都不存在）才是真未知。

### 4.2 `Any` → `object` 的方向律（全部为探针实测，非推断）

| 位置形态 | `object` 可行？ | 实测依据 |
|---|---|---|
| 返回值 / 协变位（`-> object`、`list[object]`、`Future[object]`） | ✅ 0 error | 探针 #5 / #9 |
| 参数位（`def f(v: object)`，调用方传 `str`） | ✅（收紧调用方） | 探针 #6 |
| `dict[str, object]` 命名空间 + `exec(src, ns)` + 下标写回 | ✅ 0 error | 探针 #1 / #13 |
| 递归 `type Json = None \| bool \| int \| float \| str \| list[Json] \| dict[str, Json]` | ✅ 0 error | 探针 #7 / #14 |
| `**kwargs: object` 透传进有类型的基类 `__init__` | ❌ **8 error** | 探针 #3 |
| 枚举基类具名参数后 `super().__init__(...)` | ✅ 0 error | 探针 #4 / #10 |
| 注解位使用 `try/except ImportError: pass` 导入的类名 | ✅ 0 error | 探针 v4 |
| 运行时调用该导入的类名（`Parser(lang)`） | ❌ `possibly unbound` | 探针 v4 |
| `except ImportError: Name = object` 兜底 | ❌ `Variable not allowed in type expression` + Unknown 风暴 | 探针 v3 |
| 未装 stub 库的类名（`from lupa import LuaObject`） | ❌ `unknown import symbol` | 探针 v3 |
| `ts: ModuleType` 以替代 `Any` | ⚠️ 无收益：`ModuleType.__getattr__` 返回类型即 `Any` | 探针 #8 |

---

## 5. 分类处置表（185 个类型位置 → 15 处保留）

图例：`object` = 降级 `object` 并显式窄化；`Json` = 递归 JSON 别名；
`具名` = 枚举基类参数；`精确` = 换成真实类型；**保留** = 进守卫登记表。

| # | 类别（实测定位） | 处数 | 处置 | 依据 / 影响面 |
|---|---|---:|---|---|
| **R1** | LSP wire：`dict[str, Any]` 与出入口 `-> Any`（`client.py` / `parsing.py` / `protocol.py` / `manager.py` / `diff.py` / `sync.py`） | **57** | `dict[str, object]` | `navigation.py:156-157` 已用 `params: dict[str, object]` + `-> object` —— 同包既定风格，本类是向它对齐。消费侧 `Completion` / `Diagnostic` dataclass 不变，**`Any` 不外泄到 L3** |
| **R2** | 异构容器与不透明原值：`list[Any]` / `Sequence[Any]` / `*args: Any` / `getattr` 原值 / `terminal.py:156 factory`（`yaterc_options.py` 7、`parsing.py` 若干、`loader.py:140/152 setup,hook`、`diagnostics.py:211 value`、`pty_proc.py:188/197`） | **30** | `list[object]` / `Sequence[object]` / `*args: object` / `Callable[..., object] \| None` | 这些值**随后全部经 `isinstance` / `callable()` 校验**（§3.3 第 3 条既有形态），换 `object` 不新增窄化，反而让漏校验处变红。`factory` 直接取同文件 `:534` 已声明的类型 |
| **R3** | `asyncio.Future[Any]`（`client.py:223/455/473`） | **3** | `Future[object]` | 探针 #5 |
| **R4** | asyncio / 进程句柄：`_reader`/`_writer`/`_proc`（`client.py:215-217`）、`_connect -> tuple[Any,Any,Any]`（:285）、`ConnectFn`（:39）、`_start_stderr_drain stream`（:397）、`_spawn_bg coro`（:426） | **7** | `StreamReader` / `StreamWriter` / `asyncio.subprocess.Process` / `Awaitable[object]` | typeshed 全覆盖。**风险**：测试经 `connect=` 注入假流，若不贴合 `StreamReader`，该注入点退为 `tuple[object, object, object]` + 边界 `cast` 并转登记 N2（§7 Wave 3 风险 ①） |
| **R5** | `navigation.py:155 client: Any` | **1** | `LspClient` | `LspClient` 具备 `start_request`（`client.py:453`）/ `settle_request`（:444）/ `send_cancel`（:489）；且 `navigation.py:22` 已运行时导入 `yate.editor_lsp.client.LspError` —— **零新增依赖边**，不触 R2 / R6 |
| **R6** | 用户可写的开放配置值：`initialization_options: Any` / `settings: Any`（`config.py:58-59`、`client.py:113-114`、`bridges/syntax_lsp.py:71-72`） | **6** | `Json`（`dict[str, JsonValue] \| None`） | 比 `Any` 更严（拒非 JSON 值），且正好是现有注释理由 "arbitrary LSP JSON" 的精确表达 |
| **R7** | yaterc / 主题 `exec()` 命名空间 `dict[str, Any]`（`yaterc_options.py` 15 / `yaterc.py:181` / `theme/files.py:43`） | **17** | `dict[str, object]` | typeshed 中 `exec` 的 `__globals` 即 `Mapping[str, object]`；探针 #1 / #13 实测通过 |
| **R8** | 从磁盘读入的 JSON 文档（`fonts.py` 6 / `yxp/manifest.py` 5 / `yxp/records.py` 2） | **13** | `Json` + 每边界一次 `cast` | 探针 #7 / #14；把 "`json.loads` 返回 `Any`" 这条唯一入口收敛为单次窄化（`fonts.py:385` 注释自述的 step-by-step 正是该形态） |
| **R9** | `**kwargs: Any` **组件**透传（`chrome.py:42/182`、`commandline.py:250`、`completion.py:89`、`explorer.py:94`、`palette.py:144`、`statusbar.py:96`、`terminal.py:114/526`、`view.py:112`、`whichkey.py:105`、`diff/pane.py:228`） | **12** | `具名`：`*children: Widget, name/id/classes/disabled` | 实测全仓（`yate/`+`tools/`+`tests/`）这些组件的构造点**只传 `id=`**（8 处命中全为 `id=`），枚举成本与风险都低；探针 #4 / #10 |
| **R10** | `palette.py` 条目 payload `tuple[str, str, Any]`（:171/212/218/233/246/280/295/328） | **8** | `NamedTuple` + 判别联合（§3.4 明确允许 `NamedTuple`） | payload 实测只有两态：`Path`（files / recent）与 `("command"\|"action", name)`（`palette.py:230/260/286/291`），完全可枚举 |
| **R11** | `terminal.py:542 compose() -> Any` | **1** | `ComposeResult` + `@override` | 实测 textual 8.2.8 `ComposeResult = Iterable[Widget]`；探针 #2 唯一提示即缺 `@override`（`reportImplicitOverride = "error"`） |
| **R12** | ConPTY 句柄（`pty_proc.py:430-435`：`_hpc` / `_in_write` / `_out_read` / `_proc_info` / `_attr_buffer` / `_si_ex`） | **6** | `wintypes.HANDLE` + 同文件已定义的嵌套 `ctypes.Structure` 子类 | 注解位类型化对 POSIX 安全（PEP 563 不求值）；CI 已 `pyright --pythonplatform Windows` 钉死分析平台（`.github/workflows/test.yml` lint 作业注释）。**限制**：POSIX 运行时分支不得引用这些名字 |
| **R13** | tree-sitter 句柄用在**注解位**（`languages.py:171/172/242/345`、`backend.py:53 _PARSERS` / `:323 tree` / `:426 _tree`） | **7** | `精确`：`try: from tree_sitter import Language, Query, Tree, Node, Parser` / `except ImportError: pass` | 探针 v4 实证注解位 0 error；**构造调用继续走 `ts` 模块句柄**（运行时用类名即报 `possibly unbound`）。`tree_sitter` 自带 `py.typed` + `__init__.pyi`（实测） |
| **R15** | `Callable[..., Any]` 别名体（`logs.py:63 ExcepthookFn`、`api.py:68 AnyCallback`） | **2** | `Callable[..., object]` | 探针 #9。`AnyCallback` **名字不改**（R14 门面 14 名冻结，`test_architecture.py:324`），只改别名体 |
| **N1** | ~~保留~~ **已消除（2026-12-15 后记）**：`services/extensions/lua/runtime.py` 的 lupa 句柄（原 :78/81/106/156/182/187/188/201） | **8** | **精确化**：dev 依赖引入 `types-lupa>=2.8`（PEP 561 stub-only，装出 `lupa-stubs/`）；注解位 `try: from lupa import LuaRuntime / except ImportError: pass`（同 R13 模式，保持零成本导入），签名 `LuaRuntime` / `object` / `Callable[..., object]`，动态取回的 chunk/teardown 在边界处 `cast` 重申契约 | 原保留理由为"库无 `py.typed`、类名不可导入（探针 v3）"；用户指令改用 stubs 包后前提不再成立。pyright 实测 0 error，3 个 lupa 登记键已从 `ANY_REGISTRY` 删除 |
| **N2** | **保留**：`ts` 动态模块句柄（`languages.py:195 tree_sitter() -> Any`、`backend.py:100/322/475 ts`）+ `yaterc.py:143 ThemeRegistrar` | **5** | **保留 `Any` + 登记** | `ModuleType.__getattr__` 返回类型即 `Any`（探针 #8），换 `ModuleType` 只藏不减。`ThemeRegistrar` 参数是 L2 主题对象，L0 不得反向 import（**R4**），显式 `Any` 最诚实 —— §3.3 第 2 条 |
| **N3** | **保留**：透传壳 —— `bridges/syntax_lsp.py:155 spec(**kwargs: Any) -> LangSpec`、`api.py:418 guarded(*args, **kwargs) -> Any` | **2** | **保留 `Any` + 登记** | 探针 #3 证明 `object` 不可行；`具名` 会把 `LangSpec` 字段表钉死在桥里、随插件 API 演进漂移；`guarded` 是插件回调透传壳，`object` 会让装饰后的返回值对插件不可用 |
| | **合计** | **185 = 170 消除 + 15 保留** | | |

---

## 6. 备选路线与否决理由

| 路线 | 做法 | 否决理由 |
|---|---|---|
| **B1 全量 `object` 化（零保留）** | 所有 `Any` 一律换 `object` | ① `**kwargs: object` 在 strict 下不通过（探针 #3，8 error）；② `lupa` 类名不可导入（探针 v3）；③ 把 15 处真未知伪装成已知，违反 §3.3 第 1/2 条与 §4.1 判据 |
| **B2 为 LSP 建 TypedDict 协议层** | 为 `CompletionItem` / `Diagnostic` / `Range` / `TextEdits` 写 `TypedDict` | ① `TypedDict` 全仓 **0 处**（实测），属新形状；② LSP 规范字段绝大多数 optional 且服务器普遍**违反** schema —— `parsing.py` 的存在理由就是宽容解析，`total=False` 的 TypedDict 会把"服务器实际发什么"的隐性知识写成上百个字段声明，零行为收益、维护面巨大；③ 与 §三.1"不建公共类型层"红线相邻。**列为后续可选深化，不进本方案** |
| **B3 引入第三方 LSP 类型包**（`lsprotocol` 等） | 直接用现成协议模型 | ① 新硬依赖，与"可选依赖 + 优雅降级"设计冲突；② `pyproject.toml` 的 `dependencies` 现仅 `textual` + `pyperclip`（实测），扩依赖须独立评审；③ 版本锁定成本。**否决** |
| **B4 为 `ts` / `lupa` 各建 `Protocol`** | 结构化类型描述用到的几个成员 | 直接违反 **R2**（`Protocol` 存量 4 个已冻结、禁止新增）。要开此路须先改 R2 白名单 + 补守卫，属规则修订，不在本方案范围 |
| **B5 允许这些叶模块用 `TYPE_CHECKING`** | 注解位延迟导入 | 直接违反 **R6**（全仓 0 处，守卫 `test_no_type_checking` @ :695）。且**实测不需要**：探针 v4 证明 `try/except ImportError: pass` 在注解位等效合法 |
| **B6 只补注释、不动类型（沿 #7 先例）** | 给 144 处补 `# noqa: Any` | 见 §3.1：该注释零执法面，已出现三处失真样本。仅在 §11 D1 选"维持 #7"时成立 |
| **B7 顺带清扫 `tests/`** | 同标准处理 521 处 | ① 测试里的 `cast(dict[str, Any], …)` 是在**构造畸形线格式**喂宽容解析器，换 `object` 只会让每个断言多两次 cast，可读性下降；② 单文件体量（`test_lsp.py` 116 处无理由）会把一次类型重构撑成数千行 diff，掩盖真实变更。**否决**；守卫扫描面只含 `yate/` |

---

## 7. 分波实施计划

波次原则：**每波一个语义单元、完成即提交**（`task-orchestration.md` §二 提交纪律）；
波内文件不重叠可并行，波间串行；每波收尾必须过 §8 门禁。
`yate/` 剩余类型位置按 §5 处数逐波递减，**每波实测值回填 §9，不得用预估充当实测**。

```mermaid
flowchart LR
    W0["Wave 0<br/>登记表骨架<br/>只报告不拦截<br/>185 → 185"] --> W1["Wave 1 机械替换<br/>R2/R3/R7/R11/R15 = 53<br/>185 → 132"]
    W1 --> W2["Wave 2 Json 别名<br/>R6/R8 = 19<br/>132 → 113"]
    W2 --> W3["Wave 3 LSP 主体<br/>R1/R4/R5 = 65<br/>113 → 48"]
    W3 --> W4["Wave 4 组件签名<br/>R9/R10 = 20<br/>48 → 28"]
    W4 --> W5["Wave 5 可选依赖/ConPTY<br/>R13/R12 = 13<br/>28 → 15"]
    W5 --> W6["Wave 6<br/>守卫落地 + 规则订正"]
    W0 -. 探针结论回灌 .-> W3
```

### Wave 0 —— 探针固化与登记表骨架

- **输入**：本文件 §2、§4.2、§13。
- **改动文件**：`tests/test_architecture.py` —— 新增 `ANY_REGISTRY: dict[str, str]`，
  键 = `相对路径#符号或字段名`，值 = 非空英文理由；初始内容 = §5 的 N1/N2/N3 共 **15 处**。
- **输出**：一个"只报告不拦截"的用例（打印当前计数，暂不 `assert`），供后续各波对照递减。
- **验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
  ```
  预期：全绿（无新断言），打印基线 `yate/ type positions = 185`。
- **风险**：0（未触碰生产码）。

### Wave 1 —— 零歧义机械替换（R2 / R3 / R7 / R11 / R15，共 53 处）

- **改动文件**：`yate/yaterc_options.py`、`yate/yaterc.py`、`yate/editor_components/theme/files.py`、
  `yate/editor_components/terminal.py`、`yate/editor_term/pty_proc.py`、
  `yate/editor_lsp/client.py`（仅 Future 3 处）、`yate/editor_lsp/parsing.py`（仅 `list`/`Sequence`）、
  `yate/services/extensions/loader.py`、`yate/diagnostics.py`、`yate/logs.py`。
- **输出**：185 → **132**。
- **验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/test_yaterc_options.py tests/test_set_options.py tests/test_config.py tests/test_terminal.py tests/test_tracing.py -q --cov-fail-under=0
  .venv\Scripts\python.exe -m pytest tests/ -q -n auto
  ```
- **风险**：`dict[str, object]` 后每个 `namespace["k"]` 消费点需窄化 ——
  `yaterc_options.py` 的各提取器**本就已 `cast` + `isinstance` 双重校验**，本波实质是
  "就地换名 + 补 `@override`"。最大行为风险面是 rc 解析，由 `test_yaterc_options.py` 兜底。

### Wave 2 —— `Json` 递归别名（R6 / R8，共 19 处）

- **别名落点**（依 §3.5"别名落在拥有该概念的模块"，**不建公共类型层**）：
  `yate/editor_lsp/protocol.py` 声明 `type JsonValue` / `type JsonObject`（wire 概念的主人）。
  消费者 `yate/config.py`、`yate/services/fonts.py`、`yate/services/yxp/{manifest,records}.py`、
  `yate/services/extensions/bridges/syntax_lsp.py` 沿合法方向 import。
- **本波第 1 步先核对依赖方向**：`config.py`(L0) → `editor_lsp.protocol`(L0) 是同层横向边，
  由 `tests/test_architecture.py` 的 `_LAYER_RANKS` + `test_no_unregistered_upward_imports` 判定；
  若该边非法，则在 `config.py` 内**独立声明一份同形别名**，不为类型新开 import 连线。
- **输出**：132 → **113**。
- **验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/test_fonts.py tests/test_yxp.py tests/test_lsp.py tests/test_config.py -q --cov-fail-under=0
  ```
- **风险**：`type` 语句惰性求值，自引用在 3.12 合法（探针 #7 已证）；
  `json.loads` 处必须**恰好一次** `cast`，多处 cast 即说明别名没用对。

### Wave 3 —— LSP wire 主体（R1 / R4 / R5，共 65 处）

- **改动文件**：`yate/editor_lsp/{client,parsing,protocol,manager,diff,sync,navigation}.py`（7 文件）。
- **输出**：113 → **48**。
- **验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/test_lsp.py tests/test_app_lsp.py tests/test_lsp_hover.py tests/test_lsp_navigation.py tests/test_lsp_navigation_flows.py tests/test_lsp_real_server.py tests/test_lsp_worker_teardown.py tests/test_python_lsp_ext.py -q --cov-fail-under=0
  ```
- **风险（本方案最高）**：
  ① 精确化 `_reader` / `_writer` / `_proc` 后，测试经 `connect=` 注入的**假流**可能与
  `StreamReader` 不贴合 —— 处置见 §5-R4：注入点退为 `object` + 边界 `cast` 并转登记 N2，
  即"注入缝的开放是刻意的"，不追求测试桩也精确；
  ② 该波"行为不变"最难自证，必须靠 LSP 用例全绿 + `test_lsp_real_server.py` 真实服务器腿取证；
  ③ `parsing.py` 是渲染热路径，`cast` 无运行时代价，但**不得**为凑类型插入运行时校验分支。

### Wave 4 —— 组件签名与 palette 判别联合（R9 / R10，共 20 处）

- **改动文件**：`yate/editor_components/`{`chrome.py`、`commandline.py`、`completion.py`、
  `explorer.py`、`palette.py`、`statusbar.py`、`terminal.py`、`view.py`、`whichkey.py`、`diff/pane.py`}。
- **输出**：48 → **28**。
- **验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/test_editor_compose.py tests/test_app_panes.py tests/test_completion_popup.py tests/test_app_palette.py tests/test_palette.py tests/test_palette_preview.py tests/test_diffview.py tests/test_chrome.py tests/test_explorer.py tests/test_whichkey_panel.py -q --cov-fail-under=0
  .venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
  ```
  冒烟必跑：这批组件全在渲染热路径上，签名写错会直接让 `compose()` / `on_mount` 崩。
- **风险**：Textual 小版本若给 `Widget.__init__` 增参，枚举式签名会**静默丢参** ——
  每处加英文注释钉住 "mirrors textual.widget.Widget.__init__ as of 8.2.8"；
  并确认 `@override` 齐备。若不接受该维护成本，本波退为 N 类登记（§11 D2）。

### Wave 5 —— 可选依赖与 ConPTY（R13 / R12，共 13 处）

- **改动文件**：`yate/editor_syntax/ts_backend/{languages,backend}.py`、`yate/editor_term/pty_proc.py`。
- **输出**：28 → **15（下限）**。
- **验收命令**：
  ```powershell
  .venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
  .venv\Scripts\python.exe -m pytest tests/test_ts_backend.py tests/test_highlight.py tests/test_highlighting.py tests/test_syntax_engine.py tests/test_pty_proc.py tests/test_app_terminal.py tests/test_terminal.py tests/test_terminal_emulator.py -q --cov-fail-under=0
  .venv\Scripts\python.exe -m pytest tests/test_pty_proc.py -q -n 1
  ```
  （`pty_proc` 属时序敏感面，按 `python-coding-style.md` §4.7 用 `-n 1` 复核。）
- **风险**：
  ① 注解位导入让**未装 `[ts]` extra 的环境**在类型检查期看不到符号；运行期无影响（PEP 563）。
  **已知盲区**：本机与 CI 的 `pip install -e ".[dev]"` 都含 `ts`（`pyproject.toml` 注明
  "dev includes the ts group"），故该形态在两条腿上均不可观测 —— 必须在代码注释里写明；
  ② `except ImportError` 分支**必须为空操作**（`pass`）：写成 `Name = object` 会触发
  `Variable not allowed in type expression` 并连锁 Unknown 风暴（探针 v3 实测）；
  ③ `wintypes.HANDLE` 只能出现在注解位，不得进 POSIX 运行时分支。

### Wave 6 —— 守卫落地与规则订正（G2 / G3）

见 §10 与 §11。

---

## 8. 每波通用验收（收尾门禁，`task-orchestration.md` §二.7）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

本方案专用度量（每波跑一次并写回 §9）：

```powershell
.venv\Scripts\python.exe .qwen/tmp/any_census.py yate
.venv\Scripts\python.exe .qwen/tmp/any_reason.py
```

基线（2026-12-11 实测）：pyright **486 files / 0 error / 0 warning**；
`yate/` 218 行 / **185** 类型位置；`tools/` 41 / 28；`tests/` 587 / 521；`pack/` 11 / 10。

---

## 9. 执行结果回填表（执行阶段填写，禁止用预估冒充实测）

| 波次 | 类别 | 消除处数 | 改动文件数 | `yate/` 剩余类型位置 | pyright | pytest | 架构用例 | 覆盖率 | 冒烟 | 提交 |
|---|---|---:|---:|---:|---|---|---|---|---|---|
| 基线 | — | — | 0 | 185 | 0 error | 待实测 | 49 | 待实测 | 待实测 | — |
| 0 | 登记表 | 0 | 1 | 185 | 0 error | 全绿 | 50（+1 报告用例，实测打印 185） | — | — | 126d4047 |
| 1 | R2/R3/R7/R11/R15 | 41（计划 53，见偏差注 ①） | 11 | 144 | 0 error | 全绿（-n auto） | 50 全绿 | — | — | 25a4edb5 |
| 2 | R6/R8 | 22（计划 19，见偏差注 ②） | 9 | 122 | 0 error | 全绿（-n auto） | 50 全绿 | — | 129/129 | 784bac65 |
| 3 | R1/R4/R5 | 73（计划 65，见偏差注 ③） | 8 | 49 | 0 error | 全绿（-n auto） | 50 全绿 | — | 129/129 | 89a0fc3e |
| 4 | R9/R10 | 20 | 12 | 29 | 0 error | 全绿（-n auto） | 50 全绿 | — | 129/129 | f79e1d67 |
| 5 | R13/R12 | 14（计划 13，偏差注 ⑤） | 5 | **15（下限达成）** | 0 error | 全绿（-n auto） | 50 全绿 | — | 129/129 | f71f0ddb |
| 6 | 守卫 + 规则 | 0（守卫 2 + 演练 2 + 规则订正） | 3 | 15 | 0 error | 全绿（-n auto） | 51 全绿 | — | exit 0 | 834e6f5e |
| **合计** | | **170** | | **15（= 登记下限）** | 0 error | 4384 passed / 10 skipped | 51 全绿 | 92.76%（≥75） | 129/129，exit 0 | — |

> **收尾实测（2026-12-14，worktree `../yate-any-elimination` @ `feature/ref-any-elimination`）**：
> 全量门禁并行口径全绿——pyright（Windows 平台钉定）`0 errors`；
> `pytest tests/ --cov=yate --cov-branch -n auto` → `4384 passed, 10 skipped`，
> 覆盖率 `92.76% ≥ 75%`；架构测试 `51 passed`；`tools.smoke_test run --jobs 4` → exit 0（129/129）；
> `tools.changelog check` → exit 0（未发布段按设计在 release 刷新，无需手编）。
> census 终态：`yate/` 类型位置 **185 → 15**（6 个 import 行、15 个注解位全部落在
> `ANY_REGISTRY` 的 10 个符号键内）；全仓 744 → 660 行。执行全程在独立 worktree
> 内完成（§二.1 分支纪律），主仓 master 工作树零改动、未推送。

> **后记实测（2026-12-15，types-lupa 消除 N1）**：dev extra 引入 `types-lupa>=2.8`
> （实测安装版本 `2.8.0.20260827`，装出 `site-packages/lupa-stubs/` 平铺 PEP 561
> stub-only 布局）。`runtime.py` 8 处注解位 `Any` 全部精确化：`LuaRuntime` /
> `object` / `Callable[..., object]`，动态取回值在边界 `cast`；注解位导入走
> `try: from lupa import LuaRuntime / except ImportError: pass`（R13 同款，无 lupa
> 安装时模块仍零成本导入，运行时继续 `importlib.import_module("lupa")`）。
> `ANY_REGISTRY` 10 → **7 个符号键**；census 探针实测 `yate/` 注解位 Any 行
> **15 → 7**（另 5 行为 `from typing import Any` import 行，单列不占登记）。
> 门禁复跑全绿：`pyright yate/ tests/ tools/ pack/` → `0 errors`；
> `pytest tests/ -q -n auto` → exit 0；架构守卫 + lua 扩展测试
> （test_architecture + test_lua_engine + test_lua_extensions）→ exit 0。
> 合计修正：**185 = 178 消除 + 7 保留**。

> **偏差注 ⑤（Wave 5，实测）**：净消除 14 行 > 计划 13——计划未分类的 `pty_proc.py:449
> _load_functions -> dict[str, Any]` 按 R12 精神一并落地为 `dict[str, Callable[..., object]]`
> （ctypes 函数指针表），两处 HRESULT 消费点补边界 `cast(int, …)`；`reportPrivateUsage`
> 使 `ctypes._FuncPtr` 不可用（strict 含该检查），故取 `Callable[..., object]`。
> R13 落点与计划一致（try/except ImportError + 注解位精确名 + 构造调用走 `ts` 句柄）。

> **偏差注 ④（Wave 4，实测）**：① R9 具名签名**不含 `*children: Widget`**——计划探针
> 已证实全部构造点只传 `id=`，`*children` 形同虚设；实测 strict 对省略父类 `*children`
> 形参的 override 不报错（探针 .qwen/tmp/probe_nokids.py），省略更贴合"只透 id"现状，
> 也杜绝未来调用方误传 children。各基类按实际父签名取形：Static 子类 4 参、
> Screen 子类仅 name/id/classes（无 disabled）、Widget/Vertical/Horizontal/ScrollView
> 子类 4 参；Tree 子类沿用 label 固定 `Text("")`。② R10 判别联合为 **4 成员**——
> 计划"两态"漏计了参数模式 `("arg", full)` 第三种元组形态，联合补 `ArgPayload`
> 成员。③ `view.py` 超 size-exempt +6 行（具名签名展开），按两向同步守卫流程重记录
> 968 → 974（规则表 + `SIZE_EXEMPT_LINE_COUNTS` 同步更新）。剩余 29 = 15 登记 +
> Wave 5 的 14（pty_proc 7 + ts_backend 7；计划 13 未含 `pty_proc.py:449`）。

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

> **偏差注 ②（Wave 2，实测）**：R8 的行级清零数高于计划——`fonts.py` 7 行（计划 6）、
> `manifest.py` 6 行（计划 5）、`records.py` 3 行（计划 2）。计划按"边界一次 cast"抽象计数，
> 行计数把 `-> dict[str, Any]` 签名行与 `json.loads` 行分开计。另：`Json` 别名落点实测为
> `editor_lsp.protocol`，`config.py`(L0) → `protocol`(L0) 同层边合法（`_LAYER_RANKS` 均为 0，
> 守卫未拦截）；连带收益：`fonts.py`/`manifest.py` 的下游 isinstance 窄化后 cast 全部消失，
> 仅剩 json.loads 边界各一次 cast，与 R8"恰好一次"要求一致。

> **偏差注 ①（Wave 1，实测）**：`parsing.py` 的 `list/Sequence` 行（:141/:150/:302）与 R1 的
> `dict[str, Any]` cast **同行共存**，按 §2.1 行计数口径只有在 Wave 3 清掉同行的 dict cast
> 后才会从计数中消失——实际本波仅 :302 一行清零。计划把"53 处"按类别预分配到行，
> 低估了行级重叠；净差 12 处顺延到 Wave 3，总下限 15 不变。

---

## 10. 防回归守卫（G2）

§五 自检清单里的"没有新增 `Any`"是纸面条款（§2.5）。落地沿用仓库既有范式 ——
白名单集合 + 规则文档两处同步，先例 `SIZE_EXEMPT_FILES` / `SIZE_EXEMPT_LINE_COUNTS` /
`NON_ASCII_COMMENT_EXEMPT` / `EXTENSION_FACADE_NAMES` —— 在 `tests/test_architecture.py`
新增 **2 个用例**：

1. **`test_any_annotations_are_registered`**
   AST 扫 `yate/**/*.py` 注解位的 `Name("Any")` 与 `Subscript(..., Name("Any"))`
   （复用 `_imprecise_app_annotations` 的遍历骨架，`tests/test_architecture.py:1302`；
   含字符串前向引用展开，堵住 `"list[Any]"` 这类漏网）。
   每个命中必须落在 `ANY_REGISTRY`，键为 `相对路径#符号/字段名`，值为**非空英文理由**；
   初始集合恰为 §5 的 N1/N2/N3 共 **15 处**。
   **实现要求**（§2.1 踩坑的直接结论）：判定必须走 AST/token，
   **禁止**用"行内出现 `Any`"的行匹配 —— 后者会把字符串字面量与注释一并计入或误剔。
2. **`test_any_registry_has_no_dead_entries`**
   登记表每个键仍能在源码中找到对应注解位 —— 防"改完代码忘了删登记"，
   这正是 §3.1 三条注释失真样本的成因。

配套（**两处同步**，硬要求）：

- `.trae/rules/python-coding-style.md` §3.3：把"三种许可场景"改写为
  "**默认禁写 `Any`；例外必须是 `ANY_REGISTRY` 登记的三类之一（库无类型面 /
  跨层不可 import 的句柄 / 插件 API 透传壳），由守卫逐项比对**"，
  并写明 `# noqa: Any` 的角色从"唯一凭据"降级为"人类可读说明"；
- `.trae/rules/architecture-boundaries.md` §六：用例总数 **49 → 51**，
  对照表补 #50 / #51 两行；§五 自检清单的 `Any` 项改为指向新守卫；
- CHANGELOG 双语同步（`CHANGELOG.md` + `CHANGELOG.zh.md`），受 changelog 门禁约束。

**扫描面只含 `yate/`**；`tools/` / `tests/` / `pack/` 只登记事实、不拦截（§6-B7）。
`tools/` 的 28 处若日后有闲，按 Wave 1 的机械手法顺带处理，不单独立波。

**负向演练（仓库惯例，必做）**：临时在某 L2 组件插入一个未登记的 `x: Any` →
确认新守卫红 → 还原并通过。演练结果写入 §9。

---

## 11. 待用户裁决项

| # | 决策点 | 选项 | 建议 |
|---|---|---|---|
| **D1** | 是否推翻 `py-style-audit-plan.md` #7 "补注释即认可"的先例 | A. 推翻，按本方案消除 170 处；B. 维持先例，只补 144 处注释 + 守卫棘轮（约 1/10 工作量，留 170 处） | **A** —— §3.1 三条失真样本已证明注释路线不可持续 |
| **D2** | `**kwargs: Any` 12 处组件透传 | A. 枚举基类具名参数；B. 保留 `Any` 转登记 N 类 | **A**（实测构造点只传 `id=`，成本极低），代价是 Textual 升级需复查签名 |
| **D3** | LSP wire 用 `dict[str, object]` 还是统一 `Json` | A. `editor_lsp/` 内 `object`（与 `navigation.py` 现状一致、churn 最小）；B. 统一 `Json`（更强，但 wire 值实际可含非 JSON 形态，语义未必贴切）；C. TypedDict（=B2，已否决） | **A** 用于 `editor_lsp/`；**B** 用于"从磁盘读来的 JSON"（fonts / yxp / yaterc） |
| **D4** | `tests/` 521 处是否纳入 | A. 不纳入（守卫只扫 `yate/`）；B. 另立后续波 | **A**（§6-B7） |

---

## 12. 风险清单与回滚

| 风险 | 触发面 | 缓解 | 回滚 |
|---|---|---|---|
| 类型面改动误改行为 | 全波 | 每波只允许"注解 / `cast` / `@override` 变更"；提交前逐行自查 diff（`task-orchestration.md` §二.4 修复纪律对首轮实现同样适用） | 每波独立提交，`git revert` 单波回退 |
| `dict[str, object]` 漏窄化产生新诊断 | Wave 1/2/3 | pyright 0 诊断是硬门槛，不可能静默漏过 | 同上 |
| LSP 假流桩与精确 `StreamReader` 不兼容 | Wave 3 | 注入点退为 `object` + 边界 `cast` 并转登记 N2（§5-R4） | 同上 |
| 枚举止损 Textual 参数面，升级后静默丢参 | Wave 4 | 注释钉住 8.2.8 基线；D2 可退回保留 `Any` | 同上 |
| 注解位导入可选依赖，在缺包环境误报 | Wave 5 | 仅类型检查期可见，运行期零影响；已登记 CI 不可观测盲区（§7 Wave 5 风险 ①），必要时该 7 处退回 `Any` 并入登记表 | 同上 |
| `wintypes.*` 注解在 POSIX 求值 | Wave 5 | PEP 563 使注解不求值；CI `--pythonplatform Windows` 已钉死 | 同上 |
| 覆盖率门槛波动（`fail_under = 75`，实测 ~92.8%） | 全波 | `cast` 不计入分支，影响可忽略；每波照跑 `--cov` | — |
| 新守卫误报/漏报（行匹配的老毛病） | Wave 6 | 复用既有 AST 骨架而非行匹配（§10 实现要求） | — |

---

## 13. 附录：探针与环境事实清单

探针文件位于 `.qwen/tmp/`（一次性、不进仓库、不导入 `yate`）：
`any_probe.py`、`any_probe2.py`、`any_probe3.py`、`any_probe4.py`、
`any_census.py`（逐行定档）、`any_matrix2.py`（区域×类别）、`any_reason.py`（理由合规度）、
`pyrightconfig.json`（`typeCheckingMode: strict` + `pythonVersion: 3.12` +
`reportImplicitOverride: error`，与 `pyproject.toml` 同参）。

```powershell
.venv\Scripts\python.exe -m pyright --outputjson --project .qwen\tmp .qwen\tmp\any_probe4.py
.venv\Scripts\python.exe .qwen\tmp\any_census.py yate
```

| 项 | 假设 / 待验事实 | 实测结论 | 支撑 |
|---|---|---|---|
| #1 / #13 | `exec()` 命名空间可用 `dict[str, object]`（含下标写回） | ✅ 0 error | R7 |
| #2 | `compose()` 可写 `ComposeResult` | ⚠️ 仅缺 `@override` | R11 |
| #3 | `**kwargs: object` 可透传基类 `__init__` | ❌ **8 error**（`content`/`expand`/`shrink`/`markup`/`name`/`id`/`classes`/`disabled`） | R9 必须"具名"；N3 保留理由 |
| #4 / #10 | 枚举具名参数（含 `*children: Widget`）后 `super().__init__(...)` | ✅ 0 error | R9 |
| #5 | `Future[object]` + `set_result(object)` | ✅ 0 error | R3 |
| #6 | `dict[str, object]` 线格式 + `isinstance` 窄化 | ✅ 0 error | R1 |
| #7 / #14 | 递归 `type Json` 别名（3.12 `type` 语句）+ `json.loads` 单次 `cast` | ✅ 0 error | R6 / R8 |
| #8 | `ModuleType` 能否消掉 `ts` 句柄的 `Any` | ❌ `ModuleType.__getattr__` 即返回 `Any`（只换位不减） | N2 保留理由 |
| #9 | `Callable[..., object]` 回调位 | ✅ 0 error | R2 / R15 |
| v4 | `try/except ImportError: pass` 后类名用在注解位 | ✅ 注解位 0 error；❌ 运行时调用报 `possibly unbound` | R13（7 处） |
| v3 | `lupa` 类名可否用于注解 | ❌ `"LuaObject" is unknown import symbol` + `Type of "eval" is unknown` | N1 保留理由（8 处） |
| v3 | `except ImportError: Name = object` 兜底 | ❌ `Variable not allowed in type expression` + Unknown 风暴 | R13 必须 `pass` 形态 |
| 环境 | tree-sitter 是否"无 stub" | ❌ **有**：包目录含 `py.typed` + `__init__.pyi`，`Language`/`Query`/`Tree`/`Node`/`Parser` 均有定义 | §3.1 失真样本 1 |
| 环境 | Textual `Widget.__init__` 是否有 `**kwargs` | ❌ 无（`Static`/`Vertical`/`ScrollView`/`Tree`/`ListView` 同） | R9 可行性 |
| 环境 | 是否有工具读取 `# noqa:` | ❌ 无 ruff / flake8 / pre-commit 配置文件，pyright 不识别 | §0 缺陷、G2 |
| 环境 | `TypedDict` 全仓用量 | 0 处（`yate`+`tools`+`tests`+`pack` 实测无命中） | §6-B2 属新形状 |
| 环境 | 组件构造点实际传入的 kwargs | 只有 `id=`（8 处命中，`editor_compose.py` / `diff/screen.py`） | R9 低风险 |
| 环境 | 现有 `Any` 守卫 | 仅 `App[Any]`(:1338) / `Screen[Any]`(:1409) 两条特例；共 49 用例 | §2.5、G2 |

---

**批准前不动代码。** 请就 §11 的 D1–D4 给方向，或直接指出需增删的波次 / 类别。
