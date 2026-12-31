# yate 架构与文件结构评审报告

- 日期：2026-12-31
- 基线：`master` @ `15af93a5`（v0.2.20，工作区干净）
- 范围：`yate/` 全部 188 个 Python 模块（54,875 行）＋ `tests/` 233 个测试文件（96,420 行）＋ `tools/` 94 个模块 ＋ `pack/` ＋ 两套 CI 配置 ＋ `pyproject.toml` ＋ `.trae/` 治理语料（rules 8 / documents 686 / reviews 159）＋ 根级双语 README/FEATURES ＋ `yate/docs/` ＋ `yate/resources/`
- 性质：**架构与文件结构评审**。全部结论由本次实测取证支撑（文件扫描、AST 解析、`git` 取证、守卫套件局部执行、命令实跑），未采信任何"文档声称"而未核实的条目；子代理产出逐条复核，4 条不实结论已剔除（见 §5）。
- 行数口径：一律 `splitlines()`，与 `tests/test_architecture.py` 的 `SIZE_EXEMPT_LINE_COUNTS` 同源（实测八项登记值与磁盘逐字相等）。
- 修复排期不入本记录，另见 [architecture-review-fixes-plan.md](../documents/architecture-review-fixes-plan.md)。

---

## 0. 结论摘要

**分层本身没有实质问题；不合理的是仓库的文件构成与"过程信息"的落点。**

正面证据（本次实测，非引用旧结论）：

- `python -m pytest tests/test_architecture.py -q` → **65 passed**，全部守卫绿。
- `UPWARD_EDGES_FROZEN` 为空集（`tests/test_architecture.py:174`），全仓**零向上依赖边**。
- 导入环只有 9 处：2 处是 R6 禁用 `TYPE_CHECKING` 的既定代价（`editor ⇄ editor_compose`、`editor ⇄ editor_dispatch`），其余是包根 re-export 造成的 `pkg ⇄ pkg.sub`。
- `flows/` 层确实没有 Editor / App 句柄：`yate/flows/*.py` 里 `editor: Editor`、`self._ed`、`self.editor` **零命中**（98 处 "editor" 字样全在 docstring 描述注入关系）——拆分是真降耦合，不是换个地方耦合。
- 规则文档引用质量高：`.trae/rules/` 8 个文件共 **192** 处路径型引用，仅 **3** 处不可解析，且 3 处都是刻意的反例（`interfaces.py`、`vim_keymap_review_plan.md`、`review-20260926.md`）。
- `# type: ignore` 实测 7 处、全在 `yate/editor_term/pty_proc.py`，与规则正文 §三.3 逐字一致。

真正的问题集中在三条主线：

| # | 主线 | 一句话 |
|---|---|---|
| 1 | **仓库构成失衡** | `.trae/` 占 52.4% 的受控文件；治理文档行数是产品代码的 2.56 倍，且近 13 天增速是代码的 1.7 倍 |
| 2 | **导览与现实脱节** | README 项目结构段仍指向已删除的 `completion.py` 与已子包化的 `*_flows.py`，漏登记 3,002 行根模块；打包图标工具的默认源文件根本不存在 |
| 3 | **执法面有洞** | widget 耦合冻结只扫 `flows/`（35 条依赖在名单外）；800 行阈值被当成"目标"而非"信号"；函数级体量零预算（最长函数 536 行）；规范正文里的代码行号锚点无人校验 |

---

## 1. 仓库构成实测

### 1.1 受控文件分布（`git ls-files`）

| 区域 | 受控文件数 | 占比 |
|---|---:|---:|
| `.trae/` | **864** | **52.4%** |
| `yate/` | 282 | 17.1% |
| `tests/` | 234 | 14.2% |
| `tools/` | 217 | 13.2% |
| `screenshots/` | 25 | 1.5% |
| 根目录文件 | 12 | 0.7% |
| `pack/` | 7 | 0.4% |
| `.github/` | 3 | — |
| `.codebuddy/` | 2 | — |
| `.workflow/` `typings/` `.vscode/` | 各 1 | — |
| **合计** | **1,649** | 100% |

### 1.2 行数量级

| 内容 | 文件数 | 行数 | 相对产品代码 |
|---|---:|---:|---:|
| `yate/**/*.py` | 188 | 54,875 | 1.00× |
| `tests/*.py` | 233 | 96,420 | **1.76×** |
| `.trae/**/*.md` | 863 | 140,489 | **2.56×** |
| └ `.trae/documents/*.md` | 686 | 115,732 | 2.11× |
| └ `.trae/reviews/*.md` | 159 | 21,603 | 0.39× |

