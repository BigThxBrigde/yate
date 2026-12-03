# git-integration pr-review 修复方案（2026-12-03）

状态：DONE（用户 2026-12-03 批准，三波修复 + 复审 + 六门禁全部完成）。

规范来源：`.trae/reviews/`（本次 pr-review 结论将归档）、
`.trae/documents/git-integration-plans/overview.md`、`issue-IKZ3YP.md`。
工作位置：既有 worktree `yate-git-integration` / 分支 `feature/enh-git-integration`，
相对 `master` ahead 16 笔；续作任务，不新建 worktree。

## 一、评审结论与独立复核

`code-review-expert` 剧本派发成功，结论 **REQUEST_CHANGES：2 major / 0 blocker**；
六道门禁在评审侧均绿，但属“假绿灯”。主代理未直接采信子代理数字，用一次性真实
git 探针独立复现两项（探针已删除，未入库），结论一致。

| # | 级别 | 问题 | 独立证据 |
|---|---|---|---|
| 1 | major | `u` 记录字段错位，冲突文件着色/gutter 全失效 | 真实 git 冲突仓 token：`u UU N... 100644 100644 100644 100644 <h1> <h2> <h3> conflict.txt`；`token.split(" ", 10)` → 11 段、末段为路径；当前代码要求 12 段并取 `parts[11]`，真实仓库解析为 `files={}` |
| 2 | major | 行标记缓存不随工作区内容失效，二次保存后 gutter 停留旧行集 | 同一 modified 文件二次编辑：porcelain v2 输出**完全相同**，真实 `git diff HEAD` **变化**；`refresh()` 因 state 相等保留 `_marks_cache`，`line_marks` 两次都返回 `modified={0}` |

### 探针误读更正（必须回填总纲）

plan-h 期间的探针把冲突文件名写成 `a b.txt`，并用 `token.split(" ")` 计数得到
12 段，误判为“4 hash + 路径 `fields[11]`”。实际 porcelain v2 的 `u` 记录是
**4 mode + 3 hash + 路径**；空格路径在 `maxsplit=10` 下整体落在 `parts[10]`，
不需要也不应该改成 12 段。plan-h 依据该误读改坏解析并同步改坏测试夹具，
本波须回退并显式登记。

## 二、目标与非目标

目标：

1. 恢复真实 git 的 `u` 记录解析（`maxsplit=10` / `parts[10]` / `len==11`），
   全部测试夹具与文档口径回到 4 mode + 3 hash；保留 rename 双路径与 file manager 重绘。
2. 让行标记缓存在 `DOCUMENT_SAVED` / `DOCUMENT_ACTIVATED` 时显式失效并强制重绘，
   保留“clean 文件零 diff”“worker 内预热”“同一 status 快照跳过 polling 重绘”三项优化。
3. 修正总纲 §七.8 与 plan-h 的错误结论，归档本次 pr-review 记录。

非目标：不改轮询频率与选项、不改主题 token、不改 CHANGELOG、不推送/不合并、
不重写历史评审记录（只追加本次记录）。

## 三、备选方案与否决理由

| 方案（行标记失效） | 结论 | 理由 |
|---|---|---|
| A：事件驱动显式失效 + 强制重绘 | **采用** | 只在保存/切换 buffer 时多跑一次 diff，保住定时轮询的零 diff 短路；语义直接 |
| B：`refresh()` 每次无条件清 marks | 否决 | 每 3 秒对当前文件 spawn 一次 diff，放弃 M1 优化且无事件语义 |
| C：缓存键加 `(mtime, size)` | 否决 | 仍需解决 `state == last_state` 跳过 repaint 的问题，且引入文件元数据竞态；比 A 复杂 |

## 四、分步实施

### wave-1：解析回退（独占文件 `yate/services/git.py`、`tests/test_git_service.py`）

1. `git.py` 模块 docstring 16-18 行、parser 264-270 行：
   `u` 改回 `maxsplit=10` / `parts[10]` / `len(parts)==11`，注释写明
   “four mode fields + three hash fields precede the path”。
2. `tests/test_git_service.py` 全部 `u` fixture 去掉第 4 个 hash（`jkl`），
   用例 docstring 改回 `fields[10]`；空格路径用例继续断言整段路径入表，并补断言
   `ghi` 不作为路径出现。
3. 新增一条真实 token 字面量回归用例（4 mode + 3 hash + 空格路径），
   锁定“真实 git 布局下冲突文件键为 UNMERGED”。
4. 验收：`.venv\Scripts\python.exe -m pytest tests/test_git_service.py -q`
   与真实 git 冲突仓探针结果一致（冲突路径入 `files`）。

### wave-2：缓存失效与强制重绘（独占文件 `yate/services/git.py`、`yate/flows/git_flows.py`、`tests/test_git_service.py`、`tests/test_git_flows.py`）

1. `GitService.invalidate(path: Path | None = None)`：清指定 rel（None 清全部）
   的 `_marks_cache`，不动 snapshot。
2. `GitFlows` 新增 `_force_repaint: bool`；`_on_saved` / `_on_activated` 在
   `git_enable` 时调用 `invalidate()` 并置位，再 `poll()`。
3. `_refresh_and_apply` 的短路改为
   `if state == self._last_state and not self._force_repaint: return`，
   apply 后清标志；状态栏等段仍复用同值 snapshot。
4. 测试：service 层用 fake runner 依次返回旧/新 diff，断言 `invalidate()` 后
   `line_marks` 返回新行集；flows 层断言同值 state + 保存事件仍触发四个 repaint 回调一次。
5. 验收：`pytest tests/test_git_service.py tests/test_git_flows.py -q`。

### wave-3：文档更正与评审归档

1. `.trae/documents/git-integration-plans/overview.md` §七.8：更正 u 字段结论，
   追加“探针误读更正”段；plan-h 文档同步加勘误注记。
2. 新增 `.trae/reviews/2026-12-03-pr-review-enh-git-integration.md`：
   记录 2 major、复核证据、自我批判、六门禁实测与修复后结论。
3. 回填本报告真实结果与提交序列。

```mermaid
flowchart LR
    A["wave-1 u 解析回退"] --> B["wave-2 缓存失效 + 强制重绘"]
    B --> C["wave-3 总纲勘误 + 评审归档"]
    C --> D["六道门禁 + 主代理复核"]
```

## 五、风险与回滚

| 风险 | 处置 |
|---|---|
| 回退 u 解析影响 plan-h 的 rename/file-manager 修复 | 两者独立；wave-1 后跑全量 git 测试确认无回归 |
| 强制重绘导致保存后回调重入 | `_force_repaint` 在 apply 末尾清除；`poll()` 在途去重仍生效 |
| 失效粒度过粗（清全部 marks）带来一次额外 diff | 只在 save/activate 触发，且当前文件才预热；可接受 |
| 文档勘误与既有实录矛盾 | 以新证据覆盖旧结论并保留误读说明，不删除历史提交记录 |

回滚：逐波 `git revert <commit>`；无持久化 schema，revert 即净。

## 六、验收门禁（主代理亲自执行）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

通过判定：六条退出码 0；架构 49 passed；覆盖率 ≥75%；
pytest 与冒烟 `never awaited` 计数 0；真实 git 冲突仓探针冲突路径入表；
同一 state + 变化 diff 场景下二次 `line_marks` 返回新行集。
