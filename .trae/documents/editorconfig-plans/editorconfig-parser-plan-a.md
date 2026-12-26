# 子计划 a — L0 EditorConfig 解析器与架构守卫登记（wave-1）

主计划：[`../editorconfig-plan.md`](../editorconfig-plan.md) · 总纲：[`overview.md`](overview.md) ·
issue：`IL6AT1`。本文件内仓库相对路径以 `.trae/documents/editorconfig-plans/` 为基准。

## 1. 输入

- 主计划 §2 事实清单、§3.2 公开契约、§3.3 属性映射、§4/§5 风险与回滚。
- 既存样本：`../../../.editorconfig:14-81`（真实 root 链 + glob + 节顺序样本）。
- 架构守卫：`../../../tests/test_architecture.py:149-172`（`_LAYER_RANKS`）、
  `188-205`（`UI_FREE_FILES`）、`890-908`（`test_keymaps_services_and_models_stay_ui_free`）、
  `1133-1175`（层秩键与守卫表互查）、`1279-1292`（`textual.app` 禁令）；
  `../../../.trae/rules/architecture-boundaries.md:46-52`（L0 清单）、
  `66-110`（Mermaid 依赖图）、`361-427`（§六守卫表，当前止于 #64）。

## 2. 独占文件清单

| 文件 | 操作 | 备注 |
|---|---|---|
| `../../../yate/editorconfig.py` | 新建 | L0 单文件叶面，stdlib-only，预计 380–460 行（<800 阈值） |
| `../../../tests/test_editorconfig.py` | 新建 | 解析器 / glob / root 链 / 映射 / 缓存单测 |
| `../../../tests/test_architecture.py` | 修改 | `_LAYER_RANKS`、`UI_FREE_FILES`、新增守卫 #65 |
| `../../../.trae/rules/architecture-boundaries.md` | 修改 | §一 L0 清单与 Mermaid 图、§六 #65 行 |

其他文件一律只读；不修改 `yate/config.py`、`yate/session.py`、`yate/editor_core/document.py`。

## 3. 具体修改

### 3.1 `yate/editorconfig.py`（新建）

模块 docstring 用英文一句话概述职责（`misc-rules.md` §四 / `python-coding-style.md` §2.2），
首行可执行语句 `from __future__ import annotations`，导入仅 stdlib：`os`、`re`、
`collections.abc.Sequence`、`dataclasses.dataclass`、`functools.lru_cache`、`pathlib.Path`。

按以下结构实现（严格纯数据、零上层依赖、零 `Any`、零 `Protocol`、零 `TYPE_CHECKING`）：

1. **类型与常量**（`python-coding-style.md` §2.5 用 `#:` 注释）：
   - `EditorConfigSection`、`ParsedEditorConfig`、`ResolvedEditorConfig`、`EditorConfigValues`
     四个 `@dataclass(frozen=True)`，字段见主计划 §3.2；`EditorConfigValues.sources: tuple[Path, ...] = ()`。
   - `_INDENT_DOMAIN: tuple[int, int] = (1, 16)`；`_MAX_BRACE_EXPANSIONS: int = 256`；
     `_CACHE: dict[Path, tuple[int, int, ParsedEditorConfig | None]] = {}`。
   - 合法映射常量：`_CHARSETS = {"utf-8": "utf-8", "utf-8-bom": "utf-8-sig", "utf-16le": "utf-16-le", "utf-16be": "utf-16-be"}`、
     `_EOLS = {"lf": "\n", "crlf": "\r\n"}`。

2. **`parse_editorconfig(text: str) -> ParsedEditorConfig`**（约 45 行）：
   - 用 `text.splitlines()` 逐行 `line.strip()`；空行与 `#` / `;` 起始行跳过。
   - 行以 `[` 开头且 `]` 结尾（含 `]` 后仅空白）→ 节名 `line[1:line.rindex("]")].strip().lower()`，
     建立新节；畸形节行忽略。
   - 否则按第一个 `=` 切分（`key, sep, value = line.partition("=")`；`sep == "="` 且 `key.strip()` 非空才算属性行）：
     `key = key.strip().lower()`，`value = value.strip()`（值大小写原样保留）。
     `key == "root"` → `root = value.casefold() == "true"`；其余 `properties` 追加 `(key, value)` 到当前节，
     无节（preamble）的非 `root` 键忽略。
   - 返回 `ParsedEditorConfig(Path(""), root, tuple(sections))`（`path` 由调用方 `_load_config` 填写）。

