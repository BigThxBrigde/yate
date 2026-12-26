# Sub-plan E: 双语手册同步与门禁回填（wave-4）

> 唯一规范来源：../overview.md。依赖 wave-1..3 全部验收通过。

## 输入与依赖

- 输入：issue IL678W §三「双语手册、changelog 同步更新」；`doc-conventions.md` §三/§四。
- 依赖：wave-1..3 的最终行为与编码名、选项域、状态栏格式。

## 独占文件清单

- `yate/resources/manual.en.md`
- `yate/resources/manual.zh.md`
- `.trae/documents/file-encoding-eol-plans/overview.md`（仅回填执行结果）
- `CHANGELOG.md` / `CHANGELOG.zh.md` / `yate/resources/changelog.{en,zh}.md`：**不手工编辑**（文件头声明由 `python -m tools.changelog` 生成；以 `python -m tools.changelog check` 退出码 0 作为门禁；提交信息按 `git-commit-message.md` 书写，由发布流程生成 changelog）。

## 具体修改

1. `yate/resources/manual.en.md`：
   - 在命令表（:921-935 附近）追加三行：`:set fileformat=CRLF|LF`、`:set fileencoding=utf-8|utf-8-sig|utf-16-le|utf-16-be|gbk|gb18030`、以及状态栏说明（右侧元信息段显示编码与 `CRLF` / `LF` / `MIXED`）。
   - 补一小节说明 BOM 识别与保留、GBK/GB18030 与 UTF-16 支持、不可编码字符保存报错且原文件不变、`:set` 作用域为当前文档级、内部缓冲统一 LF。
   - 补全说明（:873-875 附近）：`:set` 值候选同样覆盖 `fileformat` 与 `fileencoding`。
2. `yate/resources/manual.zh.md`：在对应位置做**逐条对齐**的中文更新（:841-855 命令表、:794-795 补全说明、编码小节）。两份文件必须同时修改、结构一致（`doc-conventions.md` §三）。
3. 门禁回填：把以下实测数字写回 `overview.md` 末尾「执行记录」小节：各波验收命令退出码、pyright 诊断数、pytest 通过/跳过数、架构守卫数、覆盖率、冒烟结果、changelog check 退出码、偏离记录（子代理零产出主代理代笔、选项顺序测试扩展说明）。

## 验收命令

```powershell
.venv\Scripts\python.exe -m tools.changelog check
```

随后由主代理执行总纲 §六全部五项门禁（退出码全 0）。

## 风险与回滚

- 风险：双语手册行号漂移或中英不一致；以同段落键词定位并在两份文件中同步插入。
- 回滚：`git checkout -- yate/resources/manual.en.md yate/resources/manual.zh.md`。