### 1.3 近 13 天增量（自 2026-12-18 起，139 次提交）

| 区域 | 新增行 | 新增文件 |
|---|---:|---:|
| `.trae` | **4,668** | 24 |
| `tests` | 3,257 | — |
| `yate` | 2,749 | 7 |
| `tools` | 356 | — |

治理文档的增量是产品代码的 **1.7 倍**；新增文件数 **3.4 倍**。

### 1.4 `yate/` 包内分布（Python 文件）

| 包 | 文件 | 行数 | 备注 |
|---|---:|---:|---|
| `editor_components/` | 38 | 14,364 | 28 个平铺模块 + 3 子包 |
| **根级单文件模块** | **20** | **9,444** | **占全包 17.2%** |
| `services/` | 25 | 6,420 | 11 平铺 + `extensions/` + `yxp/` |
| `flows/` | 20 | 5,862 | 全部平铺 |
| `editor_core/` | 12 | 4,788 | |
| `editor_lsp/` | 8 | 3,788 | |
| `editor_syntax/` | 7 | 2,843 | |
| `keymaps/` | 6 | 2,690 | 同包跨 L0/L1 |
| `editor_term/` | 5 | 1,774 | |
| `editor_sprites/` | 28 | 1,406 | 其中 `chars/` 25 文件 / 1,059 行 |
| `keyproto/` | 6 | 924 | |
| `extensions/` | 1(.py) | 118 | 另有 2,880 行 Lua 内容 |

跨包依赖密度（文件级 import 计数）：`editor_components → 根级 82`、`flows → 根级 66`、`根级 → flows 41`、`根级 → editor_components 35`、`services → 根级 32`。

扇入 Top：`logs` 74、`session` 33、`paths` 29、`editor_components.theme` 28、`editor_sprites.render` 27。
扇出 Top：`editor` 51、`editor_compose` 48、`editor_sprites.characters` 26、`diagnostics` 18。

---

## 2. 问题清单

### P1-1 打包图标工具的默认源文件不存在；真实资产全仓零引用 ★可复现

| 项 | 内容 |
|---|---|
| 现象 | `python -m tools.pack icon` 是 README 唯一的图标再生成路径，其默认输入指向不存在的文件 |
| 证据 | `tools/pack/icon.py:32` `DEFAULT_SOURCE: Path = repo_root() / "yate" / "yate.jpg"`；`tools/pack/icon.py:67-68` 对不存在的 source 抛 `FileNotFoundError` |
| 复现 | `python -c "from tools.pack.icon import DEFAULT_SOURCE; print(DEFAULT_SOURCE, DEFAULT_SOURCE.is_file())"` → `...\yate\yate.jpg False` |
| 资产实况 | `git ls-files yate` 只有 `yate/yate.png`（无 `.jpg`）；`git grep -n "yate\.png"` → **全仓 0 命中**（含 `.trae`） |
| 文档连带 | `README.md:395`、`README.md:401`、`README.zh.md:399`、`README.zh.md:404`、`tools/pack/cli.py:5`、`tools/pack/cli.py:51`、`tools/pack/cli.py:61`、`tools/pack/icon.py:5` 全部照抄 `yate/yate.jpg` |
| 为何没被发现 | `tests/test_pack_icon.py` 只有 3 个用例（`:70/:84/:98`），全部用 `tmp_path / "yate.jpg"` 自造输入，从不校验 `DEFAULT_SOURCE` |
| 影响 | 提交 `d30e9b0c` 换 logo 时把 `.jpg` 改成 `.png`，工具与 4 处文档没跟上。`pack/_common.py:27-28` 声明 `yate.ico` 由该命令生成——即打包链的**再生能力已断**，只因 `.ico` 已提交才没红 |

### P1-2 README / FEATURES 项目结构段与代码现实脱节（双语两份同错）

README 是仓库唯一的结构导览，其 "Project layout" 段：