3. **glob 引擎**（约 120 行）：
   - `_expand_braces(pattern: str) -> list[str]`：扫描字符，遇到未转义 `{` 找对应未转义 `}`，
     按顶层逗号拆候选（支持嵌套），递归展开每个候选并拼接前后缀；结果总量超过 `_MAX_BRACE_EXPANSIONS`
     立即返回 `[]`（不匹配）；无括号返回 `[pattern]`；`\{` / `\}` 视为字面量。
   - `_glob_to_regex(expanded: str) -> re.Pattern[str]`：逐字符构造正则，`**` → `.*`、
     `*` → `[^/]*`、`?` → `[^/]`、`[!...]` → `[^<chars>/]`（对 `^`、`]`、`\` 做转义，支持 `a-z` 范围）、
     `[...]` → `[<chars>]`、`\x` → `re.escape(x)`、其余 `re.escape(ch)`；以 `^` / `$` 锚定并 `re.compile`。
     用 `@lru_cache(maxsize=512)` 缓存。
   - `glob_match(pattern: str, rel_path: str, *, case_sensitive: bool | None = None) -> bool`：
     `case_sensitive` 为 `None` 时取 `os.name != "nt"`；不敏感时两侧先 `.casefold()`；
     对每个 `_expand_braces(pattern)` 结果用 `_glob_to_regex(...).fullmatch(...)` 判定，任一命中即 `True`。
   - `section_matches(pattern: str, rel_path: str, *, case_sensitive: bool | None = None) -> bool`：
     `"/" not in pattern` → 用 `rel_path.rsplit("/", 1)[-1]` 匹配；否则用完整 `rel_path` 匹配。

4. **root 链与缓存**（约 80 行）：
   - `_load_config(directory: Path) -> ParsedEditorConfig | None`：读 `directory / ".editorconfig"`；
     不存在返回 `None`；`OSError` / `UnicodeDecodeError` 记 `log = tracing.get_logger(__name__)` 级别
     `log.warning("editorconfig: cannot read %s: %s", path, exc)` 并返回 `None`（禁止静默吞异常，§4.5；
     `yate.logs` 属 R12 唯一允许的 L0 日志豁免依赖，不 import `textual.app`）。
     命中 `_CACHE`：检查 `(st_mtime_ns, st_size)` 与缓存一致则复用，否则重读并更新。
   - `clear_cache() -> None`：清空 `_CACHE` 与 `_glob_to_regex.cache_clear()`。
   - `resolve_editorconfig(path: Path, *, case_sensitive: bool | None = None) -> ResolvedEditorConfig`：
     `target = path.resolve()`；`start = target.parent`；从 `start` 逐级 `parent` 向上收集
     `_load_config(directory)`，遇 `parsed.root is True` 停止（包含该文件）；到 `parent == directory` 停止。
     收集顺序为近→远 `files`；翻转后按远→近逐文件逐节计算 `rel = target.relative_to(directory).as_posix()`，
     对 `section_matches(section.pattern, rel, case_sensitive=...)` 为真的节追加 `(directory / ".editorconfig", section)`。
     合并 `properties: dict[str, str]` 按远→近顺序覆盖（键已 lower、值原样），返回 `ResolvedEditorConfig`。
     `case_sensitive` 默认走 Windows 大小写不敏感规则（与 `glob_match` 一致）。

5. **属性映射**（约 90 行）：
   - `_valid_indent(value: str) -> int | None`：纯 ASCII 十进制整数（`value.isascii() and value.isdigit()`），
     转 `int` 后落在 `_INDENT_DOMAIN` 才返回，否则 `None`（拒绝 `"+4"`、`"4.0"`、`" 4 "`、`"0"`、`"17"`）。
   - `_bool_value(value: str) -> bool | None`：仅精确 `"true"` / `"false"`。
   - `map_editorconfig_sections(resolved: ResolvedEditorConfig) -> EditorConfigValues`：
     从默认全 `None` 的局部字段出发，按 `resolved.sections`（远→近）逐节处理：
     - `props = dict(section.properties)`（键已 lower，同节重复键后者覆盖前者）。
     - `indent_style` → `use_spaces`；`indent_size` → 先取 `_valid_indent`；若为 `"tab"` 则取
       `_valid_indent(props.get("tab_width", ""))` 或 `4`（同节缺省 4）；
       `tab_width` → `_valid_indent(props.get("tab_width", ""))`，**当同节 `tab_width` 与 `indent_size` 都给出合法数值时，
       先应用 `tab_width` 再不让 `indent_size` 覆盖它**；其他非法值不修改已有字段（回退下一优先级）。
     - `end_of_line` → `_EOLS.get(value)`；`charset` → `_CHARSETS.get(value)`。
     - `trim_trailing_whitespace` / `insert_final_newline` → `_bool_value(value)`。
     - `max_line_length`：`value == "off"` → `None`（显式清除）；否则 `_valid_indent` 之外用
       `value.isascii() and value.isdigit() and int(value) > 0` → `int(value)`；非法不修改。
     - 返回 `EditorConfigValues(..., sources=resolved.files)`。
   - `resolve_editorconfig_values(path: Path) -> EditorConfigValues`：
     `return map_editorconfig_sections(resolve_editorconfig(path))`。

6. **日志**：`log = tracing.get_logger(__name__)`（`from yate.logs import tracing` 属 L0→L0 合法连线，
   R12 允许；若为避免任何 `yate` 导入，可改为 `logging.getLogger(__name__)`——
   **裁定：使用 `yate.logs.tracing` 以统一 R12 tracing 语义**，并在子计划 a 验收中由架构测试确认无 `textual.app` 导入）。

### 3.2 `tests/test_architecture.py`（修改）

- `149-172` `_LAYER_RANKS`：在 `("session_snapshot.py", 1),` 之后、`("keymaps/keys.py", 0),` 之前插入
  `("editorconfig.py", 0),`（显式 L0 登记，虽未列入默认 L0 也须可检索）。
- `188-205` `UI_FREE_FILES`：在 `"session_snapshot.py",` 之后插入 `"editorconfig.py",`，使其同时被
  `#8 test_keymaps_services_and_models_stay_ui_free` 与 `#16 test_ui_free_layers_do_not_import_textual_app` 覆盖。
