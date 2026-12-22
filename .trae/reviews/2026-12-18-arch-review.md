# yate 架构评审报告

- 日期：2026-12-18
- 基线：`master` @ `23290414`（工作区干净）
- 范围：`.trae/` 全量治理语料（rules 8 / wikis 2 / agents 5 / skills 4 / documents 656 / reviews 149 / specs 2）＋ `yate/` 全部 183 个 Python 模块 ＋ `tests/` 216 个测试文件 ＋ `tools/` 92 个工具模块 ＋ 两套 CI 配置 ＋ `pyproject.toml`
- 性质：**架构评审**。结论全部由本次实测取证支撑，未采信任何"文档声称"而未核实的条目（除明确标注 ⚠️ 的二手条目）。

---

## 0. 结论摘要

yate 的分层架构本身**不是问题**——L0–L4 五层、R1–R15 规则、51 条可执行守卫，在本次实测中全部为绿，且 `architecture-boundaries.md` 声明的三条"零例外"硬指标（`UPWARD_EDGES_FROZEN` 为空集、`TYPE_CHECKING` 全仓 0 处、`SCROLLBAR_EXEMPT` 为空集）**逐条核实为真**。在一个 5.3 万行的项目里维持这种一致性，纪律水平明显高于同类。

真正的问题是**第二序的**：这套治理体系已经把"规则"建得很好，但**规则、执法、文档、代码四者之间的一致性完全靠人工维护**，而实测显示这个人工环节正在失守。

| # | 结论 | 性质 |
|---|---|---|
| 1 | **生命周期不变式只覆盖一半**：!164 的拆解闸门只挡 App 级 `spawn`，13 处 widget/命令级 `run_worker` 仍是裸调用，且**无任何守卫**。同一类缺陷自 2026-09-23 起在 5 个不同日期复发 | 架构缺口（可致线上崩溃/资源泄漏） |
| 2 | **R8 / R9 / R10 三条规则零执法**：在 `tests/test_architecture.py` 里只出现在一句 docstring 中，无对应用例；R9 要求的"id ↔ `.tcss` 两处同步"连一次 `css` 字样都没出现在守卫里 | 执法面缺口（自 2026-09 悬置） |
| 3 | **文档改动绕过 CI**：`.github/workflows/test.yml` 的 `paths-ignore` 排除 `.trae/**`，而 `test_size_exemption_line_counts_match_rule` 恰恰要解析 `.trae/rules/` 里的表格做三方比对 | 制度漏洞 |
| 4 | **规则文档已出现可测量的自相矛盾**（6 处，见 §3C）：同一文件既说 49 个用例又说 51 个；既说豁免集合长度 6/7 又说测试断言 8；R9 的 id 清单里留着同一条文宣告"已整行删除"的 `#file-manager-head` | 文档↔守卫漂移 |
| 5 | **`session_snapshot.py` 在守卫里登记为 L1 且进 `UI_FREE_FILES`，在 903 行规则正文里 0 次提及**——这正是本仓库自己在 2026-11-02 定义为"漏登漂移"并修过一次的那类缺陷 | 同上 |
| 6 | 治理语料规模已达代码的 **2.53 倍**（134,151 行文档 vs 53,056 行代码），索引登记率约 24%、状态块覆盖率 26%、相对死链 243 处 | 可维护性风险 |
| 7 | 分层模型有 **3 处实质模糊**（`keymaps/vim.py` 装编辑行为、`services/*` 同层双秩、包根↔子模块 6 组互导环） | 建模精度 |
| 8 | `Editor` 是全仓最高扇出（49）+ 61 方法 + 13 个 `*flows`，且每接入一个新流程必须改它 5 处——它是**设计上的串行点**，近 6 周 26 次改动居全仓第一 | 结构性瓶颈 |

一句话：**架构本身成熟，架构的"宪法执行机制"是当前最大的技术债来源。** 建议的主线不是再拆模块，而是把已经写在规则里、但只靠人记着的约束，尽可能下沉成可执行断言，并让文档表格成为**从守卫反推生成的产物**而非人工同步的源头。

---

## 1. 评审方法与取证口径

所有数字来自本次实测，可复现：

```
python -m pytest tests/test_architecture.py -q          # 51 passed（实测通过，非引用文档）
python .qwen/tmp/archscan.py   # 规模、导入图、扇入扇出、类型纪律、并发面
python .qwen/tmp/cycles.py     # 包级/模块级导入环、tests 组织
python .qwen/tmp/workers.py    # run_worker 接收者分类、mounted/attached 谓词分布
python .qwen/tmp/verify.py     # 环成因归属、editor↔compose 机制、probes 残留
python .qwen/tmp/r9.py         # R9 id 清单 ↔ app.tcss 实际选择器
python .qwen/tmp/final.py      # 规则文档内部计数自相矛盾、wiki 陈旧度
git log --pretty=format: --name-only --since=2026-11-01 -- yate/   # 改动热度
```

行数一律按 `splitlines()`（即 `test_source_files_within_size_threshold` 自己的口径）。文档正文中的 `.trae/documents/`、`.trae/reviews/` 内容抽样阅读，密集结论标 ⚠️ 者为子代理调研所得、未经我逐条复核。

> 上述 `archscan.py` / `cycles.py` / `workers.py` / `verify.py` / `r9.py` / `final.py` 写在 `.qwen/tmp/`（会话暂存目录，**不随报告交付、下次会话可能已不存在**）。需要复现时按其名字里的意图重写即可，核心逻辑各不超过 30 行；报告里所有数字都同时给出了可直接核对的位置（文件:行 或 集合名），不必依赖这些脚本。

---

## 2. 基线：这套架构做对了什么

评审结论要有意义，必须先说明它是在什么水准上挑毛病。以下均为本次实测确认：

1. **依赖方向真的收住了。** `UPWARD_EDGES_FROZEN: frozenset[str] = frozenset()`——运行时读取该集合，长度 0。规则正文宣称"2026-10-20 例外清零、全仓零向上连线"，属实。
2. **体量豁免表是真的同步的。** 8 个豁免文件的登记值（`commands.py` 889 / `editor.py` 1060 / `file_manager/screen.py` 1051 / `view.py` 977 / `buffer.py` 1565 / `manager.py` 1275 / `langdefs.py` 841 / `vim.py` 1771）与我的独立实测**逐字节相等**。
3. **`Any` 治理有正向+反向双守卫。** `test_any_annotations_are_registered` 拦未登记的 `Any`，`test_any_registry_has_no_dead_entries` 拦"改完代码忘删登记"。后者是很多仓库会漏掉的一环。实测 `ANY_REGISTRY` 7 个键，理由均为英文。
4. **守卫本身有负向演练。** 51 条里有一条 `test_support_mouse_gate_after_forward_would_fail_the_guard`——专门断言"把闸门挪到转发之后"会让 #27 判红。这是把"守卫的有效性"也纳入回归，少见且值得保留。
5. **异常边界是干净的。** 全仓 `yate/` **0 处裸 `except:`**；300 处宽异常捕获全部落在有边界的模块（`pty_proc` 16、`lsp/client` 13、`lsp/manager` 13）。
6. **包根惰性是真的。** `yate/flows/__init__.py` 不 re-export 任何子模块，只声明共享回调别名（`MessageFn`/`SpawnFn`/`OverlayPusher`/`StateQuery`/`OpenSelectedFn`/`SetQuickFixFn`），且用 PEP 695 `type` 语句——有守卫 `test_callable_aliases_use_type_statements` 执法。
7. **CI 配置里的每条约束都有出处注释。** 例如 `pyright --pythonplatform Windows` 旁边写明了为什么（typeshed 按会话平台门控 Win32 桩，pipeline #145）、`-n auto` 旁边写明了实测数字（308s→95s）。

---

## 3. 发现清单

### A. 执法面缺口——规则写了，但没有任何东西在执行它

#### A1【P0】异步工作的生命周期不变式只覆盖了一半，且无守卫

**这是本次评审中唯一可能直接导致用户可见故障的架构缺口。**

!164（`0f21bbaf` "gate teardown-window worker spawns and LSP client starts"）修的是 CI 冒烟 stderr 失败，根因链记录为"防抖裸 `call_later` → spawn 落进 drain 快照之后 → `ensure_client` 无视 `_shutting_down`"。修复手段是 **App 级 spawn 闸门**：流程模块通过注入的 `spawn=app.run_worker` 起 worker，闸门在拆解窗口拒绝新 worker。

实测这个闸门是**选择性生效**的：

| 起 worker 的方式 | 站点数 | 是否过闸门 |
|---|---|---|
| 注入的 `spawn=`（`flows/*` 10 处 + `editor_compose.py` 10 处） | 20 | ✅ 是 |
| `self.run_worker(...)`（L2 组件内部） | **11** | ❌ 否 |
| `editor.app.run_worker` / `self.app.run_worker` | 2 | ❌ 否（后者在 `editor.py:885`） |

