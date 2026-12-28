# 子计划 e — 双语手册、yaterc 优先级与 CHANGELOG（wave-4）

主计划：[`../editorconfig-plan.md`](../editorconfig-plan.md) · 总纲：[`overview.md`](overview.md) ·
issue：`IL6AT1` §七。本文件内仓库相对路径以 `.trae/documents/editorconfig-plans/` 为基准。

## 1. 输入

- 已定稿的四波行为（主计划 §3.2–§3.4、子计划 a–d）：
  - L0 解析模块 `../../../yate/editorconfig.py` 与 `.editorconfig` 支持属性全集；
  - 优先级契约（缩进/参考列宽/保存策略 `.editorconfig` > yaterc；编码/EOL 探测 > `.editorconfig` > 内置默认）；
  - `max_line_length` 只作状态栏 `Col <n>` 与视图参考列，不改 `wrap`；
  - 保存策略顺序与未命中时零回退；`diagnostics.py` 来源标注。
- 既有文档事实：
  - `../../../yate/docs/README.md:6-13`（英文索引）、`21-31`（中文索引）；
  - `../../../yate/docs/yaterc.en.md:101-108`（Option scope）、`../../../yate/docs/yaterc.zh.md:92-98`（选项作用范围）；
  - `../../../yate/docs/yaterc.en.md:3` / `yaterc.zh.md:3` 的双语互链格式；
  - `../../../CHANGELOG.md:1-6` / `CHANGELOG.zh.md:1-6` 的生成声明与 `../../../tools/changelog/cli.py:1-20`、`252`；
  - `../../../.trae/rules/doc-conventions.md:67-72`（双语同增同改）、`74-78`（根级文档）、`80-94`（相对路径引用）。

## 2. 独占文件清单

| 文件 | 操作 | 备注 |
|---|---|---|
| `../../../yate/docs/editorconfig.en.md` | 新建 | 英文 EditorConfig 支持说明 |
| `../../../yate/docs/editorconfig.zh.md` | 新建 | 中文对应版（同步、硬约束） |
| `../../../yate/docs/README.md` | 修改 | en/zh 两个索引列表各加一行 |
| `../../../yate/docs/yaterc.en.md` | 修改 | 选项作用域补优先级说明与互链 |
| `../../../yate/docs/yaterc.zh.md` | 修改 | 同步中文优先级说明与互链 |
| `../../../CHANGELOG.md` | 修改 | 通过生成器补记 `[Unreleased]` 新功能条目 |
| `../../../CHANGELOG.zh.md` | 修改 | 同步中文条目 / `zh_overrides.json` 译文（见 §3.3） |

其他文件一律只读；**禁止修改** `../../../yate/resources/manual.en.md` 与
`../../../yate/resources/manual.zh.md` 既有章节语义（issue §六非目标）。

## 3. 具体修改

### 3.1 `yate/docs/editorconfig.en.md` 与 `editorconfig.zh.md`（新建，成对）

文件头遵循既有双语互链格式：
- 英文：`# EditorConfig Support` + `**English** · [中文](editorconfig.zh.md)`；
- 中文：`# EditorConfig 支持` + `[English](editorconfig.en.md) · **中文**`。

两份内容逐节对应，包含：

1. **Overview / 概览**：说明 yate 读取项目 `.editorconfig` 作为 per-file 第二层来源；
   解析器为 L0 UI-free 纯数据模块（相对链接 `[yate/editorconfig.py](../editorconfig.py)`）。
2. **Root chain and precedence / root 链与叠加顺序**：
   从目标文件所在目录逐级向上读，遇 `root = true` 停止；多文件由近及远叠加，
   同一文件内后出现的节覆盖先出现的节；节名与键名大小写不敏感、值大小写敏感；
   相对链接 `[repo .editorconfig](../../.editorconfig)`（注意：`yate/docs/` → 仓库根为 `../..`）。
