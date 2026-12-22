---
alwaysApply: true
scene: git_message
---

1. 提交信息应符合git commit规范，主题和消息体必须全部使用英文。
2. 使用conversation模板, 生成提交信息。
3. 信息格式为：`type(scope): subject`
4. `type` 为提交类型，`scope` 为影响范围，`subject` 为提交主题。
5.  `type` 可选值：`feat`（新功能）、`fix`（修复）、`refactor`（重构；许可缩写 `ref`，master 既有提交史已一致使用，2026-12-22 评审闭环收录）、`docs`（文档）、`test`（测试）、`chore`（构建工具、辅助工具等）、`build`（构建系统或外部依赖变更，如 pyproject 依赖钉版；2026-12-16 评审 MINOR 闭环补录）。
6. `scope` 可选，用于指定影响的模块或组件。
7. `subject` 为提交主题，应简洁明了，描述提交的内容。
8. 提交粒度与时机：每一小步执行完即提交一次，一笔提交只含一个语义单元，不得攒成大批量提交（大批量提交使更改记录难查）。粒度与时机的唯一规范来源为 `task-orchestration.md` §二「提交纪律」。

