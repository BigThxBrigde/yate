# full-repo-audit r4 · 13 维全仓审计（2026-12-28）

**Scope**: `master` @ `a67b5810`，`yate/` 全包 188 文件 / 48k 行 + tests/tools/pack 关联面。
前例：r1 2026-09-26 / r2 2026-10-18 / **r3 2026-10-18**（[2026-10-18-full-repo-audit-r3.md](2026-10-18-full-repo-audit-r3.md)）。
本轮为 r3 后首次全仓扫尾，重点覆盖 r3 之后的新增面（encoding/EOL、chunked、editorconfig、
file-manager 三栏屏、soft-wrap 布局）。同日完成的 `!170` EditorConfig 合并后 13 维复核
（diff 基线 `c4ec53c9..a67b5810`，31 文件 +3704−51）原为独立记录
`2026-12-28-editorconfig-post-merge.md`，现并入本文档附录（见文末）。

**方法**（multi-dim-review Step 6 fan-out）：五路只读读者（SA D1-D3 / SB D4-D5 / SC D6-D7 /
SD D8-D10 / SE D11-D12+登记项），主代理逐条复证（file:line 回读 + 活探针实测），门禁全由
主代理亲自执行。SA/SC 首轮经 Explore 通道回报被摘要管线压扁，改由主代理直接复证 SA 的
6 条在途线索、并以独立读者重派 D6/D7，两路结论互相印证。

## Hard gates（主代理实测）

| 门禁 | 结果 |
|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings，exit 0 |
| `pytest tests/ -q -n auto` | exit 0 全绿 |
| `pytest tests/test_architecture.py -q` | exit 0（65 守卫） |
| `pytest --cov=yate --cov-branch -n auto` | 92.97% ≥ 75，exit 0 |
| `tools.smoke_test run --jobs 4` | 1579/1579 checks，129/129 scenarios，exit 0 |
| `tools.changelog check` | exit 0（unreleased 落后 18 commit 属"刷新于 release"口径） |

```
Overall: REQUEST_CHANGES — 1 MAJOR / 7 MINOR / 1 SUSPECT / SUGGESTION 若干
```

修复方案：[review-audit-r4-fixes-plan.md](../documents/review-audit-r4-fixes-plan.md)
（分支 `feature/fix-audit-r4`，应修尽修闭环轮）。

## Findings

**[MAJOR] yate/editor_core/encoding.py:102-112（`decode_probe`）+ yate/editor_core/chunked.py:97-125 — 64 KiB 头部探测在多字节序列中间截断时把 UTF-8 大文件误判为 GBK/gb18030**
Problem: 探测串 `raw[:65536]` 若断在一个多字节字符中间，utf-8 严格解码必然失败；
带 BOM 分支 `break` 落候选链、无 BOM 分支直接落候选链，而 GBK/gb18030 对截断字节串
几乎总能"成功"解码 → 整个 chunked 文档用错误 codec 解码为乱码。活探针实测：
`decode_probe(('测试内容'*20000).encode()[:65536])` → `('gb18030', 0)`；同一文件
全量 `decode_bytes` → utf-8。违反 IL678W 计划自设的"全量与分块结论一致"目标
（[file-encoding-eol-plans/overview.md](../documents/file-encoding-eol-plans/overview.md) L11）。
已登记的"64 KiB head probe tradeoff"（[2026-12-26-file-encoding-eol.md](2026-12-26-file-encoding-eol.md) L42）
覆盖的是 EOL/CR-only 近似，不含本编码误判 → 新证据成立。触发条件：文件 ≥ chunked
阈值（config `large_file`，默认下限 1 MiB）且 64 KiB 边界落在多字节序列内——CJK 文本
概率约 2/3。
Fix（方向建议）: 带 BOM 时信任 BOM（严格解码失败不再 break 到候选链，或先按
`errors="ignore"` 容错）；无 BOM 候选验证前把探测串尾部回退到 ≤3 字节的完整边界
（utf-16 回退 1 字节），再走严格解码。