- 文件末尾新增守卫函数（与 §六 #65 同名）：
  `def test_editorconfig_parser_is_l0_ui_free() -> None:`
  断言：① `../../../yate/editorconfig.py` 存在；
  ② `_layer_rank("editorconfig.py") == 0`；
  ③ `_yate_imports(path)` 中不存在任何以 `yate.editor`、`yate.app`、`yate.session`、
     `yate.editor_components`、`yate.flows` 开头的模块（允许 `yate.logs`）；
  ④ 源码 AST 中不存在 `ast.ImportFrom` 带 `module == "textual"` 或以 `"textual."` 开头；
  ⑤ 源码不含 `Protocol` 类定义、`TYPE_CHECKING` 导入、`Any` 注解。

### 3.3 `.trae/rules/architecture-boundaries.md`（修改）

- `46-52` L0 叶子清单末尾补入 `editorconfig.py`（与 `dist_meta.py` 并列），文字说明
  「UI-free 纯数据 `.editorconfig` 解析与 glob 匹配，零上层依赖」。
- `66-110` Mermaid 图 L0 节点 `LEAVES` 标签追加 `editorconfig.py`。
- `361-427` §六表末尾追加一行（编号连续、无缺口，满足 `test_rule_guard_table_covers_collected_cases`）：
  `| 65 | `test_editorconfig_parser_is_l0_ui_free` | R4/R12（editorconfig.py 纯 L0 UI-free、零上层依赖） |`

## 4. 详细测试用例（`tests/test_editorconfig.py`）

命名遵循 `test_<behavior>_<condition>_<expected>`，每条写明三要素。测试一律通过
`tmp_path` 建 `.editorconfig`，并在修改文件后调用 `clear_cache()`。

