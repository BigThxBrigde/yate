# File encoding and line ending support (issue IL678W) — 总纲

> 唯一规范来源。所有执行波次、独占文件清单、裁决与验收命令以本总纲及其子计划为准。
> 主代理在规划子代理 `planner` 失效（团队成员表为空、零落盘产物）后按 `subagent-workflow.md` §五.4 亲自代笔方案，如实记录。

## 一、目标与非目标

**目标**（逐条对应 IL678W §二/§三）：

1. BOM 识别与保留：UTF-8 / UTF-16 LE / UTF-16 BE BOM；缓冲无 U+FEFF；未编辑再保存逐字节一致；切换编码/另存按新编码约定写 BOM。
2. UTF-16 支持：带 BOM 的 UTF-16 LE/BE 解码与同字节序回写；`ChunkedTextFile` 的探测与分块解码同步支持，全量与分块结论一致。
3. GBK / GB18030 检测：UTF-8 与 BOM 之后引入确定性候选，英文 locale 下中文样本不乱码、`cp1252` 不抢判；不可编码字符保存报错且原文件字节与 mtime 不变。
4. 状态栏指示：右侧元信息段显示编码与 `CRLF` / `LF` / `MIXED`（兼容存量 `CR`），与 `:set` 实时联动。
5. `:set fileformat` / `:set fileencoding`：运行期切换当前文档换行符与编码，即时反映状态栏并决定下一次保存格式；合法值与报错文案统一登记 `OPTION_SPECS`，补全/校验从单表派生。

**非目标**（IL678W §四/§五）：无 BOM UTF-16；乱码重解/置信度 UI；自动归一 `MIXED`；第三方 chardet 类依赖；改 yaterc 加载与信任门控、`:set` 分派框架、大文件分块架构；改文本模型/撤销栈/搜索高亮。

## 二、代码取证结论（文件:行号，均为实测）

| 位置 | 现状与约束 |
|---|---|
| `yate/editor_core/document.py:158-177` | `_decode` 顺序：UTF-8 BOM → `utf-8` → `locale.getpreferredencoding(False)` → `cp1252` → `utf-8(errors="replace")` |
| `yate/editor_core/document.py:180-195` | `_dominant_eol` 统计 CRLF / 单 LF / 单 CR，平局偏 CRLF；无换行计 LF |
| `yate/editor_core/document.py:103-119` | `open()` 记录 `doc.eol` 后将 `\r\n`/`\r` 归一为 `\n` |
| `yate/editor_core/document.py:343-438` | `save()` 先 `text.encode(self.encoding)` 再 `mkstemp` + `os.replace` 原子写；编码错误发生在写盘前，原文件字节与 mtime 不变 |
| `yate/editor_core/chunked.py:52-75` | `_decode_probe` 镜像 `_decode` 顺序，返回 `(encoding, bom_offset)`；当前 UTF-8 BOM offset=3 |
| `yate/editor_core/chunked.py:254-267` | `_read_raw_chunk` 按 `b"\n"` 对齐行边界；UTF-16 下 `b"\n"` 后仍有 1 字节，直接复用会错位 |
| `yate/editor_core/chunked.py:274-277` | `_decode_bytes` 用 `errors="replace"` 逐块解码；`utf-8-sig` 特判为 `utf-8` |
| `yate/editor_components/statusbar.py:176` | `meta_plain = f"{buf.line_count} lines · {doc.filetype} · {doc.encoding}"`；无换行形态 |
| `yate/editor_components/statusbar.py:202-221` | 渲染指纹元组（R13 组件自持，缓存命中即跳过重建），须加入换行指标 |
| `yate/config.py:402-661` | `OPTION_SPECS` 单表；行序决定 `:set` usage 与 yaterc 报错顺序；`OptionSpec.parse_set_text` 的 `enum` 走 `domain` 精确成员检查 |
| `yate/config.py:674-704` | `SET_OPTION_SPECS` / `set_option_names()` / `set_option_value_candidates()` 全部派生自单表 |
| `yate/commands.py:45-56,209-228` | `SET_OPTION_INDEX` 与 `SET_APPLY`（规范名 → 应用函数）是唯一 side-effect 层 |
| `yate/commands.py:298-321` | `_make_set_completer` 静态候选来自 `set_option_value_candidates`（enum domain），无需新增字面量 |
| `yate/commands.py:563-594` | `_set` 解析失败显示 `spec.invalid_message`，不改状态 |
| `yate/editor.py:809-839` | `set_filetype` 示范了文档级 setter + `self.refresh_ui()` 联动状态栏 |
| `yate/editor.py:529,578` | `refresh_ui()` 调 `self.status_bar.refresh_status()` |
| `tests/test_option_specs.py:135-151` | 钉死 `SET_OPTION_SPECS` 与 rc_visible 精确元组；追加两选项后需在此扩展期望并保留既有相对顺序断言 |
| `tests/test_editor_core.py:1498-1511` | `bytes([0x81, 0x8D])`（2 字节，可被 GBK 合法解码为「亶」）必须仍降级为 `utf-8` 替换；构成 GBK 候选的最小证据门槛依据 |
| `tests/test_app_panes.py:896-931` | `cp1252` 样本 `b"caf\xe9"` 必须仍判 `cp1252`（GBK/GB18030 均无法解码该字节串） |
| `tests/test_architecture.py:2508-2538` | 守卫 `test_option_definitions_have_single_source`：禁止在 `_make_set_completer` 写死枚举、禁止在 config.py 写死 `invalid_message="` |
| `tools/changelog/` | `CHANGELOG.md` / `CHANGELOG.zh.md` / `yate/resources/changelog.{en,zh}.md` 由 `python -m tools.changelog generate` 生成，文件头声明勿手改；`python -m tools.changelog check` 为门禁 |

