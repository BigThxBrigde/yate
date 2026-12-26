# Sub-plan A: L0 统一编码探测与 Document 持久化（wave-1）

> 唯一规范来源：../overview.md。本子计划独占文件清单以外的文件一律不碰。

## 输入与依赖

- 输入：issue IL678W §二.1/2/3、总纲 §三.1/3.2/3.3。
- 依赖：无。本波产物是 wave-2/3 的 API 基础。

## 独占文件清单

- `yate/editor_core/encoding.py`（新增，L0，仅 stdlib）
- `yate/editor_core/document.py`
- `tests/test_encoding_detection.py`（新增）
- `tests/test_editor_core.py`（仅追加新用例，不修改既有断言）

## 具体修改（定位到行号）

### 1. 新增 `yate/editor_core/encoding.py`

模块 docstring 用英文；`from __future__ import annotations` 在 docstring 后；无 `Any` / `TYPE_CHECKING` / `Protocol`；注释与 docstring 全英文（misc-rules §四）。

公开 API（全部带类型注解与 docstring）：

```python
#: Ordered BOM table: bytes -> canonical codec.
BOMS: tuple[tuple[bytes, str], ...] = (
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe", "utf-16-le"),
    (b"\xfe\xff", "utf-16-be"),
)

#: Fixed deterministic non-BOM candidate order (see overview section 3.1).
CANDIDATE_CODECS: tuple[str, ...] = ("utf-8", "gbk", "gb18030")

#: Minimum number of bytes belonging to multibyte sequences for a
#: GBK/GB18030 candidate to be accepted.
MIN_CJK_MULTIBYTE_BYTES: int = 4

def bom_for(encoding: str) -> bytes: ...
def decode_bytes(raw: bytes) -> tuple[str, str]: ...
def decode_probe(raw: bytes) -> tuple[str, int]: ...
def encode_text(text: str, encoding: str) -> bytes: ...
def analyze_eol(text: str) -> tuple[str, bool]: ...
```

行为约定：

- `decode_bytes(raw)`：
  1. 遍历 `BOMS`：`raw.startswith(bom)` 时尝试 `raw[len(bom):].decode(codec)`（注意 `utf-8-sig` 用 `raw.decode("utf-8-sig")` 即可，其余用去 BOM 后的字节 + `codec`）；成功返回 `(text, codec)`。UTF-8 BOM 失败时**仅**该分支落入后续候选（保持 `document.py:159-169` 既有行为）；UTF-16 BOM 失败也落入后续候选。
  2. 依次试 `CANDIDATE_CODECS`：`gbk` / `gb18030` 只有在 `_multibyte_bytes(raw, codec) >= MIN_CJK_MULTIBYTE_BYTES` 时才接受；`_multibyte_bytes` 通过逐字节推进解码器统计非 ASCII 序列消耗的字节数（可用 `codecs.getincrementaldecoder(codec)()` 逐字节喂入，统计返回值长度 > 1 或单字节非 ASCII 的字节数；实现须可解释且 O(n)）。
  3. 依次试 `locale.getpreferredencoding(False)` 与 `"cp1252"`（去重、跳过空串、捕获 `UnicodeDecodeError` / `LookupError`）。
  4. 全部失败返回 `(raw.decode("utf-8", errors="replace"), "utf-8")`。
- `decode_probe(raw)`：与 `decode_bytes` 同顺序，但只做合法性探测，返回 `(encoding, bom_offset)`；`bom_for(encoding)` 决定 offset（3 / 2 / 0）；全失败返回 `("utf-8", 0)`。
- `bom_for(encoding)`：`utf-8-sig`→`b"\xef\xbb\xbf"`、`utf-16-le`→`b"\xff\xfe"`、`utf-16-be`→`b"\xfe\xff"`、其余→`b""`。
- `encode_text(text, encoding)`：`bom_for(encoding) + text.encode(codec)`，其中 `codec = "utf-8" if encoding == "utf-8-sig" else encoding`；不可编码时直接抛 `UnicodeEncodeError`（由调用方处理，不做替换）。
- `analyze_eol(text)`：沿用 `document.py:180-195` 计数与平局规则，返回 `(dominant_eol, mixed)`；`mixed = sum(1 for c in (crlf, lf, cr) if c > 0) >= 2`。

### 2. `yate/editor_core/document.py`

- 新增 `from yate.editor_core.encoding import analyze_eol, decode_bytes, encode_text`（导入排序按字母序，绝对导入）。
- `__init__`（:77 附近）新增 `self.eol_mixed: bool = False`，注释说明「打开时是否混用多种换行；`:set fileformat` 切换后清零」。
- `open()`（:108-119）：`text, encoding = cls._decode(raw)` → `eol, mixed = cls._analyze_eol(text)` → `doc.eol = eol; doc.eol_mixed = mixed`。
- `open_chunked()`（:149-155）：`text, _ = cls._decode(probe)` → `eol, mixed = cls._analyze_eol(text)` → `doc.eol = eol; doc.eol_mixed = mixed`。
- `_decode()`（:157-177）：改为薄委托 `return decode_bytes(raw)`。
- `_dominant_eol()`（:179-195）：改为薄委托 `return analyze_eol(text)[0]`（保留内部/潜在调用兼容）。新增 `_analyze_eol()` 委托返回二元组。
- `promote_to_full()`（:295-297）与 `reload()`（:337-339）：同步 `self.eol_mixed = full.eol_mixed`。
- `save()`（:394-400）：`data = encode_text(text, self.encoding)` 替换 `text.encode(self.encoding)`；`UnicodeEncodeError` 在 `mkstemp` 之前抛出，原子写契约与 mtime 不变自然成立。docstring 补一句「BOM 由编码规范化层按目标编码写入」。