3. **Supported properties / 支持属性表**（与主计划 §3.3 逐项一致）：
   `indent_style`、`indent_size`、`tab_width`（含同节 `tab_width` 优先与 `indent_size = tab` 缺省 4）、
   `end_of_line`、`charset`（列出 4 个映射值并注明 `latin1` 因 `fileencoding` 域限制被忽略）、
   `trim_trailing_whitespace`、`insert_final_newline`、`max_line_length`（正整数 / `off`，仅参考列与状态栏，不改 `wrap`）。
   域校验：缩进宽度 1..16，非法值忽略回退下一优先级；未知属性（含 `ij_*`）静默忽略。
4. **Priority / 优先级**（与主计划 §3.4 逐字一致的两条链）：
   - 缩进 / 参考列宽 / 保存策略：`.editorconfig` > yaterc / 内置默认；
   - 编码与换行符：已存在文件探测结果 > `.editorconfig` > yaterc 内置默认 / `:set`。
   说明 `:set fileformat` / `:set fileencoding` 仍作用于当前文档；无路径 buffer（`enew`）不应用。
5. **Save pipeline / 保存管线**：去行尾空格与 tab → 处理末尾换行 → 按 `Document.eol` 转换 → 编码写出；
   仅写盘字节、不改 buffer 内容与 dirty 状态；未命中 `.editorconfig` 时行为与旧版一致。
6. **Diagnostics / 诊断**：`yate --diag` 的 `[config]` 节给出 `editorconfig chain` 与 `option sources`
   （`yaterc` / `editorconfig` / `detected`）。
7. **Glob syntax / glob 语法**：`*`、`?`、`**`、`[abc]` / `[!abc]`、`{a,b}`（含嵌套）、`\` 转义；
   无 `/` 节名只匹配文件名，含 `/` 相对 `.editorconfig` 目录；Windows 大小写不敏感。
8. **Limitations / 限制**：不支持 IDE 扩展属性、不支持数值区间 `{1..3}`、不做保存时 reindent、
   不在 `:saveas` / 重命名后重新解析。

以上括号内 `../editorconfig.py` / `../../.editorconfig` 是**新建文档所在目录 `yate/docs/` 下的链接基准**；
所有仓库内链接必须使用相对路径（`doc-conventions.md` §五），禁止盘符或仓库根绝对路径。

### 3.2 `yate/docs/README.md`、`yaterc.en.md`、`yaterc.zh.md`

1. `yate/docs/README.md`：
   - 英文列表（6-13）在 `- `extensions.*.md`` 之前插入
     `- `editorconfig.*.md` -- per-file EditorConfig support and precedence;`；
   - 中文列表（21-31）对应位置插入
     `- `editorconfig.*.md` -- 按文件生效的 EditorConfig 支持与优先级；`。
2. `yaterc.en.md` 在 `101-108` 的 `Option scope` 条目之后（约 `108` 行后）新增一个短小节：
   ```markdown
   ### Interaction with `.editorconfig`

   `tab_width` / `use_spaces` are the global fallback: a matching `.editorconfig`
   section overrides them per file.  `fileencoding` and `fileformat` are applied
   per document; for existing files the probed encoding and EOL outrank
   `.editorconfig`, while new buffers use `.editorconfig` `charset` /
   `end_of_line` before the built-in defaults.  Save policies
   (`trim_trailing_whitespace`, `insert_final_newline`) and `max_line_length`
   also come from `.editorconfig` per file.  See
   [EditorConfig Support](editorconfig.en.md).
   ```
3. `yaterc.zh.md` 在 `92-98` 的「选项的作用范围」条目之后（约 `98` 行后）同步新增：
   ```markdown
   ### 与 `.editorconfig` 的关系

   `tab_width` / `use_spaces` 是全局回退值：命中的 `.editorconfig` 节按文件覆盖它们。
   `fileencoding` / `fileformat` 作用于当前文档：已有文件的编码与换行探测结果优先于
   `.editorconfig`；新建 buffer 则先取 `.editorconfig` 的 `charset` / `end_of_line`，
   再回退内置默认。保存策略（`trim_trailing_whitespace`、`insert_final_newline`）
   与参考列宽 `max_line_length` 同样按文件来自 `.editorconfig`。
   详见 [EditorConfig 支持](editorconfig.zh.md)。
   ```
   既有章节语义一字不改，仅追加上述说明与互链；两份文件同批更新（双语同步硬约束）。

### 3.3 `CHANGELOG.md` / `CHANGELOG.zh.md`

不改已发布段，按 `../../../tools/changelog/cli.py` 的生成口径补记 `[Unreleased]`：
1. 在 wave-1..4 各笔提交完成后运行：
   `.venv\Scripts\python.exe -m tools.changelog generate --root-only`
   （若需中文译文，用 `python -m tools.changelog zh-commit <hash> "中文摘要"` 写入
   `tools/changelog/zh_overrides.json` 后重新生成；**注意**：该 json 不在本子计划独占清单内，
   若需修改须先回填 `overview.md` 独占矩阵并获批准，默认仅补英文摘要 + 中文 `[缺中文]` 占位，
   与现有 `[Unreleased]` 惯例一致，避免越界）。
2. 验收 `.venv\Scripts\python.exe -m tools.changelog check` 退出码 0。
3. 若生成器因 worktree 缺少完整 git 历史而输出 `SKIP`（退出码 0），则以手工在两份文件头部
   `> ...` 说明之后、`## [0.2.19]` 之前插入 `## [Unreleased]` 段作为兜底，格式与
   `../../../tools/changelog/render.py:58`、`87` 一致：
   - `CHANGELOG.md`：`### Features` + `- ... (issue IL6AT1)`；
   - `CHANGELOG.zh.md`：`### 新功能` + 同条中文（无译文时附 `[缺中文]`）。
   任何兜底都须保持两份文件条目一一对应。

