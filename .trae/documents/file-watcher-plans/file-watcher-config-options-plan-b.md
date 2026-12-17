# file-watcher plan-b：config 单表登记 file_watch / file_watch_interval

所属波次：**wave-1**（与 plan-a 并行，文件互不重叠）。
issue：IL1YIP §三.6 / §五第 8 条。总纲见 `overview.md`。

## 输入

- 代码取证（当前行号，已逐条复核）：
  - [config.py](../../../yate/config.py) dataclass git 选项 183-190（`git_enable`
    186 / `git_poll_interval` 190）；OPTION_SPECS git 行 539-561；
    `KNOWN_OPTIONS` 派生 625-627；`SET_OPTION_SPECS` 派生 632-642；
    `set_option_value_candidates` 652-662；
  - [yaterc_options.py](../../../yate/yaterc_options.py) `_extract_options`
    472-490 遍历 OPTION_SPECS（表驱动，加载器零改动）；
  - 既有守卫：`test_option_specs.py::test_rc_visible_spec_names_are_yateconfig_fields`
    （rc-visible 名必须是 YateConfig 字段）、架构守卫 #42
    `test_option_definitions_have_single_source`；
  - 测试先例：[test_git_config.py](../../../tests/test_git_config.py) 全文件。

## 目标

1. `YateConfig` 新增 `file_watch: bool = True` 与 `file_watch_interval: int = 2`；
2. OPTION_SPECS 单表新增两行（rc_visible=True、settable=True，bool / int(1,300)）；
3. yaterc 加载、`:set` 命令、候选补全、usage 摘要全部由单表自动派生，零额外接线。

## 非目标

- 本计划不接线 SET_APPLY 与运行时武装（归 plan-d）；
- 不动既有选项行序（新行插在 git 行之后，rc 校验顺序与 `:set` usage 顺序对
  既有选项保持不变）。

## 备选方案与否决理由

- **默认值 `file_watch = False`**（保守 opt-in）：否决——issue 的痛点是零感知，
  默认关闭等于功能不存在；仓库先例（`git_enable` / `which_key` /
  `session_persist` / `support_mouse`）均为 additive 能力默认开启 + 显式 opt-out。
- **间隔上界 60**：否决——对齐 `git_poll_interval` 的 `(1, 300)` 单一心智模型，
  两个轮询选项同一 domain 形态；上界是防呆不是产品约束。
- **别名 `watch_files`**：否决——命名跟随 `git_enable`/`git_poll_interval`
  的「域前缀 + 属性」形（`file_watch` / `file_watch_interval`），与手册表序
  一致，检索性最好。

## 分步实施

### 步骤 1：dataclass 字段

- 输入：`yate/config.py`（662 行）。
- 改动文件清单：`yate/config.py`。
- 具体修改：在 `git_poll_interval` 字段（L190）之后插入：

```python
    #: Master switch for the external file-change watcher (``file_watch = False``
    #: in yaterc).  On by default: opened files are polled for on-disk changes;
    #: an unedited buffer auto-reloads, a buffer with unsaved edits gets a
    #: one-shot conflict notice naming ``:reload``.  The switch is an explicit
    #: opt-out (git_enable precedent).
    file_watch: bool = True
    #: File-watch poll interval in seconds (``file_watch_interval = 2``).
    #: Bounded 1..300 like git_poll_interval: the lower bound is the
    #: detection-latency ceiling, the upper bound keeps a pathological rc
    #: value from silently disabling the watcher.
    file_watch_interval: int = 2
```

### 步骤 2：OPTION_SPECS 两行

- 具体修改：在 `git_poll_interval` 行（L550-561）之后插入：

```python
    OptionSpec(
        name="file_watch",
        aliases=(),
        rc_visible=True,
        settable=True,
        kind="bool",
        domain=None,
        invalid_message="file_watch must be on|off (true/false/1/0/yes/no accepted)",
        invalid_message_fmt="file_watch must be True or False, got {value!r}",
        summary="file_watch=on|off",
    ),
    OptionSpec(
        name="file_watch_interval",
        aliases=(),
        rc_visible=True,
        settable=True,
        kind="int",
        domain=(1, 300),
        invalid_message="file_watch_interval must be an integer between 1 and 300",
        invalid_message_fmt="file_watch_interval must be an integer between 1 and "
        "300, got {value!r}",
        summary="file_watch_interval=2",
    ),
```

