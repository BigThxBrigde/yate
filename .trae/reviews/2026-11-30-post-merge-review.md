# Post-Merge 多维评审：`feature/enh-full-repo-review`（2026-11-30）

- 时间：2026-11-30；模式：`multi-dim-review` 合并后增量评审闭环（只读评审 + 当轮修复）。
- 基线：分支 `feature/enh-full-repo-review`；master `805b8b19`；
  master→分支合并提交 `8af42acc`（冲突为 §三.7 行数表与其镜像 `SIZE_EXEMPT_LINE_COUNTS`，
  按合并后实测 1737/881 取 master 侧，三方镜像一致后架构守卫全绿）。
  合并后分支树与 master 树完全一致（`git diff master HEAD` 为空）。
- 评审口径：合并增量 `f504aef4..HEAD`（53 文件，主体 quickfix-nav 特性 + 双语文档 + 冒烟场景）。
- 方法：5 名只读审查员两波 fan-out（SA D1-D2 ∥ SB D3-D5 ∥ SC D6-D7；SD D8-D10 ∥ SE D11-D13），
  主代理逐条现读回读复核候选、亲跑六道门禁；修复波 FW-a/FW-b 后由
  `code-review-expert` 复审，复审发现的 1 MAJOR + 4 MINOR 由主代理迭代闭合。
- 计划文档：[post-merge-review-plan.md](../documents/post-merge-review-plan.md)。
- 排除项：生成物内容（changelog 四件）、lock/二进制、既有已闭环项（无新证据不重提）。

**Overall: APPROVE（修复后）— 0 BLOCKER / 3 MAJOR / 19 MINOR 全部当轮闭环**
（首轮评审 2 MAJOR + 15 MINOR，复轮回炉 1 MAJOR + 4 MINOR）；
4 SUSPECT / 13 SUGGESTION 登记（§③）。修复提交：`76d029be`（产品面 26 文件
+499/−80）、`c71348e8`（测试/工具/文档面 16 文件 +389/−81）、
`f0da7316`（复轮回炉 7 文件 +90/−5）。

## ① 十三维度小结

| 维度 | 结论 | 关键发现与处置 |
|---|---|---|
| D1 正确性 | 2 MAJOR + 3 MINOR，全修 | 面板 open 先 repaint 后 show 且无 on_resize→隐藏期零宽跳过裁剪，`on_resize` 兜底（实测 Textual 8.2.8 display 翻转必发 Resize）；label 内部换行击穿一条目一行不变式→`splitlines` 折叠；reveal 视口含边框 off-by-one→content region；空 severity 悬空分隔符→分段省略；jump 失败零日志→tracing 留痕 |
| D2 健壮性 | clean | 全域唯一 except 为具体 `OSError` + 用户反馈；theme attach/detach 成对；buffer 恒 ≥1 行反证越界钳制候选 |
| D3 安全 | clean | 条目/chooser/结果区渲染全为 `Text.append` 纯文本或 escape 后 markup；reveal `is_file()` 守卫；无新增 exec/shell/反序列化面 |
| D4 算法复杂度 | 2 MINOR + 1 SUGGESTION，全修 | `lsp_sync` 循环不变量 `Path(doc.name)` hoist、`counts_for` 重复复制重扫→就地 `diags` 求和、severity labels 常量化；复杂度类全线性 |
| D5 性能 | 0 分级 + 2 SUSPECT | 常数级无实测入 Suspects（见 §③） |
| D6 架构边界 | clean（1 MINOR 修） | R1–R15 无违例；`UI_FROZEN_FILES` 死登记 `modals` 删除；`SearchResultsFn` 别名落主模块保方向 |
| D7 结构与职责 | 2 MINOR 修 | 守卫用例计数 48→49 三处同步（§一/§六/对照表）；`flows/__init__` 惰性论证 docstring 随 session import 如实改写；SIZE 镜像三方对账（vim 修复后 1744） |
| D8 类型纪律 | 1 MINOR 修 | 跨模块回调别名缺失（`Callable[[list[FileMatch]], None]` 两处内联）→ PEP 695 `type SearchResultsFn`；future-annotations/绝对导入/@override 15 文件逐核通过 |
| D9 风格惯用法 | 4 MINOR 修 | `lsp_sync` 模块 docstring overlay 过期、`QuickFixList` 摘要行断句、`push_jump` 调用方枚举过期、面板 severity 渲染段（并入 D1 处置） |
| D10 并发/运行时 | 1 MINOR 修 + 1 SUSPECT | `quickfix_flows` 零 logger 违 D10 留痕→补 lazy-% warning；worker→面板未挂载窗口纯读码不可证，入 Suspect |
| D11 测试与验证 | 4 MINOR 修 | replace 选择契约钉值、unknown severity 分支用例、`raising=False` 移除、`_Harness.picked` 死脚手架转断言；三处 `inspect.getsource` 文本钉全部改行为钉（LSP PIPE spy / 截图时序 / seed 转发） |
| D12 文档双语 | 2 MINOR 修 | 冒烟场景 docstring「Three」→「Five」；计划文档计数自相矛盾订正；lsp/manual 双语成对逐段核对通过；CHANGELOG 生成物形态核验无手改 |
| D13 硬门禁 | 全绿 | 见 §④ |

