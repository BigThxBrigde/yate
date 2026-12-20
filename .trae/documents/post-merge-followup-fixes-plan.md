# Spec：合并后评审遗留项「全部修复」（2026-11-30）

- 基线：worktree `yate-full-repo-review`、分支 `feature/enh-full-repo-review`、HEAD `8da5ef11`。
- 状态（2026-12-20 核实回填）：已全部完成——F1-F17 对应实现提交 `6dc894e3` / `c96bd5f8` /
  `e016f197`，文档销账提交 `81660ccd` / `f978923c`；
  [任务清单](post-merge-followup-fixes-tasks.md) 21 项已逐条对照当前代码核实勾选，
  六道门禁数字见评审记录 §⑧。
- 来源：[post-merge 评审记录](../reviews/2026-11-30-post-merge-review.md) §③（S1–S4）、
  §③b（G1–G13）；[修复方案](full-repo-review-fixes-plan.md) §七 D-11。
- 用户授权：「全部修复」＋全程无人值守；D-11 由「待用户裁决」转为按最小安全语义定案。
- 纪律：产品源码 `yate/**` 由主代理修改；英文注释；pyright strict 零诊断；行长 ≤100；
  修复带判别用例（回滚判红）；`vim.py` 行数变动须三方同步（`SIZE_EXEMPT_LINE_COUNTS` =
  规则三.7 = 评审记录，当前 1744）；文档禁盘符路径；每步分别提交（`fix(review)` /
  `test(review)` / `docs(review)` / `docs(plan)`），不 push；临时脚本用后即删。

## 一、取证任务（先证据后处置，SUSPECT 纪律）

| id | 取证 | 方法 | 判定规则 |
|---|---|---|---|
| E1 | S1：终端把 ESC+j/k/q 合并为 alt 序列是否属实 | 临时脚本喂原始字节 `\x1bj` 给 keyproto/Textual 输入解析（先 `dir(keyproto)` 摸 API），记录产出的事件名 | 合并属实 → 歧义为终端侧固有、应用层不可分辨 → 不改分派语义，补注释记录危害并如实定案；不属实 → 直接销案 |
| E2 | S2：扫描完成→quickfix 镜像链第二全量消费者的常数占比 | 临时脚本构造 20 000 命中 `FileMatch` 集，`perf_counter` 分别计时 `_scan` 等量级、`set_search_results` 展平、`QuickFixList.replace`、面板 `_body_text` | 镜像链 ≪ 扫描（预期成立，扫描为文件 I/O 主导）→ 实测数字入记录后销案；否则做增量化修复 |
| E3 | S3：worker 回调落在面板未挂载窗口的 `query_one` | 临时脚本：未挂载 `QuickFixPanel` 直接 `repaint()`，确认 `NoMatches`；并核对 `editor_compose` 挂载时序 | 可达性以守卫收口（见 F3），pilot 时序证据入记录 |

## 二、修复清单（决策完备）

### 产品面 `yate/**`（主代理）

- **F1（S1 处置）**：按 E1 结果，在 `keys.py` QUICKFIX_* 常量注释与 `vim.py`
  `_NAVIGATION_KEYS` 注释处补一句英文：legacy 终端会把 ESC+字母合并为 alt 序列，
  应用层无法与真实 alt 键区分（kitty 协议终端可区分）。不改分派。
- **F2（S2 处置）**：按 E2 结果，实测数字与结论写入评审记录；无产品改动（预期）。
- **F3（S3）**：`quickfix_panel.py::_paint` 首行加 `if not self.is_mounted: return`
  守卫（`on_mount` 内调用时已挂载，不受影响）；`tests/test_quickfix_panel.py`（或
  对应测试文件）补判别用例：未挂载直接 `repaint()` 不抛 `NoMatches`。
  - 偏离注记（2026-12-20 核实）：实现落的是 `if not self.is_attached: return`
    （`yate/editor_components/quickfix_panel.py:115`），非 spec 原文的 `is_mounted`。
    理由：统一挂载谓词口径——`is_mounted` 在 `on_mount` 体内尚为假，按原文实现会
    吞掉挂载期首次绘制；`is_attached` 在 `on_mount` 内已为真，且挂载本身会触发
    绘制，跳过未附着面板无损。判别用例
    `tests/test_quickfix_panel.py::test_repaint_before_mount_is_skipped_not_raised`
    钉住该语义。
- **F4（G5）**：`lsp_navigation_flows.py:263` `for r in rows` → `for loc_row in rows`。
- **F5（G6）**：`vim.py` `_NAVIGATION_KEYS` 字面量改每键一行 + 尾逗号；行数变动后三方同步。
- **F6（G7）**：`quickfix_flows.py::jump_to` 两个失败分支（`OSError` / `revealed` 为假）
  在 `return` 前补 `self._repaint()`，面板高亮跟随已前移的游标；补用例钉「失败后
  面板重绘一次」。
- **F7（G8）**：`session.py::QuickFixList.replace`：`self.label = label` 改为
  非空批次才覆盖；批次为空且列表清空时 `label = ""`。核对既有钉该行为的用例并同步。
