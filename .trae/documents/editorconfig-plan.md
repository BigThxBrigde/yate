# EditorConfig 支持方案 — root 链解析 + per-file 缩进/编码/换行/保存策略覆盖

任务来源：Gitee issue `IL6AT1`（https://gitee.com/jermaine/yate/issues/IL6AT1，2026-12-26）。
worktree 根目录 `../../`（分支 `feature/feat-editorconfig`，parent `master` `c4ec53c9`）。
角色与流程依据：[`../agents/plan-architect-designer.md`](../agents/plan-architect-designer.md)、
[`../rules/task-orchestration.md`](../rules/task-orchestration.md) §二第 2 步、
[`../rules/plan-before-execute.md`](../rules/plan-before-execute.md)。

子计划总纲：[`editorconfig-plans/overview.md`](editorconfig-plans/overview.md)。

## 1. 目标与非目标

### 1.1 目标

1. 新增 L0 UI-free 单文件解析模块 `../../yate/editorconfig.py`：解析 `.editorconfig` INI 子集、root 链、完整 EditorConfig glob、按目录缓存，只产纯数据，不含任何应用逻辑。
2. 在 L1 `../../yate/session.py` 打开 buffer 时按文件路径套用覆盖值；在 L0 `../../yate/editor_core/document.py` 保存出口按序执行 per-file 保存策略；未命中任何 `.editorconfig` 时既有打开/编辑/保存路径与现状**逐字一致**。
3. 落实 §4 优先级契约：缩进、参考列宽、保存策略为 `.editorconfig` 显式值 > yaterc 全局/内置默认；编码与 EOL 为已存在文件探测结果 > `.editorconfig` > yaterc > 内置默认。
4. 在 L2 状态栏与视图参考列显示 `max_line_length`（数值 / `off`），完全不改变既有 `wrap` 视口折行语义。
5. `../../yate/diagnostics.py` 的 `[config]` 输出标注生效来源（yaterc / editorconfig / 探测）。
6. 同步架构守卫面（`../../.trae/rules/architecture-boundaries.md` 与 `../../tests/test_architecture.py`）、双语手册（`../../yate/docs/` en/zh 同步）、`../../yate/docs/yaterc.en.md` / `../../yate/docs/yaterc.zh.md` 优先级描述与 `../../CHANGELOG.md` / `../../CHANGELOG.zh.md`。

### 1.2 非目标（与 issue §六一致）

- 不支持 IDE 扩展属性（`ij_*`、`spelling_exclusion_words` 等）与 `root` 以外的全局指令；未知属性一律忽略不报错。
- 不支持 `{num1..num2}` 数值区间展开（issue 未要求，避免扩大 glob 复杂度）。
- 不为无路径 buffer（`enew`、`Document(None, ...)`）应用 `.editorconfig`。
- 不做保存时自动 reindent / 按 `indent_style` 转换已有缩进字符。
- 不改双语手册既有章节语义；仅在 `../../yate/docs/` 新增/补充 EditorConfig 说明。
- 不新增 `:set` 选项、不改 `OPTION_SPECS` 域、不新增 Protocol / `TYPE_CHECKING` / `Any`。
- 不在 `:saveas` / `session.retarget` 后重新解析 `.editorconfig`（既有路径按打开时解析结果保留，记为已知边界）。

## 2. 调研事实清单（文件:行号，全部来自实际代码）

> 相对路径以本文件所在目录 `.trae/documents/` 为基准。

