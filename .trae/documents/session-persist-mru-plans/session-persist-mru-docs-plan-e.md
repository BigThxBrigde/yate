# 子计划 e：双语文档与变更记录 — wave-3（可与 plan-d 并行）

前置：wave-2 全部验收（行为面已定型，文档以 plan-a/b/c/d 的最终行为为准）。
必读 [overview.md](overview.md) 与 `doc-conventions.md` §三（双语同步硬约束）。

## 1. 输入与取证事实

- 双语选项手册：`yate/docs/yaterc.en.md` / `yate/docs/yaterc.zh.md`
  （选项表按 `OPTION_SPECS` 的 rc-visible 名维护）；
- 用户手册：`yate/resources/manual.en.md` / `yate/resources/manual.zh.md`
  （命令表、Ctrl+P 说明所在）；
- 变更记录：仓库根 `CHANGELOG.md` / `CHANGELOG.zh.md`；
- rc 示例：`yaterc.example`（224 行，选项样例清单）；
- 文档测试：`tests/test_mdlint.py`（Markdown lint）与 `tests/test_manual.py`
  （manual 双语一致性，具体断言以该文件现状为准 —— 执行时先读再改）；
- 本计划为纯文档修改，按 `misc-rules.md` §三豁免测试与门禁（但 mdlint/manual
  用例仍须跑，它们是文档自身的回归面）。

## 2. 独占文件清单（wave-3 与 plan-d 不重叠）

| 文件 | 操作 |
|---|---|
| `yate/docs/yaterc.en.md` | 修改（选项表加 2 行） |
| `yate/docs/yaterc.zh.md` | 同步修改 |
| `yate/resources/manual.en.md` | 修改（命令 + Ctrl+P 说明） |
| `yate/resources/manual.zh.md` | 同步修改 |
| `CHANGELOG.md` / `CHANGELOG.zh.md` | 修改（各 1 条目） |
| `yaterc.example` | 修改（2 行样例，可选，低风险） |

## 3. 具体修改（内容契约，双语一一对应）

1. `yaterc.{en,zh}.md` 选项表追加（与 `OPTION_SPECS` 拼写逐字一致）：
   - `session_persist`：bool，默认 `True`；说明「同时控制退出自动保存与启动
     自动恢复；关闭后显式 :mksession / :loadsession 仍可用」；
   - `mru_size`：int 0..500，默认 `100`；说明「0 禁用最近文件记录与 Ctrl+P
     最近分组」。
2. `manual.{en,zh}.md`：
   - 命令表追加 `:mksession [NAME]` / `:loadsession [NAME]` / `:listsession` /
     `:delsession NAME` / `:recent`（各配一句行为描述：缺失/损坏会话给出提示
     且保持当前会话不变；`:recent` 打开最近文件面板）；
   - Ctrl+P 段落补一句：空查询顶部显示 Recent files 分组（最多
     `min(mru_size, 10)` 条），非空查询模糊分数优先、同分按最近使用排序；
   - 新增一小节「会话持久化」：默认槽 `sessions/default.json` 退出保存 /
     启动恢复；命令行显式 path、hex/diff/file-manager 模式优先于自动恢复；
     快照只存路径与视图状态，不含未保存内容。
3. `CHANGELOG.md` / `CHANGELOG.zh.md`：Unreleased/最新小节追加一条 ENH 条目
   （会话持久化 + 最近文件 + 新选项 + 新命令），双语同义。
4. `yaterc.example`：注释样例区追加 `session_persist = True` / `mru_size = 100`
   两行（带英文注释，随包模板注释纪律适用 misc-rules §四）。

## 4. 验证方案

- `.venv\Scripts\python.exe -m pytest tests/test_mdlint.py tests/test_manual.py -q`
  （退出码 0；`test_manual.py` 若含双语行数/小节对齐断言，双语同步修改天然满足）；
- 人工核对：`.en.md` 与 `.zh.md` 对应小节逐条对齐（名称、默认值、域全部一致）；
- 按 `misc-rules.md` §三：纯文档变更豁免 pyright/pytest 全量门禁，收尾汇报注明。

## 5. 输出

AC13 全部落地：选项表双语、manual 命令与 Ctrl+P 说明双语、CHANGELOG 双语、
rc 样例。

## 6. 风险与回滚

- 风险：manual 双语小节错位触发 `test_manual.py` 断言 → 同步修改 + 跑用例；
  行数对齐类断言以实测为准调整措辞而非删内容。
- 回滚：还原 7 个文档文件即回原状，无行为影响。
