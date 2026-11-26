# Deployment Information

## Trạng thái đã kiểm chứng

Local Docker deployment đã chạy lại từ Docker Desktop mới cài ngày 2026-11-27:

- Docker Engine 29.9.3, Compose 5.7.1, context desktop-linux.
- Compose project k5-day14-final gồm agent và Redis; cả hai healthy.
- Agent image build mới đo **274 MB**.
- Agent publish localhost:8000; Redis publish loopback `127.0.0.1:16379->6379` (host 6379 đang bận).
- Redis URL nội bộ: redis://redis:6379/0.
- GET /health và GET /ready trên agent đều trả 200 khi Redis healthy.

Lệnh dựng stack:

    docker compose -p k5-day14-final -f 06-lab-complete/docker-compose.yml up -d --build

Checker gốc được khôi phục nguyên bản từ Git và chạy trong Linux container Python 3.11 với Docker socket và host network; Redis Compose truy cập tại cổng loopback 16379:

    docker run --rm --network host --mount type=bind,source=<repo>,target=/workspace --mount type=bind,source=/var/run/docker.sock,target=/var/run/docker.sock --workdir /workspace/06-lab-complete day14-checker-runner python check_production_ready.py --redis-url redis://127.0.0.1:16379/0

Kết quả: **PASS 12/12 tiêu chí, 43/43 checks passed**. Output mới nhất ở `reports/production-readiness-restored.txt`; build output ở `reports/docker-compose-build.txt`.

## Public URL — Render

Deployment `day14-agent` is Live at [https://day14-agent-gu5u.onrender.com](https://day14-agent-gu5u.onrender.com). Render reports the deployment from commit `29aeb0f` as successful. PowerShell checks verified these real responses:

| Request | Result |
|---|---|
| `GET /health` | `200 OK` — `{"status":"ok"}` |
| `GET /ready` | `200 OK` — `{"ready":true,"status":"ready"}` |
| `POST /ask` without `X-API-Key` | `401 Unauthorized` — `{"detail":"Invalid or missing API key"}` |
| `POST /ask` with valid `X-API-Key` | `200 OK` — answer returned; usage `input_tokens=1`, `output_tokens=15`, `cost_usd=9.15e-06` |

The successful authenticated answer was: “Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.” The key was supplied through a masked PowerShell secure input and is not included in this report or screenshots.

Evidence screenshots are in `screenshots/dashboard.png` (Render service and public URL), `screenshots/running.png` (successful Live deployment and health logs), and `screenshots/test.png` (the four API checks with the key masked). The root `render.yaml` configures the Blueprint and sets `rootDir: 06-lab-complete`; the matching lab-level file is retained. Render documentation: [Blueprint setup](https://render.com/docs/infrastructure-as-code), [Blueprint YAML reference](https://render.com/docs/blueprint-spec), and [Key Value](https://render.com/docs/key-value).

## Platform configuration

- Render Blueprint: `06-lab-complete/render.yaml`
- Railway fallback: `06-lab-complete/railway.toml`

Cả hai cấu hình health check /health, bind PORT do platform cấp và giữ secret ngoài source. Render Blueprint tham chiếu Redis connection string bằng biến môi trường.

## Environment variables

Compose injects PORT=8000 và REDIS_URL=redis://redis:6379/0. Local `.env` bị ignore bởi Git và loại khỏi Docker build context; không stage file này. Các biến ứng dụng gồm AGENT_API_KEY, ENVIRONMENT, RATE_LIMIT_PER_MINUTE, DAILY_BUDGET_USD và MONTHLY_BUDGET_USD.

## Runtime verification

- Thiếu hoặc sai X-API-Key: 401; key đúng: 200.
- Rate limit Redis: 429 sau 5 request trong checker; restart agent vẫn bị 429.
- Cost guard budget 0.000001 USD: 402 ở request đầu.
- Redis down: /health 200 và /ready 503.
- SIGTERM trong Linux container: request đang chạy trả 200 và process exit code 0.
- Docker stop: exit code 0 sau 0,8 giây.

## Benchmark verification

Observability stack chạy bằng Compose project day14-benchmark gồm 2 agent replicas, Nginx, Prometheus, Grafana, Jaeger và Locust. Eval API v2 đạt 23/23 (100%) và quality gate PASS. Load-test concurrency, tail latency, scale 1/3 và Locust đã được lưu trong reports/ và benchmark-results/; số liệu chi tiết nằm ở BENCHMARK_REPORT.md.

Smoke verification: Prometheus ready 200, Grafana health 200, Jaeger UI 200, agent metrics có output; promtool test rules SUCCESS. Output ở `reports/observability-smoke.txt` và `reports/promtool-alert-rules.txt`. Chaos test đã làm hai alert thật chuyển sang firing; kết quả và thời gian nằm trong `reports/alert-chaos-summary.json` và `reports/alert-chaos-observations.txt`.

## Evidence files

- `reports/production-readiness-restored.txt`
- `reports/checker-before-restore.diff`, `reports/production-readiness-before-restore.txt`, `reports/checker-restore-provenance.json`
- `reports/docker-compose-build.txt`
- `reports/eval_v1.json`, `eval_v2.json`, `eval_v2_fixed.json`
- `reports/load_v2_c1.json`, `load_v2_c10.json`, `load_v2_c50.json`, `load_v2_c100.json`
- `reports/load_v2_slow_0.json`, `load_v2_slow_0.03.json`, `load_v2_slow_0.1.json`
- `reports/scale_1.json`, `scale_3.json`
- `reports/locust-v2-final.txt`
- `benchmark-results/v2_locust_final_stats.csv`, `scale_1_stats.csv`, `scale_3_stats.csv` và các CSV liên quan
- `reports/trace-log-correlation.json`, `reports/alert-chaos_stats.csv`
- `reports/alert-chaos-summary.json`, `reports/alert-chaos-observations.txt`
- `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`
- `screenshots/grafana-dashboard.png`, `jaeger-slow-trace.png`, `jaeger-error-trace.png`, `prometheus-alert-firing.png`

Không dùng apt-get trong WSL; dependency và checker runtime đều được cài/chạy trong các image/container Linux của Docker.
