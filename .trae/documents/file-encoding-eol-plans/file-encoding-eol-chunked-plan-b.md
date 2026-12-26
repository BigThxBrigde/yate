# Sub-plan B: ChunkedTextFile UTF-16 / GBK 一致解码（wave-2 ∥ plan-c）

> 唯一规范来源：../overview.md。依赖 wave-1 的 `yate/editor_core/encoding.py`。

## 输入与依赖

- 输入：issue IL678W §二.2、§三「分块加载与全量加载一致」；总纲 §三.5。
- 依赖：wave-1 已落盘 `encoding.decode_probe` / `analyze_eol` / `bom_for`。

## 独占文件清单

- `yate/editor_core/chunked.py`
- `tests/test_chunked.py`（仅追加新用例，不改既有断言）
- `tests/test_document_chunked.py`（仅追加 new 用例，不改既有断言）

## 具体修改（定位到行号）

1. `yate/editor_core/chunked.py:24` 删除 `import locale`（探测已下沉到 encoding.py；文件仍保留 `threading` 等）。新增 `from yate.editor_core.encoding import bom_for, decode_probe`。
2. `_decode_probe`（:52-75）：改为薄委托 `return decode_probe(raw)`，docstring 说明语义与 `Document._decode` 同源。
3. `__init__`（:125-133）：`self.encoding, bom_offset = decode_probe(probe)`；CR-only 守卫对 UTF-16 采用编码相关字节串：
   - `utf-16-le`：`b"\r\x00" in probe and b"\n\x00" not in probe`
   - `utf-16-be`：`b"\x00\r" in probe and b"\x00\n" not in probe`
   - 其余：`b"\r" in probe and b"\n" not in probe`
4. `_read_raw_chunk`（:254-267）：按编码对齐 chunk 边界：
   - 定义 `unit = 2 if self.encoding in ("utf-16-le", "utf-16-be") else 1`；`newline = b"\n\x00"` / `b"\x00\n"` / `b"\n"`。
   - 读 `aligned = (self._chunk_size // unit) * unit` 字节。
   - 若 `data and not data.endswith(newline) and start + len(data) < self.total_bytes`：继续按 `unit` 字节小块读直到 `data.endswith(newline)` 或到文件尾（UTF-16 场景禁止 `handle.readline()` 按单字节 `b"\n"` 截断）。
   - 不变量：`start` 始终为 `bom_offset` + 前面 chunk 长度之和，UTF-16 下为偶数；每个 chunk 结束于码元边界与换行码元之后。
5. `_decode_bytes`（:274-277）：`codec = "utf-8" if self.encoding == "utf-8-sig" else self.encoding`；`return data.decode(codec, errors="replace")`。因 BOM 字节已由 `_bom_offset` 跳过，此处不再剥 BOM。
6. `_advance_boundary_locked`（:234-252）：无需改动，仍用 `_read_raw_chunk` 与 `_decode_bytes`；`start` 首值 `self._bom_offset` 为 2（UTF-16）或 3（UTF-8 BOM）或 0。

## 详细测试用例

追加到 `tests/test_chunked.py`：

1. `test_chunked_text_matches_full_decode_for_utf16_le_bom`：arrange `b"\xff\xfe" + "中文\r\n第二行\n".encode("utf-16-le")` 写入 tmp_path，且 `chunk_size=16` 强制多 chunk；act `ChunkedTextFile(path, chunk_size=16).read_rows(0, 2)` 与 `Document.open(path).buffer.lines`；assert `encoding == "utf-16-le"` 且两者行列表逐行相等、无 U+FFFD。
2. `test_chunked_text_matches_full_decode_for_utf16_be_bom`：同上 BE 变体，assert `encoding == "utf-16-be"`。
3. `test_chunked_text_matches_full_decode_for_gbk_under_cp1252_locale`：monkeypatch `yate.editor_core.document.locale.getpreferredencoding` 与 `yate.editor_core.encoding.locale.getpreferredencoding` 返回 `"cp1252"`；arrange `"中文测试\n第二行\n".encode("gbk")`；assert `chunked.encoding == "gbk"` 且 `read_rows` 与全量一致。
4. `test_chunked_text_matches_full_decode_for_gb18030`：arrange 含 4 字节 GB18030 字符的样本；assert `encoding == "gb18030"` 且一致。
5. `test_chunked_probe_returns_utf16_bom_offset`：参数化 LE/BE；assert `encoding == ...`、`_bom_offset == 2`、`read_rows(0, 1)` 首行无 U+FEFF。

追加到 `tests/test_document_chunked.py`：

6. `test_open_chunked_records_same_eol_and_encoding_as_full_open`：UTF-16 LE BOM + 混合 CRLF/LF 样本；act `Document.open_chunked(path, chunk_size=16)` 与 `Document.open(path)`；assert `encoding`、`eol`、`eol_mixed` 三者一致。

## 验收命令

```powershell
.venv\Scripts\python.exe -m pyright yate/editor_core/chunked.py tests/test_chunked.py tests/test_document_chunked.py
.venv\Scripts\python.exe -m pytest tests/test_chunked.py tests/test_document_chunked.py -q -n auto
```

## 风险与回滚

- 风险：UTF-16 边界对齐遗漏导致末尾多读/少读 1 字节 → 用 `chunk_size=16` 与 2 行以上样本强制跨块覆盖。
- 回滚：`git checkout -- yate/editor_core/chunked.py tests/test_chunked.py tests/test_document_chunked.py`；wave-1 产物不受影响。
