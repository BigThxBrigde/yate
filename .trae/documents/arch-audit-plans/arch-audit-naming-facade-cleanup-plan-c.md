# plan-c：m3 sync 撞名更名 + m4 私有别名公开化 + m5 theme 门面统一（wave-1）

- 发现来源：IL3XKW m3、m4、m5
- 波次：wave-1（与 plan-a ∥ plan-b 并行）
- 性质：命名/导入面清理，全部为 1:1 替换，零行为变化、零行数变化（豁免文件行数钉值不动）

## 一、目标与非目标

目标：
1. **m3**：`yate/editor_lsp/sync.py`（L0 线上 didChange 编排，160 行）更名 `document_sync.py`，消除与 `yate/flows/lsp_sync.py`（L3 UI 派发，154 行）的 "sync" 语义撞车；`flows/lsp_sync.py` **不动**（§五 命名守卫明文"同步适配器按动词命名如 `LspSync`"是其规范身份）；
2. **m4**：`_WelcomeRow`（`yate/editor_components/welcome.py:39`）去下划线改 `WelcomeRow`——它本就是 L2 包内跨模块共享类型（`view.py:38/169/815` 三处消费），私有名 + `__all__` 强列（welcome.py:22-25 注释自述"被迫"）是命名与事实矛盾；同步删除 `python-coding-style.md:59` 的登记例外；
3. **m5**：三处绕过主题门面直引深层模块的 import（`editor_components/terminal.py:47`、`editor_components/manual.py:60`、`editor_components/file_manager/model.py:23` 的 `from yate.editor_components.theme.themes import Theme`）统一改走 `yate.editor_components.theme` 门面（`theme/__init__.py:49` 已再导出 `Theme`，§三.5 门面豁免在案），并落一条防回归守卫。

非目标：
- 不改 `sync.py` / `welcome.py` / 三组件的任何逻辑；
- 不动 `tests/**` 中对 `theme.themes` 的直引（tests 不在拦截面，§六 R14 同款口径）；
- 不改 `editor_lsp/__init__.py`（实测未再导出 `sync`，包根轻量守卫 `test_editor_lsp_package_root_is_light` 不受影响）。

## 二、现状取证（实测导入面）

- `yate.editor_lsp.sync` 全部引用（`*.py` 检索）：
  - `yate/editor_lsp/manager.py:21`（docstring `:mod:` 引用）、`:60`（`from yate.editor_lsp.sync import OpenDocState, dispatch_change`）；
  - `tests/test_lsp_navigation.py:39`、`tests/test_lsp_hover.py:25`（`from yate.editor_lsp.sync import OpenDocState`）；
  - 历史计划文档若干（`.trae/documents/**`，按 `doc-conventions.md` §五"存量随下次修改迁移"，不改）；
  - `tests/test_architecture.py` 无 `editor_lsp/sync` 字面引用（实测 grep 命中仅 `flows/lsp_sync.py`，`:25/:229`——不属于本更名面）；
- `_WelcomeRow` 全部引用：`welcome.py:22,25,39,64,66,86,154`、`view.py:38,169,815`、`tests/test_welcome.py:20,26,115`、`.trae/rules/python-coding-style.md:59`（登记例外清单）；
- `theme.themes` 直引（yate/ 内）：仅 §一.3 所列三处 + `theme/files.py:21`（theme 包内部，合法保留）。

## 三、改动设计

### 3.1 m3 更名（文件移动 + 4 处导入面）

```powershell
git mv yate/editor_lsp/sync.py yate/editor_lsp/document_sync.py
```

1. `document_sync.py` 模块 docstring 首段补一句："Renamed from ``sync.py`` (audit IL3XKW m3): the name states the
   LSP ``textDocument`` wire domain and no longer collides with the L3 UI
   dispatcher :mod:`yate.flows.lsp_sync`."（行数 +≤2，非豁免文件无钉值义务）；
2. `manager.py:21` docstring 引用与 `:60` import 改为 `document_sync`——**两处均须原行数替换**（manager.py 是豁免钉值文件 1275 行）；
3. `tests/test_lsp_navigation.py:39`、`tests/test_lsp_hover.py:25` import 同步；
4. `editor_lsp/__init__.py` 包根 docstring 的模块清单不含 sync 行（实测 `:7-10` 只列 protocol/client/manager），无需改。

