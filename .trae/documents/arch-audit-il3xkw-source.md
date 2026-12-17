# Issue IL3XKW — ENH: yate 全仓库架构审核（原文转录）

- 来源: https://gitee.com/jermaine/yate/issues/IL3XKW
- 状态: 待办的；创建: 2026-12-18 06:42；提交人: Jermaine007
- 基线: master `23290414`（!165 file-watch 已合入）

**方法**：两个并行取证面（组装层与守卫面 / 服务层与耦合面）+ 规则文档三方核对。
**总评**：分层纪律本身执行到位（零向上连线、UI-free 面零违规、选项单表已兑现），
真正的债务集中在**治理层**——豁免与登记机制只进不出、守卫体系在复制自身、
L3 组装层在机械膨胀。以下 6 MAJOR + 10 MINOR。

## MAJOR

### M1. `Editor` 组装层已演化为 20 个 Flows 的机械注册表，豁免掩盖的是结构性问题

**现状**：`editor.py` 1060 行（豁免在案），47 条类属性注解、其中 20 个 Flows 属性
（`editor.py:141-166`）；8 个 `_build_*` 工厂全部在 `editor_compose.py`（该文件 569 行），
`_build_pane_stack` 约 215 行串行构造 11 个对象（`editor_compose.py:306-521`）；
注入参数悬殊：`macro_flows` 3 个 vs `overlay_flows` 20 个（`overlay_flows.py:46-68`）；
`editor.py:202-230` 有 28 行 "Assembly order:" 流水注释。

**问题**：每个新功能 wave 都重复"类属性注解 + import + 工厂调用 + 顺序注释"四步仪式，
规则 §三.8 用 6 条清单把仪式固化成规范——这是把重复合法化而非消除重复。
`editor.py` 的增长是线性外推的（session-persist +98 行、file-watch +5 行），
豁免登记不能阻止下次越线；20 参数的 `OverlayFlows` 已是上帝构造函数。

**建议**：

1. Flows 注册改声明式数据表（构造器 + 注入键位表），`Editor.__init__` 遍历表组装，
   替代逐个手写工厂；注入参数按主题收敛为 frozen dataclass（传具体对象，不违 R2）；
2. `_build_pane_stack` 按"模型 / 面板 / 流程"拆为三个子工厂；
3. 对 `editor.py` 恢复硬约束：下次越线必须拆分而非续豁免。

### M2. 键位漂移守卫 7 连复制，385 行同构守卫代码未收敛

**现状**：`tests/test_architecture.py`（2416 行、51 守卫）中 7 条
`*_keys_are_shared_and_identical`（`:1807/1845/1922/1980/2035/2074/2171`）为同一 AST 骨架的
复制粘贴——parse vsc/vim → 找 `build_bindings` → 断言共享常量 + 禁字面量 → 运行时 lookup
断言，仅常量表与期望 action 三处差异，合计约 385 行。

**问题**：这是"每加一个功能键复制一条守卫"的反模式——守卫本身成了需要守卫的重复代码。
按历史节奏（约每两周一个功能键），第 8 份拷贝已在路上。helper 抽象缺位使负向演练成本
也随份放大。

**建议**：抽参数化 helper（入参：共享常量名集合、禁字面量集合、期望 action 映射、
可选 chord 断言），7 条守卫各缩为数据驱动的 5-10 行；`test_architecture.py` 预计净减 300+ 行。

### M3. `UI_FROZEN_FILES`"冻结"机制已退化为耦合登记簿：15/20 flows（75%）import editor_components

**现状**：`UI_FROZEN_FILES` 15 键（`tests/test_architecture.py:203-297`）；flows/ 20 个流程
模块中 15 个 import `editor_components`；R11 条目（`architecture-boundaries.md:153-196`）的
"先登记后 import"记录逐 wave 追加，无一例反向解冻。

**问题**："冻结"的语义是阻止扩散，实际效果是把每次新耦合合法化——名单从 2026-10 的 5 个
涨到 15 个，L3/L2 边界事实上已名存实亡：大半 flows 层就是 UI 层。耦合增长被制度性豁免，
而非被偿还。

**建议**：

1. R11 登记语义从"冻结存量"改为"限期偿还"：每个新键登记时必须写明偿还路径
   （如 widget 直引改回调注入）；