| 事实 | 位置 | 对方案的约束 |
|---|---|---|
| `YateConfig.tab_width = 4`、`use_spaces = True` | `../../yate/config.py:146-147` | 内置缩进默认，作为 `.editorconfig` 未命中时的回退值 |
| `YateConfig.wrap = False`（视口宽度软换行） | `../../yate/config.py:177-182` | `max_line_length` 不得触碰该开关与 `wrap_layout.py` 的折行语义 |
| `tab_width` 域 `(1, 16)`、`settable=False` | `../../yate/config.py:435-445` | `.editorconfig` 的 `indent_size` / `tab_width` 合法域同为 1..16；`:set tab_width` 实际不可设置（issue 文字为泛指，保持 `:set` 现状） |
| `use_spaces` `settable=False` | `../../yate/config.py:446-455` | 同上 |
| `fileformat` 域 `("CRLF", "LF")`，`rc_visible=False` | `../../yate/config.py:664-674` | `YateConfig` 无 `fileformat` 字段（`../../yate/config.py:131-239`）；yaterc 级编码/EOL 实际只有内置默认 `utf-8` / `\n` 与 `:set` 当前文档值 |
| `fileencoding` 域 6 项（无 `latin1`），`rc_visible=False` | `../../yate/config.py:675-686` | 决定忽略 `charset = latin1` |
| 上述 6 项候选被单测钉死 | `../../tests/test_set_encoding_options.py:160-165` | 若扩展域加入 `latin1` 会破坏既有断言，故明确忽略 |
| `:set` 分发走 `SET_OPTION_INDEX` / `SET_APPLY` | `../../yate/commands.py:575-606`、`../../yate/commands.py:64-71`、`../../yate/commands.py:230-239` | `:set fileformat` / `fileencoding` 只改当前 `Document`，保持不动 |
| `Editor.set_fileformat` → `doc.set_eol` | `../../yate/editor.py:846-851` | `:set` 语义不变，`.editorconfig` 只在打开时套用 |
| `Editor.set_fileencoding` → `doc.encoding` | `../../yate/editor.py:853-858` | 同上 |
| `EditorSession.make_buffer` / `apply_buffer_options` 统一套用 yaterc 缩进 | `../../yate/session.py:360-371` | 新增 `apply_editorconfig` 在其后叠加 per-file 覆盖 |
| `EditorSession.open`：`path.exists()` 分支调用 `_open_sized`，否则 `Document(path, make_buffer())`，随后 `apply_buffer_options` | `../../yate/session.py:385-407`（尤其 398-402） | 用 `path.exists()` 区分「探测结果」与「新建 buffer」，这是 §3.3 编码/EOL 优先级的判据 |
| `EditorSession.open_async` 同形 | `../../yate/session.py:409-433`（尤其 424-428） | 异步路径必须同步套用，零分叉 |
| `EditorSession.new_buffer` / `close_active` / `close_under` 创建 `Document(None, ...)` | `../../yate/session.py:461-467`、`521-543`、`545-573` | 无路径 buffer 不套用 `.editorconfig` |
| `EditorSession.retarget` 仅改 `doc.path` | `../../yate/session.py:575-585` | 不重解析，记为边界 |
| `Document.__init__` 暴露 `encoding`、`eol`、`eol_mixed`、`_original_eols` | `../../yate/editor_core/document.py:47-106`（尤其 62、77-84） | 新增 `trim_trailing_whitespace` / `insert_final_newline` / `max_line_length` / `editorconfig_sources` 字段，默认 `None` / `()` 保证零回退 |
| `Document.open` 探测编码与主导 EOL、混合 EOL 行尾表 | `../../yate/editor_core/document.py:110-130` | 已存在文件探测结果不动 |
| `Document.open_chunked` 文件头探测编码与 EOL | `../../yate/editor_core/document.py:137-169` | 大文件同样走探测 > editorconfig 规则 |
| `Document.set_eol` 清除 `eol_mixed` 与 `_original_eols` | `../../yate/editor_core/document.py:181-189` | `:set fileformat` 保持原语义 |
| `Document.save` 出口：`text = self.buffer.get_text()` → 混合 EOL 回放或 `self.eol` 转换 → `encode_text` | `../../yate/editor_core/document.py:341-451`（尤其 394、401-412） | 在 394 后插入「去尾随空白 → 处理末尾换行」，并在启用策略时跳过 `_original_eols` 无修改回放；编码写出 412 不动 |
| `decode_bytes` BOM → 固定候选顺序；`encode_text` 按 BOM 表加前缀 | `../../yate/editor_core/encoding.py:19-26`、`69-92`、`115-123` | charset 映射目标必须落在既有 BOM/域词汇表内 |
| `analyze_eol` / `line_endings` | `../../yate/editor_core/encoding.py:126-169` | 既有 EOL 探测契约不动 |
| `indent_unit(tab_width, use_spaces)` 及 `TextBuffer` 缩进字段 | `../../yate/editor_core/indentation.py:98-106`、`../../yate/editor_core/buffer.py:138-152`、`952`、`961-962` | `.editorconfig` 覆盖 `tab_width` / `use_spaces` 即自动作用于缩进单元 |
| 保存唯一入口 `doc.save()` / `doc.save(path)` | `../../yate/flows/document_flows.py:501`、`568` | 策略在 `Document.save` 出口统一生效，覆盖 `:w`、`:saveas`、`api.save()` |
| `StatusBar.refresh_status` 的 `meta_plain` 与指纹缓存 | `../../yate/editor_components/statusbar.py:188-191`、`217-241` | 追加 `· Col <n>` 并把 `doc.max_line_length` 纳入指纹 |
| `StatusBar` 无 L3 导入，走具体对象注入 | `../../yate/editor_components/statusbar.py:91-134` | 只从 `Document` 读纯数据，不引入新依赖边 |
| `EditorView.render_line` 的 `text_w` / 单元格窗口循环 | `../../yate/editor_components/view.py:576-590`、`733-787` | 在循环内按 `cell_idx - start == max_line_length` 画参考列，完全不改 `_sync_wrap` / `wrap_layout.py` |
| `theme.active().fg_dim` 可用 | `../../yate/editor_components/theme/themes.py:89`、`185` | 参考列用现成主题色，无需改主题表 |
| `DiagnosticsInput` 冻结快照与 `[config]` 节 | `../../yate/diagnostics.py:37-56`、`324-338`；快照构造在 `../../yate/cli.py:532-546` | 给快照加带默认值的字段，向后兼容 `../../tests/test_diagnostics.py:53` |
| 架构层秩表与 UI-free 名单 | `../../tests/test_architecture.py:149-172`、`188-205` | 新增 `("editorconfig.py", 0)` 与 `UI_FREE_FILES` 加 `"editorconfig.py"` |
| 层秩键必须在规则正文出现 | `../../tests/test_architecture.py:1133-1145` | `../../.trae/rules/architecture-boundaries.md` §一 L0 清单必须登记 `editorconfig.py` |
| 守卫表与收集用例双向一致 | `../../tests/test_architecture.py:1147-1175` | 新增 `test_editorconfig_parser_is_l0_ui_free` 必须同批补 §六 #65 行 |
| 既有规则正文 L0 清单 | `../../.trae/rules/architecture-boundaries.md:46-52`、`66-110` | 新叶面登记在 L0 清单和 Mermaid 图 |
| 双语手册索引与优先级描述位置 | `../../yate/docs/README.md:6-13`、`21-31`；`../../yate/docs/yaterc.en.md:101-108`；`../../yate/docs/yaterc.zh.md:92-98` | 新增 `editorconfig.{en,zh}.md` 并同步更新索引与作用域说明 |
| CHANGELOG 由工具生成，存在 `[Unreleased]` 与 `check` 门禁 | `../../CHANGELOG.md:1-6`、`../../tools/changelog/cli.py:1-20`、`252` | 执行阶段用 `python -m tools.changelog generate --root-only` + `zh-commit` 补记，不手改已发布段 |
| 仓库自带 `.editorconfig` 含 `root = true`、`[*]`、`[*.{py,pyi,spec,example}]`、`[lua.example]`、`[*.md] trim_trailing_whitespace = false`、`[*.{bat,cmd}] end_of_line = crlf` | `../../.editorconfig:14-81` | 是现成的 root 链/glob/节顺序回归样本；也意味着仓库内文件保存会命中策略，需在验收中确认既有测试不回退 |