### 3.2 m4 公开别名

1. `welcome.py`：`:39` `_WelcomeRow = list[tuple[str, str | None, bool, bool]]` → `WelcomeRow = ...`；删 `:22-24` 三行"被迫登记"注释、`__all__`（`:25`）改 `["WelcomeData", "WelcomeRow", "render_welcome_row", "welcome_rows"]`（`__all__` 行 1:1）；`:64/66/86/154` 使用点 1:1 替换；别名上方 `#:` 注释保留并去掉"private"语气（若有）；
2. `view.py:38/169/815` 三处 1:1 替换（977 行钉值不动）；
3. `tests/test_welcome.py:20/26/115` 三处 1:1 替换；
4. `.trae/rules/python-coding-style.md:55-59` 登记例外清单删除末项 `_WelcomeRow`（`:59` 行并入前一行句号收尾，行数 -1 或 1:1 均可，规则文件无钉值）。

### 3.3 m5 门面统一

三文件 import 行 1:1 替换：

```python
from yate.editor_components.theme import Theme
```

（`terminal.py:47`、`manual.py:60`、`file_manager/model.py:23`；manual.py 776 / terminal.py 691 / model.py 412 均非钉值文件且行数不变。）

### 3.4 防回归守卫（新文件，避免与 plan-a 争 `tests/test_architecture.py`）

新增 `tests/test_editor_lsp_module_names.py`（pytest function 风格，无 fixture 依赖）：

| 用例 | 行为点 |
|---|---|
| `test_editor_lsp_sync_module_is_gone` | `not (YATE / "editor_lsp" / "sync.py").exists()`——防"复生死名"回潮（沿 `EXTENSION_FORMER_MODULES` 守卫模式） |
| `test_document_sync_module_owns_wire_orchestration` | `yate/editor_lsp/document_sync.py` 存在且 `from yate.editor_lsp.document_sync import OpenDocState, dispatch_change` 可解析（运行时 import） |
| `test_flows_lsp_sync_untouched` | `yate/flows/lsp_sync.py` 存在且其 `LspSync` 类可导入——证明更名只动 L0 侧 |

新增 `tests/test_theme_facade_imports.py`：

| 用例 | 行为点 |
|---|---|
| `test_editor_components_import_theme_via_facade_only` | AST 扫 `yate/editor_components/**/*.py`（排除 `theme/` 子包自身）：任何 `ImportFrom.module.startswith("yate.editor_components.theme.")` 即违规（现面为 0，改动后保持 0） |
| `test_facade_exports_theme_type` | 运行时 `from yate.editor_components.theme import Theme` 与 `from yate.editor_components.theme.themes import Theme` 是同一对象（门面再导出未漂移） |

## 四、触发的架构条款

- 无新增/删除依赖边（更名不改边方向）；`editor_components → theme 门面` 属 L2 包内横向既有边；
- 守卫落点：两条新守卫文件独立于 `tests/test_architecture.py`（§六 对照表在 plan-d 统一回填规则文本时补记引用）。

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -m pytest tests/test_editor_lsp_module_names.py tests/test_theme_facade_imports.py tests/test_welcome.py tests/test_lsp_hover.py tests/test_lsp_navigation.py -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -c "import pathlib; [print(p, len(pathlib.Path(p).read_text(encoding='utf-8').splitlines())) for p in ['yate/editor_lsp/manager.py','yate/editor_components/view.py']]"
```

判定：全退出码 0；末条输出必须仍为 `manager.py 1275`、`view.py 977`（钉值未被扰动；若任何一步导致行数变化，同批回填 `SIZE_EXEMPT_LINE_COUNTS` 与规则 §三.7 表两处）。

## 六、风险与回滚

- 风险 1：`sync` 更名漏改动态引用（`importlib` / 字符串模块名）——执行时 `grep -rn "editor_lsp[./]sync" yate/ tests/ tools/ pack/` 复核为空（`flows/lsp_sync` 除外）；
- 风险 2：`WelcomeRow` 与既有名冲突——`editor_components` 包内 grep `WelcomeRow`（不带下划线）现面为 0（实测），无冲突；
- 回滚：`git revert <plan-c commit>`（更名走 `git mv`，revert 自动还原路径）。
