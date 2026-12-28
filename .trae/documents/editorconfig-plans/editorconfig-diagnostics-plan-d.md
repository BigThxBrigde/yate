# 子计划 d — diagnostics resolved 输出来源标注（wave-3 ∥）

主计划：[`../editorconfig-plan.md`](../editorconfig-plan.md) · 总纲：[`overview.md`](overview.md) ·
issue：`IL6AT1`（§3.4「可标注生效来源（yaterc / editorconfig / 探测），实现阶段细化」）。
本文件内仓库相对路径以 `.trae/documents/editorconfig-plans/` 为基准。

## 1. 输入

- wave-1/2 产物：`../../../yate/editorconfig.py::resolve_editorconfig_values` 与
  `../../../yate/editor_core/document.py` 的 `editorconfig_sources` / `editorconfig_values` /
  `trim_trailing_whitespace` / `insert_final_newline` / `max_line_length` 字段。
- 既有代码事实：
  - `../../../yate/diagnostics.py:20`（`dataclass` 导入）、`37-56`（`DiagnosticsInput` 冻结快照）、
    `110-133`（`format_report` 节顺序）、`324-338`（`_section_config`）、`210-215`（`_kv` 格式）。
  - `../../../yate/cli.py:460`（`target`）、`528-546`（`_diagnostics_input` 构造快照）。
  - `../../../tests/test_diagnostics.py:25-65`（`_snapshot` 构造）、`96-101`（`[config]` 断言）。
- 架构约束：`diagnostics.py` 属 L3，消费 L4 `cli.py` 注入的只读快照，不反向 import `yate.editor`
  （`../../../.trae/rules/architecture-boundaries.md:32-33`、R1/R3）。本子计划不新增任何向上依赖。

## 2. 独占文件清单

| 文件 | 操作 | 备注 |
|---|---|---|
| `../../../yate/diagnostics.py` | 修改 | 快照加带默认值的来源字段；新增来源推导函数；`[config]` 输出来源块 |
| `../../../yate/cli.py` | 修改 | `--diag` 快照构造注入来源信息 |
| `../../../tests/test_diagnostics.py` | 修改 | 追加来源标注用例 |

其他文件一律只读；尤其 `yate/session.py`、`yate/editor_core/document.py`、
`yate/editorconfig.py`、`yate/editor_components/statusbar.py` 不得改动。

## 3. 具体修改

### 3.1 `yate/diagnostics.py`

1. `20` 行导入改为 `from dataclasses import dataclass, field`；
   在 `from yate.dist_meta import requirement_groups` 后追加
   `from yate.editorconfig import resolve_editorconfig_values`（L3→L0 合法向下依赖）。
2. `DiagnosticsInput`（`37-56`）末尾追加两个**带默认值**的字段（保证 `../../../tests/test_diagnostics.py:53`
   与 `../../../yate/cli.py:539` 的既有构造零破坏）：
   ```python
   editorconfig_sources: tuple[Path, ...] = ()
   option_sources: Mapping[str, str] = field(default_factory=dict)
   ```
