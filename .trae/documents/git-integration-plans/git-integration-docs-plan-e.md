# plan-e：用户文档双语（git 手册页 + resources manual）— wave-3

- 所属波次：**wave-3**（与 plan-d 并行，文件互不重叠；内容以 plan-a..d 落地形态为准，
  若执行期接口有出入，以代码为事实修订文案，不得写未实现的行为）
- 触发条款：doc-conventions.md §三（双语成对硬约束）、§五（文档内相对路径引用）；
  issue §八；misc-rules.md §三（纯文档变更可豁免 pytest 全量，但本任务属混合变更的
  收尾波，仍跑文档相关测试）。

## 一、独占文件清单

| 文件 | 动作 |
|---|---|
| `yate/docs/git.en.md` | 新增（英文，与 git.zh.md 同时落盘） |
| `yate/docs/git.zh.md` | 新增（中文） |
| `yate/resources/manual.en.md` | 修改（`:!git status` 相邻条目区补 git 可视化说明） |
| `yate/resources/manual.zh.md` | 修改（同位置中文） |

## 二、内容规格（两页同构，逐节对应）

`yate/docs/git.{en,zh}.md`：

1. **概览**：被动可视化三能力（状态栏 git 段 / gutter 变更条 / 树着色），明确"不提供
   写操作"边界（issue §四）。
2. **状态栏 git 段**：` 分支名` + 圆点语义（绿=clean、黄=dirty）；非仓库/`git_enable=off`
   时整段隐藏；detached HEAD 显示 `(detached)`。
3. **gutter 变更标记**：`┃` 三色表（绿=新增、黄=修改、橙=删除，删除标在 hunk 相邻行）；
   与 LSP 诊断同格时诊断优先（固定规则，不可配置）；未跟踪文件不做行标记。
4. **资源树着色**：五态色表（增=green / 改与重命名=yellow / 未跟踪=orange /
   冲突=bold red / 删除=red strike 聚合到父目录行）；explorer 与 file manager 同规则；
   盘符行不着色。
5. **刷新机制**：轮询间隔 `git_poll_interval`（默认 3s，1..300，重启生效）；
   保存 / 切换 buffer 即时刷新；非 git 目录零感知。
6. **选项**：`git_enable` / `git_poll_interval` 表行（与 plan-b 的 yaterc 文档措辞一致）。
7. **降级与限制**：git 缺失、submodule / worktree / bare repo / 超大仓库不保证精确；
   `:!git status` 终端用法仍是全量查询入口（与 manual 相邻条目互链）。
8. **进阶路线**（一句带过，不展开）：`:git` 浮层 / lazygit / blame 为后续议题（issue §五）。

`yate/resources/manual.{en,zh}.md`：在既有 `:!git status` Shell 示例相邻处新增一小节
"Git 状态可视化"（3-5 行摘要 + 指向 `docs/git.{en,zh}.md` 的相对引用），双语同位置。

## 三、硬性写法约束

- 文件名 ASCII、`git.en.md`/`git.zh.md` 成对（tools/pack/wiki/sources.py 按
  `*.zh.md`/`*.en.md` 自动配对收集，无代码注册表需改）；
- `git.en.md` 全文英文、`git.zh.md` 中文（tools/mdlint 按后缀判语言并 lint）；
- 文档内引用仓库文件一律相对路径（doc-conventions §五），不出现盘符/家目录；
- 色名写主题 token 名（green/yellow/orange/red）而非具体十六进制（主题可变）。

## 四、验证方案

```powershell
.venv\Scripts\python.exe -m pytest tests/test_mdlint.py tests/test_manual.py tests/test_pack_wiki.py tests/test_pack_wiki_lint.py -q -n auto
```

通过判定：mdlint 对新增双语页零告警（语言/标题层级/链接形态）；test_manual 双语对
一致性通过；wiki 配对收集不因缺对报错。手工核对：两文件小节标题逐条一一对应、
色表与 plan-a..d 实现一致（对照 services/git.py 映射与组件色表）。

## 五、风险与回滚

- 风险：文档描述与实现漂移（如删除标记语义）→ 验证含"对照代码事实"步骤；
  评审时以 overview.md §3.3 决定条目为仲裁基准。
- 回滚：revert 本提交（4 文件），wiki 收集自动回落，无代码耦合。

## 六、执行期偏差与主代理裁决（2026-12-01，wave-3）

1. §二.6 选项表排版：计划"措辞与 yaterc 文档一致"与"mdlint 零告警"在长表格行上
   冲突（yaterc.en.md 同措辞行本身即触发 MD013，属其既有容忍态）。落地为
   短表（选项/类型/默认值/合法值）+ 表下列表项承载完整说明，措辞文字与
   yaterc 文档一致、仅排版载体不同。
2. git.zh.md 中文弯引号（U+201C/201D）替代 ASCII 直引号（YM003 拦截）。
3. `yate/docs/README.md` 索引未含新页（不在独占清单）。主代理裁决：补入
   `git.*.md` 条目（英/中两处），并入 plan-e 提交面。