## 三、核心裁决与备选否决

### 3.1 编码候选顺序（确定性，固定并配单测钉住）

新建 L0 模块 `yate/editor_core/encoding.py` 作为 `Document._decode` 与 `chunked._decode_probe` 的唯一探测来源：

1. **BOM 优先**：`b"\xef\xbb\xbf"` → `utf-8-sig`（offset 3）；`b"\xff\xfe"` → `utf-16-le`（offset 2）；`b"\xfe\xff"` → `utf-16-be`（offset 2）。BOM 解码失败时**不**回退到其他编码，以免把损坏的 UTF-16 当中文；交回候选顺序按普通字节处理（UTF-8 BOM 保留既有「失败则落入 legacy 顺序」行为，见 `document.py:159-169`）。
2. `utf-8`（严格）。
3. `gbk`（严格，且须满足最小 CJK 多字节证据门槛：`>= 4` 个来自多字节序列的字节，即至少 2 个双字节字符）。
4. `gb18030`（严格，同样最小证据门槛；覆盖 GBK 之外的 4 字节序列）。
5. `locale.getpreferredencoding(False)`（去重、跳过空串、捕获 `LookupError`）。
6. `cp1252`。
7. 全部失败 → `utf-8` + `errors="replace"`。

**门槛理由**：`bytes([0x81, 0x8D])` 是 GBK 合法双字节汉字「亶」，但既有测试 `test_open_falls_back_when_the_bytes_are_undecodable` 要求该 2 字节不可解码样本降级为 `utf-8` 替换；门槛设为「≥4 个多字节字节」既保留该既有测试不放松，也能识别最短的中文样本「中文」（GBK 4 字节）。这是确定性证据阈值，不是概率性字符集猜测。`b"caf\xe9"` 在 GBK/GB18030 下均因不完整多字节序列失败，故 `cp1252` 行为零回归。

**否决方案**：
- 仅用 `gb18030` 代替 `gbk`：GBK 文件会被标为 `gb18030`，状态栏与 `test_app_panes` 风格的编码断言失去精度；否决。
- 把 `gb18030` 放在 `utf-8` 之前：ASCII 兼容但 UTF-8 中文会先被 GB18030 解成乱码；否决。
- 按中文字符频率/置信度打分：违反「仅做确定性判定、不引入概率性猜测」；否决。

### 3.2 UTF-16 编码名与 BOM 约定

- 规范编码名：`utf-16-le` / `utf-16-be`（与 issue 状态栏示例 `utf-16-le` 一致）。Python 的 `utf-16-le`/`utf-16-be` 编解码器本身不读写 BOM，故由 L0 层显式管理：
  - 解码：`bom = raw[:2]` 后 `raw[2:].decode("utf-16-le"|"utf-16-be")`。
  - 编码：`bom + text.encode("utf-16-le"|"utf-16-be")`。
  - `utf-8-sig` BOM 由标准库自动读写；`utf-8`/`gbk`/`gb18030` 无 BOM。