**[MINOR] yate/editor_core/buffer.py:1168,1176,1217,1225 — 多点删除路径 O(k²)，与插入侧已完成的 O(k log k) 优化不对称**
Problem: `delete_at_points` / `delete_forward_at_points` 每处理一个 point 都
`for p,(pr,pc) in new_pos.items()` 全量重扫已记录位置；同文件
`insert_at_points:1104-1126` 已示范 suffix-sum + bisect 正确形态，L1096 注释自证
该优化"只做了 insert 一侧"。多点全选后 backspace/delete 是热路径，k 可达数千。
Fix: 复制插入侧模式（降序行表 + 后缀和 + bisect）。

**[MINOR] tests/test_architecture.py:212-266 — `UI_FROZEN_FILES` 10 处陈旧超登记**
Problem: 9 个文件键全部登记了裸包名 `"yate.editor_components"`，但实测 `yate/flows/*.py`
25 处导入全为子模块路径，零处裸包导入；守卫 #9（:987-988）为精确成员判定
（`module in allowed`），死条目永不判红。另 `flows/window_flows.py` 登记的
`"yate.editor_components.explorer"` 已偿还（实际只导入 commandline/panes，explorer
仅存于 :249 docstring 引述）未出名单。与 §三.3"登记失效（死键）也红"的仓库自律不符。
Fix: 删 9 条裸包名 + 1 条 explorer；可选补一条反向守卫（登记模块须有对应活导入）。

**[MINOR] .trae/rules/architecture-boundaries.md §二 L2 行 — 规则文本自相矛盾**
Problem: §二 职责表 L2 行写"不直连 LSP 状态"，而 R3 明文把 `LspManager` 列为组件
可接受的注入协作者，实做亦如此（editor_compose.py:259 `StatusBar(ed.session, ed.lsp, ...)`）。
两条规则对同一注入面给出相反裁决。
Fix: 修订 §二 措辞与 R3 协作者白名单对齐（如"不直连 LSP 状态**机内部**，经注入的
LspManager 只读查询除外"）。

**[MINOR] yate/services/yxp/records.py:77,140,150、yate/services/yxp/install.py:335、yate/editor_components/theme/themes.py:449,536,538,543,564 — 9 处 `# pyright: ignore` 违反 python-coding-style §4.2 禁令且无登记面**
Problem: §4.2 明文"禁止 `# pyright: ignore` 抑制（用 `cast()` 或精确类型）"，实测
yate/ 内 9 处（`reportUnusedFunction`×4、`reportUnnecessaryIsInstance`×5）；与
`# type: ignore` 的登记制（TYPE_IGNORE_REGISTRY + 守卫 #60/#61）不同，本类抑制
既无豁免登记也无守卫执法，属"规则声称禁止、现实存在、执法面空白"三向漂移。
Fix: 二选一——按 TYPE_IGNORE_REGISTRY 先例建登记守卫，或逐处改 `cast()`/精确类型
（themes.py 五处是运行期防御校验，可改为对入参先 `dict` 视图化避免冗余 isinstance）。

**[MINOR] yate/editor_core/document.py:432,435 — 保存路径全文 split 两遍**
Problem: `len(original) == len(text.split("\n"))` 之后 `zip(text.split("\n"), original)`
再次 split，O(total)×2 + 两份全行列表。
Fix: split 一次存局部变量复用。

**[MINOR] yate/editor_core/search.py:189 — 跨行替换检测扫全行表**
Problem: `if any("\n" in line for line in new_lines)` 对整份行表逐行扫描；buffer 行模型
不变式决定未触行不可能含 `\n`，扫描面应为 `by_row`。
Fix: `any("\n" in new_lines[r] for r in by_row)`。

**[MINOR] yate/editor_core/completion.py:160-164 — 越界行清理物化全键表扫描**
Problem: `for r in [row for row in cached.rows if row >= len(buf.lines)]` 每次增量刷新
O(document rows) 建表找越界键；`cached.row_count` 已知，替代即
`range(len(buf.lines), cached.row_count)` 区间迭代。
Fix: 按已知区间删除。

