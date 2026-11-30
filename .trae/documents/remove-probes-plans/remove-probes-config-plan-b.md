# remove-probes config plan-b（wave-2）

来源：`../remove-probes-plan.md`。前置：wave-1 验收通过。

## 输入

- wave-1 的删除结果（5 个文件已删，`tools/probes/` 目录不存在）。
- 主计划第二节列出的四处活引用取证行号。

## 独占改动文件清单与具体修改

1. `pyproject.toml:125-127`
   - 将 `exclude = ["**/__pycache__", "tools/probes/**"]` 改为
     `exclude = ["**/__pycache__"]`；
   - 删除紧随其后两行关于探针迁移与「not under the gate」的注释。

2. `tests/test_architecture.py:459`
   - 从 `NON_ASCII_COMMENT_EXEMPT` 中删除
     `("tools/probes/pb6_real_input_harness.py", "ensure_english_layout")` 及
     其上方「引用实测 IME 证据」的注释行；
   - 不改动守卫逻辑与其他 5 个豁免条目。

3. `tests/test_keyproto.py:135-137`
   - 保留帧数据来自 2026-09-26 真机探针的历史说明，删除指向已删脚本的路径片段
     `(<worktree>/tools/probes/win32im_probe.py)`，改写为不指向具体文件的来源说明；
   - `_PROBE_FRAMES` 常量及其测试语义保持不变。

4. `.trae/rules/architecture-boundaries.md:663,736`
   - 两处「存量 6 处」改为「存量 5 处」，保持规则文本与守卫集合一致；
   - 不修改其他架构条款。

## 测试用例

本波不新增测试。验证依靠既有守卫的行为：

| 验证目标 | 既有用例 | 通过判定 |
|---|---|---|
| 非 ASCII 注释纪律在无探针文件后仍成立 | `tests/test_architecture.py::test_comments_and_docstrings_stay_ascii` | 退出码 0，无 offender |
| 规则文档与代码豁免面一致 | `tests/test_architecture.py` 全量 | 49 passed（基线既有 1 条未登记守卫用例，见主计划偏离记录） |
| pyright 在去除排除项后仍零诊断 | `pyright` 全量 | 0 诊断 |

## 验收命令

```powershell
Select-String -Path .editorconfig,pyproject.toml,tests/test_architecture.py,tests/test_keyproto.py,.trae/rules/architecture-boundaries.md -Pattern 'tools/probes|tools\.probes|pb6_real_input_harness|win32im_probe|verify_matrix'
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
```

通过判定：搜索零命中；架构测试 49 passed；pyright 退出码 0。

## 风险与回滚

- 风险：排除项删除后 `tools/` 其它脚本暴露存量 pyright 诊断。
  处置：若出现，逐条评估；本方案不扩大到与探针无关的脚本。
- 风险：规则条目数改写遗漏第二处。
  处置：验收命令对两处均做文本复核。
- 回滚：`git restore --source=HEAD -- <4 个文件>`。
