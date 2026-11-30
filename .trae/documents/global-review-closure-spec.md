# review-closure sweep 规格（2026-11-30）

## 1. 背景与目标

用户指令：「查看 review 下还有多少没有修复或者待修复的，计划一起修复，走闭环流程」。
对 `.trae/reviews/` 索引中所有非 ✅ 条目做现状复核，把可销账的全部销账，
把已失效的登记失效，不修任何产品代码（复核结论：无仍成立的缺陷）。

## 2. 复核结论（本规格的事实基础，2026-11-30 实测于 master `0e87e25d`）

### 2.1 #46（2026-10-22 全局评审，18 WARNING + 20 SUGGESTION）——38/38 已修复

修复轮为 `fix/global-review-fixes`（总纲
`global-review-fixes-plans/overview.md` §六/§八 已记 38 项完成 + 门禁全绿）。
本次逐条回读当前 master 源码独立复核，全部确证：

| 项 | 证据（文件:行） |
|---|---|
| W-01 | `yaterc_options.py:556-560` `ft.strip().lstrip(".").strip()` + 空值拒绝 |
| W-02 | `flows/prompt_flows.py:169-247` 独立 `_confirm_replaced` 计数器 |
| W-03 | `flows/document_flows.py:208-213, 237-242` 同步/异步均捕 `OSError` |
| W-04 | `editor_components/cells.py:106-148` 零宽字符统一附着前一格 |
| W-05 | `keyproto/frames.py:138-146` `0 < code <= 0x10FFFF` + surrogate 校验 |
| W-06 | `keymaps/vim.py:687-709` 无历史查找提示 "no previous find" |
| W-07 | `keymaps/keys.py:137-147` 未知修饰词 `raise ValueError` |
| W-08 | `keymaps/vim.py:1442` 等大量 `_clear_pending()`（"must not leak a typed count"） |
| W-09 | `editor_components/theme/themes.py:475-496` `validate_theme` 遍历 `_COLOR_FIELDS` 全槽 |
| W-10 | `editor_core/project_search.py:61-64` `(?:{pattern})` 分组 |
| W-11 | `editor_lsp/parsing.py:186-204` 行列钳制 |
| W-12 | `editor_core/project_search.py:153-162` 先 `stat().st_size` 再读 |
| W-13 | `editor_term/pty_proc.py:631-656` `if ok and count:` |
| W-14 | `tools/pack/wiki/publish.py:352-392` zh/en 双 digest，en 孤儿可 prune |
| W-15 | `tools/lint_lua.py:380` `newline=""` |
| W-16 | `tools/yxp/cli.py:273-281` 仅 scaffold metadata 名称匹配才 `rmtree` |
| W-17 | `tools/smoke_test/report.py:221-227` `fail_count == 0 and r.error is None` |
| W-18 | `tools/smoke_test/scenarios/regression.py` 全面 `wait_until`，无固定睡眠 |
| S-01 | `app.py:105-116` 入口 `.strip().lower()` 归一化 |
| S-02 | `config.py:58-59` / `diagnostics.py:211` `# noqa: Any` 标注 |
| S-03 | `editor_dispatch.py:99-108` 命令行激活时 ctrl+space 显式不弹补全 |
| S-04 | `services/data_store.py:45-53` `_has_drive_prefix` 可移植拒绝 |
| S-05 | `services/extensions/api.py:325-343` 三 property 带返回注解 |
| S-06 | `services/user_setup.py:272-279` `iterdir` 在 try/except 内 |
| S-07 | `editor_components/terminal.py:430,446` `_cell_style(cell: Cell, t: Theme)` |
| S-08 | `editor_components/find_replace.py:389-394` 标签在 worker 期计算（代码注释明标 S-08） |
| S-09 | `keymaps/vim.py:599-813` VISUAL 补齐 prefix/f/t/r/`;`/`,` 处理 |
| S-10 | `keymaps/vim.py:1640` `_linewise_op` j/k/G 整行语义 |
| S-11 | `editor_components/manual.py:484-508` `except Exception` 降级为错误文本 |
| S-12 | `editor_syntax/ts_backend/languages.py:261-264` 内置名 `raise ValueError` |
| S-13 | `editor_term/pty_proc.py:532-543` 第二条 CreatePipe 失败关闭第一条 |
| S-14 | `editor_core/buffer.py:1531-1563` 仅 `text[:-1]` 非空才 move_left |
| S-15 | `tools/release/cli.py:285,379` 快照/回滚 `read_bytes`/`write_bytes` |
| S-16 | `tools/changelog/translations.py:31-58` + `cli.py:147-151` `OverrideFileError` 单行报错 |
| S-17 | `editor_core/search.py:157-190` 多行替换走 re-row 路径 |
| S-18 | `editor_core/diff.py:63-65` `align` 越界 `IndexError` |
| S-19 | `editor_lsp/protocol.py:156-179` 盘符裸路径识别 |
| S-20 | `editor_core/document.py:132-151` `utf-8-sig` BOM 处理 |

