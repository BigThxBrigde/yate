# 全维度评审确认项修复方案 · 总纲

> 主计划：[`../multi-dim-review-2026-12-11-fixes-plan.md`](../multi-dim-review-2026-12-11-fixes-plan.md)
> 来源：2026-12-11 全仓多维度评审（基线门禁全绿）。
> 工作树：`feature/fix-multi-dim-review`（基于 `master` `0754764c`）。
> 本目录是 `.trae/documents/multi-dim-review-2026-12-11-fixes-plans/`；所有引用按
> `doc-conventions.md` §五 使用相对路径。

## 一、目标 / 非目标

同主计划 §一：修复 2 MAJOR + 8 MINOR（其中 2 项为文档），记录 1 条 demoted 反证；
不重开评审、不改架构条款、不动 `CHANGELOG*.md`。

## 二、子计划索引

| 子计划 | 波次 | 覆盖 finding | 层级 | 独占文件数（产品 / 测试） |
|---|---|---|---|---|
| [`multi-dim-review-fixes-plan-a.md`](multi-dim-review-fixes-plan-a.md) | wave-1 | 1 + 4 + 5 + 6 + 7 + 8 | L3 命令 + L0 字体 + 工具/打包 | 6 / 1（新增） |
| [`multi-dim-review-fixes-plan-b.md`](multi-dim-review-fixes-plan-b.md) | wave-2 | 2 | L3 flow + L2 组件 | 2 / 2 |
| [`multi-dim-review-fixes-plan-c.md`](multi-dim-review-fixes-plan-c.md) | wave-3 | 3 | L2 组件 + 测试 | 1 / 1 |
| [`multi-dim-review-fixes-plan-d.md`](multi-dim-review-fixes-plan-d.md) | wave-4 | 9 + 10 | 纯文档（`.trae/reviews/`） | 0 / 0 |

每个子计划自包含：输入、独占文件清单、具体修改（定位到 `文件:行号`）、详细测试用例
与验证方案、可执行验收命令、风险与回滚。

## 三、执行波次表（调度唯一依据）

| 波次 | 标记 | 子计划 | 并行性 | 前置条件 | 执行者验收命令（定点） | 波次收口 |
|---|---|---|---|---|---|---|
| 1 | wave-1 | plan_a | 与 wave-2 / wave-3 的**产品文件**互不重叠 | 无 | 见 plan-a §5（含 `tests/test_session_commands.py`、`tests/test_architecture.py::test_size_exemption_line_counts_match_rule`） | 主代理同步 `commands.py` 行数后跑全量六门禁 |
| 2 | wave-2 | plan_b | 与 wave-1 / wave-3 文件互不重叠 | 无（可与 wave-1 / wave-3 并行下发） | 见 plan-b §6（`tests/test_git_file_manager.py`、`tests/test_app_file_manager.py`） | 主代理跑全量六门禁（行数预期不变） |
| 3 | wave-3 | plan_c | 与 wave-1 / wave-2 文件互不重叠 | 无（可与 wave-1 / wave-2 并行下发） | 见 plan-c §6（`tests/test_session_persistence.py`） | 主代理同步 `view.py` 行数后跑全量六门禁 |
| 4 | wave-4 | plan_d | 纯文档，独立于前三波 | 建议前三波全部验收通过后执行 | 见 plan-d §5（`git diff --check` + 相对路径 / 脱敏文本复核） | 主代理跑**最终合并全量六门禁** |

**波次纪律**：

- 波次编号 a→b→c→d 固定，批准后在施工中不得临时重排；确需调整须回填主计划 §九 并给出实测依据。
- 同一波次内文件互不重叠；wave-1 / wave-2 / wave-3 的执行者文件清单互不相交，
  调度方可按 `subagent-workflow.md` 以 2~3 个一批并行下发。
- **协调例外（必须遵守）**：`tests/test_architecture.py` 与
  `.trae/rules/architecture-boundaries.md` 是两个产品波次共用的协调文件，**由主代理独占**，
  不分配给任何执行者（见 §四.3）。因此 wave-1 与 wave-3 的"可并行"指的是执行者产品/测试文件层面；
  主代理在各自波次收口时应用对应的行数同步补丁。
- 所有波次的全量六门禁（pyright / pytest / 架构 / 覆盖率 / 冒烟 / changelog）
  **只由主代理运行**，执行者只跑本波次的定点验收命令。

## 四、依赖关系图（Mermaid）

### 4.1 波次与协调流程