| 位置 | 内容 | 现实 |
|---|---|---|
| `README.md:280` / `README.zh.md:297` | `completion.py # completion orchestration: debounce, LSP/buffer query, popup` | `yate/completion.py` **不存在**（该注释是 `yate/flows/completion_flows.py` docstring 原文；现存活点是 `editor_components/completion.py` 与 `editor_core/completion.py`） |
| `README.md:285-286` / `README.zh.md:302-303` | `*_flows.py # per-area operation flows driven by Editor: document / extension / prompt / shell / window` | 根级**无** `*_flows.py`；实为 `yate/flows/` 包，20 文件 / 5,862 行；README 通篇未出现 `flows/`。且 `*_flows.py` 这一 glob 也盖不住 `yate/flows/lsp_sync.py` |
| 结构段缺失 | — | 7 个真实根模块共 **3,002 行**未登记：`editor_compose.py`(787)、`editor_dispatch.py`(302)、`session_snapshot.py`(483)、`editorconfig.py`(515)、`yaterc.py`(221)、`yaterc_options.py`(639)、`dist_meta.py`(53)。对照：规则正文 §一 **全部点名**，即规则是新的、README 是旧的 |
| `README.md:262` / `README.zh.md:279` | `extensions/ # bundled extension: python_lsp (built-in LSP) + *.py.example templates` | 同目录另有 **2,880 行 Lua**（`nethack.lua` 786、`pacman.lua` 747、`tetris.lua` 577、`snake.lua` 424、`_yate.lua` 398、`_yate.d.lua` 208、`lib/` 940 行引擎、`games.lua` 25），结构段一字未提；`yatesh_syntax.py.example` 与 `lua.example` 也未列 |
| `README.md:203` "every `*.py` in `yate/extensions/` auto-loads" / `README.zh.md:226` 同义句 | 只说 `*.py` | `yate/services/extensions/loader.py:96` 实为 `[*directory.glob("*.py"), *directory.glob("*.lua")]`——`.lua` 同样自动装载。**这是行为描述失真，不只是清单缺项**（游戏本身在 `yate/docs/games.*.md` 与 `screenshots/README.md:163` 有文档） |
| `README.md:265-266` / `README.zh.md:282-283` | `docs/ # bilingual docs: yaterc config, extension API, themes, LSP recipes, games, which-key` | `yate/docs/` 实有 **9** 个主题，清单只列 6 个，漏 `editorconfig`、`file-manager`、`git` |
| `README.md:289-290` / `README.zh.md:306-307` | `tools/ # maintenance tooling: changelog, release, smoke_test, pack, screenshots` | `tools/` 实有 **9** 个子包，漏 `docs`、`mdlint`、`translate`、`yxp` |
| `FEATURES.md:180-181` / `FEATURES.zh.md:149` | 英文列 6 个主题；中文写死「yaterc/扩展/LSP/主题/which-key/games **六篇** × en/zh」 | 实为 9 篇；中文那份把数量写成字面量，属"手抄计数"类（与 §六 已终结的守卫计数漂移同类） |
| `yate/docs/yaterc.en.md:219` / `yaterc.zh.md:197` | `[yate/editor_components/theme.py](../editor_components/theme.py)` | **随包文档里的死链**：`theme` 早已是包（`editor_components/theme/{__init__,files,themes}.py`），`theme.py` 不存在；正确落点 `theme/themes.py`（`THEMES` 在其 `:410`）。同一符号在手册里反而是对的——`manual.en.md:1149` / `manual.zh.md:1040` 走 `theme/__init__.py:52` 的门面再导出 |
| `README.md:395/401` | `yate/yate.jpg` | 见 P1-1 |

另：`file-manager.{en,zh}.md` 这一对在 `.trae` 归档之外**无任何引用者**（`git grep -l -F` 实测），仅被 `yate/docs/README.md:8` 以 glob 形式 `file-manager.*.md` 索引——一条实际不可达的随包文档。

### P1-3 widget 耦合冻结的执法面只覆盖 `flows/`

| 项 | 内容 |
|---|---|
| 规则要求 | §一 R11「**新增** `editor_components` 导入必须先在 `UI_FROZEN_FILES` 登记」；§五 自检清单第 12 项写成泛化的"新增 `editor_components` 导入已先登记" |
| 守卫实际范围 | `tests/test_architecture.py:965-1005`：只遍历 `UI_FROZEN_FILES` 的键 + `(YATE / "flows").glob("*.py")` |
| 名单外的依赖点（实测 35 条） | `editor.py` 15、`editor_compose.py` 13、`app.py` 2、`cli.py` 2、`editor_dispatch.py` 2、`diagnostics.py` 1 |
| 潜在面 | `services/extensions/`（`_LAYER_RANKS` 判为 **L3**，见 `tests/test_architecture.py:160`）当前对 `editor_components` 是 0 条，但没有任何守卫阻止它增长——R11 的扫描面不含它，R4 的 UI-free 名单又明确把它排除（`test_keymaps_services_and_models_stay_ui_free` 的 carve-out，`architecture-boundaries.md:127-133`） |
| 后果 | "先登记后 import"对**最大的两个消费者**（`editor.py` + `editor_compose.py` 合计 28 条）完全失效：任何 PR 可以往 `editor_compose.py` 再加 10 个 widget 导入而全绿 |