- `encoding.bom_for(encoding)` 返回 `b"\xef\xbb\xbf"` / `b"\xff\xfe"` / `b"\xfe\xff"` / `b""`，供 chunked 偏移与 `Document.save` 共用。
- **否决**直接把 `utf-16` 作为规范名：其字节序跟随平台 native endian，无法保证 BE 文件按同字节序回写；否决。

### 3.3 换行指标与 EOL 切换

- `encoding.analyze_eol(text) -> tuple[str, bool]` 返回 `(dominant_eol, mixed)`；dominant 沿用 `_dominant_eol` 的平局规则（CRLF > LF > CR，无换行计 LF）；`mixed` 当三种换行计数中至少两种 > 0 时为 `True`。
- `Document` 新增 `eol_mixed: bool = False`；`open()`/`open_chunked()`/`promote_to_full()`/`reload()` 同步记录；`Document._dominant_eol` 保留为薄包装（兼容内部调用）。
- 状态栏 `eol_label(doc)`: `MIXED` 若 `doc.eol_mixed`；否则 `\r\n`→`CRLF`、`\n`→`LF`、`\r`→`CR`（兼容既有 CR-only 文件）。
- `:set fileformat` 作用域：**当前文档级**（与 `filetype` 一致），不做新建文件全局默认；无短别名（避免与现有键位/命令冲突），单选理由：保证既有会话零变化、不引入跨文档隐式状态。切换时设 `doc.eol = "\r\n"|"\n"` 并清 `doc.eol_mixed = False`，再 `editor.refresh_ui()`。

### 3.4 `:set fileencoding` 合法值与切换

- `OPTION_SPECS` 末尾追加两条 `rc_visible=False, settable=True, kind="enum"`：
  - `fileformat`: `domain=("CRLF", "LF")`，`summary="fileformat=CRLF|LF"`，`invalid_message_fmt="fileformat must be one of ('CRLF', 'LF'), got {value!r}"`。
  - `fileencoding`: `domain=("utf-8", "utf-8-sig", "utf-16-le", "utf-16-be", "gbk", "gb18030")`，`summary="fileencoding=utf-8|utf-8-sig|utf-16-le|utf-16-be|gbk|gb18030"`，`invalid_message_fmt` 列出同域。
- 追加在 `OPTION_SPECS` **末尾**：rc_visible 子序列完全不变（yaterc 报错顺序零变化）；`SET_OPTION_SPECS` 既有 18 项相对顺序不变，仅末尾追加 2 项。同步扩展 `tests/test_option_specs.py:135` 的期望元组并保留「既有子序列顺序」断言；该用例不是放宽，而是登记新选项。
- `:set fileencoding` 作用域：**当前文档级**，无短别名；切换时设 `doc.encoding = <canonical>`，再 `editor.refresh_ui()`。写盘时若存在不可编码字符，`Document.save()` 的 `text.encode()` 仍先于 `mkstemp` 抛 `UnicodeEncodeError`，原文件字节与 mtime 不变；上层命令/保存流程既有错误处理负责告警（L3 不新增异常吞没）。
- 补全：两条 enum 的 `domain` 由 `set_option_value_candidates()` 自动派生，`_make_set_completer` 零改动，满足 `test_option_definitions_have_single_source`。

### 3.5 ChunkedTextFile 对齐策略

- `_decode_probe` 改调 `encoding.decode_probe(raw)`，返回 `(encoding, bom_offset)`（`utf-16-le`/`utf-16-be` 为 2）。
- `_decode_bytes` 用 `encoding.bom_for(self.encoding)` 判空 BOM，再 `data.decode(codec, errors="replace")`；探测到的编码不再特判 `utf-8-sig`。
- `_read_raw_chunk` 对 UTF-16 采用 **2 字节对齐 + 换行码元对齐**：`start` 从 `bom_offset=2` 起始终为偶数；每次读偶数长度字节；若未到文件尾且未以 `b"\n\x00"`（LE）/ `b"\x00\n"`（BE）结尾，则按 2 字节步进继续读至该换行码元（含）为止。保证 chunk 边界落在字符与行边界上，`_split_rows` 与 `_decode_bytes` 不错位。
- `Document.open_chunked` 的 EOL 探针调用同一 `encoding.decode_probe`/`analyze_eol`，与 `ChunkedTextFile` 一致。