## Suspects

**[SUSPECT] yate/editor_components/highlighting.py:309-339 — 编辑后 token 重建的 O(document) Python 级遍历**
Claim: `_rebuild_tokens_on_edit` 从首个脏行 while 到 EOF，未变行走 identity+state
复用但仍逐行 append（100k 行文件每 content_version 一次，估 10-30ms 尖峰）；
delta==0 且尾部行未变时尾部两段可整体切片拼接（C 级 memcpy）。
Uncertainty: 切片替代与现循环同为 O(document)，属常数因子优化，需 profiler 实测
复用循环在典型/极端文档上的真实占比后再决定是否立项（r3 先例："0 defects, 2 suspects"）。

## Suggestions（登记即可，不影响裁决）

- **[SUGGESTION]** yate/editor_components/commandline.py:87,96 — `PromptInput.history`
  只 append 不裁剪（相邻去重），全仓唯一无界增长的实例缓存；建议定长 FIFO（500）。
- **[SUGGESTION]** yate/editor_core/buffer.py:493-494 满栈 `del self._undo[0]` O(1000)
  指针搬移 → `deque(maxlen=1000)`；:701 `add_cursor_at` 列表成员判定 O(k) → 伴随 set
  （_multi_points 已有 seen-set 先例）。
- **[SUGGESTION]** yate/editor_components/view.py:555-571,669 — `_syntax_kinds` 按整行
  建 kinds 表而渲染只消费窗口段；token 已按 start 有序，可 bisect 窗口首 token 只填窗口。
- **[SUGGESTION]** yate/editor_components/palette.py:267 — `root.resolve()` 在 per-file
  循环体内重复求值，可外提；:431-452 refilter 全量打分后 `sort` 再切前 12，可
  `heapq.nsmallest` + `len(q)>len(t)` O(1) 预筛。
- **[SUGGESTION]** yate/editor_components/diff/__init__.py、yate/editor_components/file_manager/__init__.py —
  纯 docstring 包根缺 `from __future__ import annotations`（§4.1 字面要求；零注解面无行为影响，
  随下次修改补齐）。
- **[SUGGESTION]** 嵌套深度 4 的三处：keymaps/vim.py:615、editor_core/buffer.py:1136、
  buffer.py:1185（均带注释可读，继续加深时再评估）。
- **[SUGGESTION]** yate/editor.py:714-722,655-656 — 游标 clamp 算术写在 L3（2-3 行，
  可下沉 view 几何或 buffer 原语）；editor.py:364 `terminal_panel.styles.height` 为
  全 L3 唯一直写 widget `.styles.*`（布局非着色，不违 R13 字面，规则收紧时是首个迁移点）。
- **[SUGGESTION]** 守卫缺口四条（规则声称 vs 执法面）：§三.5② 包根禁 re-export、
  §四 禁全局 EventBus/字符串事件名、§四 下层禁读 `app._xxx`（#23 只覆盖 flow 的
  `self.app`）、§4.2 禁 `# pyright: ignore`（见 MINOR #5 的登记面方案）。
- **[SUGGESTION]** 覆盖盲区：`dist_meta`、`editor_core/indentation`、`editor_core/completion`、
  `flows/window_flows`、`flows/prompt_flows` 无专名测试文件；`editor_sprites` 仅 2 处
  测试引用。
- **[SUGGESTION]** 冒烟缺口：editorconfig 零冒烟场景（参考列/状态栏 Col 段无像素级
  钉桩）、file_manager 仅 1 场景。
- **[SUGGESTION]** tests/test_trust.py:126、test_shell.py:406、test_theme_palettes.py:498、
  test_pack_wiki_lint.py:136/153/176/299 — caplog 未显式置 `yate.propagate=True`，
  现靠 pytest catching_logs 直挂 handler 兜底，建议补显式接线。
