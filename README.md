# Crosslight 四头评分与样件出站

同步见证片用于核对釉色评分头。作业台选择上料闸的工作路径、收集扫描证据并核销实体样件。

## 本机运行

从仓库根目录用 Python 3.11 或更新版本运行。

```bash
export PYTHONPATH=src
export PYTHONDONTWRITEBYTECODE=1
python3 -m unittest discover -s tests -v
mkdir -p scratch
python3 -m crosslight --archive scratch/demo.db demo
python3 -m crosslight bench --blocks 60
python3 -m crosslight fuzz --trials 12
```

## 工作台样例

```bash
python3 -m crosslight --archive scratch/line.db diagnose examples/witness.json
python3 -m crosslight --archive scratch/line.db review-signals routine
python3 -m crosslight --archive scratch/line.db plan examples/day.json
python3 -m crosslight --archive scratch/line.db queue examples/arrival.json
python3 -m crosslight --archive scratch/line.db read-scan examples/scan.json
python3 -m crosslight --archive scratch/line.db out day.rim day.rim.main
python3 -m crosslight --archive scratch/line.db receipt day.rim
python3 -m crosslight --archive scratch/line.db handoff day
```

联合诊断与排班取舍（AB 组带同组共同扰动、CD 已核验隔离）：

```bash
python3 -m crosslight --archive scratch/joint.db diagnose examples/joint-fault.json
python3 -m crosslight --archive scratch/joint.db dispatch examples/dispatch.json
python3 -m crosslight --archive scratch/joint.db amend examples/amend.json
python3 -m crosslight --archive scratch/joint.db session fault-day
```

`dispatch` 的 `strategy` 可取 `throughput`（默认，保留可采组四件出件量）或 `isolation`（让等待隔离组本班获独立结果）。`amend` 在首件核销后更正名单，退出件停止出站、让出余位，替补须符合原闸门条件。

`quality` 和 `witness` 用于复核输入，`scan-audit` 核对入站证据与出站凭证，`copy FILE` 创建数据库备份，`export SESSION --file FILE` 生成单班交接材料。`rehearse` 以空归档演示换班后重开旧凭证。

## 本机 HTTP

```bash
python3 -m crosslight --archive scratch/service.db serve --port 8080
```

另开终端运行以下命令。

```bash
curl -fsS http://127.0.0.1:8080/healthz
curl -fsS http://127.0.0.1:8080/routes
curl -fsS -H 'Content-Type: application/json' -d @examples/witness.json http://127.0.0.1:8080/api/diagnose
curl -fsS -H 'Content-Type: application/json' -d @examples/day.json http://127.0.0.1:8080/api/plan
curl -fsS -H 'Content-Type: application/json' -d @examples/arrival.json http://127.0.0.1:8080/api/queue
curl -fsS -H 'Content-Type: application/json' -d @examples/scan.json http://127.0.0.1:8080/api/scans
curl -fsS -H 'Content-Type: application/json' -d @examples/out.json http://127.0.0.1:8080/api/out
```

参见 [接口说明](docs/SPEC.md) 和 [工程说明](docs/DESIGN.md)。

## 可选 Docker Compose

```bash
docker compose up --build -d
curl -fsS http://127.0.0.1:22560/healthz
docker compose down
```

端口 8080 在容器内监听，数据库保存在挂载卷中。
