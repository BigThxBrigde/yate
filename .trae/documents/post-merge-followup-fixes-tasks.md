# Tasks：合并后评审遗留项「全部修复」

按序执行；[post-merge-followup-fixes-plan.md](post-merge-followup-fixes-plan.md) 为唯一规范来源。状态：`[ ]` 待办 / `[x]` 完成。

## W1 取证（主代理，临时脚本用后即删）

- [x] T1 E1：keyproto/Textual 原始字节 `\x1bj` 解析取证 → 定 S1 处置（F1）
  - 已核：解析器实测 `\x1bj` 产出单个 `alt+j` 事件（0.1 s escape 延迟，应用层与真实 alt 不可分辨），分派不改；定案注释落 `yate/keymaps/keys.py:222-224` 与 `yate/keymaps/vim.py:112-118`（评审记录 ../reviews/2026-11-30-post-merge-review.md §③ S1）。
- [x] T2 E2：20 000 命中镜像链 perf_counter 计时 → 定 S2 处置（F2）
  - 已核：实测数字入评审记录 §③ S2 行（../reviews/2026-11-30-post-merge-review.md，记录提交 81660ccd）——镜像链展平 45 ms / `replace` 0.5 ms / `snapshot` ~0，扫描文件 I/O 主导，销案无产品改动（spec F2 预期即无产品改动）。
- [x] T3 E3：未挂载面板 `repaint()` NoMatches 复现 → 定 S3 守卫（F3）
  - 已核：复现成立并收口为守卫 `yate/editor_components/quickfix_panel.py:110-116`；判别用例 `tests/test_quickfix_panel.py:258-268`。

## W2 产品面修复（主代理，`yate/**`）

- [x] T4 F1/F2：S1 注释定案 + S2 实测结论（注释落 keys.py / vim.py / 记录）
  - 已核：`yate/keymaps/keys.py:222-224` 与 `yate/keymaps/vim.py:112-118` 危害注释在位；S2 实测结论入评审记录 §③ S2 行（记录提交 81660ccd）。
- [x] T5 F3：`_paint` is_mounted 守卫 + 判别用例
  - 已核：守卫落 `yate/editor_components/quickfix_panel.py:115`（实现用 `is_attached`，偏离 spec 原文的 `is_mounted`，理由见 plan 偏离注记）；判别用例 `tests/test_quickfix_panel.py:258-268`。
- [x] T6 F4/F5/F8/F9：G5 改名、G6 字面量重排（行数三方同步）、G11 注释、G12 金丝雀注
  - 已核：`yate/flows/lsp_navigation_flows.py:282-288`（`loc_row`）、`yate/keymaps/vim.py:119-128`（每键一行 + 尾逗号）、`yate/editor_core/diff.py:117-119`（固定 8 列保守口径注）、`yate/editor_components/quickfix_panel.py:88-99`（冒烟金丝雀注）；vim.py 实测 1771 行与 `tests/test_architecture.py:524` 登记一致。
- [x] T7 F6/F7：G7 失败分支重绘 + 用例；G8 replace 标签语义 + 用例
  - 已核：`yate/flows/quickfix_flows.py:155-168` 两失败分支 `return` 前补 `_repaint()`，用例 `tests/test_quickfix_flow.py:231-234` 与 `:253-254`；`yate/session.py:284-289` 空批次不覆盖存活 label、整表清空才置空，用例 `tests/test_quickfix_model.py:72-87`。
- [x] T8 F10：G13 `;`/`,` count 透传 + 等价/边界双用例 + 性能类由构造成立
  - 已核：count 透传 `_repeat_find` → `_resolve_find` → `_find_target` → `find_char(count=n)` 单次扫描（`yate/keymaps/vim.py:1022-1027` normal、`:713-727` visual、`:1373-1456` 链路）；等价用例 `tests/test_vim_keymap.py:1266`、till 边界 `:1283`、visual 计数 `:2213`、无历史吞 count `:2238`。
- [x] T9 W2 验收：定点 pytest + `pyright yate/` + vim.py 行数三方对账
  - 已核：本 worktree 复跑定点 pytest（quickfix panel/flow/model、vim keymap、theme reset、release cli）exit 0；`pyright yate/` 0 诊断；vim.py 实测 1771 行 == `SIZE_EXEMPT_LINE_COUNTS` 登记（`tests/test_architecture.py:524`，行数守卫随架构套件全绿）。
- [x] T10 提交 `fix(review)`（产品面）
  - 已核：提交 `6dc894e3`「fix(review): close S1/S3 suspects and G5-G8/G11-G13 suggestions」（产品面 13 文件）在分支历史中。