- **[SUGGESTION]** 本索引卫生：#32 行状态标记 🔧 与正文"已闭环"矛盾（应 ✅）；
  #81 销账条件已满足（vim count 钳制与 buffer_completions 下沉均在当前树）待销；
  §一"每轮增量补一段"惯例自 2026-12-15 后中断。

## Registry re-check（README §一 未闭环项 + 本轮相关登记）

| id | 简述 | 复核 |
|---|---|---|
| 4 | ⏸ Gitee AI 评审平台限制 | 仍成立（基础设施侧，本地不可取证） |
| 9 | 📌 scrollbars 守卫 | 仍成立：scrollbars.py:40 render_bar 在位 + test_scrollbars.py 存在 |
| 10 | ⏸ 真机人工矩阵 | 仍成立（无人值守不可执行） |
| 11 | ⏸ textobjects 无界扫描 | 仍成立：textobjects.py 无任何 MAX/limit/radius 常量 |
| 14 | ⏸ devtools 桥 handler 类定义在工厂内 | 仍成立：logs.py:692/710 |
| 25 | 👀 closes_block 未接线 | 仍成立：全仓仅 indentation.py 定义 + 注释引述，零调用点 |
| 32 | 🔧 pack bundle | **已失效**：正文已闭环，标记陈旧（见 Suggestions） |
| 33 | ⚠️ O-1/O-2 进程组/Job Object | 仍成立（选型变更级，另案） |
| 51/52/53 | ⏸ workspace 复制守卫 | 仍成立且**不在仓**：workspace.py:418-443 copy_entry 已有自嵌套守卫 |
| 81 | ✅ 待销账 | **证据变化**：vim.py:63 _MAX_COUNT 钳制 + completion.py 下沉均在当前树，可销 |
| r3 D4/D5 修复 | 渲染热路径系列 | 未回潮（本轮 D4/D5 复扫，仅余上文新列项） |
| 2026-11-18 wrap_layout 修复 | update 全表遍历 | 不变：per-line 复用 + 实测 13.9ms/50k 行，Fenwick 留作未来选项 |
| IL678W 64KiB probe 权衡 | EOL/CR-only 近似 | **新证据**：编码误判不在原权衡范围（MAJOR 单列） |
| 2026-12-28 post-merge 4 MINOR | editorconfig 尾部 | 不变（已并入本文档附录，同日记录） |

## Exemption ledger（命中即合规，全表活体核对）

- NON_ASCII_COMMENT_EXEMPT：editor_sprites/characters.py:62 的 `§` 引述命中（已登记）。
- ANY_REGISTRY 7 键 / TYPE_IGNORE_REGISTRY 2 键（7 处抑制位全在 pty_proc.py）/
  PRINT_EXEMPT_SITES / WORKER_SPAWN_LEGACY_SITES 4 键：双向核对无死键无未登记命中。
- SIZE_EXEMPT_FILES 8 文件与 SIZE_EXEMPT_LINE_COUNTS 逐键等于 splitlines() 实测
  （vim 1771 / buffer 1565 / fm-screen 1062 / editor 1030 / lsp-manager 1008 /
  view 989 / commands 909 / langdefs 841），零漂移。
- UI_FROZEN_FILES：无缺登（25 处实际导入全在名单）；10 处**超登记**陈旧 → MINOR。
- SCROLLBAR_EXEMPT 空集属实（AST 传递基类扫描：editor_components 全部可滚动子类
  模块均成对调用两函数）。

## Dismissed candidates（反证排除，逐条给据）

- editor_dispatch.py:111-113 TOGGLE_KEYS 先于 active_mode 检查吞键：L101-102 注释
  自证"全局 chord 在命令行编辑中保持可用"为有意设计 → KILL。
- session.close_active 数值 clamp：test_session.py:266-277 钉死"关闭后激活前一个
  邻居"契约（身份保持属 close_under 路径，:572-600 已实现）→ KILL。
- dirty range 四调用点（completion peek / highlighting take / lsp peek 闸门 /
  document_sync 文档）：契约全部用对，test_completion_popup.py:694-712 钉死 → KILL。
