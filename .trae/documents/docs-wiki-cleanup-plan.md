# 文档与 wiki 整理修复方案（docs-wiki-cleanup）

> 来源：用户任务「整理文档和 wiki，修复更改描述不正确的地方，修复文档中的链接」。
> 分支：`feature/docs-wiki-cleanup`（parent = `feature/fix-architecture-review-fixes` @ `4c5bac0b`，
> 用户显式指定基线；该分支尚未合入 master）。
> worktree：`../yate-docs-wiki-cleanup`（独立 `.venv` 已重建）。

## 一、目标

修复 2026-12-31 架构评审修复分支（14 笔提交）落地后，活动文档与 wiki 中
描述失真、行号锚点漂移与失效路径引用：

| # | 位置 | 问题 | 修法 |
|---|---|---|---|
| F1a | `.trae/documents/overview.md` §三 #160 | `architecture-review-fixes-plan.md` 标「❌ 未实施」，实际已 14 提交闭环（收尾记录 `.trae/reviews/2026-12-31-architecture-review-fixes-closure.md` 在案） | 状态改「✅ 已实施（核对 2026-12-31）」 |
| F1b | `.trae/documents/overview.md` §二 ❌ 未实施清单 + `.trae/documents/any-elimination-plan.md` 状态块 | any-elimination 被总纲列为未实施、计划状态块自称「⏸ 待批准 / 实施状态：未开始」；实际 2026-12-14 已闭环（`ANY_REGISTRY` 双向守卫 #50/#51 在册，评审记录 `2026-12-15-any-elimination.md`、`2026-12-15-pr-review-any-elimination.md` 链接就在该计划头部） | 总纲移入 ✅（§二清单同步删该行、标题计数 3→2）；计划状态块改「已实施」并注核对日期 |
| F2 | `tests/README.md:59` | `tools/test_dependency_groups.py` 实为 `tests/tools/test_dependency_groups.py`（测试重排后唯一失效路径引用；全量相对链接扫描已通过） | 改正路径 |
| F3a | `.trae/wikis/yate-architecture.md` §3 | `editor_components` 表被 blockquote（keys.py 迁移注记）拦腰截断，`icons.py` 行成孤儿 | 注记移到表格之后 |
| F3b | 同上 §1.3 | 「`editor.py:82-328` 的 `_build_models`/`_build_widgets`/`_build_pane_stack`/`_build_key_ui` 四个工厂」——组装已迁 `editor_compose.py::ASSEMBLY_STEPS`（组装顺序即数据，`_build_*` 工厂一族 >4 个）；行号锚点漂移 | 改引 `editor_compose.py::ASSEMBLY_STEPS`，工厂描述去行号、去计数 |
| F3c | 同上 §4 | 分派顺序表 10 行全部携带 `editor.py:NNN-NNN` 行号；§6 还有 `editor.py:477-478` / `extension_flows.py:49` / `cli.py:379-380` | 表「行号」列删除，分支用条件描述定位；行内行号锚点改符号引用（与 `textual-framework-hooks.md` 既有约定「不引用行号」一致） |
| F3d | 同上 §2 / §1.1 图 | flows 清单停留 9 个（completion/document/window/prompt/shell/overlay/mouse/lsp_sync），实际 `yate/flows/` 22 个模块 | 图与表格补全为 22 模块实况 |
| F3e | 同上 §7 | 「`test_architecture.py`（架构守卫：R1–R14 …）」——守卫已拆 `tests/architecture/` 6 文件 + `_support.py`，条款至 R15 | 改为守卫套件描述；R1–R15 |
| F3f | 同上 §7 | tools 清单缺 `docs/`（overview 计数门禁）、`mdlint/`、`screenshots/`、`yxp/`、`lint_lua.py` | 按现状补全（pack 描述补 wiki 发布） |

## 二、非目标

- 历史 `.trae/documents/`、`.trae/reviews/` 内旧测试路径不批量迁移（存量不迁移裁决）；
- `docs/architecture/boundaries.md` 正文不动（守卫表 #66–#71 已与 6 守卫文件同步，实测 73 passed）；
- wiki 发布管线（`tools/pack/wiki/`）不新增 `docs/architecture/` 收集面——架构契约经 README
  链接直达仓库源，是否入 wiki 属另案；
- 不动 `yate/docs/` 双语手册（链接扫描全绿）。

## 三、备选方案与否决理由

- 方案 B：只修 F1/F2 两处「硬错误」，wiki 行号漂移留待漂移——否决：wiki 的行号表
  在本轮 editor 组装重构后已系统性失真，正是用户点名的「更改描述不正确」主体；
- 方案 C：把 wiki 的行号锚点纳入守卫 #67 扫描面——否决：属规则/守卫变更，超出
  本文档整理任务边界，登记为另案候选。

## 四、验收

1. 复跑链接探针（相对链接 + 反引号路径）：0 失效；
2. `python -m pytest tests/architecture tests/tools/test_docs_index.py -q` 全绿
   （守卫不扫描 wikis，属防御性复核）；
3. `python -m tools.docs.index --check` 仍绿（总纲仅改状态列文字）；
4. 纯文档变更，按 `misc-rules.md` §三豁免全量门禁，逐笔小提交
   （`docs(docs): ...` / `docs(wiki): ...`），不推送、不合流。

## 五、风险与回滚

- 全部为 Markdown 文字修改，`git revert` / 分支丢弃即可回滚；
- 唯一易错点：F3c 改写分派顺序表时需对照 `editor.py::handle_key` 现状（591 行起）
  核实分支顺序未变——已核对，顺序未变，仅行号失效。

## 六、执行回填（2026-12-31）

- F1–F3 全部按方案落地；4 笔提交：方案文档 / 状态修正 / tests 路径 /
  wiki 对齐（另含计数回写一笔，见下）。
- **偏离一（计划内未预见）**：F3c 核对分派体时发现逻辑已迁
  `editor_dispatch.py::_handle_key`，且分支顺序相对 wiki 旧表**有变**——
  新增 hover 收起（不消费）、`toggle_keymap`（`ctrl+/`）、`alt+shift+f`
  文件管理器三个分支，`ctrl+p` 语义变为 `overlays.open_file_palette`。
  按实测现状整表重写（14 行、去行号列），mermaid 注记同步。
- **偏离二（计划内未预见）**：F1 状态修正触发 `tools.docs.index --check`
  计数漂移（总纲 §一 速览 156/3 → 157/2，总数 +1 来自本任务计划文档自身），
  以 `--write` 回写并单独提交 `docs(plans): refresh the overview counts...`；
  回写后 `--check` 绿。
- 验收实测：`pytest tests/architecture tests/tools/test_docs_index.py -q`
  EXIT=0（>720 行 warning 为既定观察清单，非失败）；
  相对链接探针 47 文件 0 失效；反引号路径探针仅余 4 处总纲历史叙事
  （`tools/probe_keys.py` / `yate/tracing.py` / `yate/interfaces.py` /
  `yate/crash.py`，均为「已删除/未落地」的故意记载，按非目标保留）；
  `tools.docs.index --check` 绿。
- 纯文档变更，按 `misc-rules.md` §三豁免全量门禁；未推送、未合流。