### 4.1 INI 子集与大小写

1. `test_parse_editorconfig_comments_and_case_insensitive_keys_sections_preserve_value_case`
   - 前置/fixture：字符串 `"# c\n; c2\nRoot = TRUE\n[*.PY]\nIndent_Style = SPACE\nEnd_Of_Line = CRLF\n"`。
   - 操作：调用 `parse_editorconfig(text)`。
   - 断言：`parsed.root is True`；`parsed.sections == (EditorConfigSection("*.py", (("indent_style", "SPACE"), ("end_of_line", "CRLF"))),)`；原始值大小写未变。
2. `test_parse_editorconfig_ignores_malformed_lines_and_preamble_properties`
   - 前置/fixture：文本含 `"no-equals\n= orphan\n[unclosed\nfoo = 1\n"` 与 preamble 下 `indent_style = tab`。
   - 操作：调用 `parse_editorconfig`。
   - 断言：不抛异常；preamble 属性不进入任何节；畸形行不产生节或属性。
3. `test_map_editorconfig_values_are_case_sensitive`
   - 前置/fixture：`root = true` + `[*]` 含 `end_of_line = CRLF`、`indent_style = Space`、`charset = UTF-8`。
   - 操作：`resolve_editorconfig_values(target)`（`target = tmp_path / "a.txt"`，`case_sensitive` 默认）。
   - 断言：`values.eol is None`、`values.use_spaces is None`、`values.encoding is None`（大写值全部忽略）。

### 4.2 root 链正反例与目录缓存

4. `test_resolve_editorconfig_stops_at_root_true`
   - 前置/fixture：`tmp_path/.editorconfig` 写 `root = true` + `[*] indent_size = 2`；
     `tmp_path.parent` 侧不放配置（用 `tmp_path / "sub"` 子目录，上层 `tmp_path` 有 root=true，再上层一个无 root 的 `.editorconfig` 写 `indent_size = 8` 放在 `tmp_path` 的父级不可控，故改为在 `tmp_path` 内构造 `outer/inner`：`outer/.editorconfig` 含 `root = true` + `indent_size = 2`，在 `tmp_path` 放 `indent_size = 8`，`outer/inner/a.py` 为目标）。
   - 操作：`resolve_editorconfig(path)`。
   - 断言：`files == (outer/".editorconfig",)`；`properties["indent_size"] == "2"`；不存在 `indent_size == "8"`。
5. `test_resolve_editorconfig_without_root_walks_to_filesystem_root`
   - 前置/fixture：`tmp_path/.editorconfig` 无 `root = true`，`[*.py] indent_size = 2`；
     `tmp_path/sub/.editorconfig` 无 `root`，`[*.py] indent_style = space`；目标 `tmp_path/sub/deep/a.py`。
   - 操作：`resolve_editorconfig(path)`。
   - 断言：`files` 含两个文件且顺序为近→远；`properties` 同时含 `indent_size == "2"` 与 `indent_style == "space"`。
6. `test_resolve_editorconfig_deleting_root_true_restores_upper_section`
   - 前置/fixture：`tmp_path/.editorconfig` = `root = true\n[*]\nindent_size = 8\n`；
     `tmp_path/inner/.editorconfig` = `root = true\n[*]\nindent_size = 2\n`；目标 `tmp_path/inner/a.py`。
   - 操作：先 `resolve_editorconfig_values(path)` 断言 `tab_width == 2`；
     然后把 `inner/.editorconfig` 的 `root = true` 删除并 `clear_cache()`，再次解析。
   - 断言：第二次 `files == (inner/.editorconfig, tmp_path/.editorconfig)`；`tab_width == 8`（上层同名属性重新生效）。
7. `test_resolve_editorconfig_cache_reuses_parsed_directory_until_mtime_changes`
   - 前置/fixture：`tmp_path/.editorconfig` 写 `[*] indent_size = 2`；`target = tmp_path / "a.py"`。
   - 操作：调用 `resolve_editorconfig_values(target)` 两次；再改写文件为 `indent_size = 6` 并（若需）`clear_cache()` 后重读。
   - 断言：前两次结果 `tab_width == 2` 且第一次与第二次返回的 `EditorConfigValues` 相等；第三次 `tab_width == 6`。

