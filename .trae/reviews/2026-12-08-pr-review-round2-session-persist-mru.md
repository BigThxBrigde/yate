# PR 评审记录（第 2 轮）— session-persist-mru（Gitee IL0UVG）

- 日期：2026-12-08；评审角色：pr-review skill（AI pre-review, human decision）
- 分支：`feature/enh-session-persist-mru`（base master @ `67ec1b13`，评审点 HEAD `af6b5925`）
- 评审范围：`git diff 67ec1b13...HEAD`（第 1 轮修复提交 `df5b32db` 之后的复评）
- 前轮记录：`.trae/reviews/2026-12-07-pr-review-session-persist-mru.md`（B1/M1/M2 已修，本轮验证修复质量）

## 一、第 1 轮修复核验

| 前轮发现 | 核验结论 |
|---|---|
| B1 显式 target 优先级缺失 | ✅ 修复闭合：`YateApp.__init__` 计算 `restore_session`（target 与 --diff/--hex/--file-manager 任一显式即关），跳过路径补 `load_recent()`；专项回归 `test_explicit_target_startup_skips_restore_but_loads_mru` 落地 |
| M1 wave-2 未提交 | ✅ 提交序列闭合（6b4a1c6a 补提交）；但本轮 N2 发现其行数登记本身有误（见下） |
| M2 loadsession 先拆后建 | ✅ prepare/apply 拆分落地，`test_loadsession_all_paths_gone_keeps_current_session` 落地；但拆分方式引入了新回归 M3（见下） |
| m1 mru_size=0 不闭环 | ✅ `load_recent` 加 `mru_size <= 0` 门 |
| m2~m7 | 仍未修，本轮随修复波顺手关闭（见 §四） |

## 二、门禁实测表（评审点 HEAD af6b5925）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings / 0 informations | 0 |
| `pytest tests/ -q -n auto` | 全绿 | 0 |

## 三、发现清单

### [MAJOR]

**M3. `df5b32db` 的 open-pass 前移引入回归：`:loadsession` 的 teardown 会 didClose 刚恢复的文档，共享文档出现"didClose 无 didOpen"**
- 证据：
  - `_prepare_restore` 经 `open_for_restore` → `session.open` 把恢复文档**追加进活会话**（`session.py:398` `self.docs.append(doc)` + activate）；
  - 随后 `_teardown_current_session`（`session_flows.py:495-509`）对 `session.docs` 全量 `_close_documents`（DOCUMENT_CLOSED + LSP didClose）并清 `chunked`——刚 didOpen 的恢复文档立即被 didClose，大文件恢复丢 chunked 态；
  - 共享文档路径更糟：当前会话已开 a.py、槽也含 a.py 时，prepare 判定 reused（不发 didOpen），teardown 却对 a.py 发 didClose，apply 又把它放回会话——LSP 状态永久错位。
- 修复（commit 919ae871）：
  - `_prepare_restore` 用 `finally` 把 open pass 前的 `session.docs` / `session.index` 还原——open pass 可观测地只读；
  - `_teardown_current_session(keep=prepared.opened)` 只关闭不进恢复集的文档，共享文档全程留在会话（无 didClose/didOpen 往返）。
- 回归用例：`test_loadsession_closes_only_leaving_documents`（恢复文档零 didClose）、`test_loadsession_reused_document_skips_close_reopen`（共享文档身份保持 + 零 didClose）。

### [MINOR]

**N1. `open_for_restore` 不捕 `UnicodeDecodeError`，解码失败文件穿透 —— 撤回（误报）**
- 反证：`Workspace.is_text_file`（`yate/services/workspace.py:502`）自行捕获 `UnicodeDecodeError` 返回 False（二进制分支）；`Document._decode`（`yate/editor_core/document.py:132-151`）逐编码尝试后以 `raw.decode("utf-8", errors="replace")` 兜底，**decode 不可能失败**；`session.open` 可抛出的只有 `OSError`（已捕获）。前轮 M2 附带论断与本轮 N1 均不成立，不实施修复。

**N2. 中间提交红（提交序列自破）**
- 证据（`git checkout <sha>` + pyright/pytest 实测）：
  - `8872223c`（wave-3 commands）引用 wave-2 的 `editor.session_flows` / `panes.snapshot` / `open_recent`，而接线在后续 `6b4a1c6a` —— 该提交 pyright 必红；
  - `8872223c` 登记 `editor.py=968`，但 `6b4a1c6a` 实际使 editor.py 达 **979 行**（`splitlines()` 实测）——`6b4a1c6a` 自身同样红（前两轮评审均未检出此笔）；
  - `42b4f586` 将 `tools/smoke_test/harness.py` 推到 **809 行**（越 800 阈值），到 `97a5cb19` 抽出 isolation.py 才回落——`42b4f586..97a5cb19^` 区间五笔提交全部红。
- 修复（历史重写，未推送分支，内容零变化）：
  - squash `8872223c` + `6b4a1c6a` → `8b52ddeb`（wiring + commands 一笔，guard/规则在同步笔内登记 979）；
  - squash `42b4f586` + `97a5cb19` → `7867a40a`（隔离 + 抽取一笔，harness 回落 800 以下）；
  - 最终树与重写前**逐字节一致**（`git diff backup/pre-rebase-round2 HEAD` 仅 2 行规则文档历史数字诚实性修正）。

