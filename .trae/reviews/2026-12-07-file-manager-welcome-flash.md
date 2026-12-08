# 2026-12-07 `--file-manager` 启动闪现欢迎页修复 代码评审

- **评审范围**：Gitee issue IL1416，分支 `feature/fix-file-manager-welcome-flash`，对照基线 `master` 67ec1b13，3 笔提交：
  - `9f6b6a4e` docs(plan) 方案
  - `f4c6550b` fix(app) `yate/app.py:171-177`
  - `8e4ff1c8` test(file_manager) `tests/test_app_file_manager.py:31-42, 348-408`
- **唯一规范来源**：`.trae/documents/file-manager-welcome-flash-plan.md` + issue IL1416 验收口径（任务书转述）
- **评审者**：code-review-expert（skill `python-code-review` 已加载，6 维度 + 旧三级严重度）

## Overall: LOOKS GOOD — 2 MINOR ISSUES（无 blocker / major）

核心缺陷（构造期未关闭欢迎标记导致底屏首帧绘制欢迎页）已被正确修复；探针观测点与首帧等价性经 Textual 8.2.8 源码核对成立，无更严重时序盲点。六项门禁全绿。以下 2 条为 minor 的可维护性 / 验收措辞问题，不阻塞合并。

---

## 评审发现（按严重度排序）

### [minor] 1. 验收标准 #1 措辞「首个可见帧即全屏文件管理器」与实现不符（实现仍有一帧空白底屏）

- **位置**：`.trae/documents/file-manager-welcome-flash-plan.md:121`、`:112`、`:131`；`yate/app.py:246`
- **问题描述**：
  - 计划 §4.1 #1 与 §3 修复时序图断言「首个可见帧即全屏文件管理器」，计划 `:131` 又明文把「不改动 `call_after_refresh` 延迟推屏时序」列为非目标。
  - 实现保持 `on_mount` 中 `call_after_refresh(open_fullscreen, …)`（`yate/app.py:246`），全屏屏在**首次 refresh/paint 之后**才 push。issue 自身探针（计划 §2.3）也记录 `on_mount: screens=['Screen']` 与 `after_refresh: screens=['Screen', 'FileManagerScreen']` 两个不同观测点。
  - 因此真实首帧是「空白底屏（欢迎页已不 active）」而非「全屏文件管理器」。本次修复消除了用户报告的**欢迎页闪烁**这一实际缺陷，但没有让首帧直接成为全屏文件管理器——验收标准文字与实现存在内部矛盾。
- **修复建议**：
  - 首选：将计划 §4.1 #1 与 §3 时序图注记精确为「首帧不出现欢迎页（底屏为空白编辑器），全屏文件管理器在 `call_after_refresh` 后推入」，并在 §10 风险表补登这一行为差异，使验收口径与「不改推屏时序」的非目标自洽。
  - 若 issue 确实要求字面意义的「首帧即全屏」，则属于超出本案非目标的独立改动（需改 `call_after_refresh` 时序并回归 `--diff`/`--hex` handoff），应另行立项，不应在本案悄悄扩大范围。

### [minor] 2. 首帧用例的构造期同步断言把测试耦合到特定实现位置（行为等价的 `on_mount` 方案会被误判为回归）

- **位置**：`tests/test_app_file_manager.py:358`
- **问题描述**：
  - `assert app.editor.session.welcome_visible is False` 在 `run_test()` 之前做同步断言，钉死「必须在 `__init__` 构造期赋值」，而非「首帧不出现欢迎页」这一行为。
  - 计划 §6 方案 E（`YateApp.on_mount` 内、`call_after_refresh` 之前赋值）被明确评为「可行但次优」——它同样能让首帧无欢迎页（Textual 首 paint 在 `on_mount` 之后），但若将来有人采用 E，本断言会失败，产生假阴性。探针的 `first_frame_welcome is False`（`:361`）已经行为化地覆盖首帧状态，这条同步断言在判别力上是冗余的，却额外引入了实现耦合。
- **修复建议**：
  - 保留同步断言但将其定位为「构造期不变量」并在注释中写明它锁定的是计划选定方案 A（而非唯一正确实现）；或
  - 删除该同步断言，仅保留 `first_frame_welcome is False` + 推屏后 `:368` 的 `welcome_visible is False` 两条行为断言，使用例对未来等价实现保持稳定。

---

## 重点核查结论（逐项回应任务书）

