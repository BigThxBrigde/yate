# plan-b：m1 OPTION_SPECS 表外逻辑收编（wave-1）

- 发现来源：IL3XKW m1
- 波次：wave-1（与 plan-a ∥ plan-c 并行）
- 性质：L0/L3 小步清理，行为保持为主，唯一用户可见变化是 `:set` 非法值警告文案统一（§六）

## 一、目标与非目标

目标（issue m1 四个残留点全部收编进单一事实表）：
1. filetype 别名双硬编码：`yate/config.py:475`（`aliases=("ft","language","lang")`）与 `yate/commands.py:230`（`_FILETYPE_KEYS = frozenset({"filetype","ft","language","lang"})`）——别名进 spec，删表外副本；
2. `large_file` 游离表外：`yate/config.py:659-661`（`KNOWN_OPTIONS = tuple(...) + ("large_file",)`）——收进 OPTION_SPECS；
3. `invalid_message` / `invalid_message_fmt` 双份同义文本（如 `yate/config.py:432-434`）——二选一，以 `invalid_message_fmt` 为唯一源；
4. `:set theme` 候选绕过 spec（`yate/commands.py:301` 硬分支 `key == "theme"`）——候选来源声明进表（provider 钩子）。

非目标：
- 不改任何选项的校验语义（合法域、解析规则、错误分类不变）；
- 不动 `:theme` / `:filetype` 命令自身的 completer（`_make_theme_completer` `yate/commands.py:278-282`、`_filetype_completer` `:285-288` 是命令面 completer，消费 provider 即可）；
- 不新增文件、不新增 Protocol（R2）。

## 二、现状取证（实测）

- `OptionSpec`（`yate/config.py:300-324`）：frozen dataclass，字段 `name/aliases/rc_visible/settable/kind/domain/invalid_message/invalid_message_fmt/summary/set_text_any/native_strip/invalid_message_fmt_empty`；`kind: Literal["enum","int","bool","text","any_text"]`；
- `_extract_options`（`yate/yaterc_options.py:472-495`）：遍历 `rc_visible` spec → `validate_native` → `setattr`；dict/list 类选项（`language_servers`/`screen_saver`/`file_preview`/`large_file`）由专用提取器处理，`large_file` 名称靠 `KNOWN_OPTIONS` 尾部手工 `+ ("large_file",)` 补登记；
- `SET_OPTION_SPECS`（`yate/config.py:666-676`）把 `spec.invalid_message` 复制进 `SetOption`；`commands.py:573` 在 `:set` 非法值时 `editor.message(spec.invalid_message, kind="warn")`；
- `set_option_value_candidates`（`yate/config.py:686-696`）只回静态 enum domain；动态候选在 `commands.py:299-305` 以字面分支补齐（`theme` → `editor.theme_names()`、`_FILETYPE_KEYS` → `("auto", *available_filetypes())`、`readonly` → 布尔拼写）；
- 测试断言面：`invalid_message` / `must be on|off` 类文案断言仅 7 处 / 2 文件（`tests/test_set_options.py` 5、`tests/test_option_specs.py` 2）；
- 既有守卫 `test_option_definitions_have_single_source`（`tests/test_architecture.py:2258-2284`）已钉住 domain 单源与 completer 走 `set_option_value_candidates`，本计划扩其断言面而非新建守卫编号。

## 三、改动设计

### 3.1 `yate/config.py`

1. `OptionSpec` 增两个带默认值字段（保持 frozen）：

```python
#: ``value_source`` names a dynamic candidate provider the command layer
#: resolves (``"theme"`` / ``"filetype"`` / ``"bool"``); ``""`` = static
#: ``domain`` only.  ``dedicated`` marks a dict/list option whose value
#: validation lives in a dedicated yaterc extractor -- the name still
#: lands in ``KNOWN_OPTIONS`` from the table (no manual tail).
value_source: str = ""
dedicated: bool = False
```

2. `filetype` spec（`:473-483`）加 `value_source="filetype"`；`theme` spec（`:414-424`）加 `value_source="theme"`；`readonly` spec 加 `value_source="bool"`；
3. 新增 `large_file` spec：`OptionSpec(name="large_file", aliases=(), rc_visible=True, settable=False, kind="text", domain=None, invalid_message_fmt="", summary="", dedicated=True)`（`kind` 复用 `"text"` 占位——`dedicated=True` 使通用循环跳过它，见 3.2；不扩 `kind` Literal 面以免 `validate_native` 出现死分支）；
4. `KNOWN_OPTIONS`（`:659-661`）改为纯派生：`tuple(spec.name for spec in OPTION_SPECS if spec.rc_visible)`，删除 `+ ("large_file",)` 手工尾巴与其注释中"only its name is listed here"表述（改为指向 `dedicated` 字段）；
5. **删 `invalid_message` 字段**（`OptionSpec` 与 18 处 spec 入参），新增只读派生属性：

```python
@property
def invalid_message(self) -> str:
    """The ``:set`` warning: the yaterc template minus its ``got`` tail."""
    return self.invalid_message_fmt.removesuffix(", got {value!r}")
```

`SetOption` 的 `invalid_message` 字段保留（它是 `:set` 面消费协议），`SET_OPTION_SPECS` 构造处（`:666-676`）改传 `invalid_message=spec.invalid_message`（属性派生值）。注意：`invalid_message_fmt=""` 的 spec（如新 large_file）派生为空串——`SET_OPTION_SPECS` 只收 `settable` spec，其均为非空 fmt，安全。

### 3.2 `yate/yaterc_options.py`

