# Gitee issue IKZ3YP (verbatim transcription)

URL: https://gitee.com/jermaine/yate/issues/IKZ3YP
Title: ENH - 基础 git 集成：状态栏分支/脏状态、gutter 变更标记与资源树着色

## 一、背景与现状

- 当前编辑器没有任何 git 集成：`yate/services/` 下无 `git.py`；`.git` 仅由
  `yate/services/workspace_ignores.py` 作为隐藏目录处理，LSP 只把 git 根作为项目根标记。
- `yate/editor_components/icons.py` 已有 git glyph/橙色 token，`yate/extensions/git_syntax.py.example`
  只为 `.gitignore` / `.gitconfig` / `.gitmodules` 提供声明式高亮；手册里只有 `:!git status`
  Shell 用法示例，没有仓库状态的可视化。
- 状态栏已支持注入式动态段（`yate/editor_components/statusbar.py` 的 `extension_segments`
  / `recording_label`），gutter 目前用同一个标记位显示 LSP 诊断
  （`yate/editor_components/view.py:640-666`），资源树行由 `yate/editor_components/explorer.py`
  与 `yate/editor_components/file_manager/model.py` 统一构造并走主题 token。
- 痛点：编辑时无法直接看到当前分支、仓库是否脏、哪些行被增/改/删，以及文件树中哪些文件有改动，
  必须切到终端执行 git 命令。

## 二、期望行为（最小集）

| 优先级 | 能力 | 目标 |
|---|---|---|
| P0 | 状态栏 git 段 | 显示当前分支名 + 脏状态（clean / dirty）；非 git 仓库时不显示或显式显示非仓库态 |
| P0 | gutter 变更标记 | 当前打开文件的行号列旁显示新增 / 修改 / 删除标记，随文件保存与仓库状态刷新 |
| P0 | 资源树着色 | explorer 与 file manager 的文件行按 git 状态着色（增 / 改 / 删 / 未跟踪 / 冲突），主题切换后仍正确 |

### 实现约束（硬约束）

1. 新增 `yate/services/git.py`，归属 **L0 叶子服务**：UI-free，不 import `editor_components` /
   `editor` / `app`，不在模块级做 I/O；遵循 `services/__init__.py` 不 re-export 的约定。
2. 仓库状态通过 `git status --porcelain=v2` **子进程轮询** 获取；进程执行器（runner）与工作区路径
   由构造器注入，便于测试替身；不阻塞输入线程，不在 L0 内直接创建 Textual worker。
3. 轮询生命周期由 L3/L4 驱动（参考 `IdleTracker` 在 `app.py` 的构造与轮询），间隔有上限，
   关闭 / 切换工作区时取消在途请求，不留悬空回调。
4. 行级标记若 `porcelain=v2` 不足以提供（它只给文件级状态），允许 `services/git.py` 另取
   `git diff --unified=0` 的 hunk 信息，但解析与缓存仍留在 L0；具体取数策略在方案中定。
5. 主题色必须复用 `Theme` 已有 token（`green` / `yellow` / `red` / `orange` 等），不得硬编码颜色；
   组件按 R13 自持主题订阅。

## 三、验收标准

- 在一个 git 仓库中打开 yate，状态栏显示当前分支名；文件改写并保存后，脏状态从 clean 变 dirty，
  提交 / 还原后恢复 clean；无刷新卡死或误报。
- 对已跟踪文件做新增行、修改行、删除行后，当前 buffer 的 gutter 出现对应标记；保存 / 撤销 /
  切换 buffer 后标记与磁盘 + 索引状态一致。
- gutter 标记与现有 LSP 诊断标记共存时不挤占行号列；两者同时存在时优先级明确（建议诊断优先），
  不得出现两个 mark 叠在同一格。
- explorer 与 file manager 中，新增 / 修改 / 删除 / 未跟踪 / 冲突条目使用不同 git 状态色；
  切换主题后颜色随 `theme.subscribe` 更新，重启后无残留旧色。
