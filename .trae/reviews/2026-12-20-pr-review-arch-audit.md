# arch-audit (IL3XKW) pre-merge pr-review — 2026-12-20

Verdict: **APPROVE**（0 BLOCKER / 0 MAJOR / 4 MINOR / 1 nit / 1 观察项，均不阻塞合并）。

- 评审对象：`feature/ref-arch-audit`，merge-base `23290414`（master），评审时点 HEAD `0544fcb2`，共 16 提交 / 73 文件 +9177 −5292。
- 评审方式：`pr-review` review 模式；两个并行取证面（核心重构正确性 / 守卫·治理·测试面，均 very thorough）+ 主代理逐项回读复核；五道门禁主代理亲跑，退出码如实记录。
- 前序：分支自带两轮内部评审（首轮 1 major → `9889b7a6`；终评 REQUEST_CHANGES 1 blocker → `c47e6ae5`），见 [2026-12-18-arch-audit-fixes.md](2026-12-18-arch-audit-fixes.md) §四。本轮不重提 r2 已裁决项；MINOR-1 为新证据（叙述与事实的矛盾），非 r2 nit N-1 复提。

## 一、门禁实测（2026-12-20，HEAD 0544fcb2，worktree venv）

| 门禁 | 结果 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings | 0 |
| `pytest tests/ -q -n auto` | 4501 tests / 0 failures / 0 errors / 10 skipped（junitxml 权威） | 0 |
| `pytest tests/test_architecture.py -q` | 56 passed | 0 |
| `pytest tests/ --cov=yate --cov-branch -n auto` | TOTAL 92.79% ≥ 75.0%（pyproject fail_under） | 0 |
| `python -m tools.smoke_test run --jobs 4` | 129/129 scenarios、1579/1579 checks | 0 |

## 二、Findings

```
[MINOR] yate/editor_compose.py:9-12 — 组装 docstring 断言与测试实际行为矛盾
Problem: docstring 声称 "tests never reach for the private names across the
  module boundary"，但 tests/test_editor_assembly.py:13-14 显式声明
  "tests legitimately poke at assembly internals"（文件级
  reportPrivateUsage=false），且 :137-140 直接调用
  compose._build_models / _build_git_flows / _build_file_watch_flows /
  _build_macro_flows。叙述失真会误导后续维护者以为私有工厂已无测试耦合。
Fix: docstring 改为如实描述（装配序经公开 ASSEMBLY_STEPS 面钉住；另有一个
  作用域受限的测试文件在 reportPrivateUsage=false 下触碰装配内部）。
```

```
[MINOR] tests/test_architecture.py:1592 — #55 参数预算守卫不数 **kwargs，注入扩张可绕过
Problem: test_flow_constructors_within_param_budget 计数 posonly/args/kwonly，
  不含 **kwargs；以 **kwargs 形态扩张注入面可绕过预算上限（FLOW_CTOR_PARAM_
  BUDGET=14）。类名不含 Flows/LspSync 的构造器也不在扫面。
Fix: 计数纳入 **kwargs（计 1 或显式禁止）；扫面放宽为 flows/ 目录全部类
  __init__（不只 *Flows/LspSync 命名类）。
```

```
[MINOR] tests/test_set_options.py — keymap/theme/shell 三选项的 :set 新警告文案无直接断言
Problem: m1 的 :set 警告文案合并是本分支唯一用户可见行为变化。bool 类新文案
  已由 test_set_options.py:201/235/271/304/379 钉住，但 keymap/theme/shell
  三个选项 :set 侧的派生新文案无直接断言（仅 rc 侧 fmt 有覆盖：
  test_yaterc_options.py:250、test_option_specs.py:157-158），文案漂移不会被
  测试捕获。
Fix: test_set_options.py 补三条参数化文案断言。
```

```
[MINOR] tests/test_architecture.py — UI_FROZEN_FILES 遗留键：flows/completion_flows.py 的 theme 允许键
Problem: completion_flows.py 已不再 import yate.editor_components.theme，其
  允许键为上界白名单遗留（master 时期即如此）。上界语义下不违规，但违背
  "名单即现状"的最小面原则，且与 12 键↔12 导入模块的镜像口径不一致。
Fix: 下次触碰 test_architecture.py 时顺手收缩该键，并在 ledger §2 补一行
  出名单记录。
```

```
[nit] yate/editor_components/highlighting.py — debounce 位点缺机制注记
Problem: plan-e 裁决 L0/L2 位点不迁移：manager.py 位点保持手写并已加注记
  （manager.py:564 "by design (L0; flows helpers are L3)"），highlighting.py
  位点（Textual set_timer，另一机制）保持未动但无注记——后来者无从分辨
  "有意保持"与"遗漏"。
Fix: 加一行注释指向 IL3XKW m2 裁决（Textual widget timer，非 asyncio，不适用
  flows helper）。
```

观察项（设计边界，登记不修）：`#52 test_ui_frozen_files_carry_repayment_paths`
只执法键集镜像 + 文案非空/ASCII/长度，不验证偿还承诺兑现——兑现由 #9 R11
扫描守卫与后续偿还 wave 执法，与 plan-d 设计一致。

## 三、六维度结论（review 模式）