### P1-4 治理文档的体量、索引漂移与不可执行的归档约定

1. **构成失衡**：`.trae` 864 个受控文件（52.4%）、140,489 行 md，是产品代码行数的 2.56 倍。`documents/` 根目录已平铺 190+ 个 md，另有 79 个 `<task>-plans/` 目录。
2. **索引数字已漂移，且工作流刻意不做校验**：`.trae/documents/overview.md:28` 自报「递归 `*.md` 共 **582** 篇（2026-11-20 机械实测）」，实测 **686** 篇（+104 / +18%）。生成工具 `tools/docs/index.py` 已存在，`.github/workflows/docs-consistency.yml` 也确实调用了它——但**只以 report 模式跑**，其步骤注释自述：

   > Report mode only (exit 0): the corpus still carries historical dead links (arch-review C5 ruled 存量随下次修改迁移, no mass cleanup), so the gate surface lives in `tests/test_docs_index.py` (overview.md self links + the rules allowlist); the report keeps the one-way-drift figures (unregistered / coverage / dead links) visible per run.

   `tests/test_docs_index.py` 只校验 overview.md 自身无死链、登记表非空、`.trae/rules` 在 allowlist 内——**不校验正文里的任何计数**。于是漂移的数字只在 CI 日志里被打印，永远不会让任何人变红。
3. **状态覆盖率**：实测 686 篇中仅 **175 篇（25%）** 含「实施状态」块；其中 已实施 156 / 已被取代 7 / 未实施 2 / 部分实施 2 / 已完成 1，其余 7 处状态词无法归类。也就是说 75% 的文档对新读者不表明"是否还作数"。
4. **归档约定被自己判定为不可执行**：`.trae/rules/doc-conventions.md:34` 要求任务目录合入 master 满 90 天后迁入 `.trae/documents/archive/`，而该目录不存在（`Test-Path .trae\documents\archive` → `False`）。这**不是遗漏**——`.trae/documents/arch-audit-plans/overview.md:109` 记有明确裁决：

   > **M6 documents 归档（缩小范围，裁决为"立约定不动存量"）**：实测 1253 条内部互链 + 409 处外部引用 + `tools/pack/wiki/sources.py` 按目录名生成 wiki 分组路径——批量迁 `archive/` 需重写全量链接且改变已发布 wiki URL 面，风险收益失衡。

   `tests/test_docs_index.py:37` 还用 `RULES_DEAD_ALLOWLIST = {".trae/documents/archive/"}` 把这个"已写入规则、永不存在"的目录钉成唯一允许的死链。

   **后果**：规则承诺的清理机制对**存量永久失效**，而增量继续以 1.7× 代码的速度进入同一平面目录——这是结构性发散，不是文档卫生问题。

### P2-5 800 行阈值已成为"目标"而非"信号"

| 项 | 实测 |
|---|---|
| 阈值 | §三.7 单文件 >800 行触发处置评审；`SIZE_EXEMPT_FILES` 恰 8 项，全部 >800 |
| 贴线文件 | 640–799 行共 **16 个**；距触发线 ≤14 行的有 5 个：`session.py` **797**、`editor_components/manual.py` 789、`editor_term/pty_proc.py` 788、`editor_compose.py` **787**、`editor_components/palette.py` 786 |
| 豁免表靠手改续命 | 守卫 `test_size_exemption_line_counts_match_source` 只要求"登记值 == 当前实测"，因此任何提交都能在同一次改动里把数字上调。git 取证：`f1240537 test(arch): backfill editor_lsp/manager.py line count to 1007`、`4c6b7f5d test(guards): re-measure size exemptions after teardown gates`、`a2abad67`、`e6723300`；近 20 次提交动过 `tests/test_architecture.py:488-497` 区段 |
| 规则自述无守卫 | §三.7「增量预算（IL3XKW M4）… **评审环节执法，不设自动守卫**」；§三.7「`editor.py` 硬约束（IL3XKW M1.3）：组装瘦身完成后其豁免行数**冻结**为当次实测值」——冻结只是文字，没有任何东西阻止把 1030 改成 1200 |
| 最典型的副作用 | `editor_compose.py` 是从 `editor.py` 拆出的装配层（787 行、扇出 48、`_build_pane_flows` 单函数 182 行），落在 **阈值下 13 行**，于是它既不需要豁免登记、也不触发处置评审——阈值被用作"合规线"而非"复杂度信号" |