## 3. 总体设计

### 3.1 分层与数据流

```mermaid
flowchart TD
    subgraph L4["L4 外壳"]
        CLI["cli.py：--diag 注入快照"]
    end
    subgraph L3["L3 调度"]
        DIAG["diagnostics.py：来源标注"]
        FLOWS["flows/document_flows.py：doc.save()"]
    end
    subgraph L2["L2 组件"]
        SB["statusbar.py：Col <n>"]
        VIEW["view.py：参考列标尺"]
    end
    subgraph L1["L1 会话与模型"]
        SES["session.py：open / open_async<br/>apply_editorconfig()"]
    end
    subgraph L0["L0 叶子"]
        EC["editorconfig.py：INI 子集 + root 链 + glob + 目录缓存<br/>EditorConfigValues 纯数据"]
        DOC["editor_core/document.py：策略字段 + save 出口"]
    end

    CLI -->|"只读快照"| DIAG
    DIAG -->|"读取 Document + EditorConfigValues"| DOC
    EC -->|"resolve_editorconfig_values(path)"| SES
    SES -->|"覆盖 buffer / doc 字段"| DOC
    DOC -->|"max_line_length / encoding / eol"| SB
    DOC -->|"max_line_length"| VIEW
    FLOWS -->|"save()"| DOC
```

### 3.2 L0 `yate/editorconfig.py` 公开契约（纯数据，stdlib-only）