3. 在 `_section_config`（`324`）之前新增纯函数：
   ```python
   def option_sources_for_path(
       path: Path | None, config: YateConfig
   ) -> tuple[tuple[Path, ...], dict[str, str]]:
   ```
   行为：
   - `path is None` → 返回 `((), {})`。
   - 否则 `values = resolve_editorconfig_values(path)`；`detected = path.exists()`。
   - 逐项给出来源字符串供用户自查：
     - `tab_width`：`"editorconfig"` if `values.tab_width is not None` else `"yaterc"`
     - `use_spaces`：`"editorconfig"` if `values.use_spaces is not None` else `"yaterc"`
     - `trim_trailing_whitespace`：`"editorconfig"` if `values.trim_trailing_whitespace is not None` else `"yaterc (default: off)"`
     - `insert_final_newline`：`"editorconfig"` if `values.insert_final_newline is not None` else `"yaterc (default: off)"`
     - `max_line_length`：`"editorconfig"` if `values.max_line_length is not None` else `"editorconfig (off)"` if 命中链中存在 `max_line_length = off` else `"yaterc (default: off)"`
       （实现细节：通过 `resolve_editorconfig(path).properties.get("max_line_length") == "off"` 判定显式 off；
       对普通用户展示 `"editorconfig (off)"` 更贴合排查体验。）
     - `fileencoding`：`"detected"` if `detected` else (`"editorconfig"` if `values.encoding is not None` else `"yaterc (default: utf-8)"`)
     - `fileformat`：`"detected"` if `detected` else (`"editorconfig"` if `values.eol is not None` else `"yaterc (default: LF)"`)
   - 返回 `(values.sources, sources)`。
   注：`config` 参数用于保留未来 yaterc 级别编码/EOL 的扩展点；当前 `YateConfig` 无这两个字段
   （`../../../yate/config.py:131-239`），函数内以 `config.tab_width` / `config.use_spaces` 说明默认值来源。
4. `_section_config`（`324-338`）在既有 `return [...]` 保持不变的前提下，改为先构造 `lines = [...]`，
   再按需追加：
   ```python
   if snapshot.editorconfig_sources:
       lines.append("  editorconfig chain:")
       for source in snapshot.editorconfig_sources:
           lines.append(f"    - {source}")
   if snapshot.option_sources:
       lines.append("  option sources:")
       for name in (
           "tab_width", "use_spaces", "fileencoding", "fileformat",
           "max_line_length", "trim_trailing_whitespace", "insert_final_newline",
       ):
           if name in snapshot.option_sources:
               lines.append(f"    {name}: {snapshot.option_sources[name]}")
   return lines
   ```
   `_KV_LINE_RE`（`85`）只匹配 `  key: value`（2 空格缩进），此处 4 空格缩进的 `    name: source` 不会被误着色，
   且与 `yaterc` 节既有列表风格一致；`[config]` 节标题不变，`format_report` 节顺序（110-133）不变。

### 3.2 `yate/cli.py`

在 `_diagnostics_input`（`532-546`）中，把 `diagnostics.option_sources_for_path` 的结果注入快照：
```python
sources, option_sources = diagnostics.option_sources_for_path(target, editor.config)
return diagnostics.DiagnosticsInput(
    config=editor.config,
    ext_dirs=tuple(editor.ext_dirs),
    ext_files=tuple(editor.ext_files),
    loaded_extensions=tuple(editor.extension_loader.loaded),
    lsp_configs=tuple(editor.lsp.configs()),
    lsp_states=MappingProxyType(dict(editor.lsp.states())),
    editorconfig_sources=sources,
    option_sources=option_sources,
)
```
`target` 来自 `cli.py:460`；`--diag` 不进入 TUI，仍保持无 Textual 运行依赖。

## 4. 详细测试用例（`tests/test_diagnostics.py` 追加）

1. `test_option_sources_for_path_marks_editorconfig_and_detected`
   - 前置/fixture：`tmp_path/.editorconfig` 写
     `root = true\n[*]\nindent_size = 2\ncharset = utf-8-bom\nend_of_line = crlf\nmax_line_length = 100\ntrim_trailing_whitespace = true\n`；
     已存在 `tmp_path / "a.txt"` 写 `b"hello\r\n"`；`config = YateConfig()`。
   - 操作：`sources, mapping = diagnostics.option_sources_for_path(path, config)`。
   - 断言：`sources == (tmp_path / ".editorconfig",)`；
     `mapping["tab_width"] == "editorconfig"`、`mapping["use_spaces"] == "yaterc"`、
     `mapping["fileencoding"] == "detected"`、`mapping["fileformat"] == "detected"`、
     `mapping["max_line_length"] == "editorconfig"`、
     `mapping["trim_trailing_whitespace"] == "editorconfig"`、
     `mapping["insert_final_newline"] == "yaterc (default: off)"`。
