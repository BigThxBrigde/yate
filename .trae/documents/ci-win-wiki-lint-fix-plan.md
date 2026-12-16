# CI Windows 平台 wiki lint 测试失败修复方案

任务：修复 pipeline Windows 平台（CI win runner, py3.12）`tests/test_pack_wiki_lint.py` 4 个失败。
分支：`feature/fix-ci-win-wiki-lint`（worktree `yate-ci-win-wiki-lint`，parent master `4d82e05a`）。
日期：2026-12-16。无人值守执行（用户指令"无须过问"，按总纲 §二.5 bypass）。

## 一、目标与非目标

**目标**：让 `pymarkdownlnt 0.9.42+`（含当前 PyPI 最新 0.9.43）环境下 wiki 发布的
fix pass 在 CRLF 输入上恢复正常，跨平台跨版本钉住行为；4 个 CI 失败测试全绿。

**非目标**：
- 不处理 `scan()` 对 CRLF 的 MD012 误报（0.9.41 与 0.9.43 行为一致，历史既有，另案）；
- 不钉死依赖版本（修复与 pymarkdownlnt 版本解耦，避免未来升级反复动 pyproject）；
- 不改 wiki 发布流程与行尾契约（`fix_file` 的 `newline=""` LF-out 契约保持不变）。

## 二、根因（证据链）

失败清单（CI fail.txt，win32 py3.12.10，pymarkdownlnt 0.9.43）：

1. `test_zh_page_written_with_lint_fix` — MD012 空行未被修复，`published as-is`
2. `test_lint_does_not_affect_manifest_digest` — 同上
3. `test_lint_violations_logged_not_aborting` — YM001 警告缺失（fix 崩溃劫持整页）
4. `test_bulk_lint_runs_through_the_process_pool` — 同 1（池路径同崩）

证据链（每条均本地实测复现）：

- CI traceback：`plugin_scan_context.py:97 register_replace_tokens_request` 内
  `assert self.__replace_token_list is not None` 失败 → `BadPluginError (MD012)`；
  本地 0.9.41 同函数断言在 94 行 —— 行号漂移证明 CI 安装的是 0.9.42/0.9.43
  （worktree `pip install -e ".[dev]"` 实装 0.9.43，`pip index versions` 最新 0.9.43）。
- 0.9.43 `file_scan_helper.py:686-695 __process_file_fix_lines`：line-pass 的
  `starting_new_file(...)` 只传 `fix_token_map=None`，不传 `replace_tokens_list`
  → fix-context 的 replace-token 列表恒为 None；0.9.43 MD012 在该 pass 走到
  `register_replace_tokens_request`（rule_md_012.py:214）即断言崩溃。
- **触发条件是 CRLF 输入**（探针 v6 实测，0.9.43）：
  - `fix("# title\n\nbody\n")`（LF）→ OK
  - `fix("# title\r\n\r\nbody\r\n")`（CRLF）→ **BadPluginError**（en/zh 均崩）
  - CRLF 下 MD012 空行计数在 `\r\n` 处理路径上累积超过 maximum=1，进入 fix 注册路径。
- **wiki 全部页面 pass 输入是 CRLF**（探针 v5 实测 `FIX: text='# title\r\n\r\nbody\r\n'`）：
  Windows 上测试 fixture `write_text`（`newline=None` 默认翻译 `\n`→`\r\n`）与
  CI checkout 的 autocrlf 都产生 CRLF 磁盘文件，wiki `read_bytes().decode()` 原样带入。
- **nav 页不崩**（Home.md 等）：wiki `_nav_documents` 生成的文本是 LF-only —— 与
  CI 日志"页面全崩、nav 页只剩 MD022/MD032 残留警告"完全吻合。
- 0.9.41 基线（探针 v6b，主 worktree venv）：`fix(CRLF)` → 输出 **LF**
  （`'# title\n\nbody\n'`）—— 测试断言（LF）正依赖此行为；0.9.41 对 CRLF 无崩溃。

## 三、备选方案与否决理由

| 方案 | 内容 | 裁决 |
|---|---|---|
| A. 钉版本 `pymarkdownlnt>=0.9.41,<0.9.42` | pyproject 上限回 0.9.41 | **否决（备用）**：立即恢复 CI，但把修复绑死在旧版，0.9.44+ 修复发布后还要人为解锁；且"行尾行为依赖库版本"的隐患仍在 |
| B. 等上游修复 / 升级 0.9.44 | 不动代码 | **否决**：CI 现在红，无发布时间表可依赖 |
| C. 引擎入口归一化 CRLF→LF（选定） | `LintEngine.fix()` 把 `\r\n` 归一为 `\n` 再交 pymarkdown | **选定**：行尾契约（输出恒 LF）与 0.9.41 对 CRLF 输入的实际行为一致；0.9.41 个别 CRLF 路径缺陷（围栏代码块内被插入空行、MD009 尾随空格修复失效）随归一化一并消除，MD022 在 0.9.41 上从"CRLF 下误自动修"变为与 0.9.43 一致的"不自动修"——三处变化方向均为更正确/更跨版本一致（评审探针实证，MD012/MD034/MD047 新旧输出逐字节相同）；对 0.9.41/0.9.43/未来版本均稳定；改动单点、有回归用例钉住 |