## ② 复轮回炉（`code-review-expert` 复审 `76d029be~1..c71348e8`）

- **[MAJOR] manual.py `_on_theme_change` × `_pending_width` 竞态**：resize 在途时主题
  worker 以旧缓存宽渲染、被新鲜度守卫整体丢弃且无自愈定时器（修复前至少颜色刷新）。
  修：主题路径先认领 `_body_width()` 为 pending 再按该宽渲染；补判别用例
  `test_theme_change_claims_the_freshest_width`（`f0da7316`）。
- **[MINOR] 折行字符集不全**：`replace` 三连漏 `\v \f \x85 \u2028 \u2029` →
  `" ".join(label.splitlines())` 一行收口。
- **[MINOR] 控制字符拦截止于 `ord<32`**：DEL/C1/Cf 不拦 →
  `unicodedata.category in ("Cc","Cf")`，测试补 `\x7f`/`\x85`/`\u200b`。
- **[MINOR] §一 依赖图执法面「48 个用例」漏同步** → 49。
- **[MINOR] harness M16 新分支零覆盖** → 新增
  `test_run_one_sweep_skips_exited_apps_and_dedupes_theme`（已退出非末位 app 只记
  no_crash + theme_restored 去重双分支）。

## ③ Suspects（登记，需运行时/实测证据）

| id | 位置 | 主张与取证方向 |
|---|---|---|
| S1 | `yate/keymaps/keys.py:222` + `vim.py:109` | ESC 后快速连按 j/k/q 终端侧可能合并为 alt 序列被提前消费；需 keyproto/Textual 驱动超时切分的运行时取证 |
| S2 | `yate/editor_components/find_replace.py:407` | 扫描完成→quickfix 镜像链为第二个全量消费者，大命中集叠加线性重建；需 profiler 实测 |
| S3 | `yate/flows/lsp_sync.py` worker 回调 | 面板未挂载窗口 `query_one` 抛 NoMatches 由 Textual 记录而 root 静默；常规时序不可达，需 pilot 时序证据 |
| S4 | `tests/test_theme_reset_fixture.py` | 依赖 pytest 私有 `_fixture_function`（9.2.0 实测存在）；pytest 升级改名即碎 |

## ③b SUGGESTION 登记（确认属实、咨询性，不影响结论）

| id | 位置 | 内容 |
|---|---|---|
| G1 | `tests/test_architecture.py` `test_collaborators_keep_widget_coupling_frozen` | R11 守卫只遍历已登记键，新增 flows 模块 import editor_components 不被拦截；建议对 `yate/flows/*.py` 全量扫描 |
| G2 | `.trae/rules/architecture-boundaries.md` §三.8 第 2 条 | 规则要求流程属性 `= None` 初值，全仓实践为纯注解；措辞与实践二选一订正 |
| G3 | `yate/commands.py` | 781 行距 800 阈值 19 行，下波命令增量将触发 §三.7 处置评审 |
| G4 | `yate/session.py` `snapshot()` | docstring「A copy」实返同一 tuple（语义无害），措辞可改 |
| G5 | `yate/flows/lsp_navigation_flows.py:263` | `for r in rows` 单字母与近邻 `loc` 命名不一致 |
| G6 | `yate/keymaps/vim.py:110-111` | `_NAVIGATION_KEYS` 字面量两行挤列无尾逗号 |
| G7 | `yate/flows/quickfix_flows.py` jump 失败分支 | 游标已前移但面板不高亮重绘（有 error 消息兜底） |
| G8 | `yate/session.py` `replace()` | 空批次也会覆盖列表级 `label`（无生产消费者） |
| G9 | `tools/smoke_test/scenarios/lsp_navigation.py:430` | `"references" in rendered` 裸子串理论假绿（M12 弱化残留，同场景有状态钉） |
| G10 | 提交 scope | `docs(plan)` 与 `docs(plans)` 历史混用 |
| G11 | `yate/editor_core/diff.py` `_display_width` | `expandtabs(8)` 与可配置 `tab_width` 脱钩（方向保守），宜注释注明保守口径 |
| G12 | `yate/editor_components/quickfix_panel.py` `on_resize` | 「display 翻转必发 Resize」钉在 Textual 8.2.8 实测，升级检查清单应登记该耦合 |
| G13 | `yate/keymaps/vim.py` `;`/`,` 重复 | 仍至 `_MAX_COUNT` 的 O(count×lines)，超出 M8/D-15 登记范围 |