| 符号 | 形态 | 职责 |
|---|---|---|
| `EditorConfigSection` | `@dataclass(frozen=True)` | `pattern: str`、`properties: tuple[tuple[str, str], ...]`（键已 lower、值原样） |
| `ParsedEditorConfig` | `@dataclass(frozen=True)` | `path: Path`、`root: bool`、`sections: tuple[EditorConfigSection, ...]` |
| `ResolvedEditorConfig` | `@dataclass(frozen=True)` | `sections: tuple[tuple[Path, EditorConfigSection], ...]`（应用顺序：远→近）、`files: tuple[Path, ...]`（读取顺序：近→远）、`properties: dict[str, str]`（合并后原始值，仅供诊断） |
| `EditorConfigValues` | `@dataclass(frozen=True)` | `use_spaces: bool \| None`、`tab_width: int \| None`、`eol: str \| None`（`"\n"` / `"\r\n"`）、`encoding: str \| None`、`trim_trailing_whitespace: bool \| None`、`insert_final_newline: bool \| None`、`max_line_length: int \| None`、`sources: tuple[Path, ...]`（读过的 root 链文件） |
| `parse_editorconfig(text: str) -> ParsedEditorConfig` | 纯函数 | 解析 INI 子集；`#`/`;` 行注释；节名与键名 `.lower()`；值 `.strip()` 后保留原样大小写；`root` 键的值按 `true` 判定（仅 `root` 特殊，其他值严格大小写敏感）；畸形行忽略不抛异常 |
| `glob_match(pattern: str, rel_path: str, *, case_sensitive: bool = ...) -> bool` | 纯函数 | 完整 EditorConfig glob；`case_sensitive` 默认按 `os.name == "nt"` 取反（Windows 大小写不敏感） |
| `section_matches(pattern: str, rel_path: str, *, case_sensitive: bool = ...) -> bool` | 纯函数 | 不含 `/` 的节名只匹配 basename；含 `/` 的匹配相对 `.editorconfig` 所在目录的 POSIX 路径 |
| `resolve_editorconfig(path: Path, *, case_sensitive: bool \| None = None) -> ResolvedEditorConfig` | 纯查询 | 从 `path.parent` 逐级向上读 `.editorconfig`，遇 `root = true` 停止，到文件系统根；按目录缓存（key = 目录 + `st_mtime_ns` + `st_size`）；返回应用顺序远→近的节列表 |
| `map_editorconfig_sections(resolved: ResolvedEditorConfig) -> EditorConfigValues` | 纯函数 | 按远→近逐节应用 §3.3 映射与域校验；每节 `indent_size = tab` 只对**同节** `tab_width` 求值（缺省 4） |
| `resolve_editorconfig_values(path: Path) -> EditorConfigValues` | 组合纯函数 | `map_editorconfig_sections(resolve_editorconfig(path))` |
| `clear_cache() -> None` | 清理 | 清空全局解析缓存，供测试与用户显式改配置后使用 |

**glob 实现要点**（全部在单文件内，预计 380–460 行，远低于 800 行阈值）：
1. `_expand_braces(pattern: str) -> list[str]`：递归解析 `{a,b}`（支持嵌套与 `\` 转义），上限 256 个展开分支防指数爆炸；超限分支返回空列表 = 不匹配。
2. `_glob_to_regex(expanded: str) -> re.Pattern[str]`：`**` → `.*`、`*` → `[^/]*`、`?` → `[^/]`、`[!...]` → 排除 `/` 的取反字符类、`[...]` → 字符类（含范围）、`\x` → `re.escape(x)`；`re.fullmatch` 锚定；`lru_cache(maxsize=512)` 缓存编译结果。
3. 大小写不敏感分支统一对 pattern 与 rel_path 做 `.casefold()` 后再匹配（Windows 语义）。

### 3.3 属性映射与域校验（唯一事实来源）

| EditorConfig 属性 | 目标字段 | 规则（值大小写敏感） |
|---|---|---|
| `indent_style` | `use_spaces` | `"space"` → `True`；`"tab"` → `False`；其他忽略 |
| `indent_size` | `tab_width` | 1..16 整数 → 该值；`"tab"` → 同节 `tab_width`（合法 1..16）否则 `4`；非法忽略 |
| `tab_width` | `tab_width` | 1..16 整数 → 该值；非法忽略。与 `indent_size` 同节并存且两者均为合法数值时，**取同节显式 `tab_width`**（显示宽度声明更明确），随后该节的 `indent_size` 不再覆盖 |
| `end_of_line` | `eol` | `"lf"` → `"\n"`；`"crlf"` → `"\r\n"`；`"cr"` 与其他忽略 |
| `charset` | `encoding` | `"utf-8"`→`"utf-8"`、`"utf-8-bom"`→`"utf-8-sig"`、`"utf-16le"`→`"utf-16-le"`、`"utf-16be"`→`"utf-16-be"`；`"latin1"` 与其他忽略（域扩展会破坏 `../../tests/test_set_encoding_options.py:160-165`） |
| `trim_trailing_whitespace` | `trim_trailing_whitespace` | `"true"` → `True`；`"false"` → `False`；其他忽略；未声明 → `None` |
| `insert_final_newline` | `insert_final_newline` | `"true"` → `True`；`"false"` → `False`；其他忽略；未声明 → `None` |
| `max_line_length` | `max_line_length` | 正整数 → 该值；`"off"` → `None`（显式清除先前远端节的数值）；其他忽略；不自动折行 |

### 3.4 优先级契约与保存管线

```
缩进 / 参考列宽 / 保存策略：
    .editorconfig 命中节显式值  >  yaterc 全局值 / 内置默认
