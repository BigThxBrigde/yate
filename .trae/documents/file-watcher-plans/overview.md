# file-watcher 任务总纲（issue IL1YIP）

ENH - Detect external file changes and prompt to reload (file watcher)。
打开的文件与磁盘脱钩：外部工具改写文件后 yate 零感知、零重载途径、`w` 静默覆盖。
本任务为打开的文档建立 stat 指纹基线（mtime + size，L0 `Document` 持有），新增 L3
轮询 flow 检测漂移并按文档状态分流（自动重载 / 冲突提示 / chunked 提示 / 删除提示），
配置走 OPTION_SPECS 单表，运行时开关即时武装（对齐 git 轮询全套先例）。

## 目标

1. 打开的每个文件持有 stat 指纹基线（mtime + size，对齐 hex view 先例
   `flows/overlay_flows.py` 的 `write_hex_edits` 契约）；`open` / `open_async` /
   `open_chunked` / `promote_to_full` / `save`（含 `:saveas`）/ `reload` 全部正确
   推进或重置基线。指纹归 L0 `yate/editor_core/document.py` 的 `Document`，
   是唯一事实来源。
2. 检测手段采用 **路线 A：mtime+size 指纹周期轮询**（裁决理由见下节）。
   检测到漂移后按状态分流：
   - **无本地编辑**（`modified == False`）：自动重载（VS Code 风格）+ 消息行报告；
     重载走 `Document.open` 同款 decode / EOL 管线，光标钳位保留、
     `read_only_pinned` / 缩进选项保留（对齐 `promote_to_full` 保留面）。
   - **有本地编辑**（`modified == True`）：一次性冲突提示，出路两条——
     `:reload` 丢弃本地重载 / 不作为保留本地（buffer 与 `modified` 不动）。
   - **chunked locked 文档**：一次性提示（建议 `:fullload` 或重开），
     不自动重填 placeholder、不动 `ChunkedTextFile` 字节预算。
   - **文件消失（stat OSError）**：一次性提示，不崩溃、不刷屏。
3. `read_only_pinned` 语义对齐：pinned 文档恒走无冲突分支，重载后仍 readonly
   （与 `promote_to_full` 同款）；`:set readonly=false` 解锁后回归冲突分支。
4. 自身 `save` / `:saveas` 不误报：save 成功写盘后立即推进基线
   （对齐 `write_hex_edits` 写后返回新指纹的契约）；监视对象是 path。
5. 可配置：`file_watch`（开关）+ `file_watch_interval`（间隔秒数）走
   OPTION_SPECS 单表；运行时开关即时武装 / 停止（对齐 `set_git_enabled`）；
   间隔沿用 `git_poll_interval` 先例（下次挂载生效，消息行明示）。
6. 新增对称事件 `DOCUMENT_RELOADED`（EventHub，扩展可订阅），零新增上层依赖。

## 非目标

- 不做三方合并 / diff 面板（冲突只有「重载丢弃本地」与「保留本地」两条出路）。
- 不做文本侧 `save()` 保存前 TOCTOU gate（hex view L269-272 对等物，另案）。
- 不做 workspace 级递归 watching（file-manager 目录增量刷新已有独立机制）。
- 不做文件锁 / 多进程协调；不监控 `:saveas` 之外的文件移动。
- 不改双语手册既有章节语义，只做增量同步。
- 检测范围：**全部打开文档**（每 tick 每 doc 一次 stat，廉价；基线归 doc 本身，
  天然覆盖后台标签）。提示聚合：同 tick 多文档变更按类别各聚合成一条消息行。

## 技术路线裁决

**采纳路线 A（mtime+size 指纹周期轮询），否决路线 B（watchdog 库）**：

- 零新依赖：运行时依赖面保持 `textual>=8.0` + `pyperclip>=1.8.2` 两项
  （`pyproject.toml` `[project].dependencies` 实测仅此二项）。watchdog 是第三个
  运行时依赖，直接违背仓库克制依赖面的一贯取向（lupa / tree-sitter 均为
  optional-dependencies，运行时核面从未扩容）。