### P2-6 函数级体量零预算（最大复杂度热点全在函数内）

实测最长函数（`ast` 全仓扫描 `yate/**/*.py`）：

| 行数 | 函数 | 位置 |
|---:|---|---|
| **536** | `register_commands` | `yate/commands.py:374` |
| **321** | `populate` | `yate/actions.py:28` |
| 292 | `_handle_normal` | `yate/keymaps/vim.py` |
| 236 | `main` | `yate/cli.py:356` |
| 212 | `render_line` | `yate/editor_components/view.py` |
| 212 | `build_parser` | `yate/cli.py:46` |
| 203 | `_handle_visual` | `yate/keymaps/vim.py` |
| 182 | `_build_pane_flows` | `yate/editor_compose.py:360` |
| 150 | `refresh_status` | `yate/editor_components/statusbar.py` |

守卫取证：`git grep -n "end_lineno - .*lineno" tests` → 无结果，确认**无任何函数长度守卫**。现有 #55 只管 `__init__` 参数 ≤14，#56 只管装配顺序（`ASSEMBLY_STEPS` 实测 8 步：models / git-flows / file-watch-flows / macro-flows / widgets / startup-target / pane-stack / key-ui）。

`commands.py` / `actions.py` 的豁免理由（§三.7）是"闭包 + `reg` 声明式数据，拆表会破坏 R7 钉死的单表形态"——单表形态可以保留，但 536 行的函数体仍是全仓最大的单一复杂度集中点。

### P2-7 `tests/` 平铺且命名表达的是 harness，不是被测模块

- 规模：233 个 `test_*.py` / 96,420 行（产品代码的 1.76×），**0 个子目录**；30 个文件 >800 行；§三.7 明文「`tests/` 不设限」。
- 最大文件是全仓第一：`tests/test_architecture.py` **2,786 行 / 65 条守卫**，并且它同时是 `.trae/rules/architecture-boundaries.md` 的解析器（`:123 RULES: Path = PROJECT / ".trae" / "rules" / "architecture-boundaries.md"`）。整个架构执法面集中在单文件、且依赖一个 IDE 目录里的 markdown——单点最重、可定位性最差。
- 命名误导：14 个 `test_app_*` 中真正以 `app.py`（464 行的薄外壳）为主题的只有 `test_app_css.py`、`test_app_idle.py`；其余主题是 explorer / find / find_replace / panes / render / mouse / manual / terminal / palette / lsp / file_manager。也就是说 `test_app_` 前缀表达的是"走 YateApp pilot"，不是"测 app 模块"。
- 反查不可行：63 个源模块的文件名主干不出现在任何测试文件名中（`editor_core/buffer.py` 由 2,240 行的 `test_editor_core.py` 覆盖，`logs.py` / `session_snapshot.py` / 12 个 `flows/*` 同理）。**这不是缺测**——覆盖率门槛 75、`pyproject.toml` 注释记实测 93%——是"改哪个模块该跑哪些测试"无法按名字回答。

### P2-8 包内分层与"何时建子包"的判据不统一

| 现象 | 证据 | 代价 |
|---|---|---|
| `keymaps/` 同包跨两层 | `tests/test_architecture.py:171-173`（`keymaps/keys.py` 必须排在 `keymaps/` 之前，注释明写"Prefixes are matched in order"） | 层秩靠**顺序敏感的前缀表**维持；规则正文 §一 L1 行要为它写 2 行说明 |
| `services/` 同包跨两层 | `services/extensions/` 登记 L3（`:160`），其余 services 默认 L0；R4 与 R11 曾对同一目录给出相反裁决，2026-12-20 才补裁定（`architecture-boundaries.md:127-133`，原文"此前两条规则对同一目录给出相反裁决，靠『到时候改守卫』维持和平"） | 层级不是包属性，规则文档要为每个跨层目录写例外说明 |
| `editor_components/` 分组判据不可叙述 | 31 个模块中 28 平铺；只有 `diff/`、`file_manager/`、`theme/` 建了子包，而同为"整屏"的 `manual.py`(789)、`palette.py`(786)、`terminal.py`(702)、`find_replace.py`(671)、`hexview.py`(643) 仍平铺 | 无法回答"新屏该放哪" |
| 根级模块堆积 | 20 个模块 / 9,444 行 = 全包 17.2%；其中 4 个以 `editor` 起头（`editor.py`/`editor_compose.py`/`editor_dispatch.py`/`editorconfig.py`）与 6 个 `editor_*` 包并存 | `editorconfig.py` 同时与仓内 `.editorconfig`（受控文件）和 PyPI 的 `editorconfig` 包重名，是本包最易误读的文件名 |
| `flows/` 20 文件平铺 | 5,862 行，最小 `extension_flows.py` 125 行 | LSP 类（`lsp_sync` / `lsp_navigation` / `hover`）、窗口类（`window` / `panes` / `quickfix`）可归组但无归组规则 |