## 四、实施步骤

### 步骤 1：引擎修复（独占文件 `tools/mdlint/lint.py`）

`LintEngine.fix()` 入口对 `text.replace("\r\n", "\n")` 归一化后再调
`self._api.fix_string(...)`；docstring 增补 CRLF 契约说明（英文注释，
misc-rules §四）。

- 输出：CRLF 输入不再触发 pymarkdown 0.9.42+ 的 MD012 fix 崩溃；
  产物行尾维持既有 LF 契约。
- 验收命令（worktree venv）：
  `.venv\Scripts\python.exe -m pytest tests/test_mdlint.py -q -n 1`

### 步骤 2：回归用例（独占文件 `tests/test_mdlint.py`）

新增 `test_fix_normalizes_crlf_input`：CRLF 输入（含 MD012 可修空行）→
fix 输出 LF 且空行收敛；0.9.43 未修时该用例红（BadPluginError），修复后绿，
0.9.41 下天然绿 —— 跨版本钉住。

- 验收命令：
  `.venv\Scripts\python.exe -m pytest tests/test_mdlint.py tests/test_pack_wiki_lint.py tests/test_mdlint_parallel.py tests/test_mdlint_plugins.py -q -n 1`

### 步骤 3：全量门禁（主代理亲跑）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
```

时序 flake 一律 `-n 1` 复核。清理探针文件（`probe_md012.py` / `probe_out.txt`）。

## 五、风险与回滚

- 归一化改变 fix 传参内容：行尾契约（输出恒 LF）与 0.9.41 一致（v6b 基线）；
  0.9.41 上 MD012/MD034/MD047 新旧输出逐字节相同，个别 CRLF 路径差异（代码块
  内容破坏消除、MD009 恢复修复、MD022 改为与 0.9.43 一致的不自动修）方向均为
  改善（评审探针实证）；0.9.43 环境从"崩溃"变为"正常修复"。
- 裸 `\r`（非 `\r\n`）行尾不在归一化面：0.9.41 对其行为未知且真实文档不含，
  保持最小干预；如未来需要另行立项。
- 回滚：revert 单笔提交即可（改动仅 2 文件）。

## 六、调用链（Mermaid）

```mermaid
flowchart LR
    A["wiki.run<br/>read_bytes().decode()"] -->|"CRLF text (Windows)"| B["_lint_texts / _lint_page_text"]
    B --> C["LintEngine.fix(text)"]
    C -->|"NEW: text.replace(CRLF, LF)"| D["PyMarkdownApi.fix_string"]
    D --> E["token-pass fix context (replace list OK)"]
    D --> F["line-pass fix context (replace list None)"]
    E --> G["MD012 register_replace OK"]
    F --> H["MD012 register -> assert crash (0.9.42+)"]
    style C fill:#c8e6c4
    style H fill:#f4cccc
```

## 七、执行记录（2026-12-16 回填）

- 步骤 1/2 完成：`tests/test_mdlint.py tests/test_pack_wiki_lint.py
  tests/test_mdlint_parallel.py tests/test_mdlint_plugins.py -q -n 1`
  实测 83 collected / exit 0（修复前同口径 4 failed，均在 test_pack_wiki_lint.py）；
  新增回归用例 `test_fix_normalizes_crlf_input` 随修复落地（负向红态由探针
  实证：0.9.43 裸 `fix_string` 对 CRLF 输入抛 BadPluginError，exit 1）。
- 步骤 3 全量门禁（主代理亲跑，均 exit 0）：pyright 0 errors / 0 warnings；
  `pytest tests/ -q -n auto` 全绿（4398 collected，xdist 重定向下 summary 不落盘，
  以退出码为权威）；`tests/test_architecture.py` 51 passed；`--cov=yate
  --cov-branch` 覆盖率 92.76%（≥75 达标）；`tools.smoke_test run --jobs 4`
  129/129 scenarios passed（98.56s）。
- 评审（code-review-expert，bypassPermissions，只读）：**APPROVE**，
  0 blocker / 0 major / 3 minor —— F1 文档兼容性断言收窄、F2 用例追加真实
  MD012 收敛断言、F3 本节回填；三条均已在评审迭代闭合（F1/F2 实测
  `tests/test_mdlint.py` 复跑 exit 0，pyright 单点 0 诊断）。
- 偏离记录（预先登记）：规划角色未走 plan-architect-designer 子代理
  （无人值守 + 该角色多次 spawn 失败先例），由主代理代笔本文档；
  评审角色照常派发 code-review-expert。
- 提交：`fix(mdlint): normalize CRLF input before the fix pass`（b1067403）、
  `docs(plan): record ci-win-wiki-lint fix plan`（731d4923）、评审 minor 闭合
  提交（见 git log）。