2. 优先解最贵的 3 个：`document_flows`（14 参数 + import panes/explorer/commandline）、
   `session_flows`、`lsp_navigation_flows`——三者同属 pane 树操作形态，可注入一个 L2 侧
   `PaneOps` 门面对象替代直接 import；
3. 已解耦的模块及时出名单（参照 `git_flows` / `file_watch_flows` 不 import 的先例）。

### M4. 体量豁免名单 8/8 全登记且豁免后继续增长，800 行阈值已失去治理力

**现状**：`SIZE_EXEMPT_FILES` 8 条全部豁免，无一在豁免后停止增长——`vim.py` 8 次复测从
1184→1771；`editor.py` 从 807→1060；`editor_lsp/manager.py` 从 875→1275；`buffer.py` 从
820→1565（规则 §三.7 各复测流水在案）。

**问题**：阈值的设计意图是"超线触发处置评审"，实际演化为"超线触发豁免登记"；
"单一职责"判定标准（"围绕同一状态"）过宽，内聚 ≠ 不可拆——`manager.py` 的
hover/navigation/chooser 请求编排、`editor.py` 的 20 个 Flows 接线都是清晰的拆分缝。

**建议**：

1. 豁免引入"增量预算"：豁免文件单次修改净增 >50 行须先附拆分评估，否则拒绝续豁免；
2. 对增长最快的 `manager.py` 与 `editor.py` 启动行为保持型拆分设计（只拆域、不动行为）；
3. 阈值分层：L0/L1 700 行、L2/L3 900 行，避免一刀切催生常态化豁免。

### M5. 守卫面与规则文本的"三方同步"是冗余数据而非单一事实源，且已发生漂移

**现状**：`SIZE_EXEMPT_LINE_COUNTS`（`tests/test_architecture.py:459-468`）、规则 §三.7 行数表
（`architecture-boundaries.md:467-476`）与 `splitlines()` 实测三方比对，任何行数变化须三处回填
（file-watch wave 即如此）；且漂移已发生：规则文本写 ANY_REGISTRY"初始 10 键"
（`architecture-boundaries.md:683`），实际现存 7 键（`test_architecture.py:2293-2315`）。

**问题**：用守卫对齐两份手工维护的冗余数据，成本高于消除冗余本身；规则文本中"实测 N 处 /
N 键"类快照数字随每次改动过期，读者无从分辨哪条最新。

**建议**：① 行数以 `SIZE_EXEMPT_LINE_COUNTS` 为唯一事实源，规则 §三.7 删行数列、只留名单与
豁免理由；② 规则文本中的数字型断言一律改为"以 `tests/test_architecture.py` 登记表为准"的引用；
③ `test_editor_size_exemption_is_registered` 的集合长度断言改为与 §三.7 名单互查而非硬编码 8。

### M6. `architecture-boundaries.md` 903 行已从"规范"演变为"编年史"，且是每次会话的强制加载项

**现状**：903 行中 R11 登记约占 44 行、§三.7 豁免流水约占 160 行
（`architecture-boundaries.md:354-578`，含 12+ 个"已出名单"的历史文件）、§六 51 用例对照约
60 行；每条 R 条款内嵌多轮评审日期与 commit 号；总纲规则加载器要求每次任务读全文。

**问题**：规则文档的读者是"下一个会话"，内容大半却是"过去每次改动的取证记录"。
强制加载成本随时间线性增长，边际信息密度持续下降；append-only 使新旧数字并存，
靠读者自行判断时效——这本身就是 M5 漂移的温床。

**建议**：① 拆分：正文只保留 R1-R15 条款 + 当前名单 + 守卫索引（目标 <400 行），
历史登记迁往 `documents/arch-boundary-ledger.md`（可查证，不强制加载）；② 每条登记在 ledger
带"何时可删"条款（如"文件拆分出名单即删"），建立退出机制；③ `.trae/documents/` 656 个
markdown（约 7MB）同理建立归档约定：合并满 90 天的计划目录迁入 `documents/archive/`，
"既有计划即模板"的指引只指向活跃集。

## MINOR

### m1. `OPTION_SPECS` 单一源残留表外逻辑