### 4.3 完整 glob

8. `test_glob_match_star_and_question_and_doublestar`
   - 前置/fixture：pattern 与路径组合 `("*.py", "a.py", True)`、`("*.py", "dir/a.py", False)`、
     `("a?.py", "ab.py", True)`、`("a?.py", "a.py", False)`、`("src/**/*.py", "src/a/b.py", True)`、
     `("src/**/*.py", "src/a.py", True)`、`("**/test_*.py", "test_x.py", True)`。
   - 操作：逐组调用 `glob_match(pattern, rel, case_sensitive=True)`。
   - 断言：每组结果与预期布尔值逐一相等。
9. `test_glob_match_char_classes_and_negation`
   - 前置/fixture：`("[abc].py", "b.py", True)`、`("[abc].py", "d.py", False)`、
     `("[!abc].py", "d.py", True)`、`("[!abc].py", "a.py", False)`、`("[!abc].py", "/.py", False)`、
     `("[a-c].py", "b.py", True)`。
   - 操作：逐组调用 `glob_match(..., case_sensitive=True)`。
   - 断言：每组结果与预期相等；取反字符集不得匹配 `/`。
10. `test_glob_match_brace_expansion_including_nested`
    - 前置/fixture：`("*.{py,pyi,spec,example}", "a.pyi", True)`、
      `("*.{js,py}", "a.rs", False)`、`("{a,{b,c}}*.py", "c_test.py", True)`、
      `("{*.{js,ts},Makefile}", "app.ts", True)`、`("{*.{js,ts},Makefile}", "Makefile", True)`。
    - 操作：逐组调用 `glob_match(..., case_sensitive=True)`。
    - 断言：每组结果与预期相等。
11. `test_glob_match_escaped_metacharacters`
    - 前置/fixture：`(r"\*.py", "*.py", True)`、`(r"\*.py", "a.py", False)`、
      `(r"a\{b\}.py", "a{b}.py", True)`、`(r"a\?b.py", "a?b.py", True)`。
    - 操作：逐组调用 `glob_match(..., case_sensitive=True)`。
    - 断言：每组结果与预期相等。
12. `test_glob_match_casefold_on_windows_semantics`
    - 前置/fixture：`("*.PY", "a.py")`。
    - 操作：分别调用 `glob_match("*.PY", "a.py", case_sensitive=False)` 与 `case_sensitive=True`。
    - 断言：前者 `True`，后者 `False`；`section_matches("src/*.PY", "src/a.py", case_sensitive=False)` 为 `True`。
13. `test_section_matches_basename_only_without_slash`
    - 前置/fixture：`section_matches("*.py", "a/b/c.py", case_sensitive=True)` 与
      `section_matches("src/*.py", "a/src/c.py", case_sensitive=True)`。
    - 操作：直接调用。
    - 断言：前者 `True`（无 `/` 只比 basename），后者 `False`（带 `/` 相对配置目录，路径不匹配）。

### 4.4 节优先级与属性映射域校验

14. `test_section_order_later_section_wins_matching_repo_convention`
    - 前置/fixture：`root = true\n[*.{py,example}]\nindent_size = 4\n[lua.example]\nindent_size = 2\n`；
      目标 `tmp_path / "lua.example"`。
    - 操作：`resolve_editorconfig_values(path)`。
    - 断言：`values.tab_width == 2`（后节胜出，模拟 `../../../.editorconfig:25-34`）。
15. `test_indent_size_tab_uses_same_section_tab_width_or_four`
    - 前置/fixture：两个独立配置目录：A 为 `[*] indent_style = tab\nindent_size = tab\ntab_width = 3\n`；
      B 为 `[*] indent_size = tab\n`。
    - 操作：分别解析 A/B 下目标文件。
    - 断言：A 的 `use_spaces is False` 且 `tab_width == 3`；B 的 `tab_width == 4`。
16. `test_tab_width_wins_when_both_numeric_in_same_section`
    - 前置/fixture：`[*] indent_size = 2\ntab_width = 8\n`。
    - 操作：解析目标文件。
    - 断言：`values.tab_width == 8`。
