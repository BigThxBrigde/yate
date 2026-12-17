# plan-f：m7 `tests/test_lsp.py` 按域拆分（wave-2）

- 发现来源：IL3XKW m7（3447 行实测，第二名 `test_architecture.py` 的 1.4 倍）
- 波次：wave-2（与 plan-d ∥ plan-e 并行）
- 性质：纯测试重组，零产品代码、零行为变化

## 一、目标与非目标

目标：
1. `tests/test_lsp.py`（实测 3447 行、91 个用例、12 个 section 注释）按既有 section 域拆为 3 个测试文件 + 1 个共享 harness 模块；
2. 拆分后单文件 ≤1500 行，失败定位与并行执行粒度改善（issue 动机）。

非目标：
- 不改任何用例逻辑、断言与 fixture 语义（纯移动）；
- 不拆 `tests/test_lsp_hover.py` / `test_lsp_navigation.py` / `test_completion_popup.py`——实测补全/hover/navigation/quickfix 域**已在独立文件**（issue 建议清单按假想域列举，实际 `test_lsp.py` 覆盖的是 framing/manager 生命周期/document sync/teardown 面）；
- 不动 `tests/conftest.py`。

## 二、现状取证（实测 section 面）

`tests/test_lsp.py` 12 个 section（按文件内顺序）：`framing`、`loopback fake server`、`fake client`、`manager core`、`python extension discovery`、`best-effort notifications are logged`、`sync kind / capabilities`、`incremental didChange (sync kind 2)`、`path gate / URI retarget / single didOpen (plan-b)`、`retarget equivalence (plan-e)`、`wire-level frame capture`、`teardown spawn gates`。辅助类 5 个：`FakeReader`、`FakeProc`、`ServerHarness`、`FakeClient`、`ManagerSession`。

## 三、拆分设计

| 新文件 | 迁入 section | 预估规模 |
|---|---|---|
| `tests/lsp_harness.py`（非 test_ 前缀，不被 collect） | `FakeReader` / `FakeProc` / `ServerHarness` / `FakeClient` / `ManagerSession` 及 loopback fake server 的构造辅助 | ~450 行 |
| `tests/test_lsp_framing.py` | framing、wire-level frame capture、fake client 用例 | ~700 行 |
| `tests/test_lsp_manager_lifecycle.py` | manager core、python extension discovery、best-effort notifications、teardown spawn gates | ~1300 行 |
| `tests/test_lsp_document_sync.py` | sync kind / capabilities、incremental didChange、path gate / URI retarget / single didOpen、retarget equivalence | ~1200 行 |

规则：
1. 移动以 `git mv` 语义保持 blame 可追（先建文件、整段剪切，`git log --follow` 兜底）；
2. 每个新文件头部：`from __future__ import annotations`、模块 docstring（注明"split from tests/test_lsp.py, audit IL3XKW m7"与所辖域）、导入 `from lsp_harness import ServerHarness, ...`（tests 目录内平铺导入沿既有惯例，如 `tests/test_quickfix_providers.py:34 from test_lsp_navigation_flows import ...`）；
3. 原 `tests/test_lsp.py` 删除；
4. 域间共享的常量（如 `_SEVERITY_LABELS` 类）随首个使用文件走或入 harness，禁止跨 test 文件私有名互引新增；
5. 引用面核查（执行者步骤）：`grep -rn "test_lsp\.py" tests/ tools/ pyproject.toml` ——历史文档命中不处理，代码/配置命中同步改（实测 tools 与 pyproject 无按名引用，预期为空）。

## 四、新增测试

无需新增行为用例（纯移动）；补 1 条组织性守卫进 `tests/test_flows_infra.py`？——否，避免与 plan-e 同文件冲突。改为在**验收命令**中以计数断言替代：

```powershell
.venv\Scripts\python.exe -m pytest tests/test_lsp_framing.py tests/test_lsp_manager_lifecycle.py tests/test_lsp_document_sync.py --collect-only -q
```

拆分前对 `tests/test_lsp.py` 跑同命令，两份输出用例名集合必须**逐条相等**（91 个函数名、参数化 id 全一致；用 `.venv\Scripts\python.exe -c` 读两份 collect 清单做 set diff，脚本用完即删）。

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -m pytest tests/test_lsp_framing.py tests/test_lsp_manager_lifecycle.py tests/test_lsp_document_sync.py -q
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
```

判定：全退出码 0；collect 集合 diff 为空；无文件超 1500 行。

## 六、风险与回滚

- 风险：section 间隐性顺序依赖（模块级状态、fixture 作用域）——移动后单文件内顺序保持原相对序；`-n auto` 与 `-n 1` 双口径跑（§4.7 纪律）暴露并行序问题；
- 回滚：`git revert <plan-f commit>`（4 文件 + 1 删除单提交）。