### P2-9 内部评审编号写进产品源码，且解码依赖将被冻结的文档集

实测（正则扫 `wave[- ]x` / `plan-x` / `arch-audit` / `arch-review` / `big-module-split` / `IK*`、`IL*` issue 号）：

- `yate/`：**46/188 个文件（24%）含 107 处**内部编号；Top：`editor_compose.py` 9、`flows/document_flows.py` 8、`flows/lsp_navigation_flows.py` 6。
- `tests/`：**241 处**；`tools/` 12 处。
- 典型样本是"来源叙述"，拆分完成后即失去信息量：
  - `yate/editor_components/highlighting.py:3` "Extracted from :mod:`yate.editor_components.view` (big-module-split wave c)"
  - `yate/editor_components/welcome.py:3`、`cells.py:5`、`theme/files.py:9`、`diff/pane.py:4` 同一句式
  - `yate/cli.py:322` "Division of labour (audit IL3XKW m6)"
  - `yate/flows/__init__.py:76` "(audit IL3XKW M1)"
  - `yate/yaterc_options.py` docstring "…(big-module-split wave f)"
  - `yate/editor_components/worker_spawn.py:7` "(arch-review A1, …)"

问题在于**依赖方向反了**：产品源码引用私有过程文档来解释自己，而这些文档的归档约定（P1-4）已裁决为存量不迁、增量继续膨胀。编号既不能跳转到 issue 系统，也不在仓库内自解释；叠加 `misc-rules §四` 的 ASCII 注释纪律后，注释区还额外背着一个 `NON_ASCII_COMMENT_EXEMPT` 登记表面。

### P2-10 架构契约寄放在 IDE 专有目录 `.trae/`

- `.trae/rules/architecture-boundaries.md` 是**可执行输入**：3 个测试解析它——`tests/test_architecture.py:123`、`tests/test_macro_wiring.py:29`、`tests/test_docs_index.py:32`。
- 同一目录还混装 686 篇 `documents/`、159 篇 `reviews/`、4 个 `agents/`、4 个 `skills/`、2 个 `wikis/`、1 个 `assets/`。规范条款与 AI 过程产物同层、同仓、无隔离。
- 仓库里并存 4 套工具目录：`.trae`(864 受控) / `.codebuddy`(2 受控) / `.vscode`(1) / `.qwen`(0)。`.gitignore:148-154` 对 `.codebuddy` 是**刻意白名单**（只放行 `rules/yate-rules.md` 与 `memory/MEMORY.md`），`.gitignore:163` 也刻意忽略 `.python-version`——但 **`.qwen` 不在仓内 `.gitignore` 任何一行**，它当前不受控只是因为被各人的用户级全局 gitignore 兜住。换一台机器或他人自建 `.qwen/` 就会被提交。

### P2-11 CI / 依赖声明的残留问题

