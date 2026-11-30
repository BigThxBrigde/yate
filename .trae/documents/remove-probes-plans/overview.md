# remove-probes 子计划总纲

目标：移除 `tools/probes/` 与相关测试，并清理活代码 / 配置 / 规则中的悬空引用。
主计划：`../remove-probes-plan.md`。

## 子计划索引

| 文件 | 职责 | 波次 |
|---|---|---|
| `remove-probes-cleanup-plan-a.md` | 删除 3 个探针脚本、2 个专用测试与物理目录 | wave-1 |
| `remove-probes-config-plan-b.md` | 清理 pyright 排除项、架构守卫豁免、注释路径与规则条目数 | wave-2 |

## 执行波次

| 波次 | 子计划 | 独占文件 | 前置条件 | 并行性 |
|---|---|---|---|---|
| wave-1 | plan-a | `tools/probes/**`、`tests/test_pb6_probe.py`、`tests/test_win32im_probe.py` | 用户批准方案 | 单独执行 |
| wave-2 | plan-b | `pyproject.toml`、`tests/test_architecture.py`、`tests/test_keyproto.py`、`.trae/rules/architecture-boundaries.md` | wave-1 验收通过 | 单独执行（依赖 wave-1 的删除结果） |

两波文件清单零重叠；但 wave-2 清理的是 wave-1 删除后留下的悬空引用，故必须串行。

```mermaid
flowchart TD
    A["wave-1 · plan-a<br/>删脚本 + 删测试"] -->|"git status 确认 5 个 D"| B["wave-2 · plan-b<br/>清配置 + 清守卫 + 清注释"]
    B -->|"活跃面零命中"| C["主代理六道门禁"]
```

## 全局验收口径

每波结束先跑该子计划自带验收命令；全部完成后按主计划第六节跑六道门禁。
覆盖率局部运行若需要须加 `--cov-fail-under=0`，全量门禁不加。
