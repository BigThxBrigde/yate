# review-audit-r4-fixes-plan

来源评审：[2026-12-28-full-repo-audit-r4.md](../reviews/2026-12-28-full-repo-audit-r4.md)
（master @ a67b5810，1 MAJOR / 7 MINOR / 1 SUSPECT + 附录 4 MINOR / 3 SUGGESTION）。
用户指令：「进行闭环任务修复……做到应修尽修，严格按照纪律不得违反，全程无人值守」，
并追加要求：评审文档与本任务在新分支/worktree（`feature/fix-audit-r4` @
`../yate-audit-r4`，parent `master`）执行。

**无人值守批准（偏离记录）**：闭环流程步骤 3【批准】由用户「全程无人值守」指令
预先授予，方案落盘后不再等待逐条确认，直接进入执行；本节即批准凭证。

## 一、目标与非目标

**目标**：修复 r4 评审全部 MAIN MINOR + 附录 MINOR 中可安全实施项，以及附录
SUGGESTION 中的零风险小项；登记/缓办其余项（见 §四）。

**非目标**：
- 附录 MINOR「insert_final_newline = true 折叠末尾空行」——评审明确「登记不修，
  须走 plan 流程由用户裁定」的语义决策，本轮不改实现、不改钉死用例；
- SUSPECT highlighting O(document) 重建——评审自述需 profiler 实测后再立项，本轮
  不动；
- 主评审 Suggestions 中的性能微优化（deque/FIFO/heapq/bisect 窗口等）、守卫缺口
  四条、覆盖/冒烟盲区、caplog 接线——评审口径「登记即可，不影响裁决」，本轮只
  落计划登记，不实施；
- 不推送、不合流（提交纪律 3）。

## 二、备选方案与否决理由

- **MAJOR 编码误判**：
  - 方案 A（采纳）：探测串尾部回退到完整字符边界（utf-8 连续字节 + 悬空引导字节
    各最多回退，utf-16 奇长度回退 1 字节）后再严格解码；BOM 分支同样用回退后
    串做 utf-8-sig 严格校验。与全量 `decode_bytes` 的「无效即落候选链」语义保持
    一致（回退后仍失败=真无效，非截断假失败）。
  - 方案 B（否决）：BOM 命中即信任、不再严格校验——会让「BOM + 真损坏 UTF-8」
    与全量路径结论分叉，违反 IL678W「全量与分块一致」目标。
  - 方案 C（否决）：errors="ignore" 容错解码——掩盖真损坏，且 ignore 后的解码
    长度与 chunk 边界映射复杂化。
- **MINOR pyright:ignore（9 处）**：
  - 方案 A（采纳）：全部消灭——themes.py 5 处 `reportUnnecessaryIsInstance` 改
    `object` 显式收窄（运行期防御校验对 pyright 变为必要判定）；records/install
    4 处 `reportUnusedFunction` 改公共命名（它们本就是 yxp 子包跨模块 API，
    私有下划线命名才是误报根源）。
  - 方案 B（否决）：建 PYRIGHT_IGNORE_REGISTRY 登记守卫——为 4 处 unused-function
    新增永久执法机件 + 规则修订，成本高于改名且固化抑制面。
- **MINOR 多点删除 O(k²)**：
  - 方案 A（采纳）：比照 `insert_at_points` 的 suffix-sum + bisect 形态重写两个
    删除路径，另加随机化性质测试（优化前算法作参照实现钉死语义）。
  - 方案 B（否决）：仅微调内层循环——无法消除 per-point 全量重扫，k 数千时仍
    O(k²)。
- **MINOR UI_FROZEN 陈旧登记**：方案 A（采纳）：删 10 条死键 + 在守卫 #9 内补
  反向活导入断言；方案 B（否决）：只删不补守卫——同类漂移会回潮。

## 三、分步实施（波次与验收）

每个 finding = 一个语义单元 = 一笔独立提交。子代理并行编辑互不重叠的文件，
**提交由主代理逐单元执行**（并发 worktree 下 git 索引竞争风险，偏离登记：
提交时机集中于主代理，粒度不变）。

```mermaid
flowchart LR
    W1["Wave A 并行 8 路<br/>A1 encoding MAJOR<br/>A2 buffer 删除路径<br/>A3 editor_core 三小修<br/>A4 规则文本+索引卫生<br/>A5 UI_FROZEN 登记<br/>A6 themes object 收窄<br/>A7 yxp 公共改名<br/>A8 附录散点修复"]
    W2["Wave B 主代理收口<br/>SIZE_EXEMPT 行数回填<br/>逐单元提交"]
    W3["Wave C 审核<br/>code-review-expert<br/>全量门禁"]
    W1 --> W2 --> W3
```