- open_chunked `_original_eols` 仅头部探测：chunked 文档 read_only 且 save 被
  document_flows.py:482-489 拒绝 → KILL。
- indentation `else:` 同时 opens/closes：消费方 buffer.py:951 只用 opens_block
  （回车后加缩进对 `else:` 恰为正确语义），closes_block 面见登记项 #25 → KILL。
- file_manager_flows.py:263 while 循环空 docs IndexError：session 恒 ≥1 doc
  （close_active 末位补 scratch），循环以单 scratch 终止 → KILL。
- chunked `_read_chunk_lines` 锁外读遇外部截断：退化为空行 + watcher 报外部修改，
  `_advance_boundary_locked` 防无进展自旋 → KILL。
- CR-only 检测仅头部 64 KiB：属已登记的 head-probe 权衡面（EOL 近似），无新证据 →
  维持登记。
- yaterc 失败文件保留部分副作用：docstring 明文声明 → KILL。
- loader `hash(resolved)` 参与模块名：PYTHONHASHSEED 随机化仅影响命名不影响正确性 → KILL。
- view.py `_syntax_kinds` 整行表 / palette 全量 sort：非复杂度类违规（O(行) 与
  O(m log m) 均标准做法），降级 SUGGESTION。

## Strengths

- 六门禁全绿 + 覆盖率 92.97%，四张登记表双向活体（守卫 #50/#51/#60/#61 语义与现状一致）。
- D10 并发面纪律成熟：16 处 to_thread 全为纯 IO/计算、pty 回调全走
  call_soon_threadsafe、裸 call_later 句柄全部字段化并 cancel、主题测试有 autouse 兜底。
- D8 静态面达标：186/188 文件 `__future__` 在位、legacy typing 零命中、相对导入零命中、
  App/Screen 注解全精确形态、62 处 @override 与 reportImplicitOverride=error 吻合。
- 渲染/编辑热路径的既有优化面广（identity 快路径、bisect 区间表、debounce 成对、
  有界缓存成风），本轮复杂度类违规仅余删除路径 O(k²) 一处不对称残留。

---

# 附录 · !170 EditorConfig 合并后 13 维复核（2026-12-28，并入自 `2026-12-28-editorconfig-post-merge.md`）

**Scope**: `master` @ `a67b5810`（PR !170，diff 基线 `c4ec53c9..a67b5810`，31 文件
+3704−51）。分支级评审（`2026-12-27-pr-review-editorconfig.md`）之后的合并后质量
扫尾：复核前轮 4 项发现的闭环有效性 + 全 13 维独立取证。只读评审，不改产品代码。

**Hard gates（该轮本机实测，非转述）**:

| 门禁 | 结果 |
|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings，exit 0 |
| `pytest tests/ -q -n auto` | exit 0，全绿（4 skip） |
| `pytest tests/test_architecture.py -q` | exit 0（守卫 #1-#65） |
| `pytest --cov=yate --cov-branch -n auto` | 92.98% ≥ 75，exit 0 |
| `tools.smoke_test run --jobs 4` | 1579/1579 checks，129/129 scenarios，exit 0 |
| `tools.changelog check` | exit 0（released 段 up to date） |

```
Overall: REQUEST_CHANGES — 0 BLOCKER / 4 MINOR（1 项登记不修）
```

## 附录 Findings