| 项 | 证据 | 影响 |
|---|---|---|
| **README 改动在 GitHub 侧零检查**（与 2026-12-18 P0-3 同一缺陷类，只修了 `.trae/**`） | `.github/workflows/test.yml:20-33` `paths-ignore` 含 `.trae/**`、`README.md`、`README.zh.md`、`yate/docs/**`、`docs/**`；`.github/workflows/docs-consistency.yml:29-35` 只在 `.trae/**` 变化时触发；而 `tests/test_pack_spec.py:421-424` 的 `_EXTRA_HINT_FILES` 确实读取**真实** `README.md` / `README.zh.md` 做断言（`test_build_extra_hints_when_scanned_always_name_the_lua_extra`） | 一次只改 README 的提交可以删掉 `lua` extras 提示而 GitHub 全绿，只能靠 Gitee 侧 `.workflow/test.yml`（无 paths 过滤）在**合并后**兜底 |
| **`docs/**` 是死配置条目** | `git ls-files docs` → 0（仓库不存在 `docs/` 目录） | `paths-ignore` 里一行永不匹配的规则，属"死配置" |
| 覆盖率门槛与实际差距过大 | `pyproject.toml` `[tool.coverage.report] fail_under = 75`，同段注释自述"一次改动可以从 93% 掉到 ~76% 仍然绿"；`tests/test_gate_config.py` 只钉住 75 这个数本身 | 门槛不反映真实水位，退化不带报警；`arch-sec-audit-plans` 已记"提到每腿下限需要先有一次实测的 Linux 腿总数"，属已知未决 |
| extras 双写 | `pyproject.toml:36-61`(`dev`) 与 `:87-111`(`ts`) 各写 24 条 tree-sitter 规格，`dev` 里还留着 "keep in sync with the ts group below" 注释 | 已被守卫 #63 `test_ts_and_dev_grammar_groups_match` 镜像执法；注释属冗余 |
| 双 CI 独立维护 | GitHub 4 腿（2 OS × 2 Python）+ pyright 门；Gitee 1 腿（Linux 3.12），分工写在 `.workflow/test.yml:22-35` 注释里 | 语义靠注释同步，无交叉校验 |

### P2-12 规则文档里的代码行号锚点无人校验

`.trae/rules/` 的**路径**引用质量很好（192 处仅 3 处刻意反例，见 §0），但**行号**锚点是纯手抄、零守卫：

| 位置 | 引用 | 现实 |
|---|---|---|
| `.trae/rules/python-coding-style.md:45` | `LspConnectionError`（`editor_lsp/client.py:76`） | `client.py:76` 是 `class ServerState(str, enum.Enum):`；`LspConnectionError` 在 `client.py:104` |

规则文档同时是 3 个测试的解析输入（P2-10），而这些测试只比对反引号路径集合与登记表，不看 `file:NN` 型锚点。任何一次代码上下移动都会让规范里的示例坐标静默失效——与 §六 已用守卫 #64/#46 终结的"手抄计数"是同一缺陷类，只是换了锚点类型。

---

## 3. 观察（不构成缺陷，仅供决策参考）

- `editor_sprites/chars/` 25 文件 / 1,059 行（均 42 行），`characters.py` 扇出 26 全量导入。碎片化的代价是 25 次 import 与 25 个 `.pyc`；收益是每个形象独立 diff。若改为单表/资源文件需先确认 27 个屏保形象是否还会频繁增删。
- `yate/resources/` 21 个 `.tcss` / 568 行，其中 10 个 ≤20 行（合计 109 行）。这是 `yate/paths.py:16` 明文规定的"每 widget 类一个 `<class>.tcss`、单一 loader"约定；**21 个文件逐个核对 `load_tcss("…")` 字面调用点，无孤儿、无缺失**（最小者 `editor-view.tcss` 6 行 → `view.py:104`，`terminal-view.tcss` 5 行 → `terminal.py:118`，`terminal-panel.tcss` 12 行 → `terminal.py:533`；`terminal.py` 内两个类各一份样式，仍守约）。全仓唯一非字面命中是负向用例 `tests/test_app_css.py:131`。历史名 `filemgr-screen.tcss` 只存在于 `.trae` 归档，代码零引用。
- `_LAYER_RANKS` 未登记文件默认 L0（`tests/test_architecture.py:652-658`）是 **fail-safe** 设计：新根模块若伸手拿上层，守卫直接判红；实测 95 个文件走默认，全部落在 L0 包（`editor_sprites` 29 / `services` 16 / `editor_core` 13 / `editor_lsp` 9 / `editor_syntax` 8 / `keyproto` 7 / `editor_term` 6 / 根级 7），与规则 §一 L0 清单一致。
- 无缺失 `__init__.py`：脚本扫 `yate/` 全部含 `.py` 的目录，0 个隐式命名空间包。
- `yate/docs/` 9 个主题全部 en/zh 成对；唯一非成对文件是目录索引 `README.md`（其内容双语，符合 `doc-conventions §四` 的 README 惯例）。
- `Editor` 是装配根（`editor_compose.py` 向其挂载 47 个不同属性），但 64 个方法里只有 2 个是单行委托——不是 `app_features` 那种薄转发层，R5/R7 的教训没有被换个名字复刻。
- 上一轮（2026-12-18）的全部 P0/P1 均已闭环并实测确认：worker 生命周期守卫 #57 落地（2026-12-22 偿还）、`TYPE_IGNORE_REGISTRY` 登记面 #60/#61、`session_snapshot.py` 规则正文补登 #62、`keymaps/vim.py` 豁免理由诚实化、`docs-consistency.yml` 补上 `.trae/**` 的 CI 真空、规则正文不再携带手抄数字 #46/#54。本报告的问题清单是**新一轮**，不是旧账复读。