编码 / EOL：
    已存在文件探测结果  >  .editorconfig charset / end_of_line  >  yaterc 内置默认 / :set
```

```mermaid
flowchart TD
    OPEN["EditorSession.open / open_async(path)"] --> DET{"path.exists() ?"}
    DET -->|"是：Document.open / open_chunked"| PROBED["探测编码 + 主导 EOL（不动）"]
    DET -->|"否：Document(path, make_buffer())"| NEWBUF["yaterc 默认 tab_width / use_spaces / utf-8 / LF"]
    PROBED --> APPLY["apply_buffer_options()<br/>再 apply_editorconfig(doc, detected)"]
    NEWBUF --> APPLY
    APPLY -->|"缩进 / 参考列宽 / 保存策略"| OVERRIDE["editorconfig 显式值覆盖"]
    APPLY -->|"仅 detected=False 时"| CODEC["charset / end_of_line 覆盖 doc.encoding / doc.eol"]
    OVERRIDE --> SAVE["Document.save(): 去尾随空白 → 末尾换行 → EOL 转换 → encode_text"]
    CODEC --> SAVE
```

`Document.save` 出口顺序（在 `../../yate/editor_core/document.py:394` 之后、`401-412` 之前）：
1. 若 `trim_trailing_whitespace is True`：`"\n".join(line.rstrip(" \t") for line in text.split("\n"))`（仅去空格/tab，不触碰缩进与行内空白）。
2. 若 `insert_final_newline is True`：`text = text.rstrip("\n") + "\n"`（空文本得 `"\n"`）；若为 `False`：`text = text.rstrip("\n")`。`None` 不动。
3. 仅当两个保存策略均为 `None` 时保留既有 `_original_eols` 无修改混合 EOL 回放（401-409）；否则按 `self.eol` 转换（410-411）。
4. `encode_text(text, self.encoding)`（412）不动。
5. 不改变 `self.buffer` 文本与 `self._saved_edits` 语义（保存时策略只改落盘字节，符合 issue §五）。

## 4. 备选方案与否决理由

| 备选 | 否决理由 |
|---|---|
| 采用第三方 `editorconfig` PyPI 包 | 引入新运行依赖、破坏 L0 stdlib-only 叶面与零上层依赖约束；且第三方包输出含应用语义，不满足「解析器只产纯数据」 |
| 把解析与 buffer 套用合并在 `yate/editorconfig.py` | 违反 R4/R12 与 issue §3.1「解析器不含应用逻辑」；单文件混合 I/O 解析与模型修改，职责不单一，架构测试无法钉住纯 L0 |
| 把策略放在 `DocumentFlows.save` 而非 `Document.save` | 会遗漏 `api.save()` / `diff/screen.py:541` / 直接 `Document.save()` 调用，无法保证「统一在 `Document.save` 出口」 |
| 扩展 `OPTION_SPECS.fileencoding` 域纳入 `latin1` | 破坏 `../../tests/test_set_encoding_options.py:160-165` 钉死的 6 项候选；issue 明确允许「否则忽略」 |
| 用 `configparser.ConfigParser` 直接解析 | `ConfigParser` 会把键名小写化（虽符合需求）但默认做 `%` 插值、不支持 `[!abc]` 节名保护与 INI 子集容错，且对 `=` 前后空白与行注释语义与 EditorConfig 规范有偏差；手写 40 行行解析器更可控 |
| 把 `max_line_length` 接到 `wrap` / `wrap_layout.py` | 直接违反 issue「不自动折行、不改 wrap 语义」；参考列只做视觉标尺与状态栏提示 |
| 将 `DiagnosticsInput` 改为必填新字段 | 破坏 `../../tests/test_diagnostics.py:53` 与 `../../yate/cli.py:539` 既有构造；带默认值字段可零破坏扩展 |

## 5. 风险清单与回滚路径

| 风险 | 等级 | 证据 / 触发场景 | 缓解与回滚 |
|---|---|---|---|
| 仓库自带 `.editorconfig` 的 `trim_trailing_whitespace=true` / `insert_final_newline=true` 改变仓库内文件保存字节 | 中 | `../../.editorconfig:16-20`；既有测试若经 `session.open` 打开仓库内文件再保存 | 未命中策略时零改动；wave-2 验收跑全量 `pytest`；若某既有测试被影响，按测试语义显式设置 `doc.trim_trailing_whitespace = None` / `insert_final_newline = None`，不放宽断言 |
| 目录缓存导致测试中修改/删除 `root = true` 后读到旧内容 | 中 | issue §4 反例演练 | 缓存 key 含 `(mtime_ns, size)` 且提供 `clear_cache()`；反例测试显式调用 `clear_cache()` |
| glob 括号嵌套引发指数回溯 | 中 | `{a,b}` 嵌套可组合爆炸 | `_expand_braces` 上限 256 分支；超限视为不匹配，保证打开大项目不卡死 |
| 混合 EOL / BOM 往返被保存策略破坏 | 高 | `../../yate/editor_core/document.py:401-412`、`../../yate/editor_core/encoding.py:115-123` | 策略仅在启用时跳过 `_original_eols` 回放，EOL 转换与编码写出完全复用既有代码；端到端用例覆盖 CRLF、混合 EOL、UTF-8 BOM、UTF-16 |
| 架构守卫新增后 `test_rule_guard_table_covers_collected_cases` / `test_layer_ranks_keys_appear_in_rule_text` 判红 | 中 | `../../tests/test_architecture.py:1133-1175` | 子计划 a 同批改 `_LAYER_RANKS`、`UI_FREE_FILES`、规则 §一 L0 清单与 §六 #65 行并运行架构测试 |
| 英文/中文文档或 CHANGELOG 不同步 | 低 | `../../yate/docs/README.md`、`../../CHANGELOG.md` | wave-4 统一落盘 en/zh 成对文件 + 执行 `python -m tools.changelog check` |
| `editor.py` 豁免文件净增超 50 行预算 | 低 | `../../.trae/rules/architecture-boundaries.md:280-285` | 本方案**不修改** `yate/editor.py`，完全规避该预算 |

回滚路径：每个子计划对应一笔独立提交（按 `../../.trae/rules/git-commit-message.md` 与 `task-orchestration.md` §二提交纪律），回滚按 `git revert <hash>` 单笔逆序执行；纯文档子计划 e 可独立回滚且不影响代码。禁止强推或硬重置。

## 6. 子计划与波次概览

| 子计划 | 波次 | 主题 | 独占文件 |
|---|---|---|---|
| [a](editorconfig-plans/editorconfig-parser-plan-a.md) | wave-1 | L0 解析器 + 架构守卫登记 | `yate/editorconfig.py`、`tests/test_editorconfig.py`、`tests/test_architecture.py`、`.trae/rules/architecture-boundaries.md` |
| [b](editorconfig-plans/editorconfig-application-plan-b.md) | wave-2 | Document 保存策略 + Session 应用与优先级 | `yate/editor_core/document.py`、`yate/session.py`、`tests/test_editorconfig_application.py` |
| [c](editorconfig-plans/editorconfig-display-plan-c.md) | wave-3 ∥ | 状态栏 / 参考列显示 | `yate/editor_components/statusbar.py`、`yate/editor_components/view.py`、`tests/test_editorconfig_display.py` |
| [d](editorconfig-plans/editorconfig-diagnostics-plan-d.md) | wave-3 ∥ | diagnostics 来源标注 | `yate/diagnostics.py`、`yate/cli.py`、`tests/test_diagnostics.py` |
| [e](editorconfig-plans/editorconfig-docs-plan-e.md) | wave-4 | 双语手册 + yaterc 优先级 + CHANGELOG | `yate/docs/editorconfig.{en,zh}.md`、`yate/docs/README.md`、`yate/docs/yaterc.{en,zh}.md`、`CHANGELOG.{md,zh.md}` |

波次依赖、Mermaid 图、文件独占矩阵与共用验收契约见 [`editorconfig-plans/overview.md`](editorconfig-plans/overview.md)。

## 7. 全量验收命令（主代理收尾门禁）

在 worktree 根目录执行，解释器统一 `.venv\Scripts\python.exe`：

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

通过判定：全部退出码 0、覆盖率 ≥ 75%、冒烟基线无漂移。时序 flake 用 `-n 1` 复核并修用例，不得记成偶发。

## 8. 未解决项 / 实现阶段细化点

1. `indent_size` 与 `tab_width` 同节并存的「更明确声明」已在 §3.3 裁定为显式数值 `tab_width` 优先；若评审提出不同口径，需在批准前回填本节。
2. `root = true` 的 `true` 按大小写不敏感判定（EditorConfig core 惯例如此），其余所有属性值严格大小写敏感；如验收要求 `root = TRUE` 无效，改为精确 `"true"` 即可（单测已覆盖该分支）。
3. `:saveas` / `session.retarget` 后是否重新解析 `.editorconfig` 属非目标，若后续有需求单独立项。
4. 任务分析阶段不运行测试（按角色剧本 §74）；`.venv` 已就绪且 `import yate` 指向 worktree 内路径，所有实测由执行者按各子计划命令完成。

## 9. 执行回填与偏离记录（2026-12-26 无人值守闭环）

### 9.1 实测门禁（主代理亲自执行，均退出码 0）

| 命令 | 实测结果 | 退出码 |
|---|---|---|
| `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| `.venv\Scripts\python.exe -m pytest tests/ -q -n auto` | 全绿（4644 passed, 10 skipped） | 0 |
| `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` | 65 passed（含新守卫 #65） | 0 |
| `.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto` | 分支覆盖率 **92.87%**（≥75），4644 passed, 10 skipped | 0 |
| `.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4` | 129/129 scenarios, 1579/1579 checks | 0 |
| `.venv\Scripts\python.exe -m tools.changelog check` | released changelog sections are up to date | 0 |