```mermaid
flowchart TD
    START["基线：六门禁全绿<br/>pyright 0 / pytest 0 / arch 49 / cov 92.69% / smoke 129·1579 / changelog 0"]
    W1["wave-1 · plan_a<br/>finding 1+4+5+6+7+8<br/>commands.py + 5 style files + 1 new test"]
    W2["wave-2 · plan_b<br/>finding 2<br/>flow guard + screen guard + tests"]
    W3["wave-3 · plan_c<br/>finding 3<br/>view.py constant + sleep->wait_until"]
    W4["wave-4 · plan_d<br/>finding 9+10<br/>2 review docs only"]
    SYNC1["主代理同步<br/>commands.py 869->870<br/>SIZE_EXEMPT_LINE_COUNTS + §三.7 表"]
    SYNC3["主代理同步<br/>view.py 968->971<br/>SIZE_EXEMPT_LINE_COUNTS + §三.7 表"]
    GATE1["主代理：全量六门禁"]
    GATE2["主代理：全量六门禁"]
    GATE3["主代理：全量六门禁"]
    FINAL["主代理：最终合并全量六门禁"]

    START --> W1 & W2 & W3
    W1 --> SYNC1 --> GATE1
    W2 --> GATE2
    W3 --> SYNC3 --> GATE3
    GATE1 --> FINAL
    GATE2 --> FINAL
    GATE3 --> FINAL
    GATE1 --> W4
    GATE2 --> W4
    GATE3 --> W4
    W4 --> FINAL
```

### 4.2 wave-2 跨层调用链（finding 2 的 stale-screen 路径）

```mermaid
sequenceDiagram
    participant Poll as git_flows (L3 poll)
    participant FM as FileManagerFlows (L3)
    participant Screen as FileManagerScreen (L2)
    participant DOM as Textual DOM
    Poll->>FM: refresh_git_colors() via injected callback
    FM->>Screen: is_attached ? (was is_mounted)
    alt screen popped (detached)
        Screen-->>FM: False (is_mounted would still be True)
        FM-->>Poll: no-op, no DOM query
    else attached
        FM->>Screen: refresh_git_colors()
        Screen->>Screen: is_attached guard (was is_mounted)
        Screen->>DOM: _rebuild_rows + _render_list(query_one)
        DOM-->>Screen: rows repainted
    end
```

依赖方向仍是既有冻结边 L3 `flows/file_manager_flows.py` → L2
`editor_components/file_manager/screen.py`（R11 `UI_FROZEN_FILES` 已登记）；本次**不新增**
import 边、不新增 App 句柄、不新增回调协议。

### 4.3 体量豁免行数同步（协调文件归主代理）

| 产品波次 | 豁免文件 | 改前行数 | 改后行数 | 同步落点（两处必须同改） |
|---|---|---|---|---|
| wave-1 | `yate/commands.py` | 869 | 870（`+1` = `from functools import partial`） | `tests/test_architecture.py::SIZE_EXEMPT_LINE_COUNTS` + `.trae/rules/architecture-boundaries.md` §三.7 行数表；并在 §三.7 追加一行迁移注记 |
| wave-3 | `yate/editor_components/view.py` | 968 | 971（`+3` = `#:` 注释 1 + 常量 1 + 空行 1） | 同上两处 + 注记 |
| wave-2 | `yate/editor_components/file_manager/screen.py` | 1051 | 1051（原地替换，预期不变） | 不改数字；主代理收口时用 `splitlines()` 复核，若因折行变化则按实测同步 |

> 守卫 `tests/test_architecture.py::test_size_exemption_line_counts_match_rule`
> （`:1037-1054`）逐项比对 §三.7 表 / 可执行映射 / `splitlines()` 实测三方一致；
> 数字不同步必然转红，属阻塞项。执行者不触碰这两个文件。

## 五、风险与全局回滚

见主计划 §七。要点：任一波次转红先按对应子计划「风险与回滚」撤销该波次产品/测试改动；
协调文件数字回退到 `commands.py=869` / `view.py=968`；回退后由主代理重跑六门禁确认恢复基线。

## 六、分诊台账摘要与回填

- 10 项已计划修复：见主计划 §八.1 与 §五 波次表。
- 1 条 demoted（changelog 手改）及反证：见主计划 §八.2。
- 1 条实测差异（finding 7/8 行数 100 而非 104/103）：见主计划 §八.3。
- 回填区：见主计划 §九（行数、六门禁、波次是否重排、偏离记录）；本总纲不另设备份区，避免双源漂移。
