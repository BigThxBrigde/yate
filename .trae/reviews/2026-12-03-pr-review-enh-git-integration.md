# 2026-12-03 feature/enh-git-integration 合并前评审

范围：分支 `feature/enh-git-integration` 相对 `master`（`git diff master..HEAD`），
16 笔提交 / 46 文件 / +5758−34。评审方式：按 `.trae/agents/code-review-expert.md`
剧本派发评审子代理，`python-code-review` skill 运行时不可用，按剧本回退。
评审为只读；主代理随后用真实 git 探针独立复核两项 major，未直接采信子代理数字。

## 结论（评审时点）

**REQUEST_CHANGES**：0 blocker / 2 major。六道门禁全绿，但两项功能正确性缺陷
被测试“假绿灯”掩盖，不满足合并条件。

## 发现

### [major] `u` 未合并记录字段错位，冲突着色与 gutter 全失效

- 位置：`yate/services/git.py:264-270`（当时为 `split(" ", 11)` / `parts[11]` /
  `len==12`），测试夹具 `tests/test_git_service.py` 的 `u` 记录。
- 证据：真实 git 2.37 冲突仓输出
  `u UU N... 100644 100644 100644 100644 <h1> <h2> <h3> conflict.txt`，
  即 4 mode + 3 hash + 路径；`split(" ", 10)` 得 11 段、末段为路径。
  当前代码要求 12 段，真实 `files={}`、`kind_for()→None`。
- 根因：plan-h 的临时探针用含空格路径 `a b.txt` 做 `split(" ")` 计数得到 12 段，
  误判为“4 hash + `fields[11]`”，并把测试夹具同步改错。
- 影响：issue IKZ3YP P0 的冲突文件着色失败；状态栏 dirty 因其它记录仍真而掩盖。
- 修复：回退 `maxsplit=10` / `parts[10]` / `len==11`，夹具恢复 3 hash，
  增加真实 token 字面量回归用例；总纲 §七.8 与 plan-h 加勘误。

### [major] 行标记缓存不随工作区内容失效，二次保存后 gutter 停留旧行集

- 位置：`yate/services/git.py:379-385`（state 相等保留 marks）、
  `yate/services/git.py:423-433`（缓存命中直接返回）、
  `yate/flows/git_flows.py:150-152`（state 相等跳过 repaint）。
- 证据：真实 git 探针显示对已 modified 文件二次编辑时
  `git status --porcelain=v2` 输出**完全相同**、`git diff HEAD` **变化**；
  服务两次 `line_marks` 均返回 `modified={0}`。
- 影响：issue IKZ3YP 验收「保存/撤销后标记与磁盘+索引一致」在主线场景失败。
- 修复：`GitService.invalidate(path)` 显式清 marks；`GitFlows` 在
  `DOCUMENT_SAVED` / `DOCUMENT_ACTIVATED` 失效并置 `_force_repaint`，
  同值 snapshot 也强制重绘一次，apply 后清标志；定时轮询短路保持不变。

## 强制自我批判与误报处置

- 删除 2 项存疑 minor：statusbar `+3` 宽度经渲染重算正确；`git_poll_interval`
  重启生效已在双语文档声明，非缺陷。
- `u` 项一度考虑 blocker，因不崩溃/不丢数据降为 major。
- 缓存项复核真实全链路后保留 major，非误报。
- 漏报自查覆盖正确性、边界、异常、并发、性能、类型与架构，除上述两项无新增问题。

## 评审时点门禁实测（子代理执行）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings / 0 informations | 0 |
| `pytest tests/ -q -n auto` | 100%，never awaited 0 | 0 |
| `pytest tests/test_architecture.py -q` | 49 passed | 0 |
| `pytest tests --cov=yate --cov-branch --cov-fail-under=75 -n auto` | 4259 passed / 10 skipped，93% | 0 |
| `tools.smoke_test run --jobs 4` | 129/129 场景，1579/1579 checks，never awaited 0 | 0 |

## 修复方案与后续

修复方案：`.trae/documents/git-integration-pr-review-fixes-plan.md`（用户 2026-12-03 批准）。

## 修复后结果

- 提交序列：`a66db98f` 方案 → `fe38d393` u 解析回退 → `fa5718e1` 缓存失效与强制重绘 →
  `ba28191a` 评审归档/勘误 → `9188d54c` 延迟光标恢复守卫。
- 复审（同一评审剧本，范围 `a66db98f..HEAD`）：**APPROVE**，
  0 blocker / 0 major / 1 minor（总纲 §七.9 补齐后闭合）。
- 两项 major 的真实 git 复验：冲突文件 `kind_for()` 返回 UNMERGED；同 state + 变化
  diff 下二次 `line_marks()` 返回 `{0,1,2}` 而非旧 `{0}`。
- 覆盖率轮额外发现并修复：`FileManagerScreen._restore_index` 在屏幕卸载后仍查询已拆除
  DOM，抛 `NoMatches`；已加 `is_mounted` 守卫、补回归用例并同步行数表 1047。
- 修复后门禁（主代理亲跑）：pyright 0；pytest exit 0、`never awaited=0`；架构 49 passed；
  覆盖率 92.81%（4263 passed / 10 skipped）；冒烟 129/129·1579/1579、`never awaited=0`；
  changelog check exit 0。两处 major 与一项额外缺陷全部闭合，可合并前定稿。
