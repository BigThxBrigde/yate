# remove-probes cleanup plan-a（wave-1）

来源：`../remove-probes-plan.md`。本波独占删除动作，不修改任何保留文件。

## 输入

- 用户批准的移除范围。
- 已复核的跟踪状态：`git ls-files` 列出全部 5 个待删文件。

## 独占改动文件清单

删除：

1. `tools/probes/pb6_real_input_harness.py`
2. `tools/probes/verify_matrix.ps1`
3. `tools/probes/win32im_probe.py`
4. `tests/test_pb6_probe.py`
5. `tests/test_win32im_probe.py`

同时移除物理空目录 `tools/probes/`（Git 不跟踪目录，但用户要求目录本身消失）。

## 具体动作

1. 在 worktree 根执行删除；删除后确认 `Test-Path tools/probes` 为 `False`。
2. 不修改 `tests/test_architecture.py` / `pyproject.toml` / 规则文档——那是 wave-2 的独占面。

## 测试用例

本波为删除动作，不新增测试用例。被删的两个测试文件原有 7 个用例随文件一并移除：

| 文件 | 被移除的用例 | 原验证行为 |
|---|---|---|
| `tests/test_pb6_probe.py` | `test_marker_process_count_counts_live_processes` 等 5 个 | 探针的 CIM 查询返回值语义 |
| `tests/test_win32im_probe.py` | `test_probe_module_import_does_not_enter_main_loop`、`test_probe_main_is_guarded_behind___main__` | 探针模块导入安全性 |

删除理由：这些行为只属于被移除的探针，探针消失后用例失去被测对象，保留会导致 import 失败。

## 验收命令

```powershell
git status --short
Test-Path tools/probes
.venv\Scripts\python.exe -m pytest tests/ -q --collect-only
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
```

通过判定：

- `git status --short` 显示上述 5 个文件为 ` D`（worktree 删除）；
- `Test-Path tools/probes` 输出 `False`；
- 收集阶段无 `ModuleNotFoundError`，且收集清单不含 `test_pb6_probe` / `test_win32im_probe`；
- pyright 退出码 0（`tools/probes/**` 的排除项此时仍在，但目录已不存在）。

## 风险与回滚

- 风险：隐藏 import 未被搜索覆盖。回滚：`git restore --source=HEAD -- <5 个文件>`，目录随之恢复。
- 风险：物理目录残留。处置：显式删除目录并复验 `Test-Path`。