裸调用点的精确位置（本次实测逐行定位）：

```
yate/editor_components/manual.py:430,543,565,596      （4 处）
yate/editor_components/palette.py:560,646             （2 处）
yate/editor_components/find_replace.py:376,561        （2 处）
yate/editor_components/terminal.py:663                （1 处）
yate/editor_components/highlighting.py:421            （1 处）
yate/editor_components/file_manager/screen.py:552     （1 处）
yate/commands.py:523                                  editor.app.run_worker
yate/editor.py:885                                    self.app.run_worker
```

这不是我的推断——`.trae/reviews/2026-12-16-pr-review-fix-smoke-worker-teardown.md` 自己写明"widget 级 `run_worker` 调用点（terminal/palette/manual/highlighting/find_replace/file_manager screen）不经 App 闸门，留作理论面『与本次症状无关』"。本次实测确认这份名单与实际代码**逐文件吻合**。

同时，**51 条架构守卫里没有任何一条涉及 worker 生命周期**（逐条核对守卫函数名清单）。也就是说："拆解窗口不得起新工作"这个不变式，目前只存在于 3 个 `if _shutting_down: return` 门控和一段提交说明里。

**更严重的是复发史。** ⚠️ 同一类问题在评审记录里至少 5 次出现：`2026-09-23-completion-popup-race.md`（登记未修）→ `2026-10-12-full-review.md` H1 → `2026-11-05-multi-dim-review-r2.md`（`terminal.shutdown` 吞 `wait_closed`）→ `2026-12-06-pr-review-fix-lsp-worker-teardown.md` → `2026-12-16-pr-review-fix-smoke-worker-teardown.md`。**一个需要五年内修五次的问题，不是 bug，是缺失的抽象。**

**建议**：见 §4 P0-1（把不变式收成一个 `Editor.spawn()` 语义入口，并用守卫禁止其它起法）。

#### A2【P0】R8 / R9 / R10 三条规则零执法

`architecture-boundaries.md` 第 80 行自陈执法面为"R1 / R3 / R4 / R5 / R11 / R14 的禁线条款与 §六 用例"。核对结果：

| 规则 | 内容 | 守卫 |
|---|---|---|
| R8 | 共享模型用具体对象，不再为每个消费者定义窄协议 | 仅 `test_architecture.py:98` 一句 docstring 提到 |
| R9 | 组件 id 归调度层，改 id 必须同步改 `.tcss` | 同上；**整个守卫文件里 `css`/`tcss` 字样出现 0 次** |
| R10 | 一次按键只派发一次（`event.stop()`/`prevent_default()`） | 同上 |

`app-layering-refactoring-plans/overview.md:184` 从 **2026-09** 就承认"R8/R9/R10 仍无自动守护，依赖代码评审与 Plan F 冒烟"，至今未兑现。

R9 尤其值得补，因为它是一条**已经产生实际漂移**的两处同步规则。我做了精确比对：

- R9 正文枚举 16 个 id，`yate/resources/app.tcss` 实际含 11 个；
- 5 个差额（`statusbar`/`which-key`/`hover-docs`/`file-manager`/`file-manager-head`）中，前 4 个由 R9 正文明确解释为"组件自持样式，不被外壳 CSS 引用"——**合理**；
- 但 **`#file-manager-head` 是 R9 自己的 id 枚举（`compose()` 那条）里保留的名字，而同一条 R9 正文又写着"2026-11-07 起不再包含 `#file-manager-head` 与三个 `*-head` 栏头：按用户反馈整行删除"**。同一条规则内自我矛盾，且没有任何东西能发现它。

（另注：wiki 的 `textual-framework-hooks.md:427` 提到 `get_theme_variable_defaults` 是为 "custom doc-hit CSS variables" 存在，`app.py:427` 的 docstring 也在讲这件事——CSS 变量面与 R9 的 id 面是同一件事的两半，都没有守卫。）

#### A3【P1】`# type: ignore` 被明文禁止、有 7 处存量、零登记面

`architecture-boundaries.md` §三.3：**"禁止用 `Any` / `# type: ignore` 掩盖类型不匹配（pyright strict 必须真正成立）"**；§五自检清单再问一次"没有新增 `# type: ignore`?"

实测：`yate/` 内 7 处，全在 `yate/editor_term/pty_proc.py`（`:252-256` 五个 POSIX 模块的 `import-not-found`，`:458`、`:609` 两处 `ctypes` 的 `attr-defined`）。

问题不在于这 7 处该不该存在（它们是单平台 lint 的产物，见 §3E2），而在于：**同一句话里并列禁止的两个东西，`Any` 有 `ANY_REGISTRY` + 正向守卫 + 反向防死登记守卫，`type: ignore` 什么都没有。** 于是这条禁令只约束"记得查文档的人"，不约束"顺手加一行 ignore 的人"。新增第 8 处不会有任何东西变红。

#### A4【P1】两套 review 定义互相覆盖，且 `python-code-review` 与本项目无关

⚠️ `.trae/agents/code-review-expert.md` 把 `.trae/skills/python-code-review`（含 SQL 注入 / `pickle` / `requests` 等通用 Web 反模式）设为主入口，而 `.trae/skills/multi-dim-review/SKILL.md` 的 13 维度是项目特化口径，且自己在 Step 2 做另一套路由（"one snippet → python-code-review"）。同时严重级别有三套词汇并存：CRITICAL/WARNING/SUGGESTION（python-code-review）vs BLOCKER/MAJOR/MINOR＋Suspects/Suggestions/Deferred（pr-review、multi-dim-review）vs 旧三级（code-review-expert，且该文件第 1 步自己承认"标记仍用本文件的旧三级"）。

`.trae/agents/coder.md` 未被 `task-orchestration.md` 任何步骤引用，属孤儿定义。

---

### B. 分层模型的三处实质模糊

这三条都**不违反**现有守卫——恰恰说明守卫度量的是"方向"，而这三条是"归属"层面的问题。

#### B1【P1】`keymaps/vim.py` 登记在 L1（会话与模型），实际是 L0 的编辑行为引擎

`_LAYER_RANKS` 把 `keymaps/` 整体记为 rank 1（仅 `keymaps/keys.py` 为 0）。§二 职责表说 L1 可以做的是"文档、标签、搜索、键映射集合、动作与命令容器、窗格状态模型"。

实测 `yate/keymaps/vim.py`（1771 行）的内部构成：

- 单个 `VimKeymap` 类，**43 个方法、1488 行方法体**；
- 最长的三个方法：`_handle_normal` **291 行**、`_handle_visual` **202 行**、`build_bindings` 125 行；
- 方法名即行为：`_motion`、`_apply_operator`、`_apply_vertical_operator`、`_apply_span`、`_resolve_comment_motion`、`_resolve_find`、`pending_prefix`；
- 直接 `import yate.editor_core.buffer` / `yate.editor_core.textobjects` / `yate.editor_core.words` / `yate.services.clipboard`；
- 关键词密度：`count` 211 次、`register` 86 次、`pending` 80 次、`motion` 80 次、`operator` 76 次、`delete` 46 次、`buffer` 48 次。

也就是说，这是一个**带待击状态机的模态编辑命令引擎**，它直接驱动文本缓冲区，而不是"键映射集合"。

对比证据：`keymaps/vsc.py` 162 行含 47 个 `<...>` 键面量；`keymaps/vim.py` 1771 行只含 18 个。**11 倍的体量、不到一半的键面量**——多出来的一千多行显然不是映射表。

而 `SIZE_EXEMPT_FILES` 给 `vim.py` 登记的豁免理由（`architecture-boundaries.md` §三.7）写的是"motion/operator/text-object **单一键映射域**"。理由与内容有偏差——这不是映射域，是编辑行为。`big-module-split-2-plans` 还把"不拆 `vim.py`"明确写成了非目标。

**影响不是崩溃，而是三件事**：① 分层职责表对 `keymaps/` 的描述失真，新人按表理解会误判；② 编辑行为无法在不用 vim 状态机的情况下复用/测试（`editor_core` 的 `textobjects`/`words` 才是可复用层）；③ R6 禁 `TYPE_CHECKING` ＋ vim.py 持有 session 写路径，使这块逻辑与 UI 层的解耦完全靠约定。

#### B2【P2】`services/*` 在同一份规则里既是 L0 叶子又是 L3 调度

`architecture-boundaries.md` §一 同时写：
- L3 调度层清单里包含 `services/extensions/`（门面 + api/bridges/loader/lua）；
- L0 叶子层清单里包含 `services/*`。

可执行层是由 `_LAYER_RANKS` 的最长前缀匹配消歧（`services/extensions/` → 3，其余 → 0），所以守卫是绿的。但**规则文本层面这是直接冲突**，而且埋了一个具体的未来冲突：