## ④ 硬门禁（主代理亲跑，HEAD `f0da7316`）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings | 0 |
| `pytest tests/ -q -n auto` | 全绿 | 0 |
| `pytest tests/test_architecture.py -q` | 49 passed | 0 |
| `pytest tests/ --cov=yate --cov-branch -n auto` | 4172 passed · 10 skipped，覆盖率 **92.88%**（阈值 75） | 0 |
| `tools.smoke_test run --jobs 4` | 129/129 场景（检查数 1579/1579 于 `c71348e8` 实测） | 0 |
| `tools.changelog check` | released 段一致（Unreleased 滞后 84 提交，规则容忍） | 0 |

## ⑤ 登记项复核

- **2026-11-28 pr-review M1–M19**：本轮全部处置——M1–M9 修（`76d029be`，M1 残留
  `manager.py` 注释、M5/M9 派生问题随 `c71348e8`/`f0da7316` 收口）、M10–M16 修
  （`c71348e8`）、M17 修（`c71348e8`）、M18 前轮已闭、M19 修（`c71348e8`）。
- **D-15a/D-15b**（性能残留）：闭合——diff 显示宽度 cap 500 + 降级路径；
  vim `p`/`P` 钳制 `_MAX_PASTE_REPEAT=1000`（宏告警路径保留，实测一致）。
- **D-16**（theme 测试私有耦合）：闭合——公共 API 哨兵 + 生成器推进 + A/B 顺序对。
- **D-11**（M4 退出语义）：不动，维持待用户裁决。
- **quickfix-nav 轮登记**（M1 自动开面板 / M2 替换选择语义 / M3 on_key 死路径 /
  A-12 全量重建）：现读复核全部 unchanged，登记维持。
- **2026-11-26 全仓库轮**：33 findings 与 pr-review 3 MAJOR 修复形态未被本增量破坏
  （回滚用例判别力抽查通过）。

## ⑥ 豁免台账（Step 9）

| 命中 | 吸收集 | 备注 |
|---|---|---|
| `editor.py` 881 / `vim.py` 1744 / 其余 5 文件 | `SIZE_EXEMPT_FILES` + `SIZE_EXEMPT_LINE_COUNTS` + 规则 §三.7 | 三方实测一致（修复波后复测） |
| `flows/quickfix_flows.py`、`flows/lsp_sync.py` 等 editor_components 导入 | `UI_FROZEN_FILES` | 先登记后 import；本波删除 lsp_sync 死登记 `modals` |
| 字符串字面量内 `·…—✖▲●` | 不触 NON_ASCII 守卫口径 | 注释/docstring 零新增非 ASCII |
| `quickfix_panel` 滚动条 | 未用豁免 | R15 双调用直接满足 |
| `UPWARD_EDGES_FROZEN` | 空集维持 | 本增量无新向上连线 |

## ⑦ Strengths

- 合并冲突以「实测行数取 master 侧 + 三方镜像同步」解决，守卫当场验证而非盲选一侧。
- 三处源码子串钉全部升级为行为钉，判别力经回滚推演确认（rechops/paste 钳制/截图时序）。
- 主题 fixture 三层防御对 xdist 分裂的降级语义有明确论证。
- 复轮 MAJOR 是「修复自身引入的窄竞态」，回炉后原语义与新鲜度守卫同时成立。
