# file-watcher plan-a：L0 Document 指纹基线 + reload()

所属波次：**wave-1**（与 plan-b 并行，文件互不重叠）。
issue：IL1YIP §三.1 / §三.4 / §五。总纲见 `overview.md`。

## 输入

- issue 事实：`Document` 无任何 stat 基线；`save()` 自身刷新 mtime 且
  `os.replace` 换 inode（注释明言 "must look freshly written to build tools and
  file watchers"）；hex view 已有 `(mtime, size)` TOCTOU 指纹先例。
- 代码取证（当前行号，已逐条复核）：
  - [document.py](../../../yate/editor_core/document.py) `open()` 82-95、
    `open_async()` 97-100、`open_chunked()` 102-129、`promote_to_full()`
    247-273、`save()` 275-369（写盘收尾 `self.path = target` 在 368）、
    `modified` 174-191、`read_only_pinned` 59、chunked 结构守卫 122-123、
    save 只读 gate 319-320、copystat/utime 345-355；
  - [buffer.py](../../../yate/editor_core/buffer.py) `set_cursor(pos, select=False)` 733、
    `content_edits` 199；
  - [overlay_flows.py](../../../yate/flows/overlay_flows.py) 指纹先例：
    加载期 stat 217-222、写后返回新指纹 297-298。

## 目标

`Document` 成为指纹唯一事实来源：

1. 新增公共属性 `fingerprint: tuple[float, int] | None`（`None` = 无磁盘状态）；
2. `open` / `open_chunked` 在**读盘前**捕获指纹（对齐 overlay_flows 先例：
   stat 先于读，读盘窗口内的并发写入会让基线偏旧 → watcher 下一 tick 提示
   reload 收敛；反序会静默漏检一次外部写入）；
3. `save()` 成功写盘后立即重 stat 推进基线（对齐 `write_hex_edits` 「写后返回
   新指纹」契约——自身保存永不误报，`:saveas` 换路径由既有的
   `self.path = target`（L368）+ 重 stat 天然覆盖）；
4. `promote_to_full()` 从内部 `Document.open()` 产物拷贝指纹；
5. 新增 `reload()`：复用 `Document.open` 同款 decode/EOL 管线整读重载，
   保留缩进选项 / `read_only_pinned`（对齐 `promote_to_full` L265-267 保留面）、
   光标钳位保留、清空选择锚；重载后 `modified == False`。

## 非目标

- 不在本计划引入任何 watcher 调度（L3 归 plan-c）；
- 不改 `modified` 判定契约（edit counter / `_saved_edits` / memo 不动，issue §六）；
- 不做保存前 TOCTOU gate。

## 备选方案与否决理由

- **指纹存 L1 `EditorSession` 侧 dict**：否决——基线是文档自身状态，
  save/saveas/promote 都在 L0 收尾，放 L1 会让每次 L0 写盘都要回调 L1，
  违反依赖方向（L0 零向上连线）；且 session 按 resolved_path 索引在
  saveas 换路径时要搬键，易漂移。
- **指纹在 `open` 读盘后 stat**：否决——见目标 2 的 TOCTOU 分析，
  post-read 基线在「读盘窗口内被并发改写」时静默漏检，pre-read 基线
  只多一次冗余 reload 即收敛。
- **`reload()` 重建 `Document` 对象并整体替换**：否决——`uid` 会被
  `Document._uid_counter` 重新分配，pane/leaf/quickfix/会话快照都按
  uid 引用文档；原地换 buffer（`promote_to_full` 先例）是既有形态，
  视图经 `leaf.doc.buffer` 动态取用（view.py:211），无需重绑。

## 分步实施

### 步骤 1：模块级 stat 助手

- 输入：`yate/editor_core/document.py`（369 行）。
- 改动文件清单：`yate/editor_core/document.py`。
- 具体修改：在 `_current_umask()`（L21-25）之后新增：

```python
def _stat_fingerprint(path: Path) -> tuple[float, int] | None:
    """Return the (mtime, size) fingerprint of *path*; ``None`` on OSError.

    The pair is the on-disk identity the watcher compares against -- the
    same (mtime, size) shape the hex view's write-back gate uses.  A
    vanished or unreadable file reads as ``None`` (nothing to watch yet).
    """
    try:
        stat = path.stat()
    except OSError:
        return None
    return (stat.st_mtime, stat.st_size)
```

- 输出：纯函数助手，UI-free（R4 不新增任何 import，stdlib only）。

### 步骤 2：`__init__` 持有基线

- 改动：`__init__` 在 `_modified_cache`（L77）之后新增属性：

```python
        # On-disk fingerprint (mtime, size) of the file as last read or
        # written by this document.  Captured *before* every disk read
        # (open/chunked/reload) and advanced *after* every successful write
        # (save), so yate's own saves never read as external changes (the
        # hex view's write_hex_edits post-write fingerprint contract).
        # ``None`` = no disk state yet (unnamed buffer, or a path with no
        # file behind it -- the watcher skips documents without a baseline).
        self.fingerprint: tuple[float, int] | None = None
```

