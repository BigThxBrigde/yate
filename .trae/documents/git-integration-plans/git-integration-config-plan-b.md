# plan-b：yaterc 选项 `git_enable` / `git_poll_interval` — wave-1

- 所属波次：**wave-1**（与 plan-a 并行，文件互不重叠）
- 依赖：无
- 触发条款：`test_option_definitions_have_single_source`（守卫 #42，OPTION_SPECS 单一来源）；
  双语同步硬约束（doc-conventions.md §三）；裁决 3（overview.md §五）。

## 一、输入

- 调研事实：config.py:357-542 `OPTION_SPECS`（bool 行范本 `show_hidden`:462-472，
  int 行范本 `terminal_height`:429-439）；YateConfig 字段区 config.py:131-211；
  KNOWN_OPTIONS/SET_OPTION_SPECS 派生 config.py:547-564；yaterc_options.py 的
  `_extract_options` 已遍历 OPTION_SPECS（守卫 #42 实证），**无需改动 yaterc_options.py**。

## 二、独占文件清单

| 文件 | 动作 |
|---|---|
| `yate/config.py` | YateConfig 增 2 字段；OPTION_SPECS 增 2 行 |
| `yate/yaterc.example` | 追加 git 段注释示例 |
| `yate/docs/yaterc.en.md` / `yate/docs/yaterc.zh.md` | 选项表各加 2 行（双语同步） |
| `tests/test_git_config.py` | 新增 |

## 三、具体修改

1. `yate/config.py` YateConfig（:181 `wrap` 字段之后插入，保持注释风格）：

```python
    #: Master switch for the passive git integration (``git_enable = False``
    #: in yaterc).  On by default: outside a repository every poll degrades
    #: to "no state" silently, so non-git users pay nothing and see nothing.
    git_enable: bool = True
    #: Git status polling interval in seconds (``git_poll_interval = 3``).
    #: Bounded 1..300: the lower bound is the spawn-rate ceiling (issue
    #: IKZ3YP acceptance: never one subprocess per keystroke).
    git_poll_interval: int = 3
```

2. OPTION_SPECS（:506-516 `wrap` 行之后、`yate_trace` 行之前插入两行，
   行序即 rc 校验序与 `:set` 使用序，追加在末位 scalar 区不打乱既有语义）：

```python
    OptionSpec(
        name="git_enable",
        aliases=(),
        rc_visible=True,
        settable=True,
        kind="bool",
        domain=None,
        invalid_message="git_enable must be on|off (true/false/1/0/yes/no accepted)",
        invalid_message_fmt="git_enable must be True or False, got {value!r}",
        summary="git_enable=on|off",
    ),
    OptionSpec(
        name="git_poll_interval",
        aliases=(),
        rc_visible=True,
        settable=True,
        kind="int",
        domain=(1, 300),
        invalid_message="git_poll_interval must be an integer between 1 and 300",
        invalid_message_fmt="git_poll_interval must be an integer between 1 and "
        "300, got {value!r}",
        summary="git_poll_interval=3",
    ),
```

3. `yate/yaterc.example`：在 wrap 示例附近追加（与文件既有注释语言风格一致）：

```
# git_enable = True          # passive git status (status bar / gutter / tree colors)
# git_poll_interval = 3      # seconds between git status polls (1..300)
```

4. `yate/docs/yaterc.{en,zh}.md`：选项表各追加两行（英文名 + 类型 + 默认值 + 一句说明；
   中文文档说明用中文，字段名保持英文原样）。

## 四、测试用例（tests/test_git_config.py）

| 用例名 | 三要素 |
|---|---|
| `test_git_enable_defaults_true` | 前置：`YateConfig()`；断言 `git_enable is True`、`git_poll_interval == 3` |
| `test_option_specs_contain_git_rows` | 断言 OPTION_SPECS 名集合 ⊇ {"git_enable","git_poll_interval"}，且两行 rc_visible 与 settable 均 True |
| `test_git_poll_interval_native_rejects_out_of_range` | `spec.validate_native(0)` 与 `(301)` 均 `None`；`(1)`/`(300)` 原样返回 |
| `test_git_poll_interval_set_text_parses_int` | `spec.parse_set_text("5") == 5`；`parse_set_text("abc") is None` |
| `test_git_enable_set_text_accepts_bool_spellings` | `parse_set_text("on") is True`、`"off" is False`、`"maybe" is None` |
| `test_known_options_include_git_rows` | 断言 `"git_enable" in KNOWN_OPTIONS`、`"git_poll_interval" in KNOWN_OPTIONS` |
| `test_set_option_specs_expose_git_summaries` | 断言 SET_OPTION_SPECS 中两行 summary 非空（`:set` usage 可见） |