---

## 4. 复核命令

```powershell
# 0) 基线与规模
git rev-parse --short HEAD                                   # 15af93a5
git ls-files | find /c /v ""                                 # 1649
git ls-files .trae  | find /c /v ""                          # 864
git ls-files yate   | find /c /v ""                          # 282
git log --oneline --since=2026-12-18 | find /c /v ""         # 139
git log --numstat --format="" --since=2026-12-18             # 分区域新增行

# 1) 守卫现状（本报告所有"绿/红"结论的唯一依据）
python -m pytest tests/test_architecture.py tests/test_docs_index.py tests/test_gate_config.py -q

# 2) P1-1 复现
python -c "from tools.pack.icon import DEFAULT_SOURCE; print(DEFAULT_SOURCE, DEFAULT_SOURCE.is_file())"
git ls-files yate | findstr /i ".png .jpg"                   # 只有 yate/yate.png
git grep -n "yate\.png"                                      # 0 命中
git grep -n "yate\.jpg"                                      # 8 命中（工具 + README 双语）

# 3) P1-3：flows 之外谁在依赖 editor_components
git grep -n "yate\.editor_components" -- "yate/*.py" "yate/services/*"

# 4) P2-5：贴线文件
python -c "import pathlib;fs=[(len(p.read_text(encoding='utf-8',errors='replace').splitlines()),str(p.relative_to('yate'))) for p in pathlib.Path('yate').rglob('*.py') if '__pycache__' not in p.parts];print(sorted([x for x in fs if x[0]>=640],reverse=True))"

# 5) P2-6：确认无函数长度守卫
git grep -n "end_lineno - .*lineno" -- tests                 # 空

# 6) P1-4：索引漂移与归档目录
python -c "import pathlib;print(len(list(pathlib.Path('.trae/documents').rglob('*.md'))))"   # 686，vs overview.md:28 的 582
python -c "import pathlib;print(pathlib.Path('.trae/documents/archive').exists())"           # False

# 7) P2-11：README-only 提交的执法真空
git ls-files docs | find /c /v ""                            # 0（docs/** 为死条目）

# 8) P2-12：行号锚点
python -c "import pathlib;print(pathlib.Path('yate/editor_lsp/client.py').read_text(encoding='utf-8').splitlines()[75])"
```

---

## 5. 核验边界与方法学

**未做的事**

- **未运行完整测试套件**（只跑了 `test_architecture.py` 65 项、`test_docs_index.py` + `test_gate_config.py` 12 项，全绿）、**未运行 pyright**、**未构建** wheel 或 PyInstaller 包。凡涉及"能否通过全量门禁"的判断，均以工作区内既有记录为引（`pyproject.toml` 注释与 §二 总表登记的实测覆盖率），未自行复测。
- 未做运行时行为验证：本次是静态结构评审，所有结论都来自文件扫描、AST 解析、`git` 取证与守卫套件的局部执行。

**子代理产出的取舍**

文档失真部分由两个子代理并行取证，主责人逐条复核。第一轮的 6 条结论中 **4 条不成立**，已剔除：`terminal-view.tcss` 实际被 `editor_components/terminal.py:118` 装载；`split-app-protocol-plan.md`、`arch-sec-audit-plans/overview.md` 实际存在；`code-review-fix-plan-g`、`plan_g_editor_thinning` 在全仓**无任何引用**（引用本身是虚构的）；`task-orchestration.md` 并无 `yake-<task>` 笔误（正确串在该文件 `:71`）。第二轮复核确认并新增了本报告采用的文档清单计数、随包死链与规范行号锚点各条，全部由本次自验通过。两路独立取证对 `.trae/rules` 路径引用与 `yate/resources/*.tcss` 装载面的结论一致（0 断链 / 21 个 `.tcss` 全部有字面 loader）。

**修复排期**：见 [architecture-review-fixes-plan.md](../documents/architecture-review-fixes-plan.md)（本记录按 `doc-conventions §2.1` 只登记发现与核对结论）。
