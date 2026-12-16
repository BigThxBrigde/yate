# `feature/ref-any-elimination` 合并前 pr-review（2026-12-15）

> **性质**：评审事实记录（`.trae/rules/doc-conventions.md` §2.1）。
> **方案**：[any-elimination-plan.md](../documents/any-elimination-plan.md)（互链）
> **执行事实**：[2026-12-15-any-elimination.md](2026-12-15-any-elimination.md)（互链）
> **范围**：`feature/ref-any-elimination` vs `master` merge-base `bd6d256c`；
> 评审时点 HEAD `063ba041`（types-lupa 后记 `8cdd6bbf` 在评审结论之后按用户追加指令
> 落地，落地后门禁复跑全绿，见执行记录 §5，未改变本结论）。
> **方式**：`pr-review` review 模式（六维度 + 架构边界 + 硬门禁亲跑），主代理逐条回读复核。

## 结论

Overall: **APPROVE**（AI pre-review，合并决策归人）

- 0 BLOCKER / 0 MAJOR / **3 MINOR**
- 硬门禁实测：pyright `0 errors`；全量 pytest 全绿；架构测试全绿

## MINOR（2026-12-16 用户指令全部修复）

| # | 位置 | 问题 | 处置 |
|---|---|---|---|
| M1 | `yate/editor_lsp/manager.py` | 悬挂式（多行）函数签名，可读性欠佳 | ✅ 已修 `771ab1fd`：改为同文件 `_parse_diagnostics` 的规范多行签名；行数 1258→1259，规则表与 `SIZE_EXEMPT_LINE_COUNTS` 两处同步 |
| M2 | `yate/editor_lsp/parsing.py` | 字符串式 cast | ✅ 已修 `03d4f432`：`_range_from` 四处 `cast("int \| str", …)` 改为类型表达式 `cast(int \| str, …)`，与同文件其他 cast 一致 |
| M3 | `yate/editor_lsp/protocol.py` `read_message`（评审记为 manager.py，实际在 protocol.py） | reader 参数为测试注入缝，注入面偏宽 | ✅ 已修 `42460986`：签名由 `reader: object` + 内部 cast 收窄为具体 `asyncio.StreamReader`；client 读取循环加 None 卫语句；测试桩 `FakeReader` 继承 `StreamReader` 并标 `@override`，不新增 Protocol（R2）、符合 R8 |

### MINOR 修复实测（2026-12-16，主代理亲跑）

全量门禁全绿：pyright `0 errors`；`pytest tests/ -q -n auto` exit 0；架构 `51 passed`；
`pytest tests/ --cov=yate --cov-branch -n auto` → `4387 passed / 10 skipped`、
覆盖率 `92.68%`；冒烟 `129/129` 场景、`1579/1579` checks、exit 0；
`tools.changelog check` exit 0。每笔修复后均跑 LSP 受影响面用例（M3 另含
`test_lsp.py` / `test_lsp_real_server.py` / `test_lsp_worker_teardown.py`），全绿。

> M3 偏离记录：评审仅指出"注入面偏宽"未指定目标类型。收窄为具体 `StreamReader`
> 需同步两处调用面——client 读取循环（加 None 卫语句）与测试注入桩（改继承 +
> `@override`）。选此路线而非新增 Protocol，因 R2 冻结 Protocol 白名单、R8 要求
> 跨层传具体对象；改后运行时行为不变（测试桩仍是同一两方法语义），pyright strict 零诊断。