- 形态对齐既有先例：仓库两个周期任务（git 轮询 `editor.py` `on_mount`
  `set_interval` + `git_flows.poll` 自守卫；IdleTracker `app.py` 1s `set_interval`）
  均为 `set_interval` 自守卫形态。watchdog 需要后台线程事件 → `call_from_thread`
  回主线程，引入第三种并发形态。
- 打包面：pyinstaller spec（`pack/`）与 CI 腿无需扩容；watchdog 在不同平台
  依赖不同 observer 后端，打包 hiddenimports 与平台差异都要额外验证。
- 网络盘 / 不可 watch 的 FS：watchdog 仍需回退轮询，等于维护两套检测路径；
  轮询路线只有一套。
- 检测延迟 ≤ `file_watch_interval`（默认 2s），对「外部修改后提示重载」场景
  完全够用；issue 明确「仅在实测轮询延迟不可接受时再议 watchdog」。
- 每 tick 成本：N 个打开文档 × 1 次 stat，stat 在 worker 线程执行
  （`asyncio.to_thread`，git_flows 同款），死网络挂载不阻塞输入线程。

## 分流 UX 裁决（issue §三.2 授权方案裁决项）

- 无本地编辑 → **自动重载**（VS Code 风格）：无需用户决策，prompt bar 抢占
  命令行输入反而打断阅读；自动重载保留光标与 readonly/缩进选项；基线重置后
  下一 tick 收敛，不会风暴。验收「出现重载提示并完成重载」由消息行 info 满足。
- 有本地编辑 → **消息行一次性冲突提示 + 新 `:reload` 命令**（vim 式两条出路）：
  提示不抢占 modal 焦点（issue §六明确允许消息行形态）；保留本地 = 不作为；
  丢弃本地 = `:reload`（帮助文案与提示语都点名该命令）。否决 prompt bar
  confirm 循环的理由：prompt bar 是全局单例，`activate` 会抢走用户正在输入的
  焦点；modal 屏打开时还要额外做降级处理——两条出路用「提示 + 显式命令」表达
  零新增耦合（flow 不 import editor_components，免登记 UI_FROZEN_FILES）。

## 子计划索引与执行波次

| 子计划 | 波次 | 独占文件清单（产品代码） | 主题 |
|---|---|---|---|
| `file-watcher-document-fingerprint-plan-a.md` | wave-1 | `yate/editor_core/document.py` | L0 指纹基线 + `Document.reload()` |
| `file-watcher-config-options-plan-b.md` | wave-1 | `yate/config.py` | `file_watch` / `file_watch_interval` 单表登记 |
| `file-watcher-flow-module-plan-c.md` | wave-2 | `yate/services/events.py`、`yate/flows/file_watch_flows.py`（新增） | L3 轮询 flow + `DOCUMENT_RELOADED` 事件 |
| `file-watcher-editor-wiring-plan-d.md` | wave-3 | `yate/editor.py`、`yate/editor_compose.py`、`yate/commands.py`、`tests/test_architecture.py`、`.trae/rules/architecture-boundaries.md` | timer 武装 / 停用、组装、`:set` applier、`:reload`、规则与行数表同步 |
| `file-watcher-docs-gates-plan-e.md` | wave-4 | `yate/docs/yaterc.en.md`、`yate/docs/yaterc.zh.md` | 双语手册 + CHANGELOG 生成 + 全量门禁 + 冒烟 |

波次表（task-coordinator 并行调度唯一依据）：

```text
wave-1: plan-a ∥ plan-b        （文件互不重叠，可并行）
wave-2: plan-c                 （依赖 plan-a 的 reload/fingerprint、plan-b 的 config 字段）
wave-3: plan-d                 （依赖 plan-c 的 FileWatchFlows / 事件）
wave-4: plan-e                 （依赖全部代码落地；行数表已在 plan-d 回填）
```

波次结果备注（plan-e 收尾回填，2026-12-16）：wave-1..4 全部完成，各子计划
验收命令退出码 0。plan-e 实测：pyright 0 诊断；pytest 4435 passed / 10
skipped（`-n auto`）；架构测试 51 passed；覆盖率 TOTAL 93%（fail_under=75
自执法复核退出码 0）；textual-pilot 冒烟三场景（自动重载 / 冲突+:reload /
删除一次性提示）通过。实测细节与偏离记录见
`file-watcher-docs-gates-plan-e.md` 步骤 5 实测记录块。