## 详细测试用例（新建 `tests/test_encoding_detection.py`）

命名规范 `test_<behavior>_<condition>_<expected>`，三要素齐全：

1. `test_decode_bytes_round_trips_utf8_without_bom`：arrange `"hello 中文\n".encode("utf-8")`；act `decode_bytes` + `encode_text`；assert 文本等于原文、编码 `"utf-8"`、往返字节逐字节一致。
2. `test_decode_bytes_round_trips_utf8_with_bom`：arrange `b"\xef\xbb\xbf" + "中文\n".encode("utf-8")`；assert 文本无 U+FEFF、编码 `"utf-8-sig"`、往返字节一致。
3. `test_decode_bytes_round_trips_utf16_le_bom`：arrange `b"\xff\xfe" + "中文\r\n".encode("utf-16-le")`；assert 文本 `"中文\r\n"`、编码 `"utf-16-le"`、往返字节一致。
4. `test_decode_bytes_round_trips_utf16_be_bom`：arrange `b"\xfe\xff" + "中文\r\n".encode("utf-16-be")`；assert 文本 `"中文\r\n"`、编码 `"utf-16-be"`、往返字节一致。
5. `test_decode_bytes_detects_gbk_under_english_locale`：monkeypatch `locale.getpreferredencoding` 返回 `"cp1252"`；arrange `"中文测试\r\n".encode("gbk")`；assert 编码 `"gbk"`、文本正确、往返字节一致。
6. `test_decode_bytes_detects_gb18030_four_byte_sequence`：monkeypatch locale 为 `"UTF-8"`；arrange `"中文\u20000\n".encode("gb18030")`（含 GB18030 4 字节映射）；assert 编码 `"gb18030"`、文本正确、往返字节一致。
7. `test_decode_bytes_prefers_gbk_over_cp1252_for_chinese_bytes`：monkeypatch locale 为 `"cp1252"`；arrange `"中文测试".encode("gbk")`；assert 编码是 `"gbk"` 且无 U+FFFD。
8. `test_decode_bytes_keeps_cp1252_for_single_high_byte_latin`：arrange `b"caf\xe9"`；assert 编码 `"cp1252"`、文本 `"café"`。
9. `test_decode_bytes_rejects_two_byte_binary_junk_as_gbk`：arrange `bytes([0x81, 0x8D])`、monkeypatch locale 为 `""`；assert 编码 `"utf-8"`、文本为替换字符（钉住 `test_open_falls_back_when_the_bytes_are_undecodable` 的门槛依据）。
10. `test_decode_probe_returns_bom_offsets`：参数化三组 BOM；assert `(encoding, offset)` 分别为 `("utf-8-sig", 3)` / `("utf-16-le", 2)` / `("utf-16-be", 2)`；无 BOM 样本 offset 0。
11. `test_candidate_codec_order_is_fixed`：assert `CANDIDATE_CODECS == ("utf-8", "gbk", "gb18030")`（钉住候选顺序）。
12. `test_analyze_eol_reports_crlf_lf_and_mixed`：参数化 `b""`→`("\n", False)`、`"a\r\nb\r\n"`→`("\r\n", False)`、`"a\nb\n"`→`("\n", False)`、`"a\r\nb\n"`→`("\r\n", True)`、`"a\rb\nc\r\n"`→`("\r\n", True)`。
13. `test_encode_text_raises_on_unencodable_character`：arrange `"中文😀"`、encoding `"gbk"`；act `encode_text`；assert `pytest.raises(UnicodeEncodeError)`。

## 追加到 `tests/test_editor_core.py` 的用例（不改既有断言）

1. `test_open_and_save_round_trips_six_encodings_byte_for_byte`（参数化 6 种编码样本，含混合 CRLF/LF）：`Document.open` → 断言文本/编码/`eol_mixed` → `doc.save()` → 断言 `path.read_bytes() == original`。
2. `test_open_utf16_bom_has_no_bom_char_in_buffer`：UTF-16 LE/BE 样本；assert `not doc.buffer.get_text().startswith("\ufeff")`。
3. `test_save_with_gbk_encoding_rejects_emoji_without_touching_file`：GBK 文件打开 → 插入 emoji → `:set fileencoding=gbk` 等价设 `doc.encoding = "gbk"` → `save()`；assert `pytest.raises(UnicodeEncodeError)` 且 `path.read_bytes()` 与 `stat().st_mtime_ns` 不变、无临时文件残留。
4. `test_open_mixed_eol_records_flag_and_preserves_bytes_on_save`：mixed 样本；assert `doc.eol_mixed is True`、`doc.eol == "\r\n"`、`save()` 后逐字节一致。

## 验收命令

```powershell
.venv\Scripts\python.exe -m pyright yate/editor_core/ tests/test_encoding_detection.py
.venv\Scripts\python.exe -m pytest tests/test_encoding_detection.py tests/test_editor_core.py tests/test_document_chunked.py tests/test_document_fingerprint.py -q -n auto
```

## 风险与回滚

- 风险：`_multibyte_bytes` 实现不当会在 GBK 双字节边界误计数；用 `codecs.getincrementaldecoder` 单趟推进并以 `pytest` 参数化用例覆盖 UTF-8 / GBK / GB18030 / cp1252。
- 回滚：`git checkout -- yate/editor_core/document.py` 并删除 `yate/editor_core/encoding.py` 与本波新增测试文件；无跨层依赖残留。
