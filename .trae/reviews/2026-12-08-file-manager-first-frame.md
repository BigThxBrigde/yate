# Code Review: file-manager 首帧直推（IL1416 后续）

- 日期：2026-12-08
- 评审者：code-review-expert（reviewer-fm-frame）
- 工作区：`d:/Programming/yate-file-manager-welcome-flash`，分支 `feature/fix-file-manager-welcome-flash`
- 评审范围（3 笔提交，基线 `origin/...` = 03632f3e）：
  - `6e97aa0f` docs(plan) 方案 `.trae/documents/file-manager-first-frame-plan.md`
  - `097e8b84` fix(app) `yate/app.py`：`--file-manager` 分支去掉 `call_after_refresh`，on_mount 内直推
  - `e400ecfd` test 探针断言改 `["Screen", "FileManagerScreen"]` + 新增非目录首帧用例
- 上下文（上一轮已审）：0f6c988d / 3ff6637c / 70e9a5e4 / 92ae1f92
- 结论：**APPROVE（0 blocker / 0 major / 3 minor）**

---

## 一、核查记录（证据）

### 1. 时序改动正确性 — 确认

- Textual 8.2.8 取证复核（`.venv/Lib/site-packages/textual/app.py`）：
  - 启动序列整体包在 `with self.batch_update():`（3429），Compose→Resize→`default_screen`→stylesheet→**Mount 派发（3438）** 全在批内，首帧循环 `3460-3461` 在批结束后才进入 → on_mount 期间 repaint 挂起（方案 T1/T2 属实）。
  - Mount 派发后 `if self.screen is not default_screen: self.stylesheet.apply(default_screen)`（3446-3447）→ pop 回底屏有官方样式兜底（T3 属实）。
  - `push_screen` 同步 append（2954）+ `_load_screen_css`（2952）+ `screen_change_signal.publish`（2957）；screen 自身 compose/Mount 经 `_get_screen` → `_register` + `call_next(AwaitMount)` 异步（T4/T5 属实）。
- `yate/app.py:249-251`：直推位于 `await self.editor.on_mount()`（226）与 `bind_file_manager_exit`（250）之后——方案硬性顺序不变式满足。
- `file_manager_flows.py:107` `_mounted()` 守卫此时为真（Editor.on_mount 已显式完成）。
- FM screen 自身启动竞态接线未动且适配直推：`screen.py:249` `call_after_refresh(self._wire_mount)` + `:262-264` `is_attached` 重试守卫（B1 豁免登记在案）；`_restore_index` 的 `is_attached`/list-view 双守卫（`:301-316`）保护 pop 后 deferred 回调。

### 2. `--diff` / `--hex` / overlay 零改动 — 确认

- `git diff 03632f3e..HEAD` 逐行核对：`app.py` 仅 171-177（构造期注释）与 240-251（FM 分支）两处；`--diff`（227-233）/`--hex`（234-239）分支一字未动。
- `yate/flows/file_manager_flows.py` 零 diff：`open_overlay`（:89-98）未触碰，overlay 两条入口用例（test_app_file_manager.py:45-79）全绿。

### 3. 非目录错误路径 — 确认

- `open_fullscreen` 校验链不变（flows:109-121：不存在 → `is_dir()` OSError→False → 不推屏，仅 `_message(error)`）。
- `PromptBar._show_message`（commandline.py:406-416）只写内部状态与 `display` reactive；`idle()`（:401-404）同路径——挂载期调用安全，新增探针用例 `test_file_manager_startup_non_directory_first_frame_is_base_screen`（:318-342）实跑拦截，断言面与既有 `test_fullscreen_startup_rejects_non_directory`（:295-315）一致。

### 4. 架构与风格

- 零 import 变化；调用链仍是既有边 `APP --> ED --> FLOWS`；无新增 `editor_components` 导入、无 R1-R15 触碰；注释全 ASCII（守卫 #34 过）；架构 49 守卫全过。

---

## 二、问题清单（自我批判后终版）