## 四、执行波次表（wave 内文件互不重叠；wave 间串行验收）

| Wave | 子计划 | 独占文件 | 依赖 | 验收命令（在 worktree 根运行） |
|---|---|---|---|---|
| 1 | `file-encoding-eol-core-plan-a.md` | `yate/editor_core/encoding.py`(新), `yate/editor_core/document.py`, `tests/test_encoding_detection.py`(新), `tests/test_editor_core.py` | — | `.venv\Scripts\python.exe -m pytest tests/test_encoding_detection.py tests/test_editor_core.py tests/test_document_chunked.py tests/test_document_fingerprint.py -q -n auto` |
| 2 | `file-encoding-eol-chunked-plan-b.md` | `yate/editor_core/chunked.py`, `tests/test_chunked.py`, `tests/test_document_chunked.py` | wave-1 | `.venv\Scripts\python.exe -m pytest tests/test_chunked.py tests/test_document_chunked.py -q -n auto` |
| 2 | `file-encoding-eol-statusbar-plan-c.md` | `yate/editor_components/statusbar.py`, `tests/test_statusbar_encoding.py`(新), `tests/test_git_statusbar.py`, `tests/test_macro_statusbar.py` | wave-1 | `.venv\Scripts\python.exe -m pytest tests/test_statusbar_encoding.py tests/test_git_statusbar.py tests/test_macro_statusbar.py -q -n auto` |
| 3 | `file-encoding-eol-options-plan-d.md` | `yate/config.py`, `yate/commands.py`, `yate/editor.py`, `tests/test_option_specs.py`, `tests/test_set_options.py`, `tests/test_cmdline_completions.py`, `tests/test_set_encoding_options.py`(新) | wave-1,2 | `.venv\Scripts\python.exe -m pytest tests/test_option_specs.py tests/test_set_options.py tests/test_cmdline_completions.py tests/test_set_encoding_options.py tests/test_architecture.py -q -n auto` |
| 4 | `file-encoding-eol-docs-plan-e.md` | `yate/resources/manual.en.md`, `yate/resources/manual.zh.md`, 本计划文档回填 | wave-1..3 | `.venv\Scripts\python.exe -m tools.changelog check`；全量门禁见 §六 |

```mermaid
flowchart LR
    A["wave-1: encoding.py + document.py<br/>探测/保存/EOL 指标"] --> B["wave-2: chunked.py<br/>UTF-16/GBK 分块对齐"]
    A --> C["wave-2: statusbar.py<br/>CRLF/LF/MIXED 指示"]
    B --> D["wave-3: config/commands/editor<br/>:set fileformat/fileencoding"]
    C --> D
    D --> E["wave-4: 双语手册 + 门禁回填"]
```

## 五、风险清单与回滚路径

| 风险 | 缓解 | 回滚 |
|---|---|---|
| GBK 候选误判既有拉丁-1/cp1252 双高字节样本 | 严格解码 + ≥4 多字节字节门槛；保留 `test_app_panes.py` cp1252 用例与 `test_editor_core.py` 2 字节降级用例 | 调整门槛或候选顺序后重跑 L0 回归 |
| UTF-16 chunk 边界错位导致乱码 | 2 字节对齐 + 换行码元对齐；全量 vs 分块一致性用例 | 回退 `_read_raw_chunk` 的新分支，保留探测 |
| `OPTION_SPECS` 行序破坏 usage/yaterc 顺序守卫 | 末尾追加、`rc_visible=False`；扩展 `test_option_specs.py` 时显式断言既有相对顺序不变 | 撤销两条 spec 及对应测试扩展 |
| 状态栏宽度预算被新指标挤爆 | 指标仅 3–5 字符（`CRLF`/`LF`/`MIXED`），纳入 `right_len` 与 fingerprint 统一计算 | 撤销 `meta_plain` 与 fingerprint 两处更改 |
| 切换编码后不可编码字符保存失败 | 沿用 `save()` 编码先于写盘的顺序；补 mtime + 字节不变用例 | 无需特殊回滚（原子写已保证） |

## 六、最终验收门禁（主代理亲自跑，退出码全 0）