### 步骤 3：读路径捕获

- `open()`：L84 `p = Path(path)` 之后、L85 `raw = p.read_bytes()` 之前插入
  `fingerprint = _stat_fingerprint(p)`；L92 `doc = cls(...)` 之后、`return doc`
  之前插入 `doc.fingerprint = fingerprint`。
- `open_chunked()`：L118 `p = Path(path)` 之后同款捕获（在 L119 构造
  `ChunkedTextFile` 与 L124 probe 之前），L128 `doc.buffer.move_doc_start()`
  之前 `doc.fingerprint = fingerprint`。
- `promote_to_full()`：L263 `full = Document.open(path)` 之后（L268
  `self.buffer = buf` 附近的赋值块内）新增 `self.fingerprint = full.fingerprint`。
- `open_async()`（L97-100）零改动：它转发 `cls.open`，指纹随之。

### 步骤 4：`save()` 推进基线

- 改动：`save()` 收尾 L366-368（`self._saved_edits = ...` /
  `self._modified_cache = None` / `self.path = target`）之后新增一行：

```python
        self.fingerprint = _stat_fingerprint(target)
```

- 语义：`os.replace` 已完成，本次 stat 反映 yate 自身刚写盘的状态；
  极端窗口内文件再次被外部触碰时 stat 结果即为外部状态，watcher 下一 tick
  正常报漂移——不会漏也不会误报自身。

### 步骤 5：新增 `reload()`

- 改动：插在 `promote_to_full()`（L273 结束）与 `save()`（L275）之间：

```python
    def reload(self) -> None:
        """Re-read *path* from disk into this document (local edits lost).

        The whole file goes through :meth:`open` (same decode/EOL/normal
        pipeline), then the fresh buffer is swapped in place -- the
        :meth:`promote_to_full` preservation shape: indent options carried
        over, the explicit read-only intent (:attr:`read_only_pinned`)
        restored onto the new buffer, the cursor clamped into the new
        bounds (a stale selection anchor is dropped).  ``modified`` is
        ``False`` afterwards (the saved-edit baseline moves to the re-read
        state) and :attr:`fingerprint` advances to the re-read stat.
        Raises ``OSError`` when the file cannot be read (the caller
        reports it) and ``RuntimeError`` for chunked documents (no
        editable full buffer to rebuild; the watcher only prompts those).
        """
        if self.chunked is not None:
            raise RuntimeError(
                "cannot reload a chunked document; promote it with :fullload first"
            )
        path = self.path
        if path is None:
            raise ValueError("cannot reload a document without a path")
        old = self.buffer
        row, col = old.cursor
        full = Document.open(path)
        buf = full.buffer
        buf.tab_width = old.tab_width
        buf.use_spaces = old.use_spaces
        buf.read_only = self.read_only_pinned
        # Clamp the cursor into the new buffer's bounds; set_cursor drops
        # the selection anchor (stale spans of the replaced content).
        clamped_row = min(row, buf.line_count - 1)
        clamped_col = min(col, len(buf.lines[clamped_row]))
        buf.set_cursor((clamped_row, clamped_col))
        self.buffer = buf
        self.encoding = full.encoding
        self.eol = full.eol
        self.fingerprint = full.fingerprint
        self._saved_edits = buf.content_edits
        self._modified_cache = None
```

- 数据流：无新依赖边；`Document.open` 自身递归使用（同类内调用，非新 import）。
- docstring / 注释全部 ASCII（守卫 `test_comments_and_docstrings_stay_ascii`）。

### 步骤 6：新增测试

- 改动文件清单：`tests/test_document_fingerprint.py`（新增；置于 plan-a 独占）。
- 文件头带 `# pyright: reportPrivateUsage=false`（仓库测试惯例，
  test_git_flows.py:12-13 先例——用例访问 `doc.fingerprint` 不需要，但保持
  一致头部无害；实际本文件可不带，执行者按需）。
- fixture：`tmp_path` 写样例文件；`Document.open` 构造。

用例三要素（每例 = 前置/操作/断言）：

1. `test_open_captures_fingerprint_for_existing_file`
   - 前置：`tmp_path/a.txt` 写入 `"v1\n"`。
   - 操作：`doc = Document.open(p)`。
   - 断言：`doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)`；
     `doc.fingerprint is not None`。
2. `test_unnamed_buffer_has_no_fingerprint`
   - 前置：无文件。
   - 操作：`Document(None, TextBuffer())`。
   - 断言：`doc.fingerprint is None`；`doc.path is None`。
3. `test_open_chunked_captures_fingerprint`
   - 前置：`tmp_path/big.txt` 写入若干行。
   - 操作：`Document.open_chunked(p)`。
   - 断言：`doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)`；
     `doc.buffer.locked is True`。
4. `test_save_advances_fingerprint_to_written_state`
   - 前置：`Document.open(p)`（内容 `"v1\n"`），记录 `before = doc.fingerprint`。
   - 操作：`doc.buffer.insert("x")`；`doc.save()`。
   - 断言：`doc.fingerprint[1] == 5`（size 变化）；`doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)`；
     `doc.fingerprint != before`；`doc.modified is False`。