`_extract_options`（`:480-490`）循环体首行加卫语句：

```python
for spec in OPTION_SPECS:
    if not spec.rc_visible or spec.dedicated:
        continue
```

（`large_file` 的 rc 校验仍由 `_extract_large_file` `:429-469` 全权处理，行为零变化。）

### 3.3 `yate/commands.py`

1. 删除 `_FILETYPE_KEYS`（`:229-230`）；
2. 新增模块级查表辅助（放 `_make_set_completer` 之前）：

```python
def _set_value_source(key: str) -> str:
    """The dynamic candidate source declared for a ``:set`` spelling."""
    for spec in OPTION_SPECS:
        if key == spec.name or key in spec.aliases:
            return spec.value_source
    return ""
```

3. `_make_set_completer._complete`（`:294-305`）的静态候选优先逻辑不变；动态分支改为按 `_set_value_source(key)` 分派 `"theme" / "filetype" / "bool"`，删除 `key == "theme"`、`key in _FILETYPE_KEYS`、`key == "readonly"` 三个字面分支（`readonly` 原分支的 `("true","false")` 候选由 `"bool"` 源给出，保持现值）；
4. `import` 面：`from yate.config import OPTION_SPECS`（若未导入则补；commands.py→config.py 为 L3→L0 向下边，合规）。

### 3.4 触达豁免文件？

`config.py`（696 行，非豁免）、`commands.py`（889 行，**豁免在案**）：删 `_FILETYPE_KEYS` 2 行 + 分支改写净增约 +6 行 → 终值需复测。plan-b 执行时同步 `SIZE_EXEMPT_LINE_COUNTS["commands.py"]` 与规则 §三.7 表两处（本波在 plan-d 之前，两处同步义务仍生效）。

## 四、新增/修改测试

### 4.1 新增（`tests/test_option_specs.py`）

| 用例 | 前置/操作 | 断言 |
|---|---|---|
| `test_known_options_purely_derived_from_specs` | arrange：读 `yate/config.py` 源文本；act：无 | `"large_file"` in `KNOWN_OPTIONS`；源文本不含 `+ ("large_file",)`；`KNOWN_OPTIONS == tuple(s.name for s in OPTION_SPECS if s.rc_visible)` 运行时成立 |
| `test_filetype_alias_candidates_follow_spec_value_source` | arrange：`CommandRegistry` 经 editor fixture 注册 `:set`；act：completer 前缀 `"ft=py"`； | 返回含 `"python"`（registry 命中）且 `_FILETYPE_KEYS` 不再存在于 `commands.py` 源文本（AST 名字扫描） |
| `test_large_file_dedicated_spec_skips_generic_loop` | arrange：rc 文本 `large_file = { "threshold" = 6 }`；act：`load_config` | `config.large_file.threshold == 6` 且 `config.errors == []`（专用提取器行为保持） |
| `test_large_file_rejects_non_dict_via_dedicated_error` | arrange：rc `large_file = 5`；act：`load_config` | `config.errors` 含 `"large_file must be a dict, got 5"`（现文案原样，证明收表不改错误面） |
| `test_set_invalid_message_derived_from_fmt` | arrange：`next(s for s in OPTION_SPECS if s.name == "tab_width")`；act：读 `spec.invalid_message` | `== "tab_width must be an integer between 1 and 16"`（= fmt 去尾），且 `OptionSpec` 字段清单无独立 `invalid_message`（`dataclasses.fields` 断言） |

### 4.2 修改既有用例

- `tests/test_set_options.py` 5 处 `must be on|off ...` 断言 → 改为派生文案（bool 类 spec 的 fmt 去尾，如 `"show_hidden must be True or False"`）；
- `tests/test_option_specs.py` 2 处同步；
- `tests/test_architecture.py::test_option_definitions_have_single_source`（`:2258-2284`）追加断言：`commands.py` 源文本不含 `_FILETYPE_KEYS`；`config.py` 源文本不含 `invalid_message="`（入参形态消失）；`OPTION_SPECS` 循环卫语句含 `spec.dedicated`。

## 五、验收命令（仓库根，PowerShell）

```powershell
.venv\Scripts\python.exe -m pytest tests/test_option_specs.py tests/test_set_options.py tests/test_config.py tests/test_commands.py tests/test_yaterc.py -q
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
```

判定：全退出码 0；`commands.py` 行数复测并回填两处登记表（`.venv\Scripts\python.exe -c "import pathlib; print(len(pathlib.Path('yate/commands.py').read_text(encoding='utf-8').splitlines()))"`）。

## 六、用户可见变化（显式登记）

`:set <opt>=<bad>` 的警告文案由 `invalid_message` 统一为 `invalid_message_fmt` 去尾派生值。语义差异点仅两处：`theme`（"a non-empty name"→"a non-empty string"）、bool 类（"must be on|off (true/false/1/0/yes/no accepted)"→"must be True or False"）。裁决：接受——手册（`yate/resources/manual.*.md`）grep 无该警告文案引用（执行者须复核 `manual.{en,zh}.md` 与 `yate/docs/`），双语同步义务不触发。

## 七、风险与回滚

- 风险 1：`_set_value_source` 分派遗漏 `keymap` 等既有 enum 静态候选路径 → 静态优先分支保留原样，仅动态分支改道；
- 风险 2：`large_file` spec 误入通用循环导致 `setattr(config, "large_file", dict)` 覆盖 `LargeFileConfig` → `dedicated` 卫语句 + §4.1 两用例正反路径钉死；
- 回滚：`git revert <plan-b commit>`（config/yaterc_options/commands/tests 单提交）。