评审：`code-review-expert`（`glm-5.3-flash`）两轮。R1 `REQUEST_CHANGES`（1 MAJOR / 6 MINOR），R2 `APPROVE`（0 BLOCKER / 0 MAJOR / 2 MINOR）；R2 的 2 条 MINOR 亦已当轮修复。分支共 17 笔代码/文档提交（`d83a6f3c`..`e9b2bb1f`），另加计划文档回填 1 笔。

### 9.2 偏离计划与实测依据

1. **子计划 a §4.2 用例 6**：删除 `inner/.editorconfig` 的 `root = true` 时同时移除该节 `indent_size = 2`，否则按远→近覆盖顺序结果仍为 2，与「上层 `indent_size = 8` 重新生效」断言互斥。未改覆盖优先级，未放宽断言。
2. **子计划 b §3.1 第 3 步**：混合 EOL 回放条件不因保存策略启用而禁用，改为按 `original is not None and not self.modified and len(original) == len(text.split("\n"))` 判定；实测 `test_save_policy_handles_mixed_eol_file_without_noop_replay` 得 `b"a\r\nb\nc\r\n"`，不破坏混合 EOL 往返。
3. **子计划 b §4 用例 9/10**：Windows 下 `Path.write_text` 将 `\n` 转为 `\r\n`，fixture 改用 `write_bytes` 写入计划指定的精确 LF 字节；断言与产品逻辑未改。
4. **子计划 c §4 五处测试文本订正**：状态栏位置段恒含 `Ln 1, Col 1`，断言改为 `" · Col "` / `" · Col 80"`；`"abcdef"` 中 `"f"` 索引为 5；私有 `view._wrap` 违反 pyright strict 改用公开 `view.virtual_size.height`；`size=(40,10)` 收窄使 60 字符行软换行生效；`Editor` 无 `view` 属性改用 `app.query_one(EditorView)`。参考列条件收紧为 `ch == " "`，避免宽字符次半格 `ch == ""` 被覆盖；`view.py` 保持 989 行以满足 #46 守卫。
5. **子计划 d §3.1**：`field(default_factory=dict[str, str])` 满足 pyright strict；用例 4 用 `str(Path("/demo/.editorconfig"))` 适配 Windows 路径并加载 `tab_width = 2` 的 yaterc 夹具。计划称 `_KV_LINE_RE` 不匹配 4 空格缩进与既有 `tests/test_diagnostics.py:459-471` 实测不符，按计划输出格式实现并登记该计划文本事实错误。
6. **子计划 e §4 / §3.3**：`tests/test_docs.py` 不存在，验收命令改为 `tests/test_docs_index.py`；CHANGELOG 不手工编辑生成文件，而是用 `git reset --soft c4ec53c9` 后按原语义重新提交 4 笔 feat 标题附 `(issue IL6AT1)`，再运行 `tools.changelog generate --root-only` 生成对应条目；`yaterc.en.md:219` / `yaterc.zh.md:197` 的既有死链 `../editor_components/theme.py` 按「既有章节语义一字不改」登记为存量观察项。
7. **评审迭代修复**：M-1 `wait_until` 轮询替代 resize 后单次 `pause()`；m-1 `utf-8-sig` 剥离 BOM；m-2 `MAX_CACHED_DIRS=256` LRU + `cache_size()`；m-3 删除 `Document` 上无生产读取点的两个 provenance 字段；m-4 `option_sources_for_path` 单次 `resolve_editorconfig` 并删除未使用 `config` 参数；m-5/m-6 双语手册对齐混合 EOL 回放措辞与 `· Col <n>` 段说明；R2 2 MINOR 修复前导 `/` 锚定与 102 字符行，并补软折行续行屏幕锚定测试。
8. **本地历史重写**：为让 CHANGELOG 生成器产出 `IL6AT1` 条目，对本地未推送的工作分支执行 `git reset --soft c4ec53c9` 并按原语义重提 5 笔提交（无硬重置、无强制推送、文件树语义不变）。