5. `test_saveas_retargets_fingerprint_to_new_path`
   - 前置：`Document.open(p1)`。
   - 操作：`doc.save(p2)`（p2 不预存在）。
   - 断言：`doc.path == p2`；`doc.fingerprint == (p2.stat().st_mtime, p2.stat().st_size)`。
6. `test_promote_to_full_carries_fingerprint`
   - 前置：`doc = Document.open_chunked(p)`。
   - 操作：`doc.promote_to_full()`。
   - 断言：`doc.chunked is None`；`doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)`。
7. `test_reload_replaces_buffer_with_disk_content`
   - 前置：`Document.open(p)`（`"v1\n"`）；`doc.buffer.insert("local edits")`；
     先断言 `doc.modified is True`；外部重写 `p` 为 `"v2 changed content\n"`。
   - 操作：`doc.reload()`。
   - 断言：`doc.buffer.get_text() == "v2 changed content\n"`；
     `doc.modified is False`；
     `doc.fingerprint == (p.stat().st_mtime, p.stat().st_size)`。
8. `test_reload_clamps_cursor_when_file_shrank`
   - 前置：`p` 写入 10 行；`Document.open(p)`；`doc.buffer.set_cursor((9, 0))`；
     外部重写为 2 行。
   - 操作：`doc.reload()`。
   - 断言：`doc.buffer.row == 1`；`doc.buffer.col == 0`。
9. `test_reload_keeps_cursor_within_bounds_when_unchanged`
   - 前置：`p` 写入 `"aaa\nbbb\nccc\n"`；`Document.open(p)`；
     `doc.buffer.set_cursor((1, 2))`；外部重写为 `"xxx\nyyy\nzzz\n"`（同形）。
   - 操作：`doc.reload()`。
   - 断言：`doc.buffer.row == 1`；`doc.buffer.col == 2`；
     `doc.buffer.get_text() == "xxx\nyyy\nzzz\n"`。
10. `test_reload_preserves_read_only_pinned_state`
    - 前置：`Document.open(p)`；置 `doc.read_only_pinned = True` 且
      `doc.buffer.read_only = True`（`Editor.set_readonly` 同款置位，
      editor.py:812-823 语义）。
    - 操作：外部重写；`doc.reload()`。
    - 断言：`doc.buffer.read_only is True`（对齐 `promote_to_full` L267）。
    - 反向例 `test_reload_unlocked_stays_editable`：pinned False 时重载后
      `doc.buffer.read_only is False`。
11. `test_reload_raises_oserror_on_missing_file_and_keeps_buffer`
    - 前置：`Document.open(p)`；记录 `text_before = doc.buffer.get_text()`；
      `p.unlink()`。
    - 操作：`pytest.raises(OSError): doc.reload()`。
    - 断言：异常后 `doc.buffer.get_text() == text_before`；`doc.modified` 保持
      原值。
12. `test_reload_rejects_chunked_document`
    - 前置：`Document.open_chunked(p)`。
    - 操作：`pytest.raises(RuntimeError): doc.reload()`。
    - 断言：`doc.chunked is not None`；`doc.buffer.locked is True`（未被动）。

- 验证方案（每条都要跑）：
  - 验证目标：issue §五第 1 条（基线全生命周期正确）+ reload 行为全集。
  - 命令：`.venv\Scripts\python.exe -m pytest tests/test_document_fingerprint.py tests/test_editor_core.py tests/test_document_chunked.py tests/test_document_flows_saveas.py -q`（新用例 + 既有 Document/saveas 回归一并）。
  - 通过判定：退出码 0，断言全绿。
  - 类型门禁：`.venv\Scripts\python.exe -m pyright yate/editor_core/document.py tests/test_document_fingerprint.py` → 0 diagnostics。

## 风险清单与回滚路径

| 风险 | 缓解 | 回滚 |
|---|---|---|
| 读盘窗口 TOCTOU（pre-read 基线偏旧） | 最多一次冗余 reload 即收敛；先例同款（overlay_flows stat 先行） | revert document.py 单文件 |
| `set_cursor` 行为与预期不符（anchor 清理） | 用例 8/9 锁行为；实现时若发现 set_cursor 不清 anchor，显式 `buf.anchor = None`（buffer.py 公共属性） | 同上 |
| pyright strict 对 `buf.lines[clamped_row]` 越界告警 | `clamped_row` 数学上 ≤ `line_count - 1`；如 pyright 仍标，用显式窄化（先 `line = buf.lines[clamped_row]`）不用 ignore | — |
| reload 丢失撤销栈 / 选择 | 语义即如此（等价 `:bd`+`:e` 的无副作用替代）；docstring 已写明 | — |

## 触碰的架构边界

- R4（`editor_core/*` UI-free）：零新增 import，纯 stdlib + 既有本地引用；
  守卫 `tests/test_architecture.py::test_keymaps_services_and_models_stay_ui_free`（#8）自动回归。
- 无新增跨模块交互；无新守卫需求。