串行纪律：上一波全部子计划验收命令退出码 0 才进入下一波；波次一经批准不得
执行中临时重排，确需调整须回填文档并附实测依据。

测试文件（不计入大任务判据，列出备查）：
`tests/test_document_fingerprint.py`（新增，a）、`tests/test_file_watch_config.py`
（新增，b）、`tests/test_file_watch_flows.py`（新增，c）、
`tests/test_file_watch_editor.py`（新增，d）。

## 依赖关系图

```mermaid
flowchart LR
    A["plan-a\nL0 Document\n指纹 + reload()"] --> C["plan-c\nFileWatchFlows\n+ DOCUMENT_RELOADED"]
    B["plan-b\nconfig 单表\nfile_watch*"] --> C
    C --> D["plan-d\neditor/compose/commands\n接线 + 规则同步"]
    D --> E["plan-e\n双语手册\nCHANGELOG + 门禁"]
```

## 组件接线图（落地后形态）

```mermaid
flowchart TD
    subgraph L0["L0 叶子"]
        DOC["editor_core/document.py\nDocument + fingerprint 基线 + reload()"]
        CFG["config.py\nOPTION_SPECS 单表 file_watch*"]
    end
    subgraph L3["L3 调度"]
        CMP["editor_compose.py\n_build_file_watch_flows"]
        ED["editor.py\nset_file_watch_enabled / timer 生死期"]
        CMD["commands.py\nSET_APPLY 两行 + :reload"]
        FWF["flows/file_watch_flows.py\nFileWatchFlows（新增）"]
        EVT["services/events.py\nDOCUMENT_RELOADED"]
    end
    CMP -->|"构造注入"| FWF
    ED -->|"set_interval 装配 poll"| FWF
    CMD -->|"editor.file_watch_flows.reload_active()"| FWF
    FWF -->|"读 fingerprint / 调 reload()"| DOC
    FWF -->|"读 file_watch / file_watch_interval"| CFG
    FWF -->|"emit DOCUMENT_RELOADED"| EVT
    FWF -->|"message / refresh_ui 注入回调"| ED
```

不 import `editor_components`（R11 免登记 `UI_FROZEN_FILES`，git_flows 先例）；
不持有 App 句柄（动词注入 `spawn=app.run_worker`，守卫
`test_flow_modules_hold_no_app_handle`）；层级秩由 `_LAYER_RANKS`
的 `("flows/", 3)` 前缀自动覆盖。

## 轮询 tick 时序图

```mermaid
sequenceDiagram
    participant T as set_interval tick
    participant F as FileWatchFlows
    participant W as asyncio.to_thread
    participant D as Document（L0）
    T->>F: poll()
    F->>F: 自守卫（file_watch / in-flight / mounted / 有基线文档）
    F->>F: 主线程快照 (uid, path, baseline) 行
    F->>W: _stat_paths(paths)
    W-->>F: [(mtime, size) | None]
    F->>F: 逐 doc 决策（去重键 = uid + 新指纹）
    alt 无本地编辑且漂移
        F->>D: reload()（同 open decode/EOL 管线，光标钳位）
        D-->>F: buffer 重读 + 基线推进
        F->>F: emit DOCUMENT_RELOADED + 聚合消息 + refresh_ui
    else 有本地编辑且漂移
        F->>F: 一次性冲突提示（:reload 出路；buffer 不动）
    else chunked locked
        F->>F: 一次性提示（:fullload；placeholder 不重填）
    else stat OSError（删除/重命名）
        F->>F: 一次性删除提示
    end
```

## 全局验收口径

- `python -m pyright yate/ tests/ tools/ pack/` 零诊断；
- `python -m pytest tests/ -q -n auto` 全绿（含架构测试）；
- 覆盖率 ≥ 75（`pytest tests --cov=yate --cov-branch`，`fail_under=75` 不变）；
- 冒烟通过（plan-e 手工步骤 + textual-pilot 场景）；
- 架构测试全过（本任务不新增守卫，既有守卫面自动覆盖新 flow；
  `SIZE_EXEMPT_LINE_COUNTS` 三方同步由 plan-d 执行）。
- 解释器统一 `.venv\Scripts\python.exe`（Windows PowerShell）。