### 9.3 存量债务（非本分支引入，另案登记）

并行覆盖率口径下 `tests/test_app_panes.py`、`tests/test_pty_proc.py`、`tests/test_release_tool.py`、`tests/test_release_cli.py`、`tests/test_app_find_replace.py` 等文件曾出现负载时序失败（`-n 1` 复核全绿），相关实现与用例均不在本分支 diff，归类为 master 既有负载时序债务，需另案将用例 `wait_until` 化，不得记成偶发。

## 9.4 合并前 pr-review 修复回填（2026-12-27）

来源：[2026-12-27-pr-review-editorconfig.md](../reviews/2026-12-27-pr-review-editorconfig.md)（0 BLOCKER / 1 MAJOR / 3 MINOR）。

| 发现 | 处置 | 落点 |
|---|---|---|
| MAJOR：`[]]` / `[]-]` POSIX 首 `]` 被当类结束符，产生空类 `[]` 触发 `re.PatternError` 崩打开路径 | 类扫描把 `[` / `[!` 后的首个 `]` 当字面成员；`_glob_to_regex` 对 `re.error` 兜底告警并返回 `(?!)` 永不匹配，覆盖 `[!]` / `[z-a]` 等畸形 glob | `yate/editorconfig.py`、`tests/test_editorconfig.py`（4 条回归用例先红后绿） |
| MINOR：`root` 在节内仍翻文件级根旗标 | `root` 限定前导段生效，节内 `root` 忽略，链上遍历不被节属性截断 | `yate/editorconfig.py`、`tests/test_editorconfig.py` |
| MINOR：`[!]` 编译成 `[^/]` 匹配一切 | 随首 `]` 字面成员规则变成未闭合字面量 `[!]`，不再匹配任意字符 | 同上 |
| MINOR：参考列按单元格计数，Tab / 宽字符与字符数不等 | 按子计划 c 钉死的「可见行起始后单元格」口径实现（含软折行续行屏幕锚定测试）不改动产品代码，改为在双语 `editorconfig` 手册「限制」段登记该近似 | `yate/docs/editorconfig.{en,zh}.md` |

