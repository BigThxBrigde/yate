# file-watcher plan-e：双语手册 + CHANGELOG 生成 + 全量门禁与冒烟

所属波次：**wave-4**（全部代码落地、行数表已在 plan-d 回填后收尾）。
issue：IL1YIP §五 / §八。总纲见 `overview.md`。

## 输入

- wave-1..3 全部验收通过（各子计划验收命令退出码 0）。
- 代码取证（当前行号，已逐条复核）：
  - [yaterc.en.md](../../../yate/docs/yaterc.en.md)：选项表 67-94（git 行
    84-85）、Option scope 说明 99-118、In-session 段 504-514；
  - [yaterc.zh.md](../../../yate/docs/yaterc.zh.md)：git 行 76-77（表结构
    与英文版逐行对应，双语同步为硬约束——doc-conventions §三）；
  - CHANGELOG 由 `python -m tools.changelog` 生成（`tools/changelog/` 包），
    **不手改**（issue §八明示）；
  - 门禁命令与阈值：`pyproject.toml` 119-168（pyright strict include
    `yate/tools/tests/pack`、coverage `fail_under = 75`、pytest
    `filterwarnings error::RuntimeWarning`）。

## 目标

1. 双语手册选项表各加两行 + Option scope / In-session 说明同步（en / zh
   同一步骤内成对完成）；
2. `CHANGELOG.md` / `CHANGELOG.zh.md` 经工具生成式登记；
3. 全量门禁复跑 + 架构测试 + 覆盖率 + 冒烟，回填真实结果。

## 非目标

- 不新增独立功能手册（`file-watch.{en,zh}.md`）：功能说明并入 yaterc 选项表
  与 scope 说明已足够，避免扩大双语同步面（issue §八「新增**或并入现有册**」
  择并入）；
- 不改规则文档（已在 plan-d 同步）。

## 备选方案与否决理由

- **新开 `file-watch.en.md` / `file-watch.zh.md` 手册**：否决——git 集成有
  独立册是因为它有 gutter/状态栏/explorer 多面行为；file watcher 的全部
  用户可见面 = 两个选项 + `:reload` 命令 + 提示文案，两行表格 + 一段 scope
  足以承载，独立册反而制造第二份双语同步义务。

## 分步实施

### 步骤 1：yaterc.en.md

- 改动文件清单：`yate/docs/yaterc.en.md`。
- 具体修改：
  1. 选项表 `git_poll_interval` 行（L85）之后插入两行：

```markdown
| `file_watch` | `bool` | `True` | `True` / `False` (`on`/`off`, `1`/`0`, `yes`/`no` accepted via `:set`) | Master switch for the external file-change watcher: opened files are polled for on-disk changes every `file_watch_interval` seconds. An unedited buffer auto-reloads (cursor and read-only state preserved); a buffer with unsaved edits gets a one-shot conflict notice — `:reload` discards the local edits, keeping them is the no-action path; chunked (large-file) documents are only prompted (`:fullload` or reopen); a file deleted on disk is reported once. yate's own `:w` / `:saveas` never produce a false notice. Non-boolean values are rejected. |
| `file_watch_interval` | `int` | `2` | integer `1`–`300` (bools/floats/strings rejected) | Seconds between file-change polls; the bound matches `git_poll_interval`. Read at startup — restart to apply after a change. |
```

  2. Option scope 列表（99-118）追加一条：
     `- file_watch is evaluated per poll tick; :set file_watch=off|on stops/rearms
     the timer immediately (see the in-session list below); file_watch_interval
     is read at startup.`

### 步骤 2：yaterc.zh.md

- 改动文件清单：`yate/docs/yaterc.zh.md`。
- 具体修改：与英文版**逐项成对**（行位置对齐 git 行之后）：

```markdown
| `file_watch` | `bool` | `True` | `True` / `False`（`on`/`off`、`1`/`0`、`yes`/`no` 经 `:set` 接受） | 外部文件变更监视总开关：已打开文件每 `file_watch_interval` 秒轮询一次磁盘状态。无本地编辑的 buffer 自动重载（保留光标与只读状态）；有未保存编辑的 buffer 收到一次性冲突提示——`:reload` 丢弃本地修改，不作为即保留；chunked（大文件）文档仅提示（`:fullload` 或重开）；磁盘上被删除的文件只报一次。yate 自身的 `:w` / `:saveas` 不会产生误报。非法取值被拒绝 |
| `file_watch_interval` | `int` | `2` | `1`–`300` 的整数（布尔/浮点/字符串被拒绝） | 两次文件变更轮询的间隔秒数；上界与 `git_poll_interval` 一致。启动时读取——改动需重启生效 |
```

  - zh 版 Option scope 对应位置追加同义条目。
