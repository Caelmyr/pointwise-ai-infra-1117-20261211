# Crosslight 工程说明

| 子包 | 职责 | 入口举例 | 测试 |
|---|---|---|---|
| `witness` | 样件、增益、有效支撑和重传 | `diagnose`、`quality` | `tests/test_witness.py` |
| `signals` | 精确统计量、共同支撑和校准报告 | `review-signals`、`scatter` | `tests/test_signals.py` |
| `workpieces` | 物件身份、闸门班次和交接名单 | `plan`、`handoff` | `tests/test_workpieces.py` |
| `evidence` | 双带读数、证据记录及出站审计 | `read-scan`、`scan-audit` | `tests/test_evidence.py` |
| `ledger` | 校准、班次、物件、扫描和凭证归档 | `copy`、`verify` | `tests/test_ledger.py` |
| `console` | 作业事务、命令与 HTTP 运转 | `/api/queue`、`/api/out` | `tests/test_console.py` |
| `exercises` | 常规实发、计量与回放 | `demo`、`bench`、`fuzz` | `tests/test_exercises.py` |

当前诊断以各头的增益调整后方差作为摘要，并提供逐对协变统计供工程师观察。同步中心乘积以整数归约，确认有效支持后转精确有理比。覆盖表区分遮挡和缺读。入闸读取冻结的诊断班次和身份。两种物理路径共用一个上料闸，数据库事务强制仅一个开放班。物件、扫描和出站均用自身身份，便于保留其它探头证据、旧班重开和原凭证读取。

SQLite 连接启用外键。合法重试在事务内识别，历史班次无活动标记时仍可读取。备份通过 SQLite 快照接口，导出含工作证据、班次与核销记录。`bench` 统计观测吞吐、班次 P95 和内存分配峰值。`fuzz` 回放重复、冲突、遮挡以及缺头等情况。