**[MINOR] yate/editor_core/document.py:47-51, 416-417 — `insert_final_newline = true` 折叠末尾换行串，保存静默删掉尾部空行（登记不修，见附录 Deferred）**
Problem: `_apply_final_newline(text, True)` 实现为 `text.rstrip("\n") + "\n"`，把
**全部**末尾换行删光后补一个。EditorConfig 语义只要求"文件必须以换行结尾"——
`"a\n\n"`（尾部空行）本已满足，保存却被改写为 `"a\n"`，用户内容（空行）丢失且
buffer 与磁盘不一致（下次打开行数变少）。`false` 方向（删光末尾换行）符合
"不得以换行结尾"语义，无问题。行为被 `tests/test_editorconfig_application.py:206-212`
（`b"a  \n\n"` → `b"a\n"`）钉死，且实现形态系方案有意钉死
（[editorconfig-application-plan-b.md](../documents/editorconfig-plans/editorconfig-application-plan-b.md)
L41：`text.rstrip("\n") + "\n"`），属"设计选择偏离 EditorConfig 规范语义"而非
计划外缺陷。双语手册"保存管线"第 2 步只写"确保或移除末尾换行"
（[editorconfig.en.md](../../yate/docs/editorconfig.en.md)
L66-67 / zh L57），未披露折叠行为——文档缺口独立成立。
Fix（方向建议，未实施）: true 分支改为仅在缺失时追加——
`return text if text.endswith("\n") else text + "\n"`；同批改写钉死用例并同步
双语手册措辞。空 buffer 特例见附录 Suspects。

**[MINOR] yate/editor_components/view.py:777 — `in_pad` 死条件**
Problem: `(guide_idx is None or guide_idx >= end)` 中 `guide_idx is None` 永假——
L736-738 只在 `guide_col is not None and 0 <= guide_col < text_w` 时置 None 之外的
值，而 L776 前两个合取项恰好保证该前提成立，故 `guide_idx` 此处必非 None。
Fix: 删去 `guide_idx is None or`，直接 `guide_idx >= end`。

**[MINOR] yate/editorconfig.py:357 — LRU touch 的 `_CACHE.pop(directory)` 无默认值，存在线程竞态窗口**
Problem: `cached is not None` 检查与 `pop` 非原子；`session.open_async` 经
`asyncio.to_thread(self._open_sized, ...)`（session.py:451）在线程池执行，两线程
同时命中同一目录缓存时后者 `pop` 抛 `KeyError`，异常沿 open 路径上抛。当前调用面
（顺序 await 的 UI 打开）使窗口极窄，但 `pop(directory, None)` 一行即可消除。
Fix: `_CACHE.pop(directory, None)`，或给 `_CACHE` 配 `threading.Lock`。

**[MINOR] tests/test_editorconfig_application.py:233 — 用例名与行为相反**
Problem: `test_save_policy_handles_mixed_eol_file_without_noop_replay` 的 docstring
（"still replays per-line EOLs"）与断言（`b"a\r\nb\nc\r\n"` 逐行 EOL 保留）都证明
回放**发生**了，名字里的 `without_noop_replay` 恰与实际相反。
Fix: 更名为 `..._replays_mixed_eol_when_line_count_unchanged` 一类准确表述。

## 附录 Deferred

- **document.py `insert_final_newline = true` 折叠行为**：实现形态由 plan-b 钉死、
  用例固化，改动属语义决策（改实现 vs 补文档披露），须走 plan 流程由用户裁定，
  本轮只登记。文档缺口（双语手册未披露折叠）随该决策一并处置。

## 附录 Suspects

**[SUSPECT] yate/editor_core/document.py:416-417 — 空 buffer + `insert_final_newline = true` 写出单换行**
Claim: `""` → `"\n"`，空文件保存后变成 1 字节文件；vim `fixendofline` 对空 buffer
不动作，主流工具行为不一。
Uncertainty: 需要确认目标语义（保持空文件 vs 补换行）；补一个空 buffer 用例钉死
所选行为即可闭环。

## 附录 Suggestions

- **[SUGGESTION]** tests/test_editorconfig.py:42 — docstring 引用 `_MAX_CACHED_DIRS`，
  实际公共常量名是 `MAX_CACHED_DIRS`，统一表述。
- **[SUGGESTION]** yate/editorconfig.py:35 — `_CACHE` 值类型标注含 `| None`，但
  缓存写入点（L371）从不存 `None`（miss 直接 return，不入缓存），可收窄为
  `tuple[int, int, ParsedEditorConfig]`。
