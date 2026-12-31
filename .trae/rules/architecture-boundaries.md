# architecture-boundaries（IDE 适配层）

本文件只是规则加载器的适配入口；**规范正文已迁至**
[`docs/architecture/boundaries.md`](../../docs/architecture/boundaries.md)
（2026-12-31 架构评审 P2-10：架构契约不再放在 IDE 私有目录）。

- 权威条款：R1–R15、分层清单、守卫表与自检清单全部以上述中立路径为准；
  本文件不复制条款，避免出现双份事实源。
- 修改架构边界时只改 `docs/architecture/boundaries.md` 并同步守卫用例，
  本适配层无需改动。
- 历史文档中指向 `.trae/rules/architecture-boundaries.md` 的相对链接仍然可达，
  由本文件一跳指向权威正文；新增引用请直接写中立路径。
- 只扫描 `.trae/rules/` 的加载器读本文件即可获得指针；可按文件路径加载规则的
  代理直接读 `docs/architecture/boundaries.md`。