- 非 git 目录、git 可执行文件缺失、detached HEAD、含空格/非 ASCII 路径的文件均能优雅降级：
  不崩溃、不刷错误栈，状态栏/树/gutter 不出现误导性标记。
- 轮询只在仓库内发生，频率有上限；大仓库下连续编辑不出现每次按键都 spawn git 的情况。
- 单元测试用 fake runner 注入 `git` 输出，不依赖真实 git；覆盖 v2 的普通行、重命名 (`2`)、
  未合并 (`u`)、未跟踪 (`?`) 四类记录解析。
- 工程门禁：pyright strict 零诊断、`pytest tests/ -q -n auto` 全绿、架构测试全绿
  （当前实测 49 passed）、覆盖率 ≥75%、冒烟全绿；不新增 `Protocol` / `TYPE_CHECKING`，
  新服务不触发向上导入守卫。

## 四、边界与兼容性

- 本 issue 只做"被动可视化"：不提供 git 写操作（add / commit / checkout / stash 等），
  不改动 buffer 内容，不自动提交。
- 默认行为必须对非 git 用户零感知；是否启用、轮询间隔如引入 yaterc 选项，须按双语同步硬约束
  更新选项表与示例配置。
- 不改动现有 `workspace_ignores.py` 对 `.git` 的隐藏策略，不改变 LSP 根标记逻辑。
- 不保证 submodules / worktrees / bare repo / 超大仓库的全量状态精确性；遇到不支持场景以降级为主。
- 主题 token 新增需同步 `Theme` 冻结 dataclass 与双语主题文档；优先复用现有 token。

## 五、非目标 / 后续可拆

- P1：`:git` 命令浮层（在 `yate/commands.py::register_commands` 内注册，提供状态/常用只读子命令）。
- P2：lazygit 悬浮终端（经 `OverlayFlows.push()`，新 widget 需先登记 `UI_FROZEN_FILES`；快捷键要先在
  `yate/keymaps/keys.py` 定义共享常量并在 vsc/vim 双方引用）。
- P3：blame 行显示（gutter 或 hover 卡片，需先解决与诊断/git 变更标记的优先级）。
- 本期不做 git 写操作、冲突解决 UI、提交历史浏览、分支切换面板。

## 六、待确认点

1. 行级"删除行"标记如何呈现：删除行已不在 buffer 中，是否标在 hunk 相邻行或 hunk 起始行？
2. gutter 只有一个 mark 单元格时，git 标记与 LSP 诊断的优先级与字形是否需要可配置？
3. 轮询默认间隔与开关是否暴露为 yaterc 选项（命名、默认值、是否默认启用）？
4. 资源树着色范围是否同时覆盖 file manager 的盘符/父目录行，还是仅限文件行？

## 七、参考位置

- `yate/services/idle_tracker.py`、`yate/services/events.py`：L0 服务形态与注入范例
- `yate/editor_compose.py`：L3 组装点（`_build_models` / `_build_widgets`）
- `yate/app.py`：`IdleTracker` 轮询生命周期范例
- `yate/editor_components/statusbar.py`：状态栏动态段注入与主题订阅
- `yate/editor_components/view.py:493-495,640-666`：gutter 宽度与诊断标记绘制
- `yate/editor_components/explorer.py:218-296`、`yate/editor_components/file_manager/model.py:177-218`：资源树行文本与着色
- `yate/editor_components/theme/themes.py:66-104`：可复用的主题 token
- `yate/commands.py`、`yate/flows/overlay_flows.py`、`yate/keymaps/keys.py`：进阶项接入点
- `yate/extensions/git_syntax.py.example`：现有唯一 git 相关插件

## 八、需同步的文档

- `yate/docs/git.en.md` / `yate/docs/git.zh.md`（新增或并入现有手册页）
- `yate/resources/manual.en.md` / `manual.zh.md`（状态栏/树/gutter 说明与 `:!git status` 相邻条目）
- 如新增 yaterc 选项：`yate/docs/yaterc.{en,zh}.md` 与 `yate/yaterc.example`
- `CHANGELOG` 在发布时按仓库机制更新，本 issue 不要求手改已发布段落