1. **首帧等价性与时序盲点**：成立。Textual 8.2.8 `run_test` 的 `ready_callback` 在 `_dispatch_message(events.Mount())` 之后触发（实测 `App._process_messages` 源码），`ProbeApp.on_mount` 在 pilot 返回前已完成；`call_after_refresh` 在 `on_mount` 内排队、首 paint 后才执行，故探针读到的 `screen_stack == ['Screen']` 与 `_welcome_active()` 正是首帧将渲染的值。修复在 `__init__` 赋值（`app.py:176-177`），早于任何 mount/compose/refresh，不受回调优先级影响，无时序盲点。唯一差异见 finding 1（首帧是空白底屏而非全屏 FM）。
2. **构造期赋值是否误伤其他路径**：
   - 普通启动：`file_manager_dir is None` → 不赋值，`welcome_visible` 保持 True（`test_normal_startup_keeps_welcome_active:373-385` 覆盖）。
   - `:welcome` / `:enew`：`document_flows.show_welcome()/new_buffer()` 的既有写入语义未改，用例 `:388-408` 覆盖，全绿。
   - `<alt-shift-f>` / `:file-manager` overlay：用例均构造 `YateApp(target=…)` 不带 `file_manager_dir`，标志不受影响；既有 overlay 用例全绿。
   - `--file-manager <file>` 非目录错误路径：构造期也会置 False，`open_fullscreen`（`file_manager_flows.py:109-121`）报「not a directory」后不推屏，底屏显示空白编辑器且无欢迎页。这是**计划 §10 风险 2 明确接受的有意取舍**（与「仅抑制 `--file-manager` 启动模式欢迎页」一致），既有错误提示用例 `:295-315` 全绿，按自我批判规则不作为缺陷上报。
   - `--diff` / `--hex`：不传 `file_manager_dir`，零影响。
3. **测试健壮性**：`from typing import override` + `@override` 合法（pyright 0 诊断）；`bool | None` / `list[str] | None` 类属性默认 None，每个实例在 `on_mount` 赋实例属性，无跨用例污染；`Path.cwd()` 在 pytest 下恒为有效目录且忠实对应 CLI `const="."`，`-n auto` / `-n 1` 与本轮全量门禁均无 flake。判别力充分：移除修复会使 `:358` 与 `:361` 同时失败。唯一保留的 minor 见 finding 2。
4. **架构与风格**：R1–R15 无触碰——L4 `YateApp` 经既有具体对象 `self.editor.session`（L1）写既有公开 `bool` 属性，方向向下、无新增 import/Protocol/`TYPE_CHECKING`，符合 R8；架构守卫 49 passed。python-coding-style：英文注释、4 空格、行宽 ≤100、绝对导入、`from __future__ import annotations` 均在位，pyright 0 诊断。计划先行合规（3 文件但产品代码仅 1 文件、已落盘单一主计划），提交信息 `type(scope): subject` 全英文合规。
5. **门禁实测**：见下表，五类命令全部 exit 0。

---

## 门禁实测结果（评审者亲自执行，未引用他人数字）

