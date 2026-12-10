# welcome-recents-plan-a — welcome 数据行与注入链

## 改动文件

1. `yate/editor_components/welcome.py`
   - `WelcomeData = NamedTuple("WelcomeData", (("sessions", tuple[str, ...]), ("files", tuple[Path, ...])))`；
   - `welcome_rows(t, vim_keys, cache, data=None)`：缓存键 `(t.name, vim_keys, data)`；
     hints 之后、footer 之前插入：
     - sessions 段：header `  recent sessions`（fg_dim）+ 每槽
       `[("  "+name.ljust(15), green, bold, False), (":loadsession "+name, fg_bright, False, False)]`，cap 5；
     - files 段：header `  recent files` + 每项
       `[("  "+p.name.ljust(15), green, bold, False), (str(p.parent), fg_dim, False, False)]`，cap 5；
   - `render_welcome_row(..., data=None)` 透传；`__all__` 增补 `WelcomeData`。

2. `yate/editor_components/view.py`
   - ctor 新增 `welcome_data: Callable[[], WelcomeData] | None = None`；
   - 实例态：`_welcome_data`（provider）、`_welcome_snap: WelcomeData | None`、
     `_welcome_at: float`（monotonic，1.0s 节流）；
   - `_welcome_snapshot()`：provider 为 None → None；否则节流探测后返回快照；
   - `render_line` welcome 分支与 `_welcome_lines()`（view.py:781）均传
     `data=self._welcome_snapshot()`；
   - `_welcome_cache` 注解键型扩为 `tuple[str, bool, WelcomeData | None]`。

3. `yate/editor.py`
   - `make_view`（editor.py:331）加 `welcome_data=self._welcome_data`；
   - 新增 `def _welcome_data(self) -> WelcomeData`：
     `WelcomeData(sessions=tuple(self.session_flows.list_sessions()),
     files=self.session.recent.items())`；
   - import `WelcomeData`。

4. `tests/test_architecture.py` + `.trae/rules/architecture-boundaries.md` §三.7
   - view.py / editor.py 实测行数重新登记（先例：perf-render-hotpath re-measure）。

## 测试（tests/test_welcome.py 追加）

- `welcome_rows(data=None)` 与不含 data 的旧行逐行相等（向后兼容钉死）；
- sessions/files 段渲染：名称、`:loadsession` 提示、目录列、顺序、cap 5；
- 缓存：同 data 命中缓存（同对象）；data 变化重建（不同对象）；
- `EditorApp._welcome_data` wiring：保存槽位 + 记录 MRU 后返回两者。

## 文档

- `yate/resources/manual.en.md` / `manual.zh.md`：welcome 段落补一句；
- `yate/resources/changelog.en.md` / `changelog.zh.md`：按现有条目格式追加。

## 门禁

`.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` 0；
`pytest tests/ -q` 全绿；smoke 全场景；coverage ≥75%。