- **F8（G11）**：`diff.py::_display_width` 补英文注释：固定 8 列展开、与可配置
  `tab_width` 脱钩属保守口径。
- **F9（G12）**：`quickfix_panel.py::on_resize` docstring 补一句：冒烟场景
  `quickfix_panel_next_prev_and_jump_back` 是该 Textual 8.2.8 耦合的升级金丝雀。
- **F10（G13）**：`;`/`,` 重复由 `for _ in range(n)` 改为把 `n` 作为 `count` 透传
  `_repeat_find → _resolve_find → _find_target → find_char(count=n)`（normal 分支
  1003-1017 与 visual 分支 694-716 两处；visual 的 forward-inclusive 补一步保留）。
  复杂度降为 O(line)；till 相邻边界语义随 `find_char` 计数路径变为 vim 一致
  （`2t` = 第二个匹配前一列），用例钉住新行为并钉 `3;` 与三次 `;` 常规等价。

### 测试 / 工具面

- **F11（S4）**：`tests/conftest.py` 把 autouse `reset_theme_state` 改为
  `yield from _theme_state_reset()`（模块级生成器 = 可测缝）；
  `tests/test_theme_reset_fixture.py` 删除 `_fixture_function` 内省，改为直接驱动
  `_theme_state_reset()` 过 yield。判别力：删生成器内 teardown 调用 → 本用例红；
  删 fixture 的 `yield from` → 同 worker 下 A/B 对红（分裂时降级为无害，沿用既有论证）。
- **F12（G1）**：`tests/test_architecture.py::test_collaborators_keep_widget_coupling_frozen`
  改为遍历 `yate/flows/*.py` 全集，未登记文件的 `editor_components` 导入直接判红；
  已登记键仍按白名单核。判别用例：临时新增含 import 的 flows 文件 → 守卫红（用后即删）。
- **F13（G9）**：冒烟场景 `lsp_navigation.py` 的 `"references" in rendered` 改为
  钉面板行前缀 `"references |"` 与首个条目 label 特征串（读 `_NavFakeClient` 定串）。
- **F14（D-11 定案）**：`tools/release/cli.py::release` 拆分异常处理：
  `RuntimeError/OSError/ValueError` 维持 `_abort_with_rollback` → exit 1；
  `KeyboardInterrupt` 回滚后原样 `raise`（CPython 未捕获 KeyboardInterrupt 退出码 130），
  与已批准方案 M4 对齐。`tests/test_release_cli.py` keyboard-interrupt 参数化分支
  改为 `pytest.raises(KeyboardInterrupt)` + 回滚断言不变；核对 `main()` 无吞异常包装。

### 文档面

- **F15（G2）**：`.trae/rules/architecture-boundaries.md` 三.8 第 2 条措辞改为
  与实践一致（类属性纯注解，工厂在首次使用前赋值；不要求 `= None` 初值），等行替换防行数锚点漂移。
- **F16（G3/G10 定案）**：G3 为前瞻提醒（`commands.py` 781/800），无代码动作，
  记录注明；G10 提交 scope 统一为 `docs(plan)`（历史 31:5 多数），本轮提交即遵循，记录注明。
- **F17**：评审记录 §③/§③b/§⑤ 登记项转「已修/已定案」附提交号；`.trae/reviews/README.md`
  索引行同步；本 spec 工件收尾提交。

## 三、波次与验收

| 波 | 内容 | 验收命令（worktree `.venv`） |
|---|---|---|
| W1 | E1/E2/E3 取证（临时脚本，用后即删） | 脚本输出记录进收尾提交说明 |
| W2 | F1–F10 产品面 | `pytest tests/test_quickfix_panel.py tests/test_quickfix_flows.py tests/test_keymaps_vim.py tests/test_session.py tests/test_diff_words.py tests/test_lsp_navigation_flows.py -q`；`pyright yate/`；行数复测三方同步 |
| W3 | F11–F14 测试/工具面 | `pytest tests/test_theme_reset_fixture.py tests/test_architecture.py tests/test_release_cli.py -q`；`pyright tests/ tools/`；冒烟定点场景 |
| W4 | F15–F17 文档 + 收尾 | `tools.mdlint` 通过；六道门禁全绿 |

六道门禁（主代理亲跑）：`pyright yate/ tests/ tools/ pack/`、`pytest tests/ -q -n auto`、
`pytest tests/test_architecture.py -q`、`pytest tests/ --cov=yate --cov-branch -n auto`、
`tools.smoke_test run --jobs 4`、`tools.changelog check`。

## 四、风险与回滚

- F10 改变 till 相邻边界语义：属向 vim 对齐的既有缺陷修正，用例双钉（等价 + 边界）。
- F12 扩大守卫扫描面可能暴露未登记 import：逐文件核对后补登记或改 import，不放宽守卫。
- F14 退出码 1→130 是行为变更：仅 Ctrl+C 路径，方案 M4 原文即此语义，测试同步钉。
- 每波独立提交；任一波无法转绿 `git revert` 该波提交后如实登记，不扩大范围。
