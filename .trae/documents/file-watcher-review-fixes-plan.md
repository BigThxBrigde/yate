# file-watcher-review-fixes-plan（pr-review 迭代轮修复方案）

> **来源评审记录**：[2026-12-16-pr-review-file-watcher.md](../reviews/2026-12-16-pr-review-file-watcher.md)（互链）
> **执行事实记录**：[2026-12-16-file-watcher.md](../reviews/2026-12-16-file-watcher.md)（互链）
> **范围**：评审结论 REQUEST_CHANGES（0 blocker / 1 major / 4 minor）的当轮修复。
> 修复后重跑门禁，再按 pr-review 剧本做两轮复审（先核验修复、后终评）。

## 目标

1. 消除 `_apply` 的快照基线竞态：poll 快照与 worker stat 窗口内的自身
   `save` / `:saveas` 不再产生假阳性（假重载 / 假冲突提示），saveas 换路径后
   不再对旧路径的 stat 判决已改绑的文档。
2. 补齐评审指出的测试钉住缺口（缩进选项保留、mtime-only 漂移、同 tick 多文档
   聚合、三条失败路径）与两处 minor 缺陷（静默 except、后台重载误清会话搜索）。
3. 勘误 architecture-boundaries.md 登记注记的波次记号。

## 非目标

- 不改指纹基线设计（pre-read 捕获）、不改检测路线（mtime+size 轮询）、
  不改 OPTION_SPECS 与接线形态。
- 不做 save 前 TOCTOU gate（issue 明文另案）。

## 备选方案与否决理由（major 修复）

- **采纳：卫语句 + 双基线比较**（评审建议，主代理已读码确认可行）：
  判决前比对「快照路径 vs doc 当前路径」排除 saveas 错对象；`current` 同时与
  快照基线和 `doc.fingerprint`（live 基线）比较，任一相等即视为无外部变更。
  正确性依据：外部变更永不改 `doc.fingerprint`（只有 save / saveas / reload /
  promote 改），live 基线比较不会吞掉真外部事件。
- **否决：取消快照、worker 直接读 session**——worker 线程不得触碰 session
  可变状态（poll 注释钉死的纪律），会引入更大竞态面。
- **否决：poll 前先 flush pending save**——把 watcher 与保存路径耦合，
  违反「检测是第一道防线、不与保存防线纠缠」的 issue 边界。

## 分步实施

### 步骤 F1（major）：`_apply` 判决双守卫

- 文件：`yate/flows/file_watch_flows.py`（`_apply` 循环，L164-177 一带）。
- 改动：
  1. 解包循环里使用 `_path`（去掉下划线）：`doc.path != _path` 时
     `continue`（doc 已 saveas 改绑或关闭重建，本次判决属于快照路径）；
  2. `current == baseline` 分支扩展为
     `current == baseline or current == doc.fingerprint`：任一相等即视为
     「磁盘与 yate 自身已知状态一致」，清理 `_notified` 后 `continue`；
  3. 分支注释同步改写（英文 ASCII），说明自身 save 落在快照窗口的解释逻辑。
- 新增测试（`tests/test_file_watch_flows.py`，确定性，无真实睡眠）：
  - `test_own_save_between_snapshot_and_stat_produces_no_message`：
    poll() 快照后、驱动协程前调 `doc.save()`，drive 后断言消息回调记录为空、
    `DOCUMENT_RELOADED` 监听器零命中、`doc.fingerprint` 与 buffer 不变；
  - `test_saveas_retarget_between_snapshot_and_stat_judges_nothing`：
    快照后 `doc.path` 切到新路径（模拟 saveas 改绑），drive 后断言零消息
    （旧路径 stat 的漂移不判决新 doc）。

### 步骤 F2（minor）：RuntimeError 分支补日志

- 文件：`yate/flows/file_watch_flows.py`（L222-227）。
- 改动：`except RuntimeError` 块内加
  `log.warning("unexpected chunked reload: %s", doc.name)`；
  注释保留「不可达」说明，改为「兜底 + 可观测」语义。

### 步骤 F3（minor）：reset_search 仅限活动文档

- 文件：`yate/flows/file_watch_flows.py`（`_reload`，L229-231）。
- 改动：`self._session.reset_search()` 加卫语句 `if self._session.doc is doc`；
  注释说明后台文档重载不清会话级搜索状态（活动标签高亮不受殃及）。
- 新增测试（`tests/test_file_watch_flows.py`）：
  - 后台文档自动重载后 session 搜索状态保持不变；
  - 活动文档自动重载后搜索状态被清（既有语义回归）。
  - 搜索状态置入方式以 `session.py` 的既有搜索 API 为准，不得 hack 私有字段。

### 步骤 F4（minor）：测试钉住补齐

- `tests/test_document_fingerprint.py`：
  - `test_reload_preserves_indent_options`：reload 前设 `tab_width` /
    `use_spaces`（经由 Document 公共属性），reload 后断言两值保留；
  - `test_reload_without_path_raises_value_error`：pathless Document 直调
    `reload()` 断言 `ValueError`（钉 document.py:323 守卫行）。
- `tests/test_file_watch_flows.py`：
  - `test_mtime_only_drift_triggers_reload`：外部等长替换内容（size 不变、
    mtime 变）→ 自动重载分支；
  - `test_two_docs_drift_same_tick_yield_single_aggregated_message`：
    两个 doc 同 tick 漂移 → 每类一条聚合消息（计数断言并入轮询/驱动等待，
    不依赖真实睡眠）；
  - `test_unmounted_after_stat_applies_nothing`：stat 返回后 `mounted` 为
    False → 零消息零 reload（钉 L128 守卫）；
  - `test_doc_closed_during_stat_is_skipped`：stat 期间关闭 doc → 零消息
    （钉 L165-168 守卫）。

### 步骤 F5（minor）：规则文档勘误

- 文件：`.trae/rules/architecture-boundaries.md`（R11 段 L163）。
- 改动：`file-watcher wave-c 接入` → `file-watcher wave-3 plan-d 接入`
  （"wave-c" 是 quickfix-nav 任务的既有波次记号，不得跨任务撞用）。

## 验收命令（worktree 内，解释器统一 `.venv\Scripts\python.exe`）

1. `python -m pyright yate/ tests/ tools/ pack/`（退出码 0）
2. `python -m pytest tests/test_file_watch_flows.py tests/test_document_fingerprint.py tests/test_document.py -q -n auto`（若 test_document.py 不存在以实际文件名为准；退出码 0）
3. `python -m pytest tests/ -q -n auto`（退出码 0）
4. `python -m pytest tests/test_architecture.py -q`（退出码 0）

## 风险与回滚

- F1 的 live 基线比较理论上可能把「外部写入恰好等于 yate 旧基线」的极端场景
  误判为无变更——该场景下下一 tick 指纹仍等于旧基线，与 yate 已知状态一致，
  语义上不构成需要提示的漂移，可接受；回滚即还原 `_apply` 判决段（单文件）。
- F3 行为变化仅影响后台重载场景的搜索高亮，回滚即去掉卫语句。
- 全部改动不触碰 SIZE_EXEMPT 文件行数守卫面（flows 文件无豁免登记）。

## 提交纪律

每步单独提交（scope 取该步对象）：F1+F1 测试一笔 `fix(flows)`；F2+F3+对应
测试一笔 `fix(flows)`；F4 测试补齐一笔 `test(...)`；F5 一笔 `docs(rules)`。
