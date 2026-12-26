# 2026-12-26 · IL678W 文件编码与换行符支持分支评审

- 对象：`feature/feat-file-encoding-eol`（parent `master` `0d284d69`），评审时点 HEAD `ac0054fd`（7 提交 / 25 文件 +1566−76）。
- 口径：`.trae/agents/code-review-expert.md` + `.trae/skills/multi-dim-review/` 13 维，主规范来源 [file-encoding-eol-plans/overview.md](../documents/file-encoding-eol-plans/overview.md)。
- 结论：**REQUEST_CHANGES**（0 `[BLOCKER]` / 1 `[MAJOR]` / 4 `[MINOR]`）；全部发现已于迭代波闭合并重跑全量门禁。

## 一、维度结论概要

| 维度 | 结论 | 关键依据 |
|---|---|---|
| 正确性 / 异常健壮性 / 安全 | clean | 6 编码 open/save 逐字节往返、UTF-16 无 U+FEFF、mixed-EOL `_original_eols` 对齐、编码先于 `mkstemp`、无裸 `except` |
| 算法与性能 | 1 MAJOR / 1 MINOR | UTF-16 长行分块扩展 O(n²)；`line_endings` 物化两份全文副本 |
| 架构 R1–R15 / 结构 / 类型 | clean | `encoding.py` 为 stdlib-only L0；单表选项零回归；无新 `Protocol` / `TYPE_CHECKING` / `Any`；64/64 守卫通过 |
| 风格 / 测试 / 文档 / 门禁 | 3 MINOR | `_dominant_eol` 死代码；4 处行为缺用例；方案文档缺执行记录回填 |

## 二、发现清单与闭环

### `[MAJOR]` `yate/editor_core/chunked.py:263-271` — 长行分块逐字节二次拼接

`_read_raw_chunk` 在 UTF-16 下以 `unit=2` 逐码元 `handle.read(unit)` 并 `data += piece`，400 KiB 无换行 UTF-16 实测 1.259 s、1 MiB 实测 8.836 s（约平方增长）；单字节路径同样由 `handle.readline()` 退化为逐字节循环。

- 闭环：`6e41bdf6` 恢复单字节 C 层 `readline()`，UTF-16 改为 8 KiB 对齐块读取 + `rfind` 换行码元回退切分（含跨块边界 1 字节重叠）。1 MiB 无换行 UTF-16 实测降至 0.0035 s。
- 回归用例：`320ca351` / `ffca06a9` 补 LE/BE 长行跨多 chunk 与 `Document.open` 一致性用例。

### `[MINOR]`

1. `yate/editor_core/encoding.py:157` — `line_endings` 为统计行数先 `replace` 两次再 `split`，物化两份全文副本。闭环 `4e92afb9`：单次线性扫描 + `append`。
2. `yate/editor_core/document.py:181-184` — `_dominant_eol` 无调用者死代码。闭环 `bd02de57`：删除并改注释指向 `_analyze_eol`。
3. `.trae/documents/file-encoding-eol-plans/overview.md` — 缺「执行记录」回填。闭环：追加执行记录小节，含实测数字与偏离记录。
4. 测试覆盖 4 处缺口（损坏 BOM 回退、CR-only 状态栏渲染、`:set fileencoding` 后 `save(path)` BOM、真实 `:set` → 状态栏实时联动）。闭环 `58f57966` / `c39bf0b5` / `79fb94bd` / `edf1a4b5`。

## 三、强制自我批判与结论登记

| 初版候选 | 状态 | 理由 |
|---|---|---|
| UTF-16 长行 O(n²) | 确认保留 MAJOR | 行号与内存探针一致；join 替代不改对齐语义，D4 对大输入路径判 MAJOR |
| `line_endings` 双份副本 | 确认保留 MINOR | 仅 mixed 触发，非热路径崩溃 |
| `_dominant_eol` 死代码 | 确认保留 MINOR | 全仓零调用者且行 184 未覆盖 |
| 方案文档缺执行记录 | 确认保留 MINOR | 子计划 E 第 3 条硬性要求 |
| 测试覆盖 4 处缺口 | 确认保留 MINOR | 代码路径正确，仅断言缺口 |
| `invalid_message_fmt` 重复 domain 字面量 | 删除 | 子计划 D 指定文案，与既有 spec 一致，守卫通过 |
| UTF-8 BOM 失败回退 / 64 KiB head probe 权衡 / 状态栏宽度 / enum 约束 codec / 奇数长度 UTF-16 降级 | 删除 | 均为总纲与子计划明确登记的设计取舍 |

## 四、门禁实测（修复闭环后，主代理亲自跑）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| `.venv\Scripts\python.exe -m pytest tests/ -n auto` | 4589 passed, 10 skipped | 0 |
| `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` | 64/64 | 0 |
| `.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto` | 92.86%（23990 stmts, 1336 miss, 7600 branches, 746 partial），≥75 | 0 |
| `.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4` | 129/129 scenarios, 1579/1579 checks (100%) | 0 |
| `.venv\Scripts\python.exe -m tools.changelog check` | released sections up to date | 0 |