- **功能与正确性**：五项重构（M1 组装 / M2 守卫收敛 / M3 动词解耦 / M4 requests 拆分 / m1 选项表）与裁决一致，未发现行为漂移、漏改调用点或封装破坏。组装序 master→feature 20 步逐项一致、3 处晚绑定保持、startup target 在步骤表内；三 flows 的 UI 调用点 5+8+6 全部迁移；`_clients/_open` 所有权留 manager、pending-didChange flush 逐字保留；StaleToken/arm_debounce 与手写版语义逐点等价；aliases/large_file/double-message/theme 钩子全部落表，`_FILETYPE_KEYS` 消失。
- **安全**：diff 无 secrets、无 shell/eval/pickle 引入面；requests.py 的 `_send` 能力闸门与 master `_request` 两段闸门顺序等价。
- **性能**：无新增热点；守卫收敛净减约 200 行重复 AST 解析；覆盖率 92.79% 与基线 92.87% 同级（-0.08pp，为拆分带来的分母变化，无缺口新增）。
- **可维护性**：键位守卫 384→192 行（含 helper 59 行），7 条守卫 11-29 行薄壳；test_lsp 91↔91 用例守恒、fixture 单件无复制；规则 903→409 无条款删除，ledger 669 行承接全部迁出叙事且每节带退出条款，ANY_REGISTRY 漂移数字纠正（7 键勘误）。
- **架构边界**：零向上连线保持（UPWARD_EDGES_FROZEN 空集未动）；UI_FROZEN 15→12 为真实解耦（三 flows 零 `editor_components`，12 键↔12 导入模块，无死键无漏登）；ANY_REGISTRY 7 键、BANNED_SUFFIX_WHITELIST {PaneHost} 未扩；守卫只收紧（+#52-#56）。
- **硬门禁**：五道全绿（见 §一），exit code 如实。

## 四、Strengths

1. 守卫收敛没有弱化判别力：负向演练 `test_keyguard_helper_discriminates_one_sided_drift`（:2228-2293）构造真实 stub 源码树，三类漂移逐个判红，非弱断言。
2. `UI_FROZEN_REPAYMENT` 偿还登记 + 镜像守卫把"冻结"从登记簿改造为带偿还路径的台账，M3 的治理语义落地。
3. requests.py 拆分严守红线：纯模块函数 + 参数注入 + flush 留守，豁免理由（封装完整性）未被破坏。
4. 组装重构用 `ASSEMBLY_STEPS` 公开面 + #56 AST 装配序守卫替代私有属性断言，同时保住 pyright strict（r2 blocker 的根修）。
5. test_lsp 拆分用 junit 级守恒核对（91↔91，名称逐条对照），拆分零丢用例。
6. M5 单一事实源落地同时保留了双向互查（`test_editor_size_exemption_is_registered` 改为与规则名单互查而非删守卫），治理收缩未变成执法收缩。

## 五、后续建议

- 4 MINOR + 1 nit 不阻塞合并：MINOR-1/-2/-3 建议随合并后首个触碰对应文件的 wave 顺路偿还；MINOR-4 与 nit 为一行级清理，可并入任意后续提交。
- 观察项与分支遗留观察项（`2026-12-18-arch-audit-fixes.md` §七）一并跟踪：UI_FROZEN 余 12 键的偿还波次排期、M6 存量文档归档批次。

## 六、修复波（当轮闭环，2026-12-20）

用户指令"继续修复"：4 MINOR + 1 nit 全部当轮修复，5 笔提交，观察项维持设计边界登记不修。

| Finding | 修复提交 | 内容 |
|---|---|---|
| MINOR-1 compose docstring 失真 | `b8553433` | docstring 如实改写（scoped exception 表述），公开面钉序表述不变 |
| nit highlighting 缺注记 | `31a334ea` | 补英文机制注记（Textual widget timer，非 asyncio），对齐 manager.py 先例 |
| MINOR-3 `:set` 文案无断言 | `36712d8c` | keymap/theme 参数化 invalid 断言（`OptionSpec.invalid_message` 派生面）+ shell 专项钉住 `set_text_any` 接受空值行为与防御性文案属性（shell 空值在 `:set` 面可接受，不触发 warn——option-spec-unify ⑤ 行为等价性教训的再确认） |
| MINOR-2 #55 预算绕过面 | `df20e7b7` | 扫面放宽至 `flows/` 全部类 + `**kwargs` 计入；负向演练红绿实证（非 Flows 探针 14 显式 + `**kwargs` = 15 判红、14 边界放行） |
| MINOR-4 theme 允许键遗留 | `996db33b` | 收缩 completion_flows 允许集合成成员 + 偿还文案与 ledger §2 同步补记，恢复 12 键↔12 导入模块严格镜像 |

修复波后五道门禁复跑（HEAD `996db33b`，全部 EXIT=0）：

| 门禁 | 结果 |
|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings |
| `pytest tests/ -q -n auto` | 4504 tests / 0 failures / 0 errors / 10 skipped（+3 新用例） |
| `pytest tests/test_architecture.py -q` | 56 passed |
| `pytest tests/ --cov=yate --cov-branch -n auto` | 92.87% ≥ 75%（较评审时点 92.79% 微升：新增断言覆盖了 `:set` warn 路径） |
| `python -m tools.smoke_test run --jobs 4` | 129/129 scenarios、1579/1579 checks |

结论更新：**APPROVE 维持，全部 findings 当轮闭环，分支合并就绪**。