2. `test_option_sources_for_new_file_marks_editorconfig_codec`
   - 前置/fixture：同上 `.editorconfig`，目标 `tmp_path / "new.txt"` 不存在。
   - 操作：`option_sources_for_path(path, YateConfig())`。
   - 断言：`mapping["fileencoding"] == "editorconfig"`、`mapping["fileformat"] == "editorconfig"`、
     `mapping["tab_width"] == "editorconfig"`。
3. `test_option_sources_for_path_without_editorconfig_marks_yaterc_or_detected`
   - 前置/fixture：空 `tmp_path`（无 `.editorconfig`）；已存在 `a.txt` 写 `b"hi\n"`。
   - 操作：`option_sources_for_path(path, YateConfig())`。
   - 断言：`sources == ()`；`mapping["tab_width"] == "yaterc"`、`mapping["use_spaces"] == "yaterc"`、
     `mapping["fileencoding"] == "detected"`、`mapping["fileformat"] == "detected"`、
     `mapping["max_line_length"] == "yaterc (default: off)"`。
4. `test_report_config_section_renders_sources_when_present`
   - 前置/fixture：用 `_snapshot(app)`（`tests/test_diagnostics.py:46-58`）取得快照后，
     `dataclasses.replace(snapshot, editorconfig_sources=(Path("/demo/.editorconfig"),), option_sources={"tab_width": "editorconfig", "fileencoding": "detected"})`。
   - 操作：`format_report(modified, color=False)`。
   - 断言：`"[config]" in report`、`"  editorconfig chain:" in report`、
     `"/demo/.editorconfig" in report`、`"  option sources:" in report`、
     `"    tab_width: editorconfig" in report`、`"    fileencoding: detected" in report`；
     既有断言 `"tab_width          : 2" in report` 仍成立。
5. `test_report_config_section_omits_sources_by_default`
   - 前置/fixture：现有 `_snapshot(app)` 未传新字段（`editorconfig_sources=()`、`option_sources={}`）。
   - 操作：`format_report(snapshot, color=False)`。
   - 断言：`"  option sources:" not in report`、`"  editorconfig chain:" not in report`（向后兼容）。
6. `test_diag_cli_injects_editorconfig_sources`
   - 前置/fixture：在 `tmp_path` 建 `.editorconfig`（`root = true\n[*]\nindent_size = 2\n`）与目标 `a.txt`；
     monkeypatch `sys.argv` 为 `["yate", "--diag", str(path)]` 并捕获 stdout（或复用 `tests/test_cli.py:429` 的快照捕获方式）。
   - 操作：调用 `yate.cli.main()` / 对应入口。
   - 断言：输出含 `"[config]"`、`"  option sources:"`、`"    tab_width: editorconfig"`、
     `"    fileencoding: detected"`，且退出码 0。

## 5. 验收命令

```powershell
.venv\Scripts\python.exe -m pytest tests/test_diagnostics.py -q
.venv\Scripts\python.exe -m pytest tests/test_cli.py -q
.venv\Scripts\python.exe -m pyright yate/diagnostics.py yate/cli.py tests/test_diagnostics.py
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
```

通过判定：全部退出码 0、pyright strict 零诊断、`R1` / `R3` / `#3`（无新 Protocol）/ `#50`（无新 Any）守卫全绿。

## 6. 风险与回滚路径

| 风险 | 缓解 |
|---|---|
| `DiagnosticsInput` 新增字段破坏既有构造 | 两字段均有默认值，`../../../tests/test_diagnostics.py:53` 与 `cli.py:539` 零改动仍兼容；用例 5 钉住 |
| `--diag` 路径解析触发文件读取异常 | `resolve_editorconfig_values` 对 `OSError` 记日志并返回空数据（wave-1 保证），诊断节不崩 |
| `[config]` 新增块改变 `_KV_LINE_RE` 着色或既有断言 | 新增行统一 4 空格缩进，与 `yaterc` 节列表同形；用例 4 同时断言旧行与新行 |

回滚：`git revert` 本子计划对应提交；`DiagnosticsInput` 与 `[config]` 输出立即恢复原状。
