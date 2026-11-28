# PR Review: `feature/enh-full-repo-review` → `master`

- 时间：2026-11-28；模式：`pr-review` **review**（只读 AI 预评审，人工决策）。
- HEAD `2f3d1b4d`；基线 `master`；merge-base `54a65168efd34fd56a0cbcc106962ef524cf5a66`；
  领先 24 提交 / 74 文件 / +3143 −227（含 3 次 master 合流）。
- 方法：3 名 `code-review-expert` 并行同步只读评审（产品代码 / 工具与测试 / 合并就绪与文档），
  主代理对每条 finding 重新读取 `文件:行号` 并用只读探针复核，最后亲跑六道硬门禁。
  排除项：本机 `%TEMP%` 积压、safe-delete 收尾伪影、CI 专有行为、既有登记待办。

**Overall: REQUEST_CHANGES — 0 BLOCKER / 3 MAJOR / 19 MINOR。** 无架构违例、无硬门禁红灯、
`git merge-tree` 无冲突；3 条 MAJOR 都是「修复引入的边界/证据问题」，不涉及回滚产品代码即可修正。

## ① Findings

### MAJOR

#### [MAJOR] `../../tools/release/cli.py:360-368` — 回滚体没有异常隔离，失败会跳过后续撤销步骤

**Problem:** `_abort_with_rollback` 内 `git tag -d`、`git reset --mixed`、快照 `write_bytes` 均无
`try`。`gitdata.GitError ⊂ RuntimeError`，`main()`（`:475`）的 `except RuntimeError` 会捕获回滚
自身抛出的错误：原始失败其实已在 `:350` 先打印（审核员「用户看不到原始原因」的说法不成立），
但 `tag -d` 一失败，`:365-368` 的 `reset --mixed` 与文件复原**整段不再执行**，仓库留在
「版本已 bump + changelog 已提交 + tag 可能仍在」的半发布态，用户只看到一条回滚错误。
M4 把 `OSError`/`ValueError`/`KeyboardInterrupt` 纳入回滚集后，进入该函数的路径变多。
**Fix:** 逐步隔离回滚动作，收集失败项后统一报告，确保一步失败不阻断其余步骤：

```python
    failures: list[str] = []
    if state.tag_created:
        try:
            gitdata.run_git(["tag", "-d", f"v{version}"], repo=repo)
        except gitdata.GitError as exc:
            failures.append(f"tag delete failed: {exc}")
    try:
        gitdata.run_git(["reset", "--mixed", orig_head], repo=repo)
    except gitdata.GitError as exc:
        failures.append(f"reset failed: {exc}")
    for rel, data in snapshots.items():
        try:
            (repo / rel).unlink(missing_ok=True) if data is None else (repo / rel).write_bytes(data)
        except OSError as exc:
            failures.append(f"restore {rel} failed: {exc}")
    if failures:
        print("rollback incomplete -- recover manually:\n  " + "\n  ".join(failures), file=sys.stderr)
    else:
        print(f"rolled back: tag removed, branch reset to {orig_head[:7]}, files restored", file=sys.stderr)
    return 1
```

#### [MAJOR] `../../tests/test_release_cli.py:110-129` — 回滚用例从不执行最危险的 `tag -d`

**Problem:** 主代理独立跑 `--cov=tools.release.cli --cov-branch`（两个 release 测试文件）确认
`cli.py:361`（`git tag -d`）为未覆盖行。`_stub_pipeline` 在 `generate_changelog` 内抛错，
此时 `state.tag_created` 仍为 `False`（`git_tag` 在 `_run_steps` 更靠后），所以用例断言的
「rolled back」只覆盖 `reset` + 快照恢复；把 `tag -d` 写错（参数错、调用漏）整个套件仍全绿。
这是 M4 修复的核心撤销动作，测试判别力不足。
**Fix:** 在 tag 创建**之后**注入失败（如让 `git_push` 抛 `OSError`），断言
`_tag_names(work) == []` 且分支 head 复原；保留原有三种异常参数化。

#### [MAJOR] `../documents/full-repo-review-fixes-plan.md:176`（D-6）— 四笔「越界提交」归因失实

**Problem:** D-6 写「两笔 master 合并 + 两笔模型配置 chore 是子代理越界提交、违反不合并」。
主代理用 `git merge-base --is-ancestor` 实测：`ee446b8b`（agents 模型）与 `ac47f7d1`（translate
默认模型）**都已在 master 主线**（exit 0）；`b19b283d`、`2afd0057` 是分支本地合并提交，
其第二父分别为 `81170b8b`、`ac47f7d1`，即把 master 同步进特性分支。因此这四笔不是本分支
产出的越界模型改动，D-6 让用户「合并前裁决是否拆分/回退」的前提不成立，且我在历次汇报中
重复了这一错误归因。
**Fix:** 把 D-6 改为「两笔 chore 来自 master、两笔合并为常规 master 同步；无分支本地越界
提交；合并前只需核对 master 上这两笔模型配置改动本身」，并把 §八 的待裁决项同步修正。