→ **#46 整体闭环，无需任何产品代码改动。**

### 2.2 #82 —— 已修未销账

3 MAJOR 已修复：master 侧提交 `00620497`（回滚体异常隔离 + tag-deletion 覆盖）
与 `5a69f43d`（D-6 归因订正 + 回填）；分支侧由 post-merge 闭环轮（#83）以
`76d029be`/`c71348e8`/`f0da7316` 当轮闭环。
→ 索引行更新为 ✅。

### 2.3 #51 / #52 / #53 —— 已失效

`feat/file-manager` 分支本地与远端均已不存在（`git branch -a` /
`git ls-remote` 双证），从未合入 master；三个 block/major/minor 集合针对的
代码已不在仓库。→ 登记为「已失效（分支未合入，功能另案）」。

### 2.4 维持登记不修（本轮不动）

#4 / #9 / #10 / #11 / #14 / #19 / #25-G9-3 / #31 TTY / #48 F4-F7 等 / #49 余项 /
#68 m-1 / #69 规则层 / #71 存量 / #72 余项 / #81（修复在
`feature/enh-full-repo-review` 分支，合并时销账）——理由充分，维持原状。

## 3. 变更清单（纯文档，零产品代码）

| # | 文件 | 变更 |
|---|---|---|
| 1 | `.trae/reviews/README.md` | ① #46 行 → ✅（附 2026-11-30 复核销账 + 38/38 结论）；② #82 行 → ✅（master 附 `00620497`/`5a69f43d`，分支附 #83 闭环证据）；③ #51/#52/#53 行 → ⏸ 已失效（分支未合入，功能另案）；④ 增量段新增「2026-11-30 review-closure sweep 增量」说明本轮处置 |
| 2 | `.trae/reviews/2026-10-22-global-review.md` | 文末追加「2026-11-30 复核销账」章：逐条证据表引用 + 结论 38/38 |
| 3 | `.trae/documents/global-review-closure-spec.md`、`global-review-closure-tasks.md` | 本规格与任务清单（已随本轮创建） |

## 4. 非目标

- 不修改任何 `yate/`、`tools/`、`tests/`、`pack/` 产品代码。
- 本轮文档变更全部落在 `feature/enh-full-repo-review` 分支（经用户纠正后
  复用现有 worktree，见 §6）；#81 维持 👀，合并回 master 时销账。
- 不改历史评审记录正文（只追加销账章，不删改原文）。

## 5. 验证

- 纯文档变更，按 `misc-rules.md` §三 豁免测试门禁；仍跑廉价门禁作保险：
  `pyright yate/ tests/ tools/ pack/`（应 0）、`pytest tests/test_architecture.py -q`（应全绿）。
- README 内新增/修改行的链接目标存在；无本机盘符路径、行长符合文档规范。
- 提交切分：docs(plan)（规格/任务文档）→ docs(review)（索引 + 评审记录销账章）。
- 不 push。

## 6. 执行偏离登记（纪律 #66 同类）

- 起初违反 `task-orchestration.md` §二.1 直接在 master 提交 docs(plan)
  （`005783a4`，后被整理为 `3069d046` 随 master 合流推送）；用户纠正
  「复用当前分支和 worktree」后：master 工作树上未提交的索引编辑已还原
  （未入库），本轮其余变更全部改在 `feature/enh-full-repo-review` worktree
  以分支提交完成。
- master 上的 `3069d046`（纯文档、已推送）不改写历史；本分支的规格副本
  为准（含 §2.2 分支侧证据与 §6），合并回 master 时以分支版本收敛。
