# 作业数据与接口

## 见证、诊断与作业班

`diagnose FILE` 接受 `survey`、`gains`、`isolated_pair` 和 `readings`。增益使用四个正整数，键为 A/B/C/D。每行见证含实体 `tile`、观测值映射 `heads` 和可用位 `clear`。同一见证片的重复上传按其身份去重，冲突判无效。有效观测需要见证片无遮光，并具备同步四头读数。`isolated_pair` 来自仪器登记，表示完成物理隔离核对的两头。见证至少需要六个完整片。比率采用整数对序列化。

诊断不再以各头方差离散度定责，而是比较同一片上四头的联合变化：

- `evidence.shared_component` 是四个跨组协方差 AC、AD、BC、BD 的共同分量（每头共享的釉色波动）。
- `evidence.within_pairs` 是 AB、CD 两组的组内协方差；`evidence.excess` 是组内协方差相对共同分量的超出量。
- `contrasts.GROUP.z` 是该超出量除以二阶矩的抽样标准误。`|z| ≤ evidence.z_limit`（2）视为抽样噪声。

判读顺序与结论：

| 条件 | `status` | `scope` | `heads_on_hold` | `reason` |
|---|---|---|---|---|
| 四头只有共同分量，无组超出 | `normal` | `batch` | `[]` | `shared fluctuation only` |
| 两组都带相近的正超出 | `insufficient` | `undetermined` | 四头 | `both pairs carry excess disturbance`（设备假设不容许两组同时异常） |
| 仅一组超出且另一组不接近，登记隔离组为另一组 | `review` | `group` | 该组两头 | `group disturbance isolated` |
| 仅一组超出，但该组正是登记隔离组 | `insufficient` | `undetermined` | 四头 | `joint evidence contradicts the registered isolated pair` |
| 登记两头不构成 AB 或 CD | `insufficient` | `undetermined` | 四头 | `isolated pair is not a registered group` |
| 两组都超出、跨组对照矛盾/消失、某头方差低于结构下限 | `insufficient` | `undetermined` | 四头 | 对应原因 |

`insufficient` 一律 `heads_on_hold` 为四头，即不开放直采，也不凭一个异常数指责任何组。零点偏置在中心化矩中消失，单班内的零点与共同强度不参与停组判定。

`plan FILE` 读取 `session`、`survey` 和 `route`。一台闸在一个开放班内只使用一种路径，`route` 冻结在班次和每个已排件上。`inline` 每班四个进站位，接收可用直采组。`reference` 每班两个进站位，用独立探头串行复扫。`close SESSION` 后可以开始新班。旧班的已出站凭证仍可读取。

`queue FILE` 读取 `job`, `session`, `tile`, `group`。`group` 为 `AB` 或 `CD`。同一班和同件实体只占一位。准确重传不会二次占位。`session SESSION` 显示当前班次、余量、可排组、未出站清单、`withdrawn` 和冻结的诊断摘要。

`dispatch FILE` 读取 `session`、`survey`、`arrivals` 和可选 `strategy`（`throughput` 或 `isolation`，缺省 `throughput`）。它选定本班唯一可运行的上料闸，并给出 `decision` 与逐件 `intake`：

- `assignment.route` 为实际开闸路径；同一班重复调用复用已开闸，不再换路。
- `decision.strategy`、`decision.reason`、`decision.cleared_groups`、`decision.held_groups` 说明取舍。
- `intake.arrivals[].status` 为 `accepted`、`awaiting-rescan`（该组不获准本闸）或 `deferred-capacity`（本班容量已满）。

两种策略及其真实后果（现场未排优先级，验收接受任一选择）：

- `throughput`：直采组候选超过复扫容量（两件）时开 `inline`，保留可采组四个出件位；受影响组本班等复扫，其候选标 `awaiting-rescan`。
- `isolation`：只要存在受影响组候选就开 `reference`，让等待隔离的组本班得到独立结果；可采组超过两件的部分标 `deferred-capacity`。

`amend FILE` 读取 `session`、`remove`、`add`。首件核销后值班员可更正本班名单：班次、诊断与路径继续有效；已出站件仍占原容量且原凭证可查；`remove` 的待发件停止出站，其未消费扫描仍可查；`add` 的候选须符合原闸门条件并只能占用被让出的余位。班次关闭后拒绝更正。

## 证据与出站

`read-scan FILE` 接收 `scan`、`job`、`session`、`tile`、`probe` 和两个整数 `values`。探头标识为 `heads-ab`、`heads-cd` 或 `reference`。分值量程是 0 至 10000，验收区间是 1000 至 9000，含端点。留档允许对同一实体保存不同探头的记录，以便交叉复核。

`out JOB SCAN` 只接受本班路径实际要求的探头：`inline` 用该件所属组的 `heads-*`，`reference` 用 `reference`。即使另一探头的扫描同批、同件、数值合法，也不能出站，只作为诊断保留。已撤出件的扫描不能出站。凭证绑定原件、班次、诊断和所用扫描，只核销一次。`receipt` 重开时读取已保存凭证。`scan-audit` 同时列出被使用及未使用的记录、`expected_probe`、`removed` 与探头匹配情况。

| 方法与路径 | 参数或请求体 | 结果 |
|---|---|---|
| GET `/healthz`、`/routes` | 无 | 探活、路由表 |
| POST `/api/diagnose` | 见证文档 | 诊断与统计 |
| POST `/api/plan`、`/api/queue` | 班次或样件 | 登记回执，201 |
| POST `/api/dispatch`、`/api/amend` | 排班或更正文档 | 开闸回执或更正名单，201 |
| POST `/api/scans` | 扫描文档 | 原始证据记录 |
| POST `/api/out` | `job`、`scan` | 出站凭证 |
| POST `/api/close` | `session` | 关闸交接 |
| POST `/api/preview` | `session`、`arrivals` | 顺序到达的占位预估 |
| GET `/api/status` | 无 | 班次列表 |
| GET `/api/session`、`/api/handoff` | `session` | 班次状态或交接细项 |
| GET `/api/receipt`、`/api/scan-audit` | `job` | 凭证或原始证据审核 |
| GET `/api/signals`、`/api/quality` | `survey` | 同步统计及覆盖 |

错误响应携带 `error`。无效文档为 400，归档对象不存在为 404，班次、ID 或占位冲突为 409，归档不可用为 503。应用运行于受控现场网络。