| # | 位置 | 级别 | 状态 | 描述与建议 |
|---|---|---|---|---|
| M1 | `yate/app.py:188-189` | minor | 确认保留 | 构造期注释仍写 `--file-manager` "handed to the file manager flows once mounted (same deferred-handoff shape as --diff/--hex)"——本次改动恰好移除了 deferred-handoff 形态（097e8b84），该注释已与行为矛盾。本次更新了 240-248 与 171-177 两处注释，漏掉此处。建议改为：`# CLI --file-manager request: pushed directly in on_mount (before the first paint); the flag only carries the dir across construction.` |
| M2 | `tests/test_app_file_manager.py:379-380` | minor | 确认保留 | 多行 docstring 闭合 `"""` 未独占一行（"…(no welcome, / no blank base screen).""""），违反 `python-coding-style.md` §2.1「多行 docstring 闭合独占一行」。建议单行化（约 96 字符，≤100 可容）或让闭合引号独占一行。 |
| M3 | `.trae/documents/file-manager-first-frame-plan.md:311-313` | minor | 确认保留（流程项） | §11 回填区仍为占位符：Step 3 负向演练红/绿退出码与门禁结果未回填。方案自述「演练结论记入本文档 §10 回填」。评审已独立复演（见下），但文档回填仍是执行者收尾义务（本分支先例 `92ae1f92` 即为评审后回填提交）。 |

（无 blocker / major。）

---

## 三、门禁实测（本人执行，含退出码）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `python -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| `python -m pytest tests/ -q -n auto` | 全部通过（无失败） | 0 |
| `python -m pytest tests/test_architecture.py -q` | 49 passed | 0 |
| `python -m pytest tests --cov=yate --cov-branch --cov-report=term-missing --cov-fail-under=75 -n auto` | 4297 passed, 10 skipped；TOTAL 92.88%（≥75）；无 safe-delete 伪影 | 0 |
| `python -m tools.smoke_test run --jobs 4` | 129/129 scenarios，1579/1579 checks | 0 |
| 负向演练（临时还原 `call_after_refresh` → 跑 `-k no_positional_target -n 1`） | 2 个参数化用例红（`Right contains one more item: 'FileManagerScreen'`），证明探针对时序回归有判别力 | 1（预期红） |
| 演练还原后 `git checkout -- yate/app.py` + 复跑 `tests/test_app_file_manager.py -q -n auto` | 全绿；`git status` 干净 | 0 |

覆盖率未覆盖行（抽样核对）：无本次改动文件（`yate/app.py`、`tests/test_app_file_manager.py`）相关的显著新增未覆盖行；本分支两条新路径（直推首帧 / 非目录首帧）均有专属用例。

---

## 四、自我批判记录（逐条反证）

1. **M1 反证**：重读 `app.py:188-189` 原文（非凭记忆）——"same deferred-handoff shape as --diff/--hex" 与 097e8b84 移除延迟形态的事实直接冲突；无上下文可推翻（`--diff`/`--hex` 注释仍准确，仅 FM 行失真）。级别核对：纯注释失真、无行为影响 → minor 恰当（不夸大为 major）。**确认保留**。
2. **M2 反证**：重读 `test_app_file_manager.py:379-380` 原文，闭合引号确在续行行尾；规则 §2.1 条款原文核对无误。考虑过"文件内既有混用风格，按 skill 指引整体记一次"的降级——但被改动行是本次新增文本，属新引入违规而非存量一致性，保留 minor。**确认保留**。
3. **M3 反证**：重读方案 §11（:310-313）占位符原文属实。考虑过"回填按惯例发生在评审后、当前状态符合流程节奏"——已在该条注明先例与归属（执行者收尾），不作为代码缺陷、不阻塞合并。**确认保留（降级为流程提示性质）**。
4. **误报剔除**：曾疑 `open_fullscreen` 返回值被忽略、`watch_theme` 在直推时机、`Path.cwd()`（bare 形式）边界、以及 `--file-manager <不存在路径>` 无探针用例——逐一反证：返回 `None` 无契约、`watch_theme` 不涉本次 diff、cwd 恒为存在目录、不存在路径与非目录共享同形早返回（既有用例覆盖校验内容），均不构成 finding，剔除。
5. **漏报自查**（6 维度扫描）：正确性（直推先于首帧：T1-T4 实证）；边界（非目录/不存在/OSError→False 全核）；异常处理（无新吞异常）；并发安全（push_screen 同步入栈 + AwaitMount + screen.py B1 retry + `_restore_index` 守卫全核）；性能（无涉）；类型与测试覆盖（pyright 0 + 新路径双用例 + 负向演练）——无遗漏。

**终判：0 blocker / 0 major / 3 minor → APPROVE**（minor M1/M2 建议随回填提交一并带上，M3 由执行者回填 §11）。