| 步骤 | 改动文件 | 修复内容 | 验收命令 |
|---|---|---|---|
| A1 | `yate/editor_core/encoding.py`、`tests/test_encoding_detection.py` | 新增 `_trim_partial_tail`（utf-8 回退连续字节与悬空引导字节、utf-16 奇长回退 1 字节），`decode_probe` 的 BOM 校验与候选链均用回退后串；新增回归：65536 截断 `测试内容*20000` 探测仍 utf-8、utf-8-sig 截断、截断 GBK 仍 gbk、utf-16 截断 | `.venv\Scripts\python.exe -m pytest tests/test_encoding_detection.py tests/test_document_chunked.py -q`；探针 `decode_probe(('测试内容'*20000).encode()[:65536])` == `('utf-8', 0)` |
| A2 | `yate/editor_core/buffer.py`、`tests/test_editor_core.py` | `delete_at_points` / `delete_forward_at_points` 改 suffix-sum + bisect 单遍重映射（比照 `insert_at_points:1092-1130`）；新增随机化性质测试：随机多点集下新旧实现（测试内参照版）最终 lines/cursor/extra_cursors/undo 快照一致 | `pytest tests/test_editor_core.py tests/test_document_chunked.py tests/test_vim_keymap.py -q`；性质测试 200 组种子全绿 |
| A3 | `yate/editor_core/document.py`、`yate/editor_core/search.py`、`yate/editor_core/completion.py` + 各自测试文件（不得改 `tests/test_editor_core.py`，A2 独占） | document.py:432 `split` 一次存局部复用；search.py:189 跨行检测改 `any("\n" in new_lines[r] for r in by_row)`（`new_lines` 全表仍供 join 写回）；completion.py:160 越界清理改 `range(len(buf.lines), cached.row_count)` 区间迭代 | `pytest tests/test_editorconfig_application.py tests/test_project_search.py tests/test_completion_popup.py tests/test_app_find_replace.py tests/test_diagnostics.py -q` |
| A4 | `.trae/rules/architecture-boundaries.md`、`.trae/reviews/README.md` | §二 L2 行措辞与 R3 对齐（「不直连 LSP 状态机内部，经注入的 LspManager 只读查询除外」）；索引 #32 🔧→✅、#81 按销账条件销项 | 纯文档，按 misc-rules §三豁免测试；grep 复核措辞在位 |
| A5 | `tests/test_architecture.py` | 删 9 条裸包名 + `window_flows` 的 `explorer` 死键；守卫 #9 增反向断言：每个登记子模块键在对应 flow 源码有活导入 | `pytest tests/test_architecture.py -q` |
| A6 | `yate/editor_components/theme/themes.py` | 5 处 isinstance 判定改 `object` 显式注解收窄（:449 name、:536 name、:538 dark、:543 getattr value、:564 extra value），删 `# pyright: ignore[reportUnnecessaryIsInstance]` | `pytest tests/test_theme_palettes.py tests/test_theme*.py -q` + `pyright yate/editor_components/theme/` |
| A7 | `yate/services/yxp/records.py`、`install.py`、`__init__.py`、`tests/test_yxp.py`、`tests/test_yxp_subpackage.py` | 4 处 unused-function 改公共名：`read_record_files` / `unlink_quietly` / `prune_empty_parents` / `write_record`；同步 install 导入与调用、facade re-export + `__all__` + docstring、测试 monkeypatch 点与子包守卫登记 | `pytest tests/test_yxp.py tests/test_yxp_subpackage.py -q` + `pyright yate/services/yxp/` |
| A8 | `yate/editor_components/view.py`、`yate/editorconfig.py`、`yate/session.py`、`tests/test_editorconfig_application.py`、`tests/test_editorconfig.py` | view.py:777 删死条件 `guide_idx is None or`；editorconfig.py:357 `pop(directory, None)`；:35 `_CACHE` 值类型收窄去 `\| None`；test 改名 `..._replays_mixed_eol_when_line_count_unchanged`；test_editorconfig.py:42 docstring 常量名订正；session.py `apply_editorconfig` 补惰性 `log.debug` | `pytest tests/test_editorconfig.py tests/test_editorconfig_application.py tests/test_session.py tests/test_view*.py -q` + `pyright yate/editorconfig.py yate/session.py` |
| B | `tests/test_architecture.py` | `SIZE_EXEMPT_LINE_COUNTS["editor_core/buffer.py"]` 回填 A2 后实测行数（守卫 #46） | `pytest tests/test_architecture.py::test_size_exemption_line_counts_match_source -q` |
| C | 收尾回填本计划 + 评审记录不改动 | 全量门禁六连（pyright / pytest -n auto / arch / cov / smoke / changelog） | 见 task-orchestration §二步骤 7 命令 |

**提交粒度**（`fix(core): ...` / `test(arch): ...` / `docs(rules): ...` 等）：
A1→A8 各一笔，B 一笔，计划回填一笔；评审记录无需改动（只读事实文档）。

## 四、登记（本轮不实施）

- SUSPECT highlighting `_rebuild_tokens_on_edit` O(document) 遍历——待 profiler
  实测立项；
- 附录 MINOR `insert_final_newline` 折叠语义——待用户裁定（改实现 vs 补文档）；
- 主评审 Suggestions 全部（含守卫缺口四条、覆盖/冒烟盲区、caplog 接线、索引
  「每轮增量补一段」惯例恢复）——登记待办，不影响本轮裁决。

## 五、风险与回滚

- A2 重映射正确性风险最高：随机化性质测试 + 既有 15 个多点用例双保险；语义
  偏差即回滚该笔提交（`git revert` 单笔），不影响其余单元。
- A7 改名触碰 facade 测试缝：test_yxp_subpackage 登记表同批更新；守卫判红即
  停止回查。
- A1 编码回退逻辑影响 chunked 打开路径：test_document_chunked 全量回归 +
  冒烟 129 场景兜底。
- 回滚路径：每单元独立提交，任一单元门禁判红可单笔 revert；全量门禁在收尾
  步骤由主代理亲自执行。
