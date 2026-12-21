# PR 预评审：feature/ref-arch-review-closure

- 日期：2026-12-21
- 模式：`review`（pr-review 默认，全维度 + 结论 + 行动计划）
- 基线：`master` @ `0198f0ba`（merge-base）；分支 HEAD `e8b3194d`
- 范围：16 笔提交 / 23 文件（+1331 / -118）；无 `yate/` 产品源码改动
- 性质：AI 预评审，人工裁决；结论全部由本次实测取证支撑

## 结论

**Overall: REQUEST_CHANGES**

架构守卫实现质量高、六道门禁全绿、16 笔提交粒度干净；但新增的 GitHub
docs-consistency workflow 存在一处必然失败的依赖缺失（1 个 BLOCKER），
外加 1 个注释与实现不符的潜在死链误报（MINOR）。BLOCKER 修复后即可 APPROVE。

## 门禁实测（worktree venv，并行口径，主代理亲跑）

| 门禁 | 命令 | 结果 / 退出码 |
|---|---|---|
| pyright strict | `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` | 0 errors / 0 warnings，exit 0 |
| pytest 全量 | `-m pytest tests/ -q -n auto` | 4508 passed / 10 skipped，exit 0 |
| 架构守卫 | `-m pytest tests/test_architecture.py -q` | 64 passed，exit 0 |
| 覆盖率 | `-m pytest tests/ --cov=yate --cov-branch -n auto` | 92.81% ≥ 75，exit 0 |
| 冒烟 | `-m tools.smoke_test run --jobs 4` | 129/129 scenarios，1579/1579 checks，exit 0 |

补充实测：
- `.venv\Scripts\python.exe -m tools.docs.index --check` → exit 1（179 处死链，符合
  已知存量；CI 用 report 模式故不受影响）；
- 干净 venv 仅 `pip install -e .` 后 `python -m pytest --version` →
  `No module named pytest`，exit 1（坐实 BLOCKER）；
- `LINE_SUFFIX_RE` 对 `foo.py:12-19,33-40` 不剥离，对 `foo.py:106` /
  `foo.py:12-19` 正常剥离（坐实 MINOR）。

## Findings

### [BLOCKER] .github/workflows/docs-consistency.yml:64 — 文档一致性 job 缺少 pytest 依赖，必然失败

**Problem**：该 workflow 的安装步骤是 `python -m pip install -e .`（仅 runtime deps：
`textual` + `pyperclip`，见 `pyproject.toml:12-15`），但下一步执行
`python -m pytest tests/test_architecture.py tests/test_docs_index.py -q`。`pytest` 声明在
`dev` extra（`pyproject.toml:30`），不在 runtime deps。workflow 注释
（`:59-64`）称"dev extra 不需要，守卫只扫描源码不执行"，这个推理漏掉了 pytest 本身
及 `test_architecture.py:119` 的顶层 `import pytest`。

实测：在干净 venv 中 `pip install -e .` 后 `python -m pytest --version` 报
`No module named pytest`（exit 1）。GitHub `setup-python` 从 toolcache 取 Python，
不保证预装 pytest（官方教程均显式 `pip install pytest`）。

后果：这个 workflow 的唯一目的就是让 `.trae/**` 文档改动触发一致性守卫（arch-review
C1 / P0-3 的修复核心），结果在第一步就失败——整条"文档改动必须机器验证"的防线在
GitHub 侧完全失效，且每次 `.trae/**` 改动都会产生红灯 PR。

**Fix**：改用 `python -m pip install -e ".[dev]"`，与 `.github/workflows/test.yml:90`
保持一致；若坚持只装最小面，则至少补 `python -m pip install pytest`（注意 dev extra
还含守卫实际 import 的 `types-lupa` 等 stub，建议直接用 `.[dev]` 更稳妥）：

```yaml
      - name: Install package and dependencies
        run: python -m pip install -e ".[dev]"
```

### [MINOR] tools/docs/index.py:76 — LINE_SUFFIX_RE 不支持注释声称的逗号多段行锚

**Problem**：模块 docstring（`tools/docs/index.py:24`）声称剥离
"GitHub-style `:NN` / `:NN-NN` line suffixes"，`LINE_SUFFIX_RE` 的行内注释
（`:75`）明确举例 `py:12-19,33-40`。但正则 `(?::\d+(?:-\d+)?)+$` 实测对
`foo.py:12-19,33-40` **不剥离**（逗号段无法匹配），只对 `foo.py:106`、
`foo.py:12-19` 正常剥离。若 corpus 中出现逗号多段行锚，会被误判为死链。

