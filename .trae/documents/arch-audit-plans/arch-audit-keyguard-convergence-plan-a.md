# plan-a：M2 键位漂移守卫参数化收敛（wave-1）

- 发现来源：IL3XKW M2（[`../../reviews/2026-12-18-arch-audit-il3xkw.md`](../../reviews/2026-12-18-arch-audit-il3xkw.md)）
- 波次：wave-1（与 plan-b ∥ plan-c 并行，文件互不重叠）
- 性质：纯测试改动，零产品代码、零行为风险

## 一、目标与非目标

目标：
1. `tests/test_architecture.py` 中 7 条 `*_keys_are_shared_and_identical` 守卫（实测 `:1807` hover、`:1845` lsp_navigation、`:1922` quickfix、`:1980` macro、`:2035` soft_wrap、`:2074` jumplist、`:2171` toggle_comment）收敛为参数化 helper 的数据驱动调用，每条 ≤10 行；
2. 净减 ≥250 行（issue 预估 300+，按保留 7 条函数名与 docstring 的现实口径修正）；
3. helper 判别力经负向演练用例钉住（单侧字面量、缺共享常量、运行时漂移三类回归都必须判红）。

非目标：
- 不删除任何一条守卫的公开函数名（§六 用例对照表按名引用，函数名保留 = 对照表零改动）；
- 不改 `yate/keymaps/**`（键位本身零变化）。

## 二、取证基线（实测）

7 条守卫共享同一 AST 骨架：解析 `yate/keymaps/{vsc,vim}.py` → 找 `build_bindings` 函数节点 → 收集 `ast.Name` 集合断言共享常量 ∈ → 收集字符串常量集合断言禁字面量 ∉ → 运行时 `KeymapSet` 成员 `lookup()` 断言 action（部分含 `key_label` 断言、部分含 `keys.py` 模块级常量归属断言）。差异点穷举：

| 守卫 | required（按文件） | forbidden | runtime | labels | keys_owned |
|---|---|---|---|---|---|
| hover `:1807-1842` | 两文件同集合 `{HOVER_DOC_KEY}` | `{<f7>}` | (vsc, HOVER_DOC_KEY, show_hover_docs)(vim, 同) | — | — |
| lsp_navigation `:1845-1919` | 分文件：vsc `{GOTO_DEF_VSC_KEY, FIND_REFS_VSC_KEY, HOVER_POPUP_KEY}` / vim `{GOTO_DEF_KEY, FIND_REFS_KEY, HOVER_POPUP_KEY}` | `{gd, gr, <alt-g>, <alt-r>, <shift-k>}` | 各 3 条 + 双行共存 2×2 条（HOVER_DOC_KEY/HOVER_POPUP_KEY → show_hover_docs） | — | — |
| quickfix `:1922-1977` | 两文件同 `{QUICKFIX_*_KEY ×3}` | `{<alt-j>, <alt-k>, <alt-q>}` | 3 键 ×2 表 | — | — |
| macro `:1980-2032` | 两文件同 `{MACRO_*_KEY ×3}` | `{<f10>, <f11>, <f12>, <f7>}` | 3 键 ×2 表 | — | — |
| soft_wrap `:2035-2071` | 两文件同 `{SOFT_WRAP_KEY}` | `{<alt-z>, \x1bz}` | 1 键 ×2 表 | — | — |
| jumplist `:2074-2146` | 两文件同 `{JUMPLIST_BACK_KEY, JUMPLIST_FORWARD_KEY, MARKS_OVERLAY_KEY}` | `{<alt-left>, <alt-right>, <alt-m>, \x1b[1;3D, \x1b[1;3C, \x1bm}` | 3 键 ×2 表 | 3 键 ×2 表（`<alt-left>` 等） | 3 常量 |
| toggle_comment `:2171-2224` | 两文件同 `{TOGGLE_COMMENT_KEY, TOGGLE_KEYMAP_KEY}` | `{\x1f, <ctrl-/>, ctrl+shift+/, ctrl+shift+slash}` | comment 键走 `parse_key`、keymap 键走裸串（`parse_key` 对非 `<...>` 恒等，可统一） | — | 2 常量 |

lookup 口径核对：`Keymap.lookup(key: str)`（`yate/keymaps/base.py:201-203`）只收 raw；`parse_key`（`yate/keymaps/keys.py:137-141`）对不以 `<` 开头的 spec 原样返回——因此 helper 内统一 `lookup(parse_key(spec))` 与既有 7 条语义完全等价。

## 三、改动设计（独占文件：`tests/test_architecture.py`）

### 3.1 新增 helper（置于 `:1762` R15 守卫之后、原 hover 守卫之前）

