# 作业数据与接口

## 见证、诊断与作业班

`diagnose FILE` 接受 `survey`、`gains`、`isolated_pair` 和 `readings`。增益使用四个正整数，键为 A/B/C/D。每行见证含实体 `tile`、观测值映射 `heads` 和可用位 `clear`。同一见证片的重复上传按其身份去重，冲突判无效。有效观测需要见证片无遮光，并具备同步四头读数。`isolated_pair` 来自仪器登记，表示完成物理隔离核对的两头。见证至少需要六个完整片。比率采用整数对序列化。

`plan FILE` 读取 `session`、`survey` 和 `route`。一台闸在一个开放班内只使用一种路径。`inline` 每班四个进站位，接收可用直采组。`reference` 每班两个进站位，用独立探头串行复扫。`close SESSION` 后可以开始新班。旧班的已出站凭证仍可读取。

`queue FILE` 读取 `job`, `session`, `tile`, `group`。`group` 为 `AB` 或 `CD`。同一班和同件实体只占一位。准确重传不会二次占位。`session SESSION` 显示当前班次、余量、可排组和未出站清单。

## 证据与出站

`read-scan FILE` 接收 `scan`、`job`、`session`、`tile`、`probe` 和两个整数 `values`。探头标识为 `heads-ab`、`heads-cd` 或 `reference`。分值量程是 0 至 10000，验收区间是 1000 至 9000，含端点。留档允许对同一实体保存不同探头的记录，以便交叉复核。生产出站使用 `out JOB SCAN` 选择具体记录，形成只核销一次的凭证。`receipt` 重开时读取已保存凭证。`scan-audit` 同时列出被使用及未使用的记录和探头匹配情况。

| 方法与路径 | 参数或请求体 | 结果 |
|---|---|---|
| GET `/healthz`、`/routes` | 无 | 探活、路由表 |
| POST `/api/diagnose` | 见证文档 | 诊断与统计 |
| POST `/api/plan`、`/api/queue` | 班次或样件 | 登记回执，201 |
| POST `/api/scans` | 扫描文档 | 原始证据记录 |
| POST `/api/out` | `job`、`scan` | 出站凭证 |
| POST `/api/close` | `session` | 关闸交接 |
| POST `/api/preview` | `session`、`arrivals` | 顺序到达的占位预估 |
| GET `/api/status` | 无 | 班次列表 |
| GET `/api/session`、`/api/handoff` | `session` | 班次状态或交接细项 |
| GET `/api/receipt`、`/api/scan-audit` | `job` | 凭证或原始证据审核 |
| GET `/api/signals`、`/api/quality` | `survey` | 同步统计及覆盖 |

错误响应携带 `error`。无效文档为 400，归档对象不存在为 404，班次、ID 或占位冲突为 409，归档不可用为 503。应用运行于受控现场网络。