- **[SUGGESTION]** yate/session.py:374-396 — `apply_editorconfig` 是跨层调用
  （L1 → L0 文件 IO + 生效值改写 buffer 选项），失败面有 `_load_config` 的
  warning，但"应用了哪些覆盖"无 debug 日志；补一条 `log.debug("editorconfig: %s
  -> tab_width=%s use_spaces=%s", ...)` 惰性占位记录可省 `--diag` 往返。

## 附录 Registry re-check（前轮 4 项闭环有效性）

| 前轮发现 | 现状 | 证据 |
|---|---|---|
| MAJOR `[]]` / `[]-]` 首 `]` 崩溃 | 已修且钉死 | editorconfig.py:257-264 首位置字面成员；test_editorconfig.py:202-218 全绿；本机探针 `[]]`/`[!]]` 匹配正确 |
| MINOR `root` 节内误生效 | 已修且钉死 | editorconfig.py:128-132 `current is None` 闸门；test_editorconfig.py:278-297 |
| MINOR `[!]` 退化 `[^/]` | 已修且钉死 | 未闭合类落 L266-268 字面 `[`；test_editorconfig.py:226-227 |
| MINOR 参考列按 cell 计数 | 按裁定登记说明 | en L96-98 / zh L80 双语"限制"段 + a937b7f5 |

## 附录 Dismissed candidates（取证后排除）

- 非法节头（`[]` / `[unclosed`）后属性并入上一节：实测确认存在，但这是标准 INI
  语义（无效行忽略、键值归属当前节），模块 docstring "Malformed lines ... are
  ignored" 已覆盖 → 排除。
- 字符类转义字符双处理（`[a\-b]`）：实测生成 `^[a\-\-b]$`——两次都输出**转义后**
  的 `\-`，不构成 range 起点，无过度匹配 → 排除。
- 参考列在软换行续行重复出现：屏幕锚定是有意设计（af97d45e 钉死，双语手册
  "视觉标尺"表述）→ 排除。
- 值大小写敏感 / `latin1` 忽略 / 节名整体小写：均为文档明示的设计取舍
  （en L20-29 / zh 对应段），有钉死用例（test_editorconfig.py:67-107, 396-411）→ 排除。

## 附录 Exemption ledger

本波次**零新增**豁免登记：`editorconfig.py` 按 L0 登记于 `_LAYER_RANKS`（:170）与
`UI_FREE_FILES`（:206），守卫 #65（:2757）与规则正文（§一 L0 清单 + mermaid + §六
#65）三处同步在位；未触碰 `SIZE_EXEMPT_FILES`（510 行 < 800）、`UI_FROZEN_FILES`、
`ANY_REGISTRY`、`TYPE_IGNORE_REGISTRY`、`PRINT_EXEMPT_SITES`、`SCROLLBAR_EXEMPT`、
R2 Protocol 白名单。

## 附录 D6 架构复核

R1-R15 全查通过：`diagnostics.py`（L3）→ `yate.editorconfig`（L0）向下依赖；
`cli.py`（L4）注入 `DiagnosticsInput` 快照新增两字段，无反向 import（R3，
`test_diagnostics_module_does_not_import_editor` 钉死）；L2 `statusbar` / `view`
只消费具体 `Document` 协作者（R3/R8）；`session.py`（L1）→ L0 解析器（R4 守卫
#65 执法 editorconfig 自身 UI-free）；无新 Protocol / TYPE_CHECKING / 禁用命名；
状态栏指纹元组纳入 `max_line_length`（statusbar.py:234）缓存正确。

## 附录 Strengths

- 前轮全部发现以"先红后绿"负向演练闭环并钉死回归用例，本复核逐一实测有效。
- 解析器防御面成熟：`re.error` 兜底永不崩 open、花括号深度/分支双上限、LRU 双缓存
  （目录 256 + 编译 glob 512）、mtime+size 失效、BOM 剥离。
- 测试与文档覆盖密度高（1143 行新测试 + 双语指南 + 限制清单），保存策略只改写字节
  不动 buffer/dirty 基线的设计干净。
