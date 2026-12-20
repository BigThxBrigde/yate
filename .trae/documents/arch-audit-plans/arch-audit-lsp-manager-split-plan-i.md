# plan-i：M4 `editor_lsp/manager.py` 行为保持型拆分（请求编排迁出）（wave-4）

- 发现来源：IL3XKW M4（建议 2；建议 1 增量预算条款与 M1.3 硬约束已由 plan-d 入规则文本；建议 3 阈值分层**否决**，实测依据 overview §四.4）
- 波次：wave-4（与 plan-h 并行；文件面互不重叠——h 限 flows/editor_compose/test_architecture，i 限 editor_lsp 与 lsp 测试面）
- 性质：L0 包内行为保持拆分（只拆域、不动行为、不动公共 API）

## 一、目标与非目标

目标：
1. 把 `LspManager` 的 **textDocument 请求编排**（实测大方法：`request_completion` 80 行 `:632-711`、`request_hover` 52 行 `:712-763`、`request_code_actions` 52 行 `:964-1015`、`request_document_symbols` 35 行 `:894-928`、`request_rename` 35 行 `:929-963`，合计 ~254 行 + 其私有小辅助）迁出为 `yate/editor_lsp/requests.py` 模块函数；
2. `manager.py` 1275 → **≤1030 行**（仍豁免，钉值回填 `SIZE_EXEMPT_LINE_COUNTS`），增长斜率减半——直接回应 issue "8 次复测 875→1275"；
3. 拆分沿本包既有先例：`document_sync.py`（原 sync.py，plan-c 更名）的 `dispatch_change(client, table, ...)` 纯函数形态——**client/状态以参数注入，不破坏 `_clients` / `_open` 封装**（当初拒绝拆分的理由被该先例化解）。

非目标：
- 不拆 `ensure_client` / `_start_client` / `shutdown_all` / 诊断存储（生命周期与状态编排是本文件单一职责本体）；
- 不改 `LspManager` 公共方法名与签名（flows/L2 消费者零改动——`hover_flows`、`completion_flows`、`lsp_navigation_flows`、`lsp_sync` 均调 `manager.request_*`）；
- 不动 `editor_lsp/__init__.py`（包根轻量守卫 `test_editor_lsp_package_root_is_light` 的"重量级实现不进包根"约束保持——requests.py 同样不进包根）。

## 二、改动设计

### 2.1 新文件 `yate/editor_lsp/requests.py`（~300 行）

模块 docstring：request orchestration split out of manager (IL3XKW M4)，同 `document_sync` 先例；stdlib-only + 包内向下 import（client/parsing/protocol/diff），无 Textual、无 editor_components（L0 叶包纪律）。

函数形态（签名执行时按 manager 现体逐参展开，原则：**入参 = client + 该请求需要的显式状态，出参 = 现返回类型原样**）：

```python
def request_completion(client: LspClient, uri: str, params: dict[str, object], ...) -> list[Completion]: ...
def request_hover(client: LspClient, uri: str, row: int, col: int, ...) -> str | None: ...
def request_document_symbols(client: LspClient, uri: str, ...) -> list[SymbolEntry]: ...
def request_rename(client: LspClient, uri: str, row: int, col: int, ...) -> WorkspaceEdit | None: ...
def request_code_actions(client: LspClient, uri: str, region: ..., ...) -> list[CodeAction]: ...
```

（返回类型以现实现为准；`_unwrap_completion` 等悬挂辅助随迁。任何"无就绪 client"早退分支保持在 manager 委托内，函数只处理有 client 的路径——错误/空值语义与现状逐分支对照。）

### 2.2 `manager.py` 委托改写

每个公共 `request_*` 收缩为卫语句 + 委托（示例）：

```python
def request_hover(self, doc: Document, row: int, col: int) -> str | None:
    """Ask the owning server for hover markup at *(row, col)*."""
    client = self._ready_client_for(doc.path)
    if client is None:
        return None
    return requests.request_hover(client, uri_for(doc), row, col, ...)
```

- import：`from yate.editor_lsp import navigation, parsing, protocol, requests`（`:35` 行内追加 `requests`，**原行数替换**，配合方法体收缩实现净减）；
- 行为保持红线：`_shutting_down` 门控（fix-smoke-worker-teardown 波产物）、per-uri 锁、double-insurance 脏区间门等**全部留在 manager**，requests 函数不感知。