- 输出：两文件行级成对，双语同步硬约束满足（doc-conventions §三）。

### 步骤 3：In-session 段补 `:reload` 与即时开关

- 改动文件清单：两份手册同一步骤。
- 具体修改（en 版 L511-512 列表追加；zh 版对应段同步）：
  - `- :set file_watch=on|off (stops/re-arms the watcher timer immediately),
    :set file_watch_interval=<1-300> (applies next launch)`
  - `- :reload — re-read the active file from disk (discards local edits;
    the watcher names this command in its conflict notice)`
- 验收：`python -m pytest tests/test_mdlint.py -q` 全绿（手册 lint 面）。

### 步骤 4：CHANGELOG 生成

- 改动文件清单：`CHANGELOG.md`、`CHANGELOG.zh.md`（工具生成，不手改）。
- 具体操作：按 `tools/changelog` 现行接口执行（`python -m tools.changelog
  <args>`，参数以 `python -m tools.changelog --help` 实测为准），登记本任务
  （file watcher：指纹基线 + 轮询检测 + 自动重载/冲突提示 + `:reload` +
  `file_watch` / `file_watch_interval` 选项）。工具若要求 issue 号，用
  `IL1YIP`。
- 验收：`python -m pytest tests/test_changelog_tool.py tests/test_changelog_view.py -q`
  全绿；CHANGELOG 双文件同步出现新条目。

### 步骤 5：全量门禁与冒烟（收尾验收）

- 改动文件清单：无产品文件；结果回填本文件与总纲。
- 命令与通过判定（逐条执行，全部退出码 0）：
  1. `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` →
     0 diagnostics；
  2. `.venv\Scripts\python.exe -m pytest tests/ -q -n auto` → 全绿；
  3. `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` →
     51 passed（数量与合并基线一致即可，本任务零新增守卫）；
  4. `.venv\Scripts\python.exe -m pytest tests --cov=yate --cov-branch
     --cov-report=term-missing` → total ≥ 75（`fail_under` 门自执法）；
     新增文件 `yate/flows/file_watch_flows.py` 与
     `yate/editor_core/document.py` 的 reload/fingerprint 段在报告中确认
     被覆盖；
  5. 冒烟（textual-pilot 场景，脚本临时落盘、跑完即删，参照
     textual-pilot-smoke skill 流程）：
     - 前置：`tmp` 目录准备 `a.txt`（内容 v1），yate 以 `a.txt` 启动；
     - 操作：等待 > `file_watch_interval`（可临时 rc 设
       `file_watch_interval = 1`）；外部进程改写 `a.txt` 为 v2；再等一个间隔；
     - 断言（SVG 截图文本 / 状态断言）：消息行出现 `reloaded` 提示；
       视图内容为 v2；
     - 反向场景：本地插入编辑后外部改写 → 消息行出现冲突提示且 buffer 仍为
       本地内容；执行 `:reload` → buffer 变为磁盘内容；
     - 删除场景：外部删除文件 → 一次性 `file deleted on disk` 提示，第二次
       tick 无新消息；
  6. 手工冒烟兜底（无 pilot 环境时）：真实终端按上述三场景操作，核对消息行
     与状态栏无异常、无崩溃、`:w` 后不误报。

#### 实测记录（2026-12-16 plan-e 执行回填）

