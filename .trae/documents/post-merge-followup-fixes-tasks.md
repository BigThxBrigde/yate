# Tasks：合并后评审遗留项「全部修复」

按序执行；[post-merge-followup-fixes-plan.md](post-merge-followup-fixes-plan.md) 为唯一规范来源。状态：`[ ]` 待办 / `[x]` 完成。

## W1 取证（主代理，临时脚本用后即删）

- [ ] T1 E1：keyproto/Textual 原始字节 `\x1bj` 解析取证 → 定 S1 处置（F1）
- [ ] T2 E2：20 000 命中镜像链 perf_counter 计时 → 定 S2 处置（F2）
- [ ] T3 E3：未挂载面板 `repaint()` NoMatches 复现 → 定 S3 守卫（F3）

## W2 产品面修复（主代理，`yate/**`）

- [ ] T4 F1/F2：S1 注释定案 + S2 实测结论（注释落 keys.py / vim.py / 记录）
- [ ] T5 F3：`_paint` is_mounted 守卫 + 判别用例
- [ ] T6 F4/F5/F8/F9：G5 改名、G6 字面量重排（行数三方同步）、G11 注释、G12 金丝雀注
- [ ] T7 F6/F7：G7 失败分支重绘 + 用例；G8 replace 标签语义 + 用例
- [ ] T8 F10：G13 `;`/`,` count 透传 + 等价/边界双用例 + 性能类由构造成立
- [ ] T9 W2 验收：定点 pytest + `pyright yate/` + vim.py 行数三方对账
- [ ] T10 提交 `fix(review)`（产品面）

## W3 测试 / 工具面修复

- [ ] T11 F11：conftest 生成器缝改造 + test_theme_reset_fixture 去私有耦合
- [ ] T12 F12：R11 守卫全量扫描 flows + 负向演练
- [ ] T13 F13：冒烟场景 G9 强断言（先读 `_NavFakeClient` 定特征串）
- [ ] T14 F14：release KeyboardInterrupt 回滚后原样 raise（130）+ 测试同步
- [ ] T15 W3 验收：定点 pytest + `pyright tests/ tools/` + 定点冒烟场景
- [ ] T16 提交 `test(review)` 与 `fix(release)`（D-11 单独一笔）

## W4 文档与收尾

- [ ] T17 F15：architecture-boundaries 三.8 第 2 条等行订正
- [ ] T18 F16：G3/G10 定案注记（评审记录内）
- [ ] T19 F17：评审记录 §③/§③b/§⑤ 销账 + README 索引行
- [ ] T20 六道门禁全绿（主代理亲跑，数字回填记录）
- [ ] T21 提交 `docs(review)` + `docs(plan)`（spec 工件）；删除本目录外临时产物

## 门禁口径

同 post-merge-followup-fixes-plan.md §三；任何门禁红 → 修复后重跑，禁止改断言掩盖；flake 用 `-n 1` / `--jobs 1` 复核。