```powershell
.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/
.venv\Scripts\python.exe -m pytest tests/ -q -n auto
.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q
.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto
.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4
.venv\Scripts\python.exe -m tools.changelog check
```

并行下出现时序 flake 一律 `-n 1` 复核并按 `python-coding-style.md` §4.7 修用例，不得记为「偶发、重跑即过」。

## 七、执行记录（闭环实测）

**最小波次提交**（每小步单独提交，一笔一语义单元）：

| 提交 | 内容 |
|---|---|
| `16a2ccb5` | docs(plan): 总纲 + 5 子计划落盘 |
| `120ceca1` | wave-1: `encoding.py` + `document.py` 探测/保存/EOL 指标与用例 |
| `292d164e` | wave-2: `chunked.py` UTF-16/GBK 对齐与用例 |
| `cddda671` | wave-2: `statusbar.py` 编码与换行指标与用例 |
| `c76453c2` | wave-3: `OPTION_SPECS` + `:set` 接线 + 用例 |
| `4bec6703` | wave-4: `manual.{en,zh}.md` 同步 |
| `ac0054fd` | test(complete): 更新既有 `set file` 补全期望（新增两选项登记） |
| `320ca351` / `ffca06a9` | 评审迭代: 补 UTF-16 长行回归用例并校正末尾空行期望 |
| `6e41bdf6` | 评审迭代 [MAJOR]: 长行分块线性化（单字节 `readline` + UTF-16 对齐块 `rfind`） |
| `4e92afb9` / `bd02de57` | 评审迭代 [MINOR]: `line_endings` 单次扫描；删 `_dominant_eol` 死代码 |
| `58f57966` / `c39bf0b5` / `79fb94bd` / `edf1a4b5` | 评审迭代 [MINOR]: 4 组覆盖缺口补齐 |
| `05176560` | docs(review): 归档评审记录 |

**评审与迭代**：`code-review-expert` 按 `multi-dim-review` 13 维只读评审，初评 REQUEST_CHANGES（0 BLOCKER / 1 MAJOR / 4 MINOR）；全部发现当轮闭环，逐条证据与自我批判登记见 [2026-12-26-file-encoding-eol.md](../../reviews/2026-12-26-file-encoding-eol.md)。

**最终门禁（主代理亲自跑，退出码全 0）**：

| 命令 | 实测结果 | 退出码 |
|---|---|---|
| `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` | 0 errors, 0 warnings, 0 informations | 0 |
| `.venv\Scripts\python.exe -m pytest tests/ -n auto` | 4589 passed, 10 skipped | 0 |
| `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` | 64/64 | 0 |
| `.venv\Scripts\python.exe -m pytest tests/ --cov=yate --cov-branch -n auto` | 92.86%（≥75） | 0 |
| `.venv\Scripts\python.exe -m tools.smoke_test run --jobs 4` | 129/129 scenarios, 1579/1579 checks (100%) | 0 |
| `.venv\Scripts\python.exe -m tools.changelog check` | released sections up to date | 0 |

**偏离与裁决记录**：

1. 规划子代理 `planner` 失效（成员表为空、零落盘产物），主代理按 `subagent-workflow.md` §五.4 亲自代笔方案（总纲开头已记）。
2. 新增两条 `:set` enum 选项后，`tests/test_option_specs.py` 与 `tests/test_app_find.py` 的精确期望元组按新选项扩展；既有选项相对顺序与 `rc_visible` 子序列断言均保留，非放宽。
3. 评审 MAJOR 对 `_read_raw_chunk` 的复杂度修复超出子计划 B §4 的逐码元读法，但保持 2 字节对齐与 LF 码元对齐语义不变；1 MiB 无换行 UTF-16 实测由 8.836 s 降至 0.0035 s。
4. UTF-16 长行回归用例首笔提交漏计末尾空行而先红，随即以 `ffca06a9` 校正断言转绿（属用例期望错误，非产品缺陷）。
5. `CHANGELOG.md` / `CHANGELOG.zh.md` / `yate/resources/changelog.{en,zh}.md` 由 `python -m tools.changelog generate` 生成、文件头声明勿手改；以 `python -m tools.changelog check` 退出码 0 作为同步验收，提交信息按 `git-commit-message.md` 书写供发布流程生成条目。