```python
def _keymap_binding_literals(fn: ast.FunctionDef) -> tuple[set[str], set[str]]:
    """``(referenced names, string literals)`` inside one ``build_bindings``."""

def _assert_shared_key_bindings(
    *,
    required: dict[str, frozenset[str]],
    forbidden: frozenset[str],
    runtime: tuple[tuple[str, str, str], ...],
    labels: tuple[tuple[str, str, str], ...] = (),
    keys_owned: frozenset[str] = frozenset(),
) -> None:
    """Shared skeleton of the key-drift guards (audit IL3XKW M2).

    *required* maps ``"vsc.py"`` / ``"vim.py"`` to the ``keymaps/keys.py``
    constant names their ``build_bindings`` must reference; *forbidden*
    lists raw literals neither table may spell; *runtime* is
    ``(keymap, key spec, action)`` triples resolved through
    ``parse_key``; *labels* optionally pins ``key_label`` per triple;
    *keys_owned* asserts module-level ``AnnAssign`` constants in
    ``keys.py``.  A one-sided edit fails the AST leg; a table that binds
    the shared constant to a different action fails the runtime leg.
    """
```

实现要点：
- 文件定位复用模块级 `YATE / "keymaps" / name` 与既有 `ast.parse(...read_text(encoding="utf-8"))` 模式（与 `:1819-1835` 一致）；
- `build_bindings` 查找保持 `next(...)`（缺失即 `StopIteration` → 守卫红，语义同现状）；
- 运行时腿：`keymaps = {"vsc": VscKeymap(), "vim": VimKeymap()}` 一次性构造（7 条守卫原本各自构造；合并后单测内构造 1 次，避免重复 parse 键表）；
- 断言消息携带 `(file, constant)` / `(keymap, spec, action)` 元组，保持排错信息不降级。

### 3.2 七条守卫改写（每条 ≤10 行）

示例（hover）：

```python
def test_hover_key_is_shared_and_identical() -> None:
    """The hover key is named once (keymaps/keys.py) in both keymaps (AC2)."""
    from yate.keymaps.keys import HOVER_DOC_KEY

    _assert_shared_key_bindings(
        required={"vsc.py": frozenset({"HOVER_DOC_KEY"}),
                  "vim.py": frozenset({"HOVER_DOC_KEY"})},
        forbidden=frozenset({"<f7>"}),
        runtime=(("vsc", HOVER_DOC_KEY, "show_hover_docs"),
                 ("vim", HOVER_DOC_KEY, "show_hover_docs")),
    )
```

其余 6 条按 §二 差异表逐条数据化；lsp_navigation 的"双行共存"断言并入其 `runtime` 元组（4 条 extra）；jumplist 的 label 断言走 `labels` 参数；jumplist / toggle_comment 的 `keys.py` 归属断言走 `keys_owned` 参数。

### 3.3 模块头部 docstring 同步

`tests/test_architecture.py` 头部说明段（提及 7 条键位守卫结构处）补一句：键位漂移守卫共享 `_assert_shared_key_bindings` 骨架（M2 收敛），新增功能键位时**只加数据不再复制 AST 代码**。

## 四、新增测试（同文件）

`test_keyguard_helper_discriminates_one_sided_drift`（负向演练，替代历史上手工"临时回填违规"演练的自动化形态）：

- 前置：`tmp_path` 构造最小 `keymaps/{vsc,vim,keys}.py` 三文件桩（vsc 引用 `FOO_KEY` 且含字面量 `"<f9>"`；vim 不引用 `FOO_KEY`；keys.py 定义 `FOO_KEY: str = "<f9>"`），monkeypatch helper 的根路径常量（helper 内以模块级 `YATE` 定位——演练通过 `pytest.MonkeyPatch` 将 `YATE` 指向 tmp 桩目录，演练后自动还原）；
- 操作/断言：
  1. `_assert_shared_key_bindings(required=..., forbidden={"<f9>"}, ...)` 对桩源 → `pytest.raises(AssertionError)`（vim 缺常量 + vsc 含禁字面量，任一都必须判红）；
  2. 合规桩（两表都引常量、无字面量、lookup 命中期望 action）→ 不抛异常；
  3. 运行时腿漂移（桩键表绑到错误 action）→ `pytest.raises(AssertionError)`。
- 行为点：证明收敛后的骨架仍具单侧字面量、缺常量、运行时漂移三类判别力——helper 抽象不弱化执法面。

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

判定：三条命令退出码全 0；`test_architecture.py` 用例数仍为 51+1（新增演练用例）= 52 passed；`git diff --stat tests/test_architecture.py` 净变化 ≤ -250 行。

## 六、收敛前后断言对照表（执行者逐项勾选）

| 断言类别 | 收敛前位置 | 收敛后落点 |
|---|---|---|
| 7 条守卫函数名与 docstring | `:1807/:1845/:1922/:1980/:2035/:2074/:2171` | 同名保留，函数体 → helper 调用 |
| required/forbidden/runtime 数据 | 各守卫体内联 | §二 差异表逐条迁移，禁止删项 |
| jumplist labels | `:2142/:2146` | `labels=` 参数 |
| jumplist/toggle keys_owned | `:2125-2134/:2185-2194` | `keys_owned=` 参数 |
| lsp_navigation 双行共存 | `:1909-1919` | 并入 `runtime` 元组 |

## 七、风险与回滚

- 风险：helper 参数设计漏掉某条守卫的独有断言 → 判别力静默下降；缓解：§四 负向演练用例 + §六 对照表人工复核；
- 回滚：`git revert <plan-a commit>`（纯测试文件单提交）。