| # | 命令 | 实际结果 | 退出码 |
|---|---|---|---|
| 1 | `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| 2 | `.venv\Scripts\python.exe -m pytest tests/ -q -n auto` | 全绿（仅存量 10 skipped） | 0 |
| 3 | `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` | 49 passed | 0 |
| 4 | `.venv\Scripts\python.exe -m pytest tests --cov=yate --cov-branch --cov-report=term-missing --cov-fail-under=75 -n auto` | 4296 passed, 10 skipped；Total coverage **92.87%**（≥75%），2 empty files skipped | 0 |
| 5 | `.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4` | 129/129 scenarios, 1579/1579 checks (100%) | 0 |

补充实测（非门禁，用于取证）：
- `App._process_messages` / `Pilot._wait_for_screen` 源码核对（Textual 8.2.8）：确认 `ready_callback` 在 Mount 分派之后触发，探针读取时点无 flake。
- 聚焦覆盖率 `pytest tests/test_app_file_manager.py --cov=yate.app --cov-branch -q -n 1`：未覆盖行清单不含 `app.py:176-177`，新增 2 行已被覆盖（聚焦运行 total 70% 因 fail-under 报红属单文件口径，全量 92.87% 为准）。
- 并行口径下 5 项命令均未出现失败，无需 `-n 1` / `--jobs 1` 复核。

新增/修改代码覆盖率：`app.py:176-177`（构造器赋值分支）与两条分支方向（传/不传 `file_manager_dir`）均由新增用例 + 既有全屏用例覆盖，无覆盖率下降。

---

## 强制自我批判（输出前硬性环节）

### 逐条反证（重新读取核对，不凭记忆）

- **finding 1**：重新读取 `plan.md:121/112/131` 与 `app.py:246`，证据按行号真实存在；反证尝试「`call_after_refresh` 是否在首 paint 前执行」——Textual 源码与 issue 自身探针均显示两个独立观测点，反证不成立；严重度核查：不是运行时缺陷（欢迎闪烁已消除），仅为验收措辞矛盾，维持 minor，不升 major。
- **finding 2**：重新读取 `tests/test_app_file_manager.py:358` 与 `plan.md:194`（方案 E 可行性陈述），证据成立；反证尝试「方案 E 是否真的行为等价」——计划明文「也能赶上首帧」，反证不成立；严重度为可维护性，维持 minor。

### 误报剔除与降级

- **候选（删除）**：`--file-manager <file>` 非目录路径无全屏却抑制欢迎页，疑似误伤错误路径。→ 反证：`plan.md:425` 风险 2 已明确评估并接受该取舍，且 issue 口径为「仅抑制 `--file-manager` 启动模式欢迎页」，既有错误提示用例全绿。**删除**，不作为缺陷。
- **候选（删除）**：测试用 `Path.cwd()` 依赖运行时 cwd，疑似脆弱。→ 反证：pytest 下 cwd 恒为有效仓库目录，忠实对应 CLI `const="."`，门禁无 flake。**删除**。
- **候选（删除）**：`ProbeApp` 类级可变属性 `list[str] | None` 疑似跨实例污染。→ 反证：默认值为不可变 None，`on_mount` 赋实例属性，每用例新实例。**删除**。
- **候选（降级后删除）**：构造期在 L4 写 L1 模型状态疑似违反「L4 不持有业务状态」。→ 反证：架构规则禁止的是「下层读写上层私有状态」，本项目 L4→L1 向下写公开属性合法（R8），且构造期是唯一早于首 paint 的位置（CLI 无法触及尚未构造的 session），架构守卫全绿。**删除**。

### 漏报自查（6 维度反向扫描）

- 正确性：构造期赋值 → `_welcome_active()`（`view.py:561/763-769`）在 paint 时读取标志，缓存 `_welcome_cache` 仅缓存欢迎行不缓存是否在欢迎态，首帧必然 False；无遗漏。
- 边界条件：None / 普通启动 / 非目录 PATH / 空 buffer 均已覆盖；无遗漏。
- 异常处理：`open_fullscreen` 对不存在/非目录路径有守卫（`file_manager_flows.py:109-121`），本次改动未引入异常路径；无遗漏。
- 并发安全：赋值在同步 `__init__`，Textual 消息循环尚未启动，无竞态；无遗漏。
- 性能：一次布尔赋值，零开销；无遗漏。
- 类型与测试覆盖：pyright 0 诊断，新增行已覆盖（见上）；仅 finding 2 的测试耦合问题，已登记。

### 结论登记

| # | 初判 | 自我批判后状态 | 理由 |
|---|---|---|---|
| 1 | minor | **确认保留（minor）** | 验收措辞与实现内部矛盾，证据确凿，非运行时缺陷 |
| 2 | minor | **确认保留（minor）** | 同步断言实现耦合，可误判行为等价的 on_mount 方案 |
| 非目录错误路径 | major 候选 | **删除** | 计划 §10 风险 2 明确接受，非缺陷 |
| Path.cwd() 依赖 | minor 候选 | **删除** | 有效目录且忠实 CLI 语义，无 flake |
| 类级属性污染 | minor 候选 | **删除** | 默认值不可变 + 实例赋值，无污染 |
| L4→L1 状态写入 | major 候选 | **删除** | 向下写公开属性合法，构造期唯一可行位置，架构守卫全绿 |

---

## Strengths

- 修复极简（2 行可执行代码），以构造期赋值取得「早于任何 mount/render」的强保证，避免触碰 `call_after_refresh` 时序与 `--diff`/`--hex` 的同源竞态。
- 探针设计忠实复现 issue 观测点，参数化覆盖 bare / with-path 两种启动形态，并对 `:welcome`/`:enew` 与普通启动做语义回归，判别力充分。
- 计划文档调研扎实（每条带 `文件:行号`）、备选方案与否决理由完整、风险与回滚路径闭合；提交信息全英文、格式合规。
- 六项门禁全绿，架构 49 守卫未改，覆盖率 92.87% 无下降。