`UI_FREE_PACKAGES = ("editor_core", "editor_sprites", "keymaps", "keyproto", "services")`，而 `test_keymaps_services_and_models_stay_ui_free` 对每个包做 **`(YATE / package).rglob("*.py")` 全量递归**，**不排除 `services/extensions/`**。既然 `services/extensions/` 被登记为 L3，而 R11 对 L3 是"允许 import `editor_components`（登记后）"，那么**任何未来在 `services/extensions/` 下产生的合法 widget 引用都会被 R4 判红**——两条规则对同一目录给出相反裁决，只能靠"到时候改守卫"解决。

#### B3【P2】包根 ↔ 自身子模块 6 组互导环，3 组是双向环

实测（模块级 2-cycle 检测）：

```
yate.editor_core      <-> yate.editor_core.search          ★双向
yate.editor_lsp       <-> yate.editor_lsp.client           ★双向
yate.editor_syntax    <-> yate.editor_syntax.engine        ★双向
yate.services.extensions.bridges <-> ...bridges.syntax_lsp
（另有 yate.editor <-> yate.editor_compose、yate.editor <-> yate.editor_dispatch，见 B4）
```

包级 SCC 分析给出两个环：`keymaps ⇄ registries ⇄ services ⇄ session`（**成因已定位为 `services/extensions/api.py` 与 `bridges/data_event.py` 引用 session/registries/keymaps**，而这两者按 `_LAYER_RANKS` 是 L3，所以这是 L3→L1 的合法下向边，不是违规，但四个包在导入图上是一个不可分体）；以及 `editor ⇄ editor_compose ⇄ editor_dispatch`。

`2026-11-05-multi-dim-review-r2.md` §六 已记录"6 包导入环，仅登记观察、不做动作"——**本次实测确认这 6 组原样仍在**。三个 `★双向` 环全部落在 L0 叶包，也就是 §三.5 ③ 允许"有限 re-export 作为插件公共 API 面"的那三个包。它们能工作，是因为 `from __future__ import annotations`（`editor_core/__init__.py` 第 14 行实测存在）把注解延迟了。这是一根**依赖未来语句才不塌的支柱**。

#### B4【观察】`editor ⇄ editor_compose` 是 R6 的直接后果

big-module-split-2 wave-1 把组装工厂从 `editor.py` 拆到 `editor_compose.py`，但 `editor_compose.py` 需要 `Editor` 做返回类型，`editor.py` 又 `from yate.editor_compose import (...)`。因为 **R6 全仓禁 `TYPE_CHECKING`**（实测 0 处，属实），这个互导无法用"仅类型导入"打断，只能运行时互相 import。

即：**R6 在消除一类复杂度（前向引用/双份类型真相）的同时，把另一类复杂度（模块级循环）写进了架构。** 这不是错，是一个未被记录下来的取舍。建议至少在 `architecture-boundaries.md` 的 R6 条目里写明这个副作用，否则下一个读者会以为循环是意外。

---

### C. 文档即接口，但接口已不可信

治理语料的实际角色是**接口契约**：`test_size_exemption_line_counts_match_rule` 会**解析 `.trae/rules/architecture-boundaries.md` 的表格**并把数值与 `SIZE_EXEMPT_LINE_COUNTS`、`splitlines()` 实测做三方比对。也就是说，Markdown 表格在这套体系里是"源文件"级别的输入。既然它是输入，它就该被当作输入来对待——而它现在有大量与代码不符的内容，且没有东西发现（原因见 C1）。

#### C1【P0】改文档不触发任何校验

`.github/workflows/test.yml` 的 `push` / `pull_request` 触发器都带：