当前 `.trae/documents/` 与 `.trae/rules/` 实测无此形态引用（grep 0 命中），
故不产生实际误报，定为 MINOR。

**Fix**：扩展正则覆盖逗号分隔段，并同步精简注释：

```python
LINE_SUFFIX_RE = re.compile(r"(?::\d+(?:-\d+)?)(?:[,\d-]+)*$")
```

并在 docstring 补一条合成用例钉住该形态（可在 `tests/test_docs_index.py` 的
`test_find_dead_links_resolution_rules` 增加一行 `[comma anchor](target.md:12-19,33-40)`）。

## 逐维度评估

1. **Functionality & Correctness**：BLOCKER（CI 依赖缺失）已列。其余守卫实现正确：
   `test_worker_spawns_go_through_the_gated_spawn` 的 AST 计数、`_ids_in_source` /
   `_tcss_ids` 的双向子集、`_type_ignore_sites` 的 tokenize 扫描、`test_ts_and_dev_grammar_groups_match`
   的 tomllib 解析均逻辑自洽，负向演练在计划回填中有记录。文档侧 B1/C2/C3/C4/C5/E5
   的闭环声称经二进制核实均真实落地（`editor_view/` 残留 0、行号锚 0、vim.py 注在
   `:223`/`:263`、dev/ts grammar 集合相等守卫在位）。
2. **Security**：无新增风险。全部为治理语料与 AST/文件扫描，无 `subprocess` /
   `eval` / 凭据 / 路径拼接输入面。新 workflow `permissions: contents: read` 最小权限，正确。
3. **Performance**：无问题。守卫扫描规模（~670 篇文档、183 个 yate 模块）在秒级完成；
   `docs-consistency.yml` 的 `timeout-minutes: 10` 充裕。
4. **Maintainability**：新增工具 `tools/docs/index.py`（335 行）docstring 完整、闭包语义
   清晰、stdlib-only、print 在 `tools/` 天然豁免，符合编码风格。MINOR 已列注释失真。
   `TYPE_IGNORE_REGISTRY` 与 `ANY_REGISTRY` 同构，是仓库熟悉的正/反双守卫形态。
5. **Architecture Boundaries**：无违规。本分支零 `yate/` 产品源码改动，R1–R15 守卫面
   仅做"登记与执法"增强（P0-1/P0-2/P1-2/P1-5/P2-2/E5），未新增依赖连线、Protocol、
   `TYPE_CHECKING` 或 `Any`；64 条守卫实测全绿。
6. **Hard Gates**：全绿（见上表）。唯一红灯是新增 CI workflow 自身的依赖配置
   （本地门禁无法覆盖 CI 环境，已单独取证）。

## Strengths

- 把 2026-12-18 架构评审的 P0/P1 项从"规则文本"系统性下沉为可执行守卫，且每条新守卫
  都配负向演练记录；守卫数 51 → 64，六维度覆盖完整。
- 用 `test_rule_guard_table_covers_collected_cases`（#64）让规则 §六 表与实测用例双向
  钉死，终结该仓库反复出现的"手抄计数漂移"缺陷类别，是本次最有价值的一条。
- 对 C5 的处理展现了诚实的取证态度：评审的二手断言（"已登记链接全部有效"）被实测
  179 处死链推翻后，未篡改生成器语义去凑绿，而是收窄守卫面并显式登记偏离。
- 提交粒度严格按最小语义单元（16 笔对应 W1–W12 各波），未攒批；A4 的 review 定义
  收口（多入口 → multi-dim-review 唯一入口、三级词汇统一、`coder.md` 删除）干净利落。

## 行动计划

合入前**必须**完成：
1. 修复 BLOCKER：docs-consistency.yml 安装步骤改为 `pip install -e ".[dev]"`。

本 PR 内**建议**完成：
2. 修复 MINOR：扩展 `LINE_SUFFIX_RE` 覆盖逗号多段行锚并补测试。

可延后（follow-up）：
3. 评审 §8 已登记的开放项（B3 包级导入环、C6 族重复、E4 tests 平铺、smoke Linux 腿）
   维持既有 backlog 裁定，不属本 PR 范围。