**N3. `:delsession` 双提示**
- 证据：非法名时 `delete_session`（flows 层）发 "invalid session name"，`commands._delsession` 再发 "no such session"——同一命令行两条警告。
- 修复：`delete_session` 静默返回 False，消息单点收敛到命令层（commit 919ae871）。

**N4. `replace_all` 不按 cap 裁剪**
- 证据：`load_recent` 整表载入持久化 MRU，`mru_size` 调小后重启会把已裁掉的条目复活。
- 修复：`replace_all` 后 `trim(self.config.mru_size)`；回归 `test_load_recent_trims_persisted_list_to_mru_size`（commit 919ae871）。

### 第 1 轮遗留 minor（随本轮修复波关闭）

| # | 内容 | 修复 |
|---|---|---|
| m2 | `RecentFiles.record` 对全表重复 resolve | 表内元素保证已解析，直接比较（919ae871） |
| m3 | `:recent`/recent 模式白跑全量工作区遍历 | recent 模式跳过 walk（其行本被丢弃）；回归 `test_recent_mode_skips_workspace_walk`（927e7230） |
| m4 | 空查询分组视图 Files 段与遗留排序不一致 | 分组视图 Files 段按 `_entries_lower` 字典序；回归 `test_grouped_view_files_section_is_lexicographic`（927e7230） |
| m5 | decode 不捕 `RecursionError` | `decode_snapshot` / `_decode_recent` 双双加入；回归 `test_decode_snapshot_deep_nesting_rejected` / `test_load_recent_deep_nesting_degrades`（919ae871） |
| m6 | `SessionFlows` 死参数 `mounted` | 移除参数与注入点（919ae871） |
| m7 | `test_editor_compose_exports_six_factories` 命名漂移 | 改名 eight + 补齐 `_build_session_flows` import 断言（919ae871） |

## 四、重写后提交序列与逐笔验证（全部 `git checkout <sha>` 实测）

| # | 提交 | pyright | 架构/守卫测试 |
|---|---|---|---|
| 1 | 6941eba8 docs(plans) | 0 | 绿 |
| 2 | 84ec862a feat(session) L1 | 0 | 绿 |
| 3 | 7867a40a fix(smoke) 隔离+抽取（squash） | 0 | 绿 |
| 4 | eb32df1c docs(plans) | 0 | 绿 |
| 5 | 8b52ddeb feat(session) wiring+commands（squash） | 0 | 绿 |
| 6 | 302ccf78 docs(manual) | 0 | 绿 |
| 7 | 96605d43 fix(session) B1/M2 | 0 | 绿 |
| 8 | 715a59ea docs(review) | 0 | 绿 |
| 9 | 50cf4343 docs(plans) | 0 | 绿 |
| 10 | 133bfd66 docs(plans) | 0 | 绿 |
| 11 | 919ae871 fix(session) 轮 2 修复 | 0 | 绿 |
| 12 | 927e7230 fix(palette) 轮 2 修复 | 0 | 绿 |

两笔 squash 提交另跑 session/set-options/recent/compose 测试子集，全绿。

## 五、Overall 结论

**APPROVE（修复后）**

- 第 1 轮全部 blocker/major/minor 闭环；本轮唯一 major（M3 回归）已修复并双用例锁定；
- N1 经反证撤回，未实施虚假修复；
- N2 经两次 squash 重写后，**12 笔提交逐笔门禁全绿**（bisect 安全），最终树与重写前一致；
- minor 全部关闭。

## 六、自我批判表

| # | 候选发现 | 反证过程 | 结论 |
|---|---|---|---|
| 1 | M3 teardown 伤恢复文档 | 复读 `_prepare_restore`/`open_for_restore`/`session.open` 调用链：`session.open` 确在 teardown 前追加/激活；`_teardown_current_session` 全量关闭。前轮修复只保证了"失败不拆"，未保证"成功路径不误伤" | 确认保留 major |
| 2 | N1 UnicodeDecodeError 穿透 | `is_text_file` 捕获该异常返回 False；`Document._decode` 有 `errors="replace"` 终底；逐层排查无逃逸路径 | 撤回（误报，不修） |
| 3 | "N2 仅 8872223c 一笔红" | checkout 实测发现 6b4a1c6a 行数登记 968≠实测 979、42b4f586 harness.py 809 越阈——扩大修复面到两笔 squash | 扩面，全部关闭 |
| 4 | "squash 丢失波次边界" | 波次边界记录在 plans 文档（eb32df1c/50cf4343 等完整保留），提交粒度合并不损失任何计划记录；合并消息明确标注两波内容与重写原因 | 接受（红提交 > 粒度） |
| 5 | "M3 修复的 finally 隔离影响启动路径" | 启动路径（`_restore_snapshot`）prepare 后紧跟 apply，中间无观察者；docs/index 还原后被 apply 覆盖，终态不变；全量测试绿 | 无影响 |
| 6 | 漏报自查（性能/安全/并发） | m3 修复使 `:recent` 更快（无新风险）；teardown keep 用 id() 集合 O(n)；事件序无并发面 | 无新增条目 |