filetype 别名双硬编码（`config.py:475` vs `commands.py:230` `_FILETYPE_KEYS`）；
`large_file` 游离表外（`config.py:657-661`）；`invalid_message`/`invalid_message_fmt`
双份同义文本（`config.py:432-434` 等）；`:set theme` 候选绕过 `spec.domain`
（`commands.py:278`，domain=None）。建议：aliases 进 spec、large_file 收表、双文本二选一、
theme 候选加 provider 钩子。

### m2. L3 flows 层缺共享异步基础设施

同形 debounce 手写 ≥5 处（`editor_lsp/manager.py:574-583`、`flows/hover_flows.py:104-109`、
`flows/prompt_flows.py:81`、`flows/completion_flows.py:149`、
`editor_components/highlighting.py:4-6`）；"Bound `App.run_worker`" 注释逐字复制 6 处；
staleness token worker 模式重复约 13 处。建议：在 `flows/__init__.py`（现 56 行纯别名）落
`debounced()` 与 stale-guarded worker helper（注入 loop/spawn，保持分层），逐个迁移收敛。

### m3. `editor_lsp/sync.py` 与 `flows/lsp_sync.py` 命名撞车

前者是 L0 线上协议编排（`sync.py:1-16`），后者是 L3 UI 派发（`lsp_sync.py:1-9`），
"sync"语义过载。建议：L0 侧更名 `document_sync.py` 并同步导入面。

### m4. `_WelcomeRow` 私有别名跨模块泄露

`view.py:36` 引用 welcome 私有名，`welcome.py:22-25` 被迫把它写进 `__all__`。
建议：去下划线改 `WelcomeRow`（L2 包内共享），或类型移至 view 侧定义。

### m5. 3 处绕过 theme 门面直引深层模块

`terminal.py:47`、`manual.py:60`、`file_manager/model.py:23` 直引 `theme.themes`。
建议：统一走 `editor_components.theme` 门面（门面再导出豁免已在案）。

### m6. yxp 安装双 CLI 入口

`cli.py:322-345`（`--install-extension`）与 `tools/yxp/cli.py` 功能面重叠。
建议：docstring 注明分工边界，或后者 parser 收敛为前者的超集，消除语义漂移空间。

### m7. `test_lsp.py` 3448 行单文件

为第二名（`test_architecture.py` 2416）的 1.4 倍。建议按域拆分（生命周期 / 同步 / 补全 /
hover / navigation / quickfix），利于并行执行与失败定位。

### m8. 组装顺序注释沦为流水账

`editor.py:202-230` 的 28 行注释逐 wave 追加，各工厂内另有 3+ 处分散顺序注释。
建议：注释只保留"为什么顺序有约束"的依赖说明，删除逐对象叙述（顺序本身由调用序列表达）。

### m9. `session.py` 761 行双职责并存

EditorSession 既是文档模型属主又是窗格树模型属主。低优先级观察项：若 M1 拆分 `editor.py`
时顺势评估 DocSession / PaneTree 分域，暂不单独立项。

### m10. master 上两个 prunable worktree 未清理（机器本地）

`git worktree list` 显示 `yate-file-watcher`、`yate-smoke-worker-teardown` prunable。
建议执行 `git worktree prune`（本地卫生，非仓库 issue）。

## 正面确认（保持项）

- `UPWARD_EDGES_FROZEN` 空集、L0 零向上连线是实打实的架构成就；
- `OPTION_SPECS` 23→18→`SET_APPLY` 18 派生链已兑现且有守卫 + 运行时兜底钉住；
- `editor_components` 非基础设施横向耦合仅 13 对，theme/scrollbars/icons 的 shared-kernel 引用健康；
- `ANY_REGISTRY` 反向死条目守卫（#51）是登记表治理的正确方向，值得推广到其余三张登记表；
- `pack/` 与 `yate/` 无逻辑重复，`tools/` 侧均为驱动而非复制。

**优先级建议**：M2（守卫收敛，纯测试改动、零行为风险）与 m1/m3/m4/m5（小步清理）可先行；
M1/M4 联动（拆分设计）；M3/M5/M6 属治理机制修订，宜各立小任务分批偿还。如需修复，按规则以
master 为 parent 新建 worktree/分支走闭环流程。