### 2.3 登记与规则同步

- `SIZE_EXEMPT_LINE_COUNTS["editor_lsp/manager.py"]` = 拆分后实测（plan-d 后唯一事实源）；
- 规则 §三.7 该条豁免**理由句**改写："请求编排已迁 `requests.py`（arch-audit plan-i），余为 server 生命周期与状态编排单一职责"（无数字，符合 plan-d 新口径）；
- ledger §3 追加一行偿还记录："manager.py 1275→实测 N（plan-i 拆分），增量预算条款生效"。

## 三、新增测试（`tests/test_lsp_requests.py`，新文件）

| 用例 | 前置/操作 | 断言 |
|---|---|---|
| `test_requests_module_stays_l0_pure` | AST 扫 `yate/editor_lsp/requests.py` | 无 `textual` / `editor_components` / `yate.editor*` import；所有公开函数首参为 `LspClient` |
| `test_request_hover_maps_null_result_to_none` | fake client（`textDocument/hover` 返回 `{"result": None}`） | 返回 `None`，不抛 |
| `test_request_hover_flattens_marked_string` | fake client 返回 MarkedString 数组 | 返回值与迁移前 `request_hover` 对同一 fixture 的输出逐字相等（迁移时先跑原实现录基线，写入用例常量） |
| `test_request_completion_unwraps_insert_text_edits` | fake client 返回带 `textEdit` 的 item | `Completion.insert` 取 edit.new_text（`_unwrap_completion` 多行签名形态行为保持，any-elimination M1 产物） |
| `test_manager_delegates_keep_public_api` | `inspect` 枚举 `LspManager` | 五个 `request_*` 仍存在、签名不变；用 fake client 注入 manager 后走委托路径结果与直接调 requests 函数一致 |
| `test_manager_no_ready_client_short_circuits` | manager 无该 path 的 client；act `request_completion` | 返回空列表且 fake 未收到任何 RPC（早退门留在 manager 的证据） |

行为保持回归（不得改断言）：`tests/test_lsp_framing.py`、`tests/test_lsp_manager_lifecycle.py`、`tests/test_lsp_document_sync.py`（plan-f 拆分后）、`tests/test_lsp_hover.py`、`tests/test_lsp_navigation.py`、`tests/test_completion_popup.py`、`tests/test_app_lsp.py`、`tests/test_lsp_real_server.py`。

## 四、触发的架构条款

- 层秩：`requests.py` 纯 L0（`_LAYER_RANKS` 未列前缀默认落 L0，与包一致）——`test_no_unregistered_upward_imports` 绿；
- §三.5：不进包根 re-export（守卫 `test_editor_lsp_package_root_is_light` 绿）；
- R2/R6/R8：函数 + 具体对象参数，零协议零 Any；
- 命名：`requests.py` 无禁用后缀；函数名沿用 `request_*` 动词。

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -m pytest tests/test_lsp_requests.py tests/test_lsp_manager_lifecycle.py tests/test_lsp_document_sync.py tests/test_lsp_framing.py -q -n 1
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
python -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -c "import pathlib; print(len(pathlib.Path('yate/editor_lsp/manager.py').read_text(encoding='utf-8').splitlines()))"
```

判定：全退出码 0；末条 ≤ 1030 且等于回填后的 `SIZE_EXEMPT_LINE_COUNTS` 值；`grep -n "def request_" yate/editor_lsp/manager.py` 五条均为 ≤6 行委托体。

## 六、风险与回滚

- 风险 1：请求编排隐含读取 manager 私有状态（如 `_last_sync` 序列号、capabilities 缓存）→ 逐参显式化注入；若某状态无法以参数干净传递（需要回调轮询），该分支保留在 manager 内并如实缩减迁出行数（目标 ≤1030 为验收线，允许 ±30 实测浮动并回填文档）；
- 风险 2：LSP 时序敏感（incremental didChange 与 request 竞态）→ 迁移只动代码位置不动 `await` 序；`-n 1` 复核（§4.7）；
- 风险 3：与 plan-h 同波并行时 `tests/test_lsp_navigation*.py` 双改冲突——h 不改这些文件（其注入改动在 flows 侧），复核确认独占清单无交集后再下发；
- 回滚：`git revert <plan-i commit>`（requests.py 新文件随 revert 删除；钉值复原）。
