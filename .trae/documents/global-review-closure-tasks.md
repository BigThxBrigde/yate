# review-closure sweep 任务清单（2026-11-30）

对应规格：[global-review-closure-spec.md](global-review-closure-spec.md)

## T1 docs(plan)：规格与任务清单落盘

- [x] 写 `.trae/documents/global-review-closure-spec.md`（本规格，含 38/38 证据表）
- [x] 写 `.trae/documents/global-review-closure-tasks.md`（本文件）
- 提交：`docs(plan): record review-closure sweep spec and tasks`

## T2 docs(review)：索引销账

- [x] `.trae/reviews/README.md` #46 行 → ✅ 已修（2026-10-22 修复轮
  `fix/global-review-fixes`；2026-11-30 逐条回读复核 38/38 成立）
- [x] 同文件 #82 行 → ✅ 已修（分支侧 #83 `76d029be`/`c71348e8`/`f0da7316`；
  master 侧 `00620497` + `5a69f43d`）
- [x] 同文件 #51/#52/#53 行 → ⏸ 已失效（`feat/file-manager` 本地与远端均不存在、
  从未合入 master，功能另案）
- [x] 同文件增量段追加「2026-11-30 review-closure sweep 增量」
- 提交：`docs(review): close out #46/#82 and mark #51-#53 defunct`

## T3 docs(review)：评审记录追加销账章

- [x] `.trae/reviews/2026-10-22-global-review.md` 文末追加
  「2026-11-30 复核销账」章（证据表指向规格文件，不复制全文）
- 提交：随 T2 同笔或独立 `docs(review)` 提交

## T4 验证与收尾

- [x] `.venv\Scripts\python.exe -m pyright yate/ tests/ tools/ pack/` → 0 errors
- [x] `.venv\Scripts\python.exe -m pytest tests/test_architecture.py -q` → 49 passed
- [x] 纯文档豁免登记（misc-rules.md §三；本规格与任务清单即为执行记录）
- [x] 汇报闭环结论（#46/#82/#51-53 全处置；零产品代码改动）
- 提交：勾选回填随 docs(review) 提交（amend）
