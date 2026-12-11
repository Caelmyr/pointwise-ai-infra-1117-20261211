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

当前诊断在增益校准后，以四个跨组协方差（AC、AD、BC、BD）的共同分量估计整批共享的釉色波动，再比较 AB、CD 两组的组内协方差相对该分量的超出量。超出量以二阶矩的 delta 法标准误归一，`z > 2` 才指认一组。这样：

- 各头均值与方差相近、但 AB 或 CD 一起多出一项共同扰动的见证，会被联合统计识别，而单头摘要看不出。
- 四头共同振幅随批次变化时，跨组与组内协方差同比例变化，判据不动，结论仍为整批共同变化。
- 固定零点偏置在中心化矩中消失，不参与停组。
- 跨组对照矛盾、两组同时超出、某头方差低于结构下限、登记隔离组恰为故障组、或登记两头不构成 AB/CD 时，一律 `insufficient`，四头全停，不猜责任组。

同步中心乘积以整数归约，确认有效支持后转精确有理比。覆盖表区分遮挡和缺读。入闸读取冻结的诊断班次和身份。两种物理路径共用一个上料闸，数据库事务强制仅一个开放班。

`dispatch` 在开闸前比较“保留可采组四个出件位”与“让等待组本班获独立结果”两个目标，按显式 `strategy` 选定唯一路径并记录取舍；未排定优先级，默认 `throughput`，收据逐件标注 `accepted`、`awaiting-rescan` 或 `deferred-capacity`。已开闸后重复排班复用原路径。

每个已排件把冻结的 `route` 写入自身记录；出站只认该件所属班次路径要求的探头（直采用本组头、复扫用独立基准），竞争探头的扫描留作诊断但不核销。凭证绑定原件、班次、诊断与所用扫描，只核销一次。名单更正把待发件标为 `removed`，保留其扫描可查、让出余位，替补须满足原闸门条件并进入同一冻结路径。物件、扫描和出站均用自身身份，便于保留其它探头证据、旧班重开和原凭证读取。

SQLite 连接启用外键。合法重试在事务内识别，历史班次无活动标记时仍可读取。备份通过 SQLite 快照接口，导出含工作证据（含 `withdrawn` 名单）、班次与核销记录。`bench` 统计观测吞吐、班次 P95 和内存分配峰值。`fuzz` 回放重复、冲突、遮挡以及缺头等情况。