### MINOR

| # | 位置 | 问题与修复方向 |
|---|---|---|
| M1 | `../../yate/editor_lsp/sync.py:93` | docstring 称锁由 `on_document_closed` 回收，实际回收点 `_close_uri` 还被 retarget/标签转移调用；改为指向 `_close_uri` 并列出三条调用路径 |
| M2 | `../../yate/editor_components/completion.py:508,541` | 词项先占满 `MAX_ITEMS`，随后 `items[:MAX_ITEMS]` 把路径候选整体挤掉（既有问题被新常量固化）；路径项优先预算 |
| M3 | `../../yate/keymaps/base.py:211`、`../../yate/registries.py:86` | 领域异常放行名单在两处重复维护；抽 `DOMAIN_ERRORS` 常量共用 |
| M4 | `../../yate/services/workspace.py:364` | 尾部点/空格校验无 `os.name == "nt"` 守卫，POSIX 的合法名 `foo.` 会被拒绝，且 docstring 未说明新规则；加平台守卫或同步契约 |
| M5 | `../../yate/services/workspace.py:366` | Win32 保留名漏 `CONIN$`/`CONOUT$` 与上标 `COM¹/COM²/COM³`；`a\x00b` 控制字符未被拦截（实测）；补集合与 `ord(ch) < 32` 校验 |
| M6 | `../../yate/editor_lsp/client.py:607` | `[dict(settings) for _ in items]` 只浅拷贝，嵌套 `env`/`python.analysis.*` 在多份响应间共享；改 `copy.deepcopy` |
| M7 | `../../yate/editor_core/diff.py:130` | 行长 cap 用字符数而非渲染列数，`\t`/全角行实际可达数万列；按 `expandtabs(8)`/显示宽度计 |
| M8 | `../../yate/keymaps/vim.py:60,1006,1513` | `_MAX_COUNT=100000` 只是上限，重复算子仍 O(count) 逐次调用 buffer；批量原语或超阈值走 worker |
| M9 | `../../yate/editor_components/manual.py:566` | 以**渲染后**宽度决定是否重排，resize 抖动回原宽度时可能停在错误宽度；主题切换也无去抖；记录 `_pending_width` |
| M10 | `../../tests/test_lsp.py:1104` | `inspect.getsource` 断言 `stderr=PIPE` 是脆弱文本钉；行为已由 `_Stream` 用例覆盖，删除该断言或改用 spy 截获 spawn kwargs |
| M11 | `../../tools/lint_lua.py:356` | `require` 规则读未掩码的 `code_lines`，字符串字面量中的 `require("x")` 会误报（实测）；用 masked 判定调用位置、原文取实参 |
| M12 | `../../tests/test_screenshots_driver.py:69-75` | 源码子串钉只能证明文本位置，不能证明时序；改用 monkeypatch 记录 `driver→scrub→embed` 顺序 + 极小 timeout 判红 |
| M13 | `../../tests/test_smoke_cli.py:271-280` | `source.count("seed=get_seed()") == 2` 既会误红（无关新增）也会假绿（两处都改成默认值）；改 spy `run_shard` 断言收到的 seed |
| M14 | `../../tests/test_theme_reset_fixture.py:23-31` | 用例直呼 `_theme_state_teardown`，删掉 conftest fixture 里的 teardown 调用仍全绿；补「上一用例主题泄漏被 autouse 撤销」的顺序断言 |
| M15 | `../../tools/pack/zip_dist.py:261-277` | `backup is None` 分支未覆盖（`262`、`267→278` missing），且文案称「archive was replaced」，但首次 replace 失败时并未替换；记录 `replaced` 标志 |
| M16 | `../../tools/smoke_test/harness.py:514` | 全 App 不变量扫描对每个 app 重复产出 `theme_restored`（进程级全局），且扫描已 `exit()` 的 app；当前场景均单 App，属前瞻风险 |
| M17 | `../skills/pr-review/SKILL.md:24,83` | 仍写 `impact main` 与依赖方向 `R1-R5, R11`；项目基线为 `master`，规则已扩至 R1–R15（新增 R12–R15） |
| M18 | `../documents/full-repo-review-fixes-plan.md:176` | 同 MAJOR #3 的派生：§八「待用户裁决」三项中前两项基于错误归因，需随 D-6 一并订正 |
| M19 | `../../tests/test_architecture.py:388-389` | 注释块仍写 1704/848/1189，而 dict 为 1726/854/1249（三处守卫已同步，注释未同步）；改注释避免误导后续维护者 |