```yaml
paths-ignore:
  - '.trae/**'
  - 'README.md'
  - 'README.zh.md'
  - `yate/docs/**`
  - 'docs/**'
```

而 `tests/test_architecture.py` 的 `test_size_exemption_line_counts_match_rule`（#46）需要读 `.trae/rules/architecture-boundaries.md` 才能工作。

**后果**：只改规则文档表格、不改代码的提交（这类提交在这个仓库里是常规操作——`SIZE_EXEMPT_LINE_COUNTS` 的"回填 re-measure"记录就有十几条），在 GitHub 侧**完全不会跑那条本该抓住不一致的守卫**。同理，`.trae/documents/` 与 `.trae/reviews/` 的链接有效性、计数宣称，也没有任何东西在 CI 里查。

**而且这条链路不是理论风险，守卫本身就在文档里埋了一个会炸的锚点。** 实测 `test_size_exemption_line_counts_match_rule`（`tests/test_architecture.py:1047`）定位表格的方式是硬编码日期串：

```python
RULES: Path = PROJECT / ".trae" / "rules" / "architecture-boundaries.md"   # :116
text = RULES.read_text(encoding="utf-8")                                    # :1055
start = text.index("Current measured line counts (2026-11-30")              # ← 锚点是日期串
end   = text.index("2026-10-09 复核口径修正", start)
rows  = re.findall(r"\|\s*`([^`]+)`\s*\|\s*(\d+)\s*\|", text[start:end])
assert parsed == SIZE_EXEMPT_LINE_COUNTS
assert set(parsed) == SIZE_EXEMPT_FILES
```

三点同时成立：

1. 表格标题里的日期 `2026-11-30` 已经是**陈旧标签**——表格下方紧跟着 `2026-12-16 file-watcher wave-3 re-measure 1055`、`2026-12-16 master merge re-measure ... synced to these measured values` 等条目，即"日期说的是 11-30，内容是 12-16"。
2. 这个陈旧日期串是**测试能跑起来的前提**。任何一次"顺手把标题日期更新为当前日期"的纯文档编辑（在这个仓库里是常规动作），都会让 `text.index` 抛 `ValueError` 而不是断言失败。
3. 而这样的纯文档编辑，**GitHub 侧不会跑这个测试**——它只在 push 到 master 后被 Gitee 侧的全量 `pytest tests` 抓住。也就是说：改坏它 → PR 阶段全绿 → 合入 → 主干流水线变红。

（对照：Gitee 侧 `.workflow/test.yml` **没有** `paths-ignore`——见 §3E1，两边连"什么算需要跑测试的改动"的理解都是反的。本条的缓解恰恰依赖 Gitee 侧那个"低效"的设置。）

#### C2【P1】已发生的漂移（本次逐条实测）

| 文档声称 | 实测 | 出处 |
|---|---|---|
| "§六 **49** 个架构守卫用例" | 51 | `architecture-boundaries.md:80`；pytest 实测 `51 passed`，守卫函数名计数 51 |
| 表格标题"**49** 个用例逐条对照" | 表格实有 51 个编号行、编号无缺口 | 同上 §六 |
| "§六 **49** 个架构守卫用例"（第二处） | 51 | 与同文件 `:891` 自己写的"49 + 2 − 1 = 51"矛盾 |
| 行 #40 "断言集合长度为 6……扩至 **7**" | 守卫实际 `assert len(SIZE_EXEMPT_FILES) == 8` | `architecture-boundaries.md:880` vs `test_editor_size_exemption_is_registered` |
| 行 #46 "§三.7 的 **7** 个豁免文件行数表" | 8 个 | `architecture-boundaries.md:886` |
| `ANY_REGISTRY` "初始 N1/N2/N3 共 **10** 个符号键" | 现 7 个键 | `architecture-boundaries.md:890`；措辞是"初始"，可辩护，但全文无"当前值" |
| wiki "架构测试 **31** 个用例" | 51 | `.trae/wikis/yate-architecture.md:279,300` |
| wiki "**93** 个 `test_*.py`（2026-10-14 实测）" | 213 | 同上 |
| wiki `yate/editor_view/` | **不存在**（实为 `editor_components/`），正文 5 处引用 | `.trae/wikis/yate-architecture.md:25,112,164,242,296`、`textual-framework-hooks.md:23,32` |
| wiki `services/extensions/bridges.py` | 现为**子包** `bridges/`（3 处引用） | `.trae/wikis/yate-architecture.md:159`；实测 `dir yate\services\extensions` → `bridges <dir>` |
| `textual-framework-hooks.md` 的 5 个 app.py 行号锚点 | **5 个全部漂移** | 见下表 |

`textual-framework-hooks.md` 行号锚点逐个核实（这是它最核心的可导航性设计）：

| wiki 标注 | 实际 | 符号 |
|---|---|---|
| `app.py:46` | `app.py:51` | `ENABLE_COMMAND_PALETTE = False` |
| `app.py:65` | `app.py:77` | `def get_driver_class` |
| `app.py:224` | `app.py:349` | `async def on_event` |
| `app.py:282` | `app.py:426` | `def get_theme_variable_defaults` |
| `app.py:298` | `app.py:442` | `async def action_quit` |

`app.py` 现 450 行，wiki 描述的是 5 个月前的它。

#### C3【P1】`session_snapshot.py`：守卫登记了，规则正文没写

`_LAYER_RANKS` 实测含 `('session_snapshot.py', 1)`，`UI_FREE_FILES` 实测含 `"session_snapshot.py"`。**而 903 行的 `architecture-boundaries.md` 全文对它的提及次数是 0。**

对照仓库自己的先例：`file_manager_flows.py` 曾因"L3 清单漏登"在 2026-11-02 专门做了一波"命名统一波以新名首次补登，修复漏登漂移"。同类缺陷，同一处置标准——`session_snapshot.py`（session-persist 波次产物，约 2026-12-07）目前就处在当时那个状态。

`cmdline_completions.py` 在正文里出现 5 次并被专门解释过一次"名单分歧是有意，不是漏登"——说明作者对这个漂移类别是有认知的，只是没覆盖到最新加的这个。

#### C4【P1】`post-merge-followup-fixes` 账本 21 项全未销，而对应工作已合入

`../documents/post-merge-followup-fixes-tasks.md` 实测：`- [ ]` **21 条**、`- [x]` **0 条**。
`post-merge-followup-fixes-plan.md` 头部状态仍写"待执行"，基线记为 `feature/enh-full-repo-review` @ `8da5ef11`，用户授权写的是"全部修复"。
*（2026-12-22 现状核注：以上为本评审时点快照，现已闭环——任务清单 21/21 勾选，plan 头部回填"全部完成"，见 §8 C4 行；此处保留原始实测数字不改写历史事实。）*

⚠️ 但 `.trae/reviews/2026-11-30-post-merge-review.md:63-84` 已逐条标注 S1/S2 定案、S3/G1–G13 已修、D-11 定案；对应实现提交（`6dc894e3` / `c96bd5f8` / `e016f197`）⚠️ 据称为 HEAD 祖先。

同时，⚠️ 该 spec 的 F3 规定用 `if not self.is_mounted`，而代码落的是 `is_attached`（`yate/editor_components/quickfix_panel.py:113-115`，本次实测确认该文件确有 2 处 `is_attached` 且无 `is_mounted`）。**一次偏离规格的实现，规格文档没有回写。**

一个 0/21 的活账本 + 已完成的实现 + 已改的谓词，是"文档与代码分家"最干净的样本：它意味着 `.trae/specs/` 这条流程线的收尾步骤没有闭环动作。

#### C5【P2】`.trae/documents/` 索引体系已失去导航能力

⚠️（规模数字为子代理统计，抽查一致）

- 实测量级：根平铺 214 篇 + 72 个族子目录 442 篇 = **656 篇 / 110,797 行**；
- `.trae/documents/overview.md` 自称"递归 582 篇 / 含状态块 171 篇（2026-11-21 实测）"——现测 656 / 172；
- §三"全量清单"仅 159 行，约 **497 篇未登记**；根 214 篇中约 145 篇不在索引（含 `any-elimination-plan.md`、全部 `full-repo-*`、`which-key-*`、`macro-*`、`lsp-navigation-*`、`unused-symbols-*`）；
- `overview.md:8` 承诺"每篇文档头部都有统一的可检索状态块"，实测 **172/656 ≈ 26%**；
- 递归死链 **243 处 / 45 个文件**两头解析不到，其中 **98 处指向 `editor_view/`**（包已改名）、6 处指向已删的 `yate/app_features/*`。这与 `overview.md:215` "可修复类相对链接已修复"直接冲突。
- 违反 `.trae/rules/doc-conventions.md` 的实例：13 篇文档含 `file:///` 绝对 URI 共 100 处；`which-key-ui-redesign-plans/overview.md` 直写 `D:\Programming\yate-which-key`（该约定 §五 明禁本机真实路径）；`git-integration-plans/issue-IKZ3YP.md` 违反文件名小写 ASCII。

值得强调：⚠️ **索引里登记的链接全部有效（0 条指向缺失文件）——漏登是单向的**。也就是这套体系的失败模式不是"写错"，而是"写完就不管"。这决定了修法应该是"生成"而非"修订"（见 §4 P1-4）。

#### C6【P2】同一主题的族重复，导致"现行真相"没有单一位置

⚠️ which-key 3 族 + 7 篇平铺（24 篇）；macro 2 族 + 5 篇；file-manager/filemgr 4 处入口（16 篇）；全仓审计/评审类 12 族 90+ 篇。

最典型的矛盾样本：`macro-record-replay-plans/overview.md:4-8` 自我标注"方案已排除、符号在现行代码中不存在、不得作为施工依据"，但保留 490 行正文且**不进根索引**——它既是"已作废"又是"仍在"。

另一例：`cmdline_completions` 先由 `ec-structure-reorg-cmdline-rename-plan-c.md` 落在 `flows/cmdline_completions.py`，4 天后由 `naming-refactor-plans/overview.md` wave-3 迁到根级 L1 并声明"不再列入 flows 枚举"。规则文本靠括注修补（R4 条内特意写"此处名单分歧为有意，不是漏登"）。

---

### D. 结构性串行点

#### D1【P1】`Editor` 是一个由设计制造的扇入扇出双重极点

实测：

| 指标 | 值 |
|---|---|
| `yate/editor.py` 行数 | 1060（`SIZE_EXEMPT_FILES` 登记，且 `test_editor_size_exemption_is_registered` 明确断言它在名单内） |
| `Editor` 类方法数 | **61**（其中 **51 个非私有方法**） |
| 类级注解属性 | 47 |
| `*flows` 属性 | 13（chunked/document/extension/file_manager/file_watch/git/macro/mouse/navigation/prompt/quickfix/session/window） |
| 扇出（import 的 yate 模块数） | **49——全仓第一**（第二名 `editor_compose.py` 43） |
| 近 6 周改动次数 | **26——全仓第一** |

关键在于：这个热度不是巧合，是 §三.8 的**接入清单规定的**。每新增一个 L3 流程模块必须：① 在 `editor.py` 加类属性注解；② 在 `_build_*` 工厂注入协作者；③ 更新 `Editor.__init__` 组装顺序注释；④ 可能登记 `UI_FROZEN_FILES`；⑤ 同步 §一 L3 清单与本清单。**5 个动作里 3 个落在同一个文件。**

后果有直接证据：`feature/enh-session-persist-mru` 分支为同步主干做了 **4 次** `Merge branch 'master' into ...`（`6082d09f`、`866e5d15`、`b1b8c02d`、`39ac6eae`），file-watcher 分支留下了 `44dc3353 chore(merge): resolve conflicts integrating master into feature/enh-file-watcher`。（注：该用户的既定做法是已发布分支用 merge 而非 rebase，因此这个摩擦是**结构性**的，不能靠换工作流消除，只能靠减少共享改动面。）

`_build*` 工厂实测为 0 个（已在 `editor.py` 之外）——它们在 `editor_compose.py`（`spawn=` 注入实测 10 处），说明拆分方向是对的，但**属性声明、组装顺序注释、`on_mount`/`on_unmount` 接线三件事仍然锚在 `editor.py`**。

同时 §三.7 给 `editor.py` 的豁免理由是"单一职责薄委托"——而它当前是 51 个公有方法。**"薄"已经名不副实**，且没有任何守卫度量"薄"。

#### D2【P1】`is_mounted` / `is_attached` 无口径，且已复发 4 次

实测分布：

- `is_mounted`：**20 处 / 11 个文件**（`editor_components/panes.py` 6、`file_manager/screen.py` 3、`highlighting.py` 2、`flows/completion_flows.py` 2 …）
- `is_attached`：**34 处 / 8 个文件**（`file_manager/screen.py` 9、`manual.py` 6、`highlighting.py` 5、`palette.py` 5 …）
- 同一个文件里两者并存：`file_manager/screen.py`（3 vs 9）、`highlighting.py`（2 vs 5）、`manual.py`（1 vs 6）、`find_replace.py`（1 vs 3）、`palette.py`（1 vs 5）、`terminal.py`（0 vs 2）
- `self.app.is_running`：**0 处**（说明这块没有第三种形态，只有两种）

⚠️ 评审语料记录这一特定错误 4 次：`2026-10-31-file-manager.md` B1 → `2026-11-01-pr-review-feat-file-manager.md`（守卫本身是空操作）→ `2026-12-03-pr-review-enh-git-integration.md`（**新修复又用了 `is_mounted`**）→ `2026-12-11-multi-dim-review.md` MAJOR 2。并且 `pr-review-deferred-fixes-plans/overview.md:66` 建议统一收敛 9 处死守卫，**无后续文档承接**。

**而 `textual-framework-hooks.md` 完全没有覆盖这一点**——该 wiki 只讲 `YateApp` 的 5 个"零引用"钩子（`get_theme_variable_defaults` / `action_quit` / `ENABLE_COMMAND_PALETTE` / `get_driver_class` / `on_event`），讲的是 L4；而反复咬人的坑在 **L2 组件生命周期**上。这个 wiki 的定位是对的（框架耦合台账），覆盖面错了。

#### D3【P2】豁免名单在净增长，而计划写的是"收缩"

§三.7 的原文承诺是"`SIZE_EXEMPT_FILES` 镜像 §三.7 名单……**big-module-split 各波拆分完成后同步收缩**"；`big-module-split-2-plans/overview.md` 目标 4 亦写"落地后从 `SIZE_EXEMPT_FILES` 移除"。

实测轨迹相反：

- 当前 8 项。
- `editor_lsp/manager.py`：2026-10-08 big-module-split f 波拆分后**出名单**（652 行）→ 2026-11-09 因新增 hover 请求封装**重新入名单**（875）→ 1168 → 1258 → 1259 → **1275**。
- `editor.py`：2026-11-04 big-module-split-2 拆分后 **摘除豁免**（800 行）→ 2026-11-12 宏录制 wave-3 **重新入名单**（807）→ 840 → 844 → 848 → 868 → 907 → 979 → 993 → 1008 → 1013 → 1055 → **1060**。
- `commands.py`：795 → 854 → 858 → 869 → 870 → **889**（2026-12-07 首次入名单）。

也就是说，**每一个新功能波都会把一个文件推过 800 行**。800 行阈值在这里没有产生拆分压力，只产生了登记压力——因为它被"单一职责长文件可登记豁免"这条出口绕过了，而这条出口的判定（"模块 docstring 能否一句话概括"）本身无守卫。

#### D4【观察】`tools/probes` 目录残留

`git ls-files tools/probes` 输出为空、`git log` 显示 `20b9449f refactor(probes): remove probe scripts and dedicated tests`（另有 `!153`/`!152` 两笔），但 `tools/probes/` 目录**仍在磁盘上**，仅含两个 `.pyc`（`pb6_real_input_harness.cpython-313.pyc`、`win32im_probe.cpython-313.pyc`）。

已跟踪文件确实删净了，所以这只是本地未跟踪残留（`.gitignore` 覆盖 `__pycache__`），**不是仓库问题**；但它说明"删除"类任务在本地环境不会自动收尾，且这类残留会让下一次 `dir /b /s tools` 式扫描产生误判。列出以便知悉。

---

### E. 门禁与平台矩阵

#### E1【P1】两套 CI 对"什么改动需要测试"的理解是相反的

| 维度 | `.github/workflows/test.yml` | `.workflow/test.yml`（Gitee Go） |
|---|---|---|
| 触发面 | 排除 `.trae/**`、`README*`、`yate/docs/**`、`docs/**` | **无 paths 过滤**（文档改动也跑全量） |
| 平台 | ubuntu + windows | Linux only（共享 runner 限制） |
| Python | 3.12 + 3.13（2×2 矩阵） | 3.12 |
| pytest | ✅ + coverage gate | ✅ + coverage gate |
| pyright strict | ✅（`--pythonplatform Windows`） | ❌ 无 |
| changelog gate | ✅ | ✅ |
| UI smoke | ✅（**仅 Windows 腿**） | ❌ 无 |

两个文件各自有大量注释解释分工（"the two configs are independent"、"Gate split vs the GitHub side"），设计是清楚的。但：

- **`.trae` 在 GitHub 被排除、在 Gitee 被包含**，而 `.trae` 里的规则表格**是守卫的解析输入**（C1）。同一份文档改动，一边跳过校验、一边全量跑——这个分裂恰好让该被发现的漂移两边都发现不了（Gitee 跑的是 `pytest tests`，`test_size_exemption_line_counts_match_rule` 会读 `.trae/rules/`，所以 **Gitee 侧其实是能抓到的**——只要那次 push 到 master 且只有文档改动。也就是说：能抓到，但 GitHub 侧抓不到，PR 评审阶段就漏了）。
- smoke 腿自述："Provisional: only the Windows leg runs -- **the Linux leg has never run in CI**"，注释还写着"Re-add ubuntu-latest once one CI round is green here"——这是一个明确的、有记录的、尚未兑现的门禁半边。

#### E2【P2】类型门禁是单平台的，而它自己造出了那些 `type: ignore`

`.github/workflows/test.yml` 的 lint job 跑 `pyright --pythonplatform Windows`（在 ubuntu runner 上），理由写得清楚：typeshed 按会话平台门控 Win32 桩，不加这个 flag 则 `pty_proc` ConPTY / `keyproto` 驱动 / `fonts` registry 会打穿零诊断门禁（pipeline #145）。并留了 `TODO(future work): Linux-platform lint`。

后果链：
1. 分析平台固定为 Windows ⇒ POSIX 分支（`fcntl`/`pty`/`termios`/`struct`/`signal`）在 pyright 眼里"import-not-found" ⇒ **必须**写 `# type: ignore[import-not-found]`（就是 A3 那 5 处）。
2. 反过来，在真实 Linux 分析平台上这些 ignore 会变成"不必要的"。也就是说，**这 7 处 suppressions 的正确性只在一种平台视角下成立**，而那种视角是唯一被 CI 采用的视角。
3. `# type: ignore` 无登记面（A3），因此这个耦合完全没有可发现性。

`arch-sec-audit-plans/overview.md` ⚠️ 已把"CI smoke Linux 腿""覆盖率阈值上调""dev 依赖去重""SECURITY.md""`.gitattributes` eol"五项列为"不动"，把 pyright Linux TODO 列为"A4/A5/A6 登记不修"。所以这是**已知并被主动搁置**的，本次评审的作用是把它重新摆到台面上并给出解锁成本评估。

#### E3【P2】覆盖率门禁比实测低 18 个百分点

`pyproject.toml`：`fail_under = 75`，同文件注释写"Measured 2026-11-04 (full suite, branch mode, Windows, after big-module-split-2): **93%** total（19366 statements / 1087 missing, 6190 branches / 578 partial）"。

理由也是写明的：两条平台腿覆盖互斥代码块（POSIX vs Windows 后端），所以门禁必须对两条腿都成立。这个理由**站得住**，但 75 是一个"两腿之并集的下界"，而不是"每腿的下界"。当前状态下，一次改动可以让 Windows 腿从 93% 掉到 76% 而 CI 全绿。

`test_gate_config.py` 断言的是阈值的**单一来源**（防止 CI 命令行重复写死），不是阈值的高度。这是正确的设计，但留下了一个未闭合的洞。

#### E4【P2】`tests/` 是无序平铺且刻意不设体量约束的最大代码体

实测：`tests/` **216 个 `.py` 文件、0 个子目录、91,749 行**，是 `yate/`（53,056 行）的 **1.73 倍**。

- **29 个测试文件超过 800 行**，最大 `test_lsp.py` **3,447 行**、`test_architecture.py` **2,415 行**、`test_vim_keymap.py` 2,297、`test_editor_core.py` 1,996、`test_file_manager.py` 1,526、`test_app_textual.py` 1,514、`test_config.py` 1,367、`test_ts_backend.py` 1,339、`test_changelog_tool.py` 1,251、`test_app_find.py` 1,210。
- 这是有意的：§三.7 写"守卫面自 2026-10-09 起覆盖 `yate/` 与 `tools/`（**`tests/` 不设限**）"。
- ⚠️ `2026-10-17-repo-structure-layering-audit.md` 的 **S-10「tests 平铺」** 明确记为"另案"，至今未承接。

我不认为"给测试设 800 行阈值"是对的建议（会催生文件碎片化）。真正的问题在另一处：**51 条架构守卫全在一个 2,415 行的文件里**。`test_architecture.py` 同时是"宪法解释器"（解析 `.trae/rules/` 表格）与"全仓唯一执法者"（18 个守卫集合常量），它的体积直接等于治理体系的体积。这条我在 §4 P2-3 给一个具体处置。

#### E5【观察】`dev` 与 `ts` 依赖组各写一遍 25 个 tree-sitter 包

`pyproject.toml` 里同一份 25 行 grammar 清单在 `[project.optional-dependencies].dev` 与 `.ts` 各出现一次，靠注释 `# keep in sync with the ts group below` 维系。这是 §C（"两处同步"制度）在依赖层的翻版。

---

## 4. 修改建议

按 **性价比**（风险削减 ÷ 工作量）排序。P0 两条建议本轮就做；P1 五条建议排进下一两个波次；P2 以下可进 backlog。每条都给了验收方式，避免"建议本身不可判定"。

### P0-1 把"拆解窗口不起新工作"变成一个入口、一条守卫

现状是 20 处走注入 `spawn=`（有闸门）＋ 13 处裸调（无闸门）并存。

1. 在 `Editor` 上提供唯一的语义入口（沿用 §四"动词=绑定方法注入"的既有口径，不新增协议、不新增层），使 L2 组件也经注入的 `spawn` 起 worker，而不是 `self.run_worker`。这一步不必一次做完：先让 `Editor.spawn` 成为唯一**新增**允许的写法。
2. 加守卫 `test_worker_spawns_go_through_the_gated_spawn`：AST 扫 `yate/**/*.py`，`*.run_worker(` 的接收者只允许出现在一个显式登记集合里（初值即当前 13 处遗留），**新增即红**，逐波清零。这与 `UI_FROZEN_FILES` / `ANY_REGISTRY` 已有的"存量冻结 + 增量禁止"手法完全同构，是仓库熟悉的样子。
3. 把 `terminal / palette / manual / highlighting / find_replace / file_manager screen` 这 6 个文件的 widget 级 worker 列为第一批收敛目标（评审语料自己已点名这批）。

验收：`python -m pytest tests/test_architecture.py -q` 全绿；守卫集合长度从 13 单调下降；`python -m pytest tests --cov` 不因新门控产生未覆盖分支。
成本：守卫本身小（可仿 `test_flow_modules_hold_no_app_handle` 的 AST 形态）；接线改造中等。

### P0-2 给 R8/R9/R10 各补一条最小守卫，并把 R9 的自相矛盾修掉

不要试图一次性"实现 R8"。三条规则的可执行程度不同：

- **R9（最值得，因为已经有漂移）**：新增 `test_r9_widget_ids_and_tcss_are_in_sync`。做法：从 `yate/resources/*.tcss` 提取全部 `#id` 选择器，从 `editor_compose.py` / `app.py` 的 `id="..."` 字面量提取实际传入的 id，断言两者互为子集（外壳 CSS 引用的 id 必须由 `Editor` 传入；组件自持 tcss 的 id 由该组件自带）。同时**把 R9 正文 id 枚举里的 `#file-manager-head` 删掉**——同一条文已宣告它 2026-11-07 整行删除。
- **R10**：新增 `test_key_dispatch_stops_after_handling`，AST 检查 `EditorView.on_key` 里消费分支后存在 `event.stop()`/`prevent_default()`；仓库已有 `test_support_mouse_gate_lives_in_app_on_event` 用行号比较做同类事，可直接沿用其形态。
- **R8**：这条的实质是"不许为共享状态新增窄协议"，而 R2 已经通过 `test_no_new_protocols` 挡住了 `Protocol`。**建议把 R8 标注为"由 R2 覆盖，无独立守卫"**，而不是补一条假守卫。这是本条建议里唯一"减少文档"而非"增加代码"的部分。

验收：守卫数 51→53；负向演练（故意改一个 id 不改 tcss）判红后还原——这是仓库既有惯例（§六 多条守卫都记录了负向演练）。

### P0-3 取消"文档不参与 CI"

`.trae/**` 之所以被 `paths-ignore`，是为了省下 656 篇文档改动的 CI 成本——这个动机是合理的（纯文档改动跑 91,749 行测试确实浪费）。但一刀切排除，把**唯一会读 `.trae` 的守卫**也一起排除了。

建议：加一个**只跑一致性检查**的轻量 job，触发条件恰好是 `paths: ['.trae/**']`：

```
python -m pytest tests/test_architecture.py -q -k "size_exemption or rule_doc or facade"
```

这样：文档改动 ⇒ 跑一致性守卫（秒级）；代码改动 ⇒ 跑全量。两边都不浪费。同时把 `.workflow/test.yml` 的文档触发语义与之对齐（见 P2-6）。

顺带解决 C2/C4 的根因：**目前"改文档"是这个仓库里唯一不需要任何机器验证的动作，而文档在这套体系里是守卫的输入。**

### P1-1 把规则文档里的**计数**从"人工数字"改为"从守卫推导"

C2 的 6 处漂移有一个共同点：全是**手抄的数字**（49/51、6/7/8、10/7、31、93）。这些数字被写了三遍（规则正文、表格行说明、守卫断言）。

建议（由易到难）：

1. **先修锚点脆弱性**（10 分钟，纯收益）：把 `test_size_exemption_line_counts_match_rule` 的定位串从含日期的 `"Current measured line counts (2026-11-30"` 改为日期无关的稳定标记——例如让文档标题固定写 `Current measured line counts`（守卫只 `index` 这个前缀），把日期挪到紧随其后的一行 `> 更新时间：…` 里。这样"更新表格日期"不再可能把守卫炸成 `ValueError`。
2. **让守卫生成数字，而不是比对它们**。`test_size_exemption_line_counts_match_rule` 已经在解析表格了，再加一条断言"§六 表格编号行数 == 实际收集到的 `test_*` 数（51）"，并把正文里所有 `**49** 个用例` / `**7** 个豁免文件` 改成不含具体数字的表述（"§六 对照表"）。
3. 保留真正需要人写的：豁免理由、规则文本、例外登记。
4. 具体先修 4 处：`:80` 的"49"、`:880` 的"长度为 6/7"（→ 8）、`:886` 的"7 个豁免文件"（→ 8）、表格标题日期标签（→ 与实际回填日期一致）。

### P1-2 补登 `session_snapshot.py` 到规则正文

一行成本。§一 L1 清单加入 `session_snapshot.py`，并注明它由 session-persist 波次引入、层秩与 `UI_FREE_FILES` 登记位置。同时补一条守卫：**`_LAYER_RANKS` 的键必须都是规则正文出现过的文件名**（这条守卫能一次性终结 C3 这类"守卫加了、文档没加"的单向漂移，成本极低，收益是这个漂移类别永久消失）。

### P1-3 把 L2 生命周期知识写进 `textual-framework-hooks.md`

这份 wiki 的定位（"零引用成员的由来"）正好是"框架耦合台账"，但覆盖面只有 L4。建议扩为两节：
- 现有 5 个 App 钩子（保留，但**去掉行号锚点**，改"符号名 + 所在类"——5 个锚点本次实测全部漂移，行号型锚点在活跃仓库里必然失效，见 C2）。
- 新增一节 **"widget 生命周期谓词"**：`is_mounted` 与 `is_attached` 的语义差别、为什么延迟回调守卫必须用后者（`file_manager/screen.py` 的 `is_attached` 演进链有 5 条 re-measure 记录可作依据）、以及"拆解窗口 `run_worker`"的约束（与 P0-1 的守卫互为文档与代码）。
- 再加一节 **"延迟回调与 timer 的退订责任"**：`call_later` 8 处 / `set_interval` 8 处的当前归属规则（`editor.py` 4 处 `set_interval` 是最大用户）。

理由：这两条坑（D2、A1）合计在评审记录里出现了 9 次。**同一个坑反复踩，说明知识在评审记录里，而不是在 wiki 里。**

### P1-4 让 `.trae/documents/overview.md` 变成生成物

C5 的失败模式是单向漏登（已登记链接 100% 有效，未登记约 497 篇）。这类问题不该靠"更勤快地维护"解决。建议：写 `tools/docs/index.py`（放 `tools/`，pyright 已覆盖该目录，`tools/` 的 `print` 也天然豁免），从文件系统生成清单/计数/状态块覆盖率/死链报告，并把 `overview.md` 的数字段改为脚本输出。挂到 P0-3 的轻量 job 上。

顺带产出死链清单，一次性处置 `editor_view/` 的 98 处历史引用（或按 `doc-conventions.md` §五"存量文档随下次修改逐步迁移"的既定裁定，只处理高频入口文件——**这个裁定应当尊重，不要专项清扫**）。

### P1-5 `# type: ignore` 与 `Any` 同等对待

两个方案，建议取前者：
- **加登记面**：仿 `ANY_REGISTRY` 建 `TYPE_IGNORE_REGISTRY`（键 = `文件#行锚或符号`，值 = 英文理由），加两条守卫（正向拦截未登记、反向拦截死登记）。7 处存量全部登记，理由都是"pyright 以 Windows 为分析平台，POSIX 模块不可解析"。
- 或者：把 `pty_proc.py` 的 POSIX 分支收进一个独立子模块（如 `editor_term/pty_posix.py`），使平台抑制局部化。

前者与仓库既有手法同构、成本低得多；后者更干净但触碰 `unused-symbols-cleanup-plans` 记录的"`pty_proc.py` 平台占位类签名契约不可改"约束。**建议前者。**

### P2-1 重新审视 `keymaps/vim.py` 的层秩与豁免理由

不建议现在动代码（`big-module-split-2-plans` 已明确把"不拆 vim.py"列为非目标，且这是有意识的决策）。建议做的是**让文档诚实**：
- §三.7 的豁免理由从"单一键映射域"改为"模态按键分派状态机 + operator/motion/text-object 编排"——描述它真正是什么。
- §二 职责表的 L1 行加一句注：`keymaps/vim.py` 除映射表外持有 vim 模态状态机与操作符编排，是 L1 中唯一直接驱动 L0 buffer 的模块（实测它 import `editor_core.buffer` / `textobjects` / `words` / `services.clipboard`）。
- 若将来要拆，候选切法（仅供决策，非本轮建议）：状态机（pending/count/register）与操作符执行分离，后者天然属于 `editor_core`。

### P2-2 消解 `services/*` 的同目录双裁决

在 R4 与 R11 之间二选一并写进规则：
- **推荐**：明确 `services/extensions/` **不受 R4 的 UI-free 约束**（因为它按层秩是 L3），并把 `test_keymaps_services_and_models_stay_ui_free` 的 rglob 改为排除 `services/extensions/`，在守卫里留一行注释指向该裁定。
- 或者：反向确认"extensions 一律 UI-free"，把它的层秩从 3 降到 0/1。但 `_LAYER_RANKS` 写 3 是有意的（R14 把它当 L3 机件），改秩牵连更广。

无论选哪个，**先把裁定写下来**——目前是"两条规则对同一目录给出相反结论，靠没人注意来维持和平"。

### P2-3 `tests/test_architecture.py` 的 18 个集合常量外移

2,415 行、51 条守卫、18 个登记集合（`_LAYER_RANKS` / `UI_FREE_PACKAGES` / `UI_FREE_FILES` / `UI_FROZEN_FILES` / `UPWARD_EDGES_FROZEN` / `SIZE_EXEMPT_FILES` / `SIZE_EXEMPT_LINE_COUNTS` / `ANY_REGISTRY` / `SCROLLBAR_EXEMPT` / `PRINT_EXEMPT_SITES` / `NON_ASCII_COMMENT_EXEMPT` / `EXTENSION_FACADE_NAMES` …）同居一处。

建议把**登记表**抽成 `tests/architecture_ledgers.py`（纯数据，无测试），守卫留原文件。收益：登记一处改动即 diff 干净、reviewer 只看表；也让"生成规则文档数字"（P1-1）有明确 import 目标。**不建议拆守卫本体**（拆了会让"哪条规则被禁用了"变得难查，反而伤治理）。

### P2-4 `Editor` 的扇出面：度量它，而不是拆它

拆 `Editor` 的 51 个公有方法不是好主意（§二 就是要求它做"横跨多个协作者的操作"）。建议：
- 新增一条**只报告、不判红**的观测用例，打印 `len(Editor._flows attributes)` 与 `editor.py` 行数，并把趋势写进 `CHANGELOG` 之外的一个 `docs/architecture-metrics.md`（或 `tools/` 报告）。让"每波 +5 行"这件事可见，是决定何时真正处置的前提。
- 短期可做的小动作：把 §三.8 清单的第 ② ③ 步（工厂构造 + 组装顺序注释）合并到 `editor_compose.py` 内，使 `editor.py` 每波只承担**类属性注解**一处改动。这是把串行点从 5 降到 2 的实质手段，且不需要新抽象。

### P2-5 覆盖率与平台腿

- 把 `fail_under` 从 75 提到 **两条腿各自的下界**：先量一次 Windows 腿与 Linux 腿的分别总数，取 min 再留 2–3 点缓冲。这不是"上调阈值"，是"让阈值有意义"。⚠️ `arch-sec-audit-plans/overview.md:36-40` 曾把"覆盖率阈值上调"列为不动——若仍维持该裁定，请至少在 pyproject 注释里写明"75 = 两腿并集下界，非单腿下界"。
- smoke 的 Linux 腿按 workflow 注释自己设的条件补上（"Re-add ubuntu-latest once one CI round is green here"）——目前没有任何机制会触发这个"once"。建议改成 backlog 上的一条显式项。

### P2-6 其余

- **两套 CI 的文档触发语义对齐**（见 P0-3）：Gitee 侧无 `paths` 过滤而 GitHub 侧有，同一改动两边成本完全不同。
- **`dev`/`ts` 的 grammar 清单去重**：`pyproject.toml` 不支持变量引用，可用 `tools/` 脚本生成 + 一条守卫断言两组 grammar 集合相等，替代注释里的 `keep in sync`。
- **review 类定义收口**：明确 `multi-dim-review` 为全仓评审唯一入口，`python-code-review` 降级为"片段级通用检查"，`code-review-expert.md` 统一到 BLOCKER/MAJOR/MINOR 词汇（三套并存这件事本身已是一个被记录的现象）；`.trae/agents/coder.md` 若确无调用点则删除（与用户"死配置选择删除而非标注隐藏"的偏好一致）。
- **context 压缩阈值冲突**：`task-orchestration.md` §四 写 90%，四个 agent 文件写 75%。取一，其余引用它。
- **测试口径冲突**：`misc-rules.md`/`task-orchestration.md` 要求统一 `-n auto`；`pr-review` Step 3.6 与 `textual-pilot-smoke` 收尾门禁写的是无 `-n auto` 的串行，且解释器在 `.venv\Scripts\python.exe` 与裸 `python` 间分叉。统一为一份 `misc-rules.md` 单源，其余文件链接过去。
- **`legacy-issues.md` 的 3 条流程风险**里包含 `test_flow_modules_hold_no_app_handle` **非递归扫描**——这条是守卫自身的盲区，建议顺手核实（本次未独立复核，⚠️ 二手）。

---

## 5. 建议的验收命令

```bat
:: 架构守卫（应 51 → 建议 P0 后 53~54）
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q

:: 全量 + 覆盖率门禁（复现 CI）
.venv\Scripts\python.exe -m pytest tests --cov=yate --cov-branch --cov-report=term-missing -n auto

:: 类型零诊断（务必带平台 flag，理由见 .github/workflows/test.yml 注释）
pyright --pythonplatform Windows

:: 文档一致性（P0-3 新增的那个轻量 job）
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q -k "size_exemption or facade"

:: 行数口径核对（与 SIZE_EXEMPT_LINE_COUNTS 比对）
.venv\Scripts\python.exe -c "import pathlib;[print(len(pathlib.Path('yate/'+f).read_bytes().decode('utf-8','ignore').splitlines()),f) for f in ['keymaps/vim.py','editor_core/buffer.py','editor_lsp/manager.py','editor.py','editor_components/file_manager/screen.py','editor_components/view.py','commands.py','editor_syntax/langdefs.py']]"
```

> 注：本仓库 `cmd.exe` 下不要指望 `tail`/`grep`/`find`/多行 `python -c`；行数一律 `splitlines()` 口径。

---

## 6. 附录 A：实测数据

### A.1 规模

| 区域 | 文件 | 行数 |
|---|---|---|
| `yate/`（Python） | 183 | **53,056** |
| `tests/`（Python） | 216（平铺，0 子目录） | 91,749 |
| `tools/`（Python） | 92（9 个子包） | 17,965 |
| `pack/`（Python） | 1 | 208 |
| `.trae/documents/` | 656 | **110,797** |
| `.trae/reviews/` | 149 | 19,797 |
| `.trae/rules/` | 8 | 1,904 |
| `.trae/wikis/` | 2 | 448 |
| `.trae/agents/` + `.trae/skills/` | 9 | 1,205 |
| **治理语料小计**（`.trae/` 六目录，21 文件口径 = rules+wikis+agents+skills） | — | **134,151** |
| `yate/docs/`（双语手册，属产品而非治理语料） | 17 | 6,454 |

**文档 : 代码 ≈ 2.53 : 1**（134,151 / 53,056）；若含 `yate/docs/` 手册则 2.65 : 1。测试 : 代码 = 1.73 : 1。

### A.2 分层与耦合

- 向上导入边：**0**（`UPWARD_EDGES_FROZEN == frozenset()`）
- 最高扇出：`editor.py` 49、`editor_compose.py` 43、`flows/overlay_flows.py` 18、`diagnostics.py` 15
- 最高扇入：`logs` 71、`session` 32、`paths` 29、`editor_components` 27
- 模块级 2-cycle：**6**；包级 SCC：**2**（其中一个成因是 L3 的 `services/extensions`，合法但使 4 包不可分）
- `Editor`：61 方法（51 公有）、47 类属性、13 个 `*flows`

### A.3 类型与日志纪律

- `TYPE_CHECKING`：**0**（R6 达成）
- `# type: ignore`：**7**（全在 `editor_term/pty_proc.py`，无登记面）
- 注解位 `Any`：`ANY_REGISTRY` 7 键；我的 AST 原始节点计数 12（同一符号可有多个注解节点，与 7 不构成矛盾——守卫为绿说明全部已登记）
- `Protocol` 基类：4（等于 R2 冻结白名单）
- 裸 `except:`：**0**；宽异常：300 处 / 78 文件
- 模块级可变/实例形绑定：105（多数是 `log = tracing.get_logger(__name__)` 与 `__all__`，属 R12 要求的形态）

### A.4 并发面

| 原语 | 站点 | 主要位置 |
|---|---|---|
| `run_worker` | 45 / 21 文件 | `editor_compose.py` 11、`app.py` 5、`manual.py` 4 |
| `set_interval` | 8 / 5 | `editor.py` 4 |
| `call_later` | 8 / 7 | `editor_lsp/manager.py` 2 |
| `threading.Thread` | 5 / 1 | **全部**在 `editor_term/pty_proc.py` |
| `asyncio.create_task` | 3 / 2 | `editor_lsp/client.py` 2 |
| `subprocess.*` | 33 / 7 | `services/shell.py` 10、`editor_lsp/client.py` 6 |

### A.5 近 6 周改动热度（`--since=2026-11-01 -- yate/`）

```
26  yate/editor.py            13  yate/session.py
24  yate/resources/manual.en.md  12  yate/editor_components/terminal.py
24  yate/resources/manual.zh.md  12  yate/keymaps/keys.py
20  yate/editor_compose.py       11  yate/app.py
18  yate/commands.py             10  yate/yaterc_options.py
17  yate/editor_lsp/manager.py   10  yate/flows/lsp_navigation_flows.py
16  yate/keymaps/vim.py          10  yate/services/workspace.py
15  yate/editor_components/view.py 10 yate/editor_dispatch.py
13  yate/config.py                9  yate/services/extensions/api.py
13  yate/editor_components/file_manager/screen.py  9  yate/actions.py
```

手册双语文件并列第二（24/24）——与 `Editor`（26）几乎同频，印证"每个功能波都要同时改 外壳 + 两份手册 + 规则文档 + 守卫登记表"，即 §3D1 的串行代价。

### A.6 体量守卫现状（全部核对为一致 ✅）

```
keymaps/vim.py 1771 · editor_core/buffer.py 1565 · editor_lsp/manager.py 1275
editor.py 1060 · editor_components/file_manager/screen.py 1051 · editor_components/view.py 977
commands.py 889 · editor_syntax/langdefs.py 841
```

---

## 7. 附录 B：与既有评审记录的关系

本报告刻意**不重复**已在 `.trae/reviews/` 里逐条登记的功能性缺陷（例如 2026-11-26 的 6 个 Suspect、2026-12-11 的 5 个 Suspect、`shell=True` 孙进程问题）。那些是**代码级**待办，账目清楚。

本报告关注的是它们背后的**共同成因**：

| 评审记录里反复出现的表象 | 本报告定位的成因 |
|---|---|
| worker 生命周期问题 5 次复发 | A1（不变式无单一入口、无守卫） |
| 挂载谓词用错 4 次 | D2 + P1-3（知识在评审记录里而非 wiki 里） |
| 豁免/登记表两处同步忘做 6+ 次 | C1 + C2 + P1-1（文档是守卫输入却免验证、数字靠手抄） |
| 并行 flake / 恒真断言 6+ 次 | E4（测试体无结构约束；但此项我反对加行数阈值） |
| 修复自身引入回归 4 次 | C4（账本不销 → 无"改动前后状态"的可追溯基线） |
| pyright 门禁范围漏 `pack/` 两次 | E1/E2（门禁配置分散在 4 处、无一致性检查） |

若只按评审记录逐条修，这六类还会再来。P0 三条 + P1-1/P1-2/P1-3 六项，针对的正是这六个成因。

---

## 8. 2026-12-20 现状附记（复核与闭环记录）

复核基线：`master` @ `0198f0ba`（v0.2.19，含 IL3XKW `!166`）；处置分支
`feature/ref-arch-review-closure`（方案文档
`../documents/arch-review-closure-plan.md`，无人值守授权由用户 2026-12-20 指令一次性给出）。
守卫计数：评审时 51 → 复核时（!166 后）56 → 本波后 **64**（§六 表由
`test_rule_guard_table_covers_collected_cases` 与实际用例双向钉死）。

| 条目 | 现状 | 处置 |
|---|---|---|
| A1 worker 生命周期 | **闭环**（守卫面） | §六 #57 `WORKER_SPAWN_LEGACY_SITES` 冻结 14 个 AST 调用点（13 遗留裸调用 + `app.py` 闸门自持 1），新增即红；负向演练判红。L2 六文件的注入接线改造为登记的偿还目标，待后续波次 |
| A2 R8/R9/R10 | **闭环** | #58（app.tcss id ↔ shell composers；组件 tcss id 须有定义点）、#59（`EditorView.on_key` stop + prevent_default）；R8 注记"由 R2 覆盖，无独立守卫"；R9 的 `#file-manager-head` 自相矛盾已随既有波次修掉 |
| A3 `type: ignore` | **闭环** | #60/#61 + `TYPE_IGNORE_REGISTRY`（7 处存量全登记，键 = `路径#错误码`） |
| A4 review 定义 | **闭环** | `code-review-expert.md` 改经 `multi-dim-review` 路由、词汇统一 `[BLOCKER]/[MAJOR]/[MINOR]`；孤儿 `coder.md` 删除（无调用点，recycle 可恢复） |
| B1 vim.py 层秩 | **文档诚实化** | §三.7 豁免理由改写为"模态状态机 + operator/motion/text-object 编排"、§二 L1 行加偏差注（P2-1）；不动代码 |
| B2 services 双裁决 | **闭环** | R4 条款明文裁定 extensions 归 R11 管辖 + 守卫 rglob 排除 `services/extensions/`（P2-2） |
| B3 包级导入环 | **维持开放** | 观察登记（沿用 2026-11-05 r2 §六先例）；`from __future__ import annotations` 支柱事实不变 |
| B4 editor⇄compose 环 | **记录闭环** | R6 条款补"有意取舍"注记，循环不再是未被记录的意外 |
| C1 文档免 CI | **闭环** | 新增 `.github/workflows/docs-consistency.yml`（`paths: ['.trae/**']` → 架构守卫套件 + 索引报告，秒级）；`.workflow/test.yml` 注释对齐语义（Gitee 保持无过滤、作合入后兜底） |
| C2 文档漂移 | **闭环** | 规则正文侧已随 IL3XKW M5 清零（单源化）；wiki 侧本轮修复：`editor_view/` 5 处、行号锚点改符号锚、`31/93` 硬数字改指向 `tests/test_architecture.py`；wiki 其余行号引用按"随下次修改迁移"保留 |
| C3 session_snapshot | **闭环** | §一 L1 补登 + 出处注；#62 使 `_LAYER_RANKS` 每键必须在规则正文出现，终结该漂移类 |
| C4 账本 21 未销 | **闭环** | 逐条对照当前代码核实后勾选（每条附 file:line 证据）；plan 回填状态与 F3 `is_attached` 偏离注记 |
| C5 索引失能 | **工具闭环 + 一处实测反例** | 新增 `tools/docs/index.py`（stdlib-only，pyright 零诊断）+ `tests/test_docs_index.py`；实测 670 篇 / 状态块 25.2% / 未登记 510 / **已登记死链 179 处·57 篇——本报告 §3C5"已登记链接全部有效"的断言实测不成立**（评审时该结论为二手 ⚠️ 条目）。守卫面据此收窄为"overview.md 自身零死链 + rules 允许清单"；未登记与死链维持"随下次修改迁移"既定裁定 |
| C6 族重复 | **维持开放** | 尊重"存量不批量迁移"裁定，无专项清扫 |
| D1 Editor 串行点 | **部分缓解** | IL3XKW plan-g 已把工厂/组装顺序迁 `editor_compose.py`（ASSEMBLY_STEPS 即数据，#56 钉死）；P2-4 的报告型度量列为 backlog |
| D2 挂载谓词 | **知识闭环** | wiki 新增 §6 生命周期谓词（`is_mounted` 不复位 vs `is_attached`、file_manager 收紧链、拆解窗口约束）；谓词口径统一已随 C4/F3 注记固化 |
| D3 豁免净增长 | **已闭环（!166）** | M4 增量预算（>50 行须附拆分评估）+ M5 单源；本波零新增豁免 |
| D4 tools/probes 残留 | **不动作** | 本地未跟踪 `.pyc` 残留，非仓库问题（复核确认 `.qwen` 类会话暂存已清理） |
| E1 两套 CI | **语义对齐** | 见 C1 行；smoke Linux 腿维持 arch-sec-audit 既有 backlog 裁定 |
| E2 单平台 lint | **可发现性闭环** | `TYPE_IGNORE_REGISTRY` 使平台耦合可检索；Linux-platform lint 维持"登记不修" |
| E3 覆盖率门禁 | **注释澄清** | pyproject 注明 75 = 两腿并集下界、非单腿下界；阈值不动（既有裁定） |
| E4 tests 平铺 | **维持开放** | 不设阈值是既定裁定（本报告同意）；P2-3 登记表外移列 backlog（规则正文大量引用 `tests/test_architecture.py` 登记表为唯一事实源，外移需全仓改写，风险收益失衡） |
| E5 grammar 双份 | **闭环** | #63 断言 `dev`/`ts` 两 extras 的 tree-sitter 集合相等 |
| P2-6 杂项 | **闭环** | context 阈值统一 90%（3 个 agent 文件）、测试口径统一 `-n auto` + worktree venv（pr-review / textual-pilot-smoke）、`legacy-issues.md` 非递归扫描条目核实销案（现扫描面 = 顶层 + flows/，docstring 已声明，属有意设计） |

本附记只登记事实与去向，修复排期见 `../documents/arch-review-closure-plan.md` 回填记录。