## W3 测试 / 工具面修复

- [x] T11 F11：conftest 生成器缝改造 + test_theme_reset_fixture 去私有耦合
  - 已核：`tests/conftest.py:304-330`（`_theme_state_reset` 生成器缝，autouse 经 `yield from` 委托）；`tests/test_theme_reset_fixture.py:20-29` 注释声明删除私有内省、`:50-64` 直接驱动生成器过 yield。
- [x] T12 F12：R11 守卫全量扫描 flows + 负向演练
  - 已核：守卫全量扫描 `yate/flows/*.py`，未登记 `editor_components` 导入即红（`tests/test_architecture.py:995-1016`）；负向演练按 spec 为临时文件用后即删，评审记录 §③b G1 行登记「负向演练过」。
- [x] T13 F13：冒烟场景 G9 强断言（先读 `_NavFakeClient` 定特征串）
  - 已核：强断言落 `tools/smoke_test/scenarios/lsp_navigation.py:433-440`（`references&#160;|` 前缀 + `mathutil.txt:1:5` 位置，SVG 行以实体分隔空格）；gr chooser 与 quickfix canary 两场景本 worktree 实跑 32/32 checks 绿。
- [x] T14 F14：release KeyboardInterrupt 回滚后原样 raise（130）+ 测试同步
  - 已核：`tools/release/cli.py:456-469` 拆分异常处理（Ctrl+C 回滚后原样 `raise`，CPython 退出码 130），`main()`（`:495-504`）仅捕 `RuntimeError` 不吞中断；用例 `tests/test_release_cli.py:148-162` 断言 `pytest.raises(KeyboardInterrupt)` + 回滚。
- [x] T15 W3 验收：定点 pytest + `pyright tests/ tools/` + 定点冒烟场景
  - 已核：定点 pytest（theme reset / architecture / release cli）复跑 exit 0；`pyright yate/ tests/ tools/ pack/` 0 诊断；定点冒烟场景实跑通过（32/32 checks）。
- [x] T16 提交 `test(review)` 与 `fix(release)`（D-11 单独一笔）
  - 已核：提交 `c96bd5f8`「test(review): close S4/G1/G9 follow-ups」与 `e016f197`「fix(release): re-raise KeyboardInterrupt after rollback (D-11)」两笔独立提交均在分支历史中。

## W4 文档与收尾

- [x] T17 F15：architecture-boundaries 三.8 第 2 条等行订正
  - 已核：`../rules/architecture-boundaries.md` §三.8 第 2 条改为纯注解措辞（工厂首次使用前赋值，不写 `None` 初值），经 `git show HEAD` 确认为提交态内容而非仅工作区改动。
- [x] T18 F16：G3/G10 定案注记（评审记录内）
  - 已核：评审记录 §③b：G3 定案（前瞻提醒，无代码动作）、G10 定案（scope 统一 `docs(plan)`）逐行登记（../reviews/2026-11-30-post-merge-review.md）。
- [x] T19 F17：评审记录 §③/§③b/§⑤ 销账 + README 索引行
  - 已核：评审记录 §③/§③b/§⑤ 逐条标注已修/定案并附提交号（`6dc894e3`/`c96bd5f8`/`e016f197`）；../reviews/README.md 索引 #83 行含「4 SUSPECT + 13 SUGGESTION 已于后续修复轮全部闭环」与 §⑧ 门禁引用。
- [x] T20 六道门禁全绿（主代理亲跑，数字回填记录）
  - 已核：六道门禁数字回填评审记录 §⑧（pyright 0 / pytest 4176 passed·10 skipped / 架构 49 / 覆盖率 92.88% / 冒烟 129/129·1579 checks / changelog exit 0）；本次核实复跑定点 pytest、架构套件、pyright 四目标与定点冒烟均 exit 0。
- [x] T21 提交 `docs(review)` + `docs(plan)`（spec 工件）；删除本目录外临时产物
  - 已核：提交 `81660ccd`「docs(review): close out follow-up fix round in the post-merge record」+ `f978923c`「docs(plan): move post-merge follow-up spec and tasks into documents」（spec/tasks 工件迁入 documents，旧位置不再保留）；取证临时脚本按纪律用后即删，结论留痕评审记录 §③。

## 门禁口径

同 post-merge-followup-fixes-plan.md §三；任何门禁红 → 修复后重跑，禁止改断言掩盖；flake 用 `-n 1` / `--jobs 1` 复核。