## ② 审核员候选撤回（主代理反证）

- **产品审核 2 MAJOR 均撤回**：①「补全缓存 `content_version` 原地重置失步」——`_note_dirty`
  （`buffer.py:357`）是**区间并集**，`set_text` 的全量脏区不会被后续编辑覆盖；复核探针显示该场景
  结果与冷扫描一致。仅在「高亮先消费脏区 + 同行数 set_text + 后续窄编辑」时可复现陈旧行，
  但对照 `master` 的 `_buffer_row_words` 是**同一套 carry-over 语义**，非本分支引入（属存量，
  可另案）。②「`NotifyError` 未放行」——锁定 Textual 8.2.8 的 `textual.notifications` 无
  `NotifyError`，且 `Editor.message`（`editor.py:436`）走 `prompt_bar.write` 而非 `App.notify`，
  路径不存在。
- **工具审核自我批判撤回 3 条**（`strip_comments` 提前截断、depth 致 banned-call 漏检、
  `--[==[` 长注释误吞）与 2 条 MAJOR 降级（`zip` 无备份分支、全 App 不变量扫描）均经实测确认，
  与 `966cc11c` 的修复一致；详见审核报告（不落盘）。
- 主代理补查：`git merge-tree 54a65168 master HEAD` 无冲突；`git diff --check master...HEAD` 0；
  `git merge-base --is-ancestor` 结果见 MAJOR #3。

## ③ 六维度结论

| 维度 | 结论 | 说明 |
|---|---|---|
| 功能与正确性 | ⚠ 3 MAJOR | 发布回滚/测试判别力/文档归因；其余 20 文件改动逐条验算正确 |
| 安全 | ✅ | 无新增 `shell=True` / `eval` / 未校验路径拼接；信任门控与 yxp 校验未回归 |
| 性能 | ✅ | 补全聚合+top-k、toggle 选区化、诊断 span 8 行封顶、`diff_words` 行长 cap 均为净改善；残余 O(count) 登记 M8 |
| 可维护性 | ⚠ 12 MINOR | docstring/契约行号、领域异常名单、测试判别力、浅拷贝等 |
| 架构边界 | ✅ | R1–R15 无违例，架构守卫 48 全绿；`UPWARD_EDGES_FROZEN` 仍为空集 |
| 硬门禁 | ✅ | 详见 §④；S5/D-7/同步复核修复后的六道门禁全绿 |

## ④ 硬门禁（主代理亲跑，当前 HEAD `2f3d1b4d`）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings | 0 |
| `pytest tests/ -q -n auto` | 4127 收集 · 0 failed | 0 |
| `pytest tests/test_architecture.py -q` | 48 passed | 0 |
| `pytest tests/ --cov=yate --cov-branch -n auto` | 覆盖率 92.81%（阈值 75） | 0 |
| `tools.smoke_test run --jobs 4` | 128/128 场景 · 1559/1559 检查 | 0 |
| `tools.changelog check` | released 段一致 | 0 |
| `git merge-tree 54a65168 master HEAD` / `git diff --check master...HEAD` | 无冲突 / 无空白错误 | 0 |

## ⑤ Strengths

- M4 回滚异常集从 `RuntimeError` 扩到 `OSError`/`ValueError`/`KeyboardInterrupt`，方向正确且真实
  修掉了「changelog 写失败留下半发布」的漏洞；本次只是要求把回滚**内部**也做成可恢复。
- `lint_lua` 的注释/字符串单遍状态机是实质加固，10 条用例逐条对应两类 D-10 故障；随包 Lua lint 0 issue。
- 沉默失败改响亮失败：`zip_dist` 保留备份并报 stderr、`pb6` 查询失败返回 `-1`、真服务器起不来
  从 skip 改 fail、`support_mouse` 守卫从恒真改 AST 行号比较并有负向 drill。
- 三处 master 合流未见冲突，分支文档与 `master` 新增的 docs-zh-translation 共存无交叉污染。

## ⑥ 结论与下一步

**建议 REQUEST_CHANGES，暂不合并。** 本记录不修改产品代码；请用户裁决是否按 §① 修复
3 条 MAJOR（预计 3 个文件 + 2 个测试文件）后复跑门禁，再决定是否合并/推送。19 条 MINOR
中 M1–M16 建议纳入修复波次，M17–M19 属文档订正可随修复一并提交。
