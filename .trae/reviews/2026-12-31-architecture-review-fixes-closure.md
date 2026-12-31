# architecture-review 修复闭环记录（2026-12-31）

- 来源评审：[2026-12-31-architecture-review.md](2026-12-31-architecture-review.md)
- 修复方案：[architecture-review-fixes-plan.md](../documents/architecture-review-fixes-plan.md)
- 分支 / worktree：`feature/fix-architecture-review-fixes` / `../yate-architecture-review-fixes`
- 基线：`master` @ `0915e2dd`；独立 `.venv`
- 状态：14 项全部闭环；复核代理提出 1 项 BLOCKER、1 组 MAJOR 路径失效与 5 项 MINOR，
  均已修复或登记

## 一、逐条闭环

| 条目 | 结果 | 证据（文件 / 守卫 / 命令） |
|---|---|---|
| P1-1 图标默认源 | ✅ | `tools/pack/icon.py` 默认 `yate/yate.png`；`test_default_source_exists`；临时目录实转 `.ico` 成功 |
| P1-2 README/FEATURES 失真 | ✅ | 双语 README 结构段与 `yate/` 真实树一致；FEATURES 主题/工具计数改为列举；`test_readme_structure_matches_the_tree`（含幽灵模块负向演练） |
| P1-3 widget 冻结只扫 flows | ✅ | `UI_FROZEN_FILES` 覆盖 6 个 L3/L4 文件、35 条存量依赖；守卫扫描 `editor_components/` 包外全部模块 |
| P1-4 索引数字 / 状态覆盖 | ✅ | `tools/docs/index.py --write/--check`；`docs-consistency.yml` 跑计数门禁；覆盖率 24.6% 写入 §一 并校验 |
| P2-5 800 行阈值贴线 | ✅ | `SIZE_EXEMPT_BUDGETS`（上限 +50，`editor.py` 恒等冻结）；>720 行 warning 观察清单 |
| P2-6 函数级零预算 | ✅ | `register_commands` 536→20 行、`populate` 321→17 行（按域注册器，R7 单入口不变）；`test_functions_within_size_budget` + 21 条拆分评估登记 |
| P2-7 tests 平铺 | ✅ | 228 个测试文件迁入 `tests/{app,architecture,core,flows,keys,lsp,services,syntax,term,tools,widgets}/`；守卫拆 6 文件 + `_support.py` |
| P2-8 子包判据 | ✅ | `docs/architecture/boundaries.md` §三.9 四条判据 + 平铺反例 |
| P2-9 源码内部编号 | ✅ | `INTERNAL_ID_BUDGET` 逐文件只减不增；`test_no_new_internal_process_ids_in_comments` |
| P2-10 契约在 IDE 目录 | ✅ | 正文迁 `docs/architecture/boundaries.md`；`.trae/rules/architecture-boundaries.md` 留适配层；`.qwen/` 入 `.gitignore` |
| P2-11 README-only 零检查 | ✅ | `docs-consistency.yml` 触发面 + 删除死 `docs/**` 条目；README 守卫在 README-only 变更上运行 |
| P2-12 行号锚点 | ✅ | 唯一锚点改 `editor_lsp/client.py::LspConnectionError`；`test_rule_docs_cite_symbols_not_line_numbers` |
| P1-5 类型抑制登记 | ✅（上轮已闭环） | 实测确认 `TYPE_IGNORE_REGISTRY` 双向守卫在册，未改 |
| 上轮 P0/P1 其余项 | ✅（上轮已闭环） | 实测确认，未改 |

## 二、复核发现与处理

| 级别 | 发现 | 处理 |
|---|---|---|
| BLOCKER | `tools/release/cli.py` 版本门禁仍 shell out 到 `tests/test_theme_palettes.py`（已迁 `tests/widgets/`） | 路径更新；新增 `test_tool_test_path_literals_exist`（`tools/**/*.py` 的 `tests/...test_*.py` 字面量必须存在） |
| MAJOR | 7 处活跃规则/README/工具字符串指向已迁测试路径 | 全仓按 `git diff --name-status -M` 重命名表批量改写（75 个文件），历史 `.trae/documents`、`.trae/reviews` 保留原文 |
| MINOR | 新增 docstring 含 `review P2-6`，与新注释规则自相矛盾 | 删除两处；`INTERNAL_ID_RE` 增补 `review P\d+` 形态 |
| MINOR | `--write` 在 Windows 写出 CRLF；计数回读全文件搜索 | `write_text(..., newline="\n")`；新增 `_status_section_text` 限定 §一 区段 |
| MINOR | 拆分文件函数间只空 1 行、导入分组不合规 | 规范化 `commands.py` 与 6 个守卫文件的空行与导入分组 |
| MINOR | 计划文档未回填结果与偏离 | 计划 §六 回填；偏离三条逐项登记 |
| SUSPECT | `tests/widgets/test_hex_view.py` 在 `-n auto` 下曾一次执行器回收超时 | 单进程与整批重跑均通过；未在 master 侧复现对照，登记待观察，不计为本波引入 |

## 三、收尾门禁（worktree 实测）

| 命令 | 结果 |
|---|---|
| `python -m pyright` | 0 errors, 0 warnings |
| `python -m pytest tests --cov=yate --cov-branch -n auto` | 4681 passed / 10 skipped；TOTAL 92.90%（阈值 75） |
| `python -m pytest tests/architecture -q` | 73 passed |
| `python -m tools.docs.index --check` | section 1 counts match the corpus |
| `python -m tools.smoke_test run --jobs 4` | 129/129 场景、1579/1579 检查通过 |

## 四、残余风险

- `.trae/rules/architecture-boundaries.md` 现在是 14 行适配层，始终加载的规则面
  不再携带 R1–R15；按 P2-10 的"中立路径"裁决执行，需在代理任务书里显式指向
  `docs/architecture/boundaries.md`。
- 历史计划/评审文档中的旧测试路径未批量改写（存量不迁移裁决），新读者以
  `tests/README.md` 与新守卫为准。
- `test_hex_view` 的并行回收超时仍待观察；若复现，另立调试任务采运行时证据。