17. `test_invalid_indent_eol_charset_and_policy_values_are_ignored`
    - 前置/fixture：`root = true\n[*]\nindent_size = 17\ntab_width = 0\nindent_style = SPACE\nend_of_line = cr\ncharset = latin1\ntrim_trailing_whitespace = TRUE\ninsert_final_newline = yes\nmax_line_length = -10\n`。
    - 操作：解析目标文件。
    - 断言：全部字段为 `None`（`use_spaces`、`tab_width`、`eol`、`encoding`、`trim_trailing_whitespace`、`insert_final_newline`、`max_line_length`）；不抛异常。
18. `test_valid_charset_eol_and_save_policy_mapping`
    - 前置/fixture：四个配置目录分别设 `charset = utf-8-bom` / `utf-16le` / `utf-16be` / `utf-8`，
      `end_of_line = crlf`，`trim_trailing_whitespace = true`，`insert_final_newline = false`，`max_line_length = 100`。
    - 操作：逐一解析。
    - 断言：`encoding` 依次为 `utf-8-sig` / `utf-16-le` / `utf-16-be` / `utf-8`；
      `eol == "\r\n"`、`trim_trailing_whitespace is True`、`insert_final_newline is False`、`max_line_length == 100`。
19. `test_max_line_length_off_clears_earlier_section_value`
    - 前置/fixture：`tmp_path/.editorconfig` 写 `[*] max_line_length = 100`；
      `tmp_path/inner/.editorconfig` 写 `[*.md] max_line_length = off`；目标 `tmp_path/inner/a.md`。
    - 操作：解析目标文件。
    - 断言：`values.max_line_length is None`。
20. `test_unknown_editorconfig_properties_are_ignored`
    - 前置/fixture：`[*] ij_python_indent_style = space\nspelling_exclusion_words = foo\nindent_size = 2\n`。
    - 操作：解析目标文件。
    - 断言：`values.tab_width == 2`，其余字段为 `None`，不抛异常。

### 4.5 架构守卫用例

21. `test_editorconfig_parser_is_l0_ui_free`（落在 `tests/test_architecture.py`，见 §3.2）
    - 前置/fixture：真实 `../../../yate/editorconfig.py` 与 `test_architecture.py` 的 `_yate_imports` / `_layer_rank` 辅助函数。
    - 操作：运行架构测试文件。
    - 断言：该用例通过，且同批 `#62 test_layer_ranks_keys_appear_in_rule_text`、
      `#64 test_rule_guard_table_covers_collected_cases`、`#8`、`#16` 全绿。

## 5. 验收命令

```powershell
.venv\Scripts\python.exe -m pytest tests/test_editorconfig.py -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pyright yate/editorconfig.py tests/test_editorconfig.py tests/test_architecture.py
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

通过判定：全部退出码 0、pyright strict 零诊断、pyright 与架构守卫无违规、既有全量测试无断言放宽。

## 6. 风险与回滚路径

| 风险 | 缓解 |
|---|---|
| 新增 `editorconfig.py` 后 `#62` / `#64` 判红 | §3.2 与 §3.3 同批改规则正文与守卫表，验收命令中架构测试必跑 |
| 目录缓存跨测试污染 | 缓存 key 含 `(mtime_ns, size)`；修改 `.editorconfig` 的测试显式调用 `clear_cache()` |
| glob 展开组合爆炸 | `_MAX_BRACE_EXPANSIONS = 256`，超限返回空列表，配单测核验 |
| `yate.logs` 导入被误判为上层依赖 | `_LAYER_RANKS` 中 `editorconfig.py` 为 0，`logs.py` 亦为 0 且是 R12 允许的 L0 tracing 门面；`test_editorconfig_parser_is_l0_ui_free` 只禁 `editor*` / `app` / `session` / `flows` / `textual*` |

回滚：`git revert` 本子计划对应提交（解析器 + 单测 + 架构登记一笔或分笔），
回滚后 `test_rule_guard_table_covers_collected_cases` 与 `test_layer_ranks_keys_appear_in_rule_text` 恢复原状。