yaterc 文件端到端加载（`git_enable = False` 写入临时 rc → load）并入
`tests/test_yaterc_options.py` 既有夹具风格，追加一条
`test_yaterc_git_enable_false_loads`：前置 tmp rc 文件含 `git_enable = False`；act 走既有
loader 入口；断言 `config.git_enable is False`、`config.errors == []`。

## 五、验收命令

```powershell
.venv\Scripts\python.exe -m pyright yate/config.py tests/test_git_config.py
.venv\Scripts\python.exe -m pytest tests/test_git_config.py tests/test_option_specs.py tests/test_set_options.py tests/test_yaterc_options.py tests/test_config.py -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q   # 守卫 #42 必须仍绿（单一来源未破坏）
```

通过判定：全部退出码 0；守卫 #42 对 `config.py` 持表、`yaterc_options.py` 遍历表、
`commands.py::_make_set_completer` 走 `set_option_value_candidates` 的断言不受新增行影响。

## 六、风险与回滚

- 风险：`git_poll_interval` 的 `:set` 运行时改值不重启定时器——本期语义为**启动时快照**
  （与 `terminal_height` 同口径：set 后下次挂载生效）；在 yaterc 双语文档该行说明中标注
  "restart to apply"。
- 风险：yaterc.example 与文档表格式漂移——test_mdlint 仅扫 `yate/docs`，示例文件按既有
  注释风格手写即可。
- 回滚：revert 本提交（4 文件 + 1 测试），OPTION_SPECS 行数恢复，守卫 #42 无状态残留。

## 七、执行期偏差与主代理批准（2026-11-30，wave-1）

执行者实测发现计划盲点：新增两行 rc_visible+settable 规格**静态必然**触碰三处计划外
硬编码/注册面（基线实测：改动前相关 5 文件 227 passed，EXIT=0；改动后定向回归 3 条失败）：

1. `tests/test_option_specs.py::test_rc_visible_spec_names_are_yateconfig_fields`
   硬编码 `len(rc_names) == 14` → 实测 16；
2. 同文件 `test_option_specs_preserve_master_usage_and_error_order` 的
   SET_OPTION_SPECS 名序与 rc_visible 名序两个元组需按插入位（`wrap` 之后）补两行；
3. `tests/test_set_options.py::test_set_option_specs_cover_all_dispatched_options`
   要求 `SET_APPLY` 键集合覆盖全部 settable 选项 → `yate/commands.py` 必须注册
   `git_enable` / `git_poll_interval` 两个 apply 处理器（否则 `:set git_enable=on`
   命中 "no handler" 降级路径，与 settable=True 自相矛盾）。

**主代理裁定：方案 A**——扩授权本计划独占清单，追加
`yate/commands.py`（两个 `_apply_git_*` 处理器 + `SET_APPLY.update` 两键。
时序约束：`editor.git_flows` 属性到 plan-d（wave-3）才存在，wave-1 处理器**不得引用**，
否则 pyright strict 判 Editor 无此属性——
`git_enable`：写 `config.git_enable` + `editor.refresh_ui()` + ok 消息（仿
`_apply_which_key` 形态；关闭时各注入端点返回 None，重绘即清空；开启后一个轮询
周期内 chrome 补齐，消息文案注明）；`git_poll_interval`：写值 + "next mount"
提示，与 §六 启动快照口径一致。plan-d 如需即时 poll 触发，须把 `commands.py`
补登进其独占清单后再改）与 `tests/test_option_specs.py`（计数 14→16、两元组补名）。
`tests/test_set_options.py` 不改（注册后断言自然成立）。

同批批准的放置偏差：端到端用例 `test_yaterc_git_enable_false_loads` 由计划原文的
`tests/test_yaterc_options.py`（非独占清单）改放新增 `tests/test_git_config.py`，
三要素不变；`yaterc.example` 实测无 wrap 示例，git 段插在标量区末块
`which_key_auto` 之后并补 5 行英文引导注释（misc-rules §四），计划两行原文逐字保留。