- 派生面自动生效（零改动）：`KNOWN_OPTIONS`（625-627）、`SET_OPTION_SPECS`
  （632-642）、`:set` usage 顺序（行序）、候选补全
  （`set_option_value_candidates` 652-662）、yaterc 校验顺序（`_extract_options`
  遍历行序）。
- 输出：`:set file_watch=on|off` / `:set file_watch_interval=<1-300>` 与
  yaterc 双侧生效；报错文案与既有 bool/int 行同款。

### 步骤 3：新增测试

- 改动文件清单：`tests/test_file_watch_config.py`（新增）。
- 结构镜像 `tests/test_git_config.py`（`_spec` 助手 + 逐行为用例 + 一条端到端
  yaterc 加载；端到端用例的加载 API 写法以 test_git_config.py 现行代码为准，
  执行时照抄其 fixture 形态）。

用例三要素：

1. `test_file_watch_defaults_enabled_with_two_second_interval`
   - 前置：无。操作：`YateConfig()`。
   - 断言：`config.file_watch is True`；`config.file_watch_interval == 2`。
2. `test_option_specs_contain_file_watch_rows`
   - 操作：扫描 `OPTION_SPECS`。
   - 断言：两行存在；`rc_visible is True`；`settable is True`。
3. `test_file_watch_interval_native_rejects_out_of_range`
   - 断言：`validate_native(0) is None`；`validate_native(301) is None`；
     `validate_native(1) == 1`；`validate_native(300) == 300`；
     `validate_native(True) is None`（bool 不是 int 选项合法值，
     config.py:329 同款语义）。
4. `test_file_watch_interval_set_text_parses_int`
   - 断言：`parse_set_text("5") == 5`；`parse_set_text("abc") is None`；
     `parse_set_text("0") is None`。
5. `test_file_watch_set_text_accepts_bool_spellings`
   - 断言：`"on"→True`、`"off"→False`、`"yes"→True`、`"0"→False`、
     `"maybe"→None`。
6. `test_known_options_include_file_watch_rows`
   - 断言：`"file_watch" in KNOWN_OPTIONS`；
     `"file_watch_interval" in KNOWN_OPTIONS`。
7. `test_set_option_specs_expose_file_watch_summaries`
   - 断言：`SET_OPTION_SPECS` 含两名且 summary 分别为
     `"file_watch=on|off"` / `"file_watch_interval=2"`。
8. `test_yaterc_loads_file_watch_options_end_to_end`
   - 前置：tmp rc 文件写 `file_watch = False` 与 `file_watch_interval = 5`。
   - 操作：经 yaterc 加载器装载。
   - 断言：config 两字段分别为 False / 5；`config.errors == []`。
   - 反向例并入本文件：非法值（`file_watch_interval = 0`）→ 字段保持默认 2 且
     `config.errors` 非空。

- 验证方案：
  - 命令：`.venv\Scripts\python.exe -m pytest tests/test_file_watch_config.py tests/test_config.py tests/test_option_specs.py tests/test_set_options.py -q`。
  - 通过判定：退出码 0（新用例 + 既有 config/option 回归）。
  - 类型门禁：`.venv\Scripts\python.exe -m pyright yate/config.py tests/test_file_watch_config.py` → 0 diagnostics。

## 风险清单与回滚路径

| 风险 | 缓解 | 回滚 |
|---|---|---|
| 行序插入点影响既有 rc 校验错误顺序 | 新行插在 git 行之后，其余行不动；守卫 #42 与 test_config 回归 | revert config.py 单文件 |
| `test_rc_visible_spec_names_are_yateconfig_fields` 因漏加 dataclass 字段判红 | 步骤 1 与步骤 2 同计划内先后落地 | — |

## 触碰的架构边界

- R4（`config.py` UI-free）：新增数据行/字段，零 import 变化；守卫 #8 自动回归。
- 选项单一来源（守卫 #42 `test_option_definitions_have_single_source`）：两行
  均只落在 OPTION_SPECS，无第二处定义。