## 4. 验收命令与检查点

```powershell
.venv\Scripts\python.exe -m tools.changelog check
.venv\Scripts\python.exe -m pytest tests/test_changelog_view.py tests/test_docs.py -q
```

手工/脚本核对清单（纯文档变更按 `../../../.trae/rules/misc-rules.md` §三豁免测试门禁）：
1. `editorconfig.en.md` / `editorconfig.zh.md` 同时存在，小节标题与属性表逐项对应；
2. 两份新文档与 `yaterc.en.md` / `yaterc.zh.md` 中所有相对链接均可解析（无盘符、无 `/` 开头仓库根路径）；
3. `yate/docs/README.md` 中英两list 都包含 `editorconfig.*.md`；
4. `CHANGELOG.md` 与 `CHANGELOG.zh.md` 均含 `IL6AT1` 条目，`tools.changelog check` 退出码 0；
5. `yate/resources/manual.en.md` / `manual.zh.md` 零改动。

## 5. 风险与回滚路径

| 风险 | 缓解 |
|---|---|
| 中英文文档漂移 | 同波次同一执行者落盘，按 §4 清单逐节比对 |
| 相对链接层级写错 | `yate/docs/` 内互引写 `editorconfig.zh.md`，指向 `yate/editorconfig.py` 写 `../editorconfig.py`，指向仓库根 `.editorconfig` 写 `../../.editorconfig` |
| changelog 生成器覆盖手工条目 | 一律先跑生成器，再核对 `[Unreleased]`；禁止手改已发布段 |
| `zh_overrides.json` 超出独占清单 | 默认不修改该文件，中文条目按既有 `[缺中文]` 惯例；如确需补译文，先回填 `overview.md` §4 再执行 |

回滚：`git revert` 本子计划对应提交；文档与 CHANGELOG 恢复原状，不影响任何代码行为。
