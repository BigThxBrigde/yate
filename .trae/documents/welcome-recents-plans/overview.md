# welcome-recents — 欢迎页展示最近会话与文件

任务来源：用户指令「在 welcome screen 显示最近打开过的 session 和文件」。

## 目标

welcome page 在原有 banner/键位提示之下，追加两组只读数据行：

- `recent sessions`：命名会话槽位（`SESSIONS_DIR` 目录，`:loadsession NAME` 可载入）；
- `recent files`：MRU 文件列表（`session.recent.items()`，新→旧）。

两组均数据驱动显示：无数据显示时不渲染任何额外行（行为与现状逐字节一致）。

## 非目标

- 不做点击/键盘选中打开（welcome 是 render_line 纯渲染路径，行不是 widget；
  交互属后续任务）。行动路径保持既有命令 `:loadsession` / `:recent` / Ctrl+P。
- 不改 welcome 显示条件（`_welcome_active` 不动）。

## 设计要点

1. **纯数据快照** `WelcomeData(sessions: tuple[str, ...], files: tuple[Path, ...])`
   定义在 welcome.py（纯模块，无 I/O）。
2. **welcome_rows 缓存键扩展**：`(theme, vim_keys)` → `(theme, vim_keys, data)`；
   data 为可哈希 NamedTuple，数据变化即重建，无陈旧缓存。
3. **I/O 节流**：`list_sessions()` 是目录列举，welcome 每帧重渲染——
   EditorView 以 1Hz 单调钟节流探测 provider，两次探测之间复用快照。
   `session.recent.items()` 为内存元组，零成本。
4. **注入**：EditorView 新增可选 `welcome_data` 回调（与 git_marks 等既有
   回调同模式），editor.py `make_view` 接线 `self._welcome_data`。
   未注入（None）→ 完全旧行为。
5. **展示上限**：sessions/files 各取前 5（mru_size 默认 100，必须切片）。

## 尺寸登记（已知前置义务）

- view.py 932 → 新实测值（test_architecture.py 表 + rules 文档表同步）；
- editor.py 979 → 新实测值（同上）。两表均有 re-measure 先例。

## 波次

- wave A（welcome-recents-plan-a.md）：welcome.py + view.py + editor.py + 登记表；
- wave B：测试（test_welcome.py 单测 + wiring 测试）+ 双语 manual/changelog；
- wave C：门禁（pyright/pytest 全量/smoke/coverage）+ 自审迭代 + 提交。

## 验收

- pyright 0；pytest 全量绿；smoke 129 场景绿；coverage ≥75%；
- 新增用例覆盖：空数据不渲染、两段渲染与排序、cap=5、缓存键失效、
  editor._welcome_data 接线返回槽位+MRU。

## 闭环记录（2026-12-09）

- 代码提交 `e2e343f5`（wave A+B 一体落盘），docs 回填紧随其后。
- 门禁实测：pyright 0（exit 0）；pytest 全量 exit 0；smoke 129/129 场景、
  1579/1579 检查（exit 0）；coverage 92.69%（exit 0）。
- 尺寸登记：view.py 932→968、editor.py 979→993，§三.7 表与
  `SIZE_EXEMPT_LINE_COUNTS` 两处同步（先例沿用）。
- 已知观察：`test_mksession_..._roundtrip` 曾单次出现 "pane leaf 2 not
  found" 时序抖动（单测与整文件复跑均绿，与 welcome-recents 改动无关，
  与 2026-12-08 逐笔验证期间的负载抖动同签名）；后续复现则立项排查。
- 测试补注：wiring 用例以公共 API 断言原始数据源（`list_sessions` /
  `recent.items`），节流以 1.05s 真等待穿过，避免私有态访问。