| 门禁 | 命令 | 实测结果 | 退出码 |
|---|---|---|---|
| 类型检查 | `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| 全量回归 | `.venv\Scripts\python.exe -m pytest tests/ -q -n auto` | 4435 passed, 10 skipped（137.07s，无 failed/error） | 0 |
| 架构测试 | `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` | 51 passed（与合并基线一致，零新增守卫） | 0 |
| 覆盖率 | `.venv\Scripts\python.exe -m pytest tests --cov=yate --cov-branch --cov-report=term-missing` | TOTAL 93%（23680 stmts / 1352 miss / 7550 branch / 757 partial）；`coverage report --fail-under=75` 复核退出码 0（见偏离记录 3） | 0 |
| 冒烟 | textual-pilot 临时脚本三场景（脚本跑完即删） | 三场景全过（见下） | 0 |

- 覆盖覆盖面确认：`yate/flows/file_watch_flows.py` 93%（123 stmts / 8 miss：
  128, 168, 184->164, 218-227, 244->…，均为 reload 失败 / Runtime 保留分支）；
  `yate/editor_core/document.py` 93%（205 stmts / 11 miss：23-25, 168-169,
  232, 287, 323, 422, 429-430）——fingerprint 建基线段（open / open_chunked /
  promote / save）与 `reload()` 主体（L302-341 含指纹推进 L339、光标钳位）
  均已覆盖，未覆盖的 L323 仅是「无路径文档」守卫行。
- 冒烟实测（间隔注入 `YateConfig(file_watch_interval=1)`，pilot.run_test
  驱动，消息行以 PromptBar 实渲文本 + flow 回调记录双口径断言）：
  - 自动重载：外部改写 a.txt v1→v2 后一个间隔内消息行出现
    `reloaded (changed on disk): a.txt`（info），buffer 变为 v2，光标保留
    (0,0)，第二次 tick 无新消息（一次性收敛）；
  - 冲突：本地插入编辑后外部改写 → 一次性 warn
    `file changed on disk: b.txt -- buffer has unsaved edits; :reload
    discards them, keep editing to preserve`，buffer 保留本地内容、
    modified 不动；`:reload`（f5 命令行输入）后 buffer 变为磁盘内容 v2、
    modified 清零，消息行 `reloaded b.txt`（ok）；
  - 删除：外部删除文件 → 一次性 warn `file deleted on disk: c.txt`，第二次
    tick 回调记录数不变（无新消息、无崩溃）。
- 手工冒烟兜底：pilot 冒烟已全过，未触发兜底路径。
- 偏离计划处（逐条附依据）：
  1. 冒烟间隔注入用 `YateConfig(file_watch_interval=1)` 而非临时 rc 文件——
     计划原文「可临时 rc 设」本就是可选路径，两法等效（都让 tick 1s 一次）；
  2. `python -m tools.changelog generate` 默认目标同时刷新 bundle
     （`yate/resources/changelog.*.md`），计划步骤 4 文件清单只列根级双文件；
     工具默认行为如此且仓库同类先例（18e96d2a、1c66f03f）均四文件同刷，
     不视为扩大范围；
  3. 覆盖率命令按计划原文执行（后台运行至 `.coverage` 落盘），运行自身的
     pytest 退出码未被前台捕获；`fail_under` 门自执法以同一 `.coverage`
     数据用 `coverage report --fail-under=75` 复核（退出码 0，TOTAL 93%）。


### 步骤 6：结果回填

- 将步骤 5 的真实数字（pyright 诊断数、pytest 用例数、覆盖率 total、架构
  passed 数、冒烟场景结果）回填本文件「步骤 5」下方的实测记录块与
  `overview.md` 的执行波次表备注；偏离计划处（若有）逐条列明并附实测依据。

## 风险清单与回滚路径

| 风险 | 缓解 | 回滚 |
|---|---|---|
| 双语手册行错位 / 单侧遗漏 | en/zh 同一步骤成对编辑；`tests/test_mdlint.py` 与人工比对 git 行先例 | revert 两份 md |
| CHANGELOG 手改引入漂移 | 严格工具生成；test_changelog_tool 回归 | 工具重跑覆盖 |
| 覆盖率门被新增分支拉低 | plan-a/c 用例已覆盖四分支 + 边界；如仍不足按报告 term-missing 补用例（不得下调 fail_under） | 补测 |
| pilot 冒烟与并行任务互相干扰 | wave-4 独占执行（串行收尾波）；时序敏感步骤允许 `-n 1` 复核 | — |

## 触碰的架构边界

- 无代码改动；文档面不设架构守卫（architecture-boundaries §六对 `.md` 不扫描）；
  双语同步由 doc-conventions §三约束 + mdlint 测试回归。