修复后主代理亲跑全量门禁（worktree venv，均 exit 0）：pyright 0 errors / 0 warnings；`pytest tests/ -q -n auto` 全绿；架构 65 passed；分支覆盖率 92.89%（≥75%）；冒烟 129/129 scenarios；`tools.changelog check` 0。评审记录已登记于 [评审索引](../reviews/README.md)。

### 9.5 第二轮 pr-review 追加 MINOR 闭环（2026-12-27）

同日复审（0 BLOCKER / 0 MAJOR / 2 MINOR）新发现并当轮闭合：

| 发现 | 处置 | 落点 |
|---|---|---|
| 字符类内字面 `[` / `&` / 连续 `--` 使 `re.compile` 发出 `FutureWarning`（嵌套集合 / 集合差） | 类体转义 `[`、`&` 及非区间 `-`；区间 `-` 保留不转义 | `yate/editorconfig.py`、`tests/test_editorconfig.py` |
| 900 层嵌套花括号突破 Python 递归深度，`glob_match` 抛 `RecursionError` 崩打开路径 | 新增 `_MAX_BRACE_DEPTH=32`，`_expand_braces` / `_expand_alternatives` 传递递归 `depth`（局部配对计数改名 `balance` 避免遮蔽），超限返回 `[]` 不匹配 | 同上 |

2 条回归用例先红后绿；66429 组 glob 模糊模式零 FutureWarning、零异常。终态全量门禁（均 exit 0）：pyright 0 / `pytest -n auto` 全绿 / 架构 65 / 分支覆盖率 92.92% / 冒烟 129/129·1579/1579 / `tools.changelog check` 0。
