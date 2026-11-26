# Day 14 Lab — Mission Answers

> Đã kiểm chứng đến ngày 2026-11-27 trên Docker Desktop mới cài: Docker Engine 29.9.3, Compose 5.7.1, Linux containers. Không dùng `apt-get` trong WSL; mọi runtime/eval/load-test bên dưới chạy trong container.

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns trong `01-localhost-vs-production/develop/app.py`

1. `OPENAI_API_KEY` và `DATABASE_URL` nằm trực tiếp trong source, có thể làm lộ credential.
2. `DEBUG` và `MAX_TOKENS` là hằng số thay vì cấu hình theo môi trường.
3. `print` dùng cho log request/response và có thể làm lộ API key.
4. Không có `/health` và `/ready` cho liveness/readiness.
5. Uvicorn bind `localhost`, nên container không nhận traffic bên ngoài.
6. Port cố định `8000`, không đọc `PORT` của platform.
7. `reload=True` phù hợp development nhưng không phù hợp production.

### Exercise 1.2–1.3: So sánh

| Feature | Develop | Production | Vì sao quan trọng |
|---|---|---|---|
| Secrets/config | Hard-code | Environment variables | Đổi cấu hình mà không sửa code và không commit secret |
| Logging | `print` | JSON, không ghi key | Truy vấn được và tránh lộ credential |
| Bind/port | `localhost:8000` | `0.0.0.0` + `PORT` | Nhận traffic ngoài container/cloud |
| Health | Không có | `/health` + `/ready` | Phân biệt process sống với dependency sẵn sàng |
| Shutdown | Không quản lý | Lifespan/Uvicorn | Drain request đang chạy trước khi thoát |

## Part 2: Docker

### Exercise 2.1

Dockerfile final dùng `python:3.11-slim`, `/app`, copy `requirements.txt` trước để cache dependency layer, chạy bằng user `agent`, có `HEALTHCHECK` và `CMD` Uvicorn.

### Exercise 2.2–2.4 — kết quả thật

- `docker compose -p k5-day14-final -f 06-lab-complete/docker-compose.yml up -d --build` hoàn tất; agent và Redis đều `healthy`.
- Redis publish loopback `127.0.0.1:16379->6379` (host 6379 đang bận); agent dùng `redis://redis:6379/0` trên Compose network.
- Checker đo image production **274 MB**, dưới ngưỡng 500 MB; `/health` trong container trả 200; `docker stop` exit code 0 sau 0,8 giây.
- Bằng chứng: `reports/docker-compose-build.txt` và `reports/production-readiness-container.txt`.

## Part 3: Cloud Deployment

- Blueprint chính: `render.yaml` ở repo root (`rootDir: 06-lab-complete`), đồng bộ với `06-lab-complete/render.yaml`; Railway fallback: `06-lab-complete/railway.toml`.
- Public service `day14-agent` đã deploy thành công và Live tại https://day14-agent-gu5u.onrender.com (Render deploy commit `29aeb0f`). Render Blueprint khai báo web service cùng Redis, sinh `AGENT_API_KEY` và nối `REDIS_URL` từ Redis service.
- Kiểm chứng PowerShell trên URL thật: `GET /health` → **200** `{"status":"ok"}`; `GET /ready` → **200** `{"ready":true,"status":"ready"}`; `POST /ask` thiếu `X-API-Key` → **401** `{"detail":"Invalid or missing API key"}`; `POST /ask` có key hợp lệ → **200** với câu trả lời và usage `input_tokens=1`, `output_tokens=15`, `cost_usd=9.15e-06`.
- Lệnh POST có key dùng secure input đã che; không ghi API key vào source, báo cáo hay ảnh chụp. Bằng chứng deploy và API checks: `screenshots/dashboard.png`, `screenshots/running.png`, `screenshots/test.png`.
- Railway TOML chỉ khai báo build Dockerfile, health check và restart policy; Redis và API key cần cấu hình riêng trên Railway.
- Cloud Build pipeline trong `03-cloud-deployment/production-cloud-run/cloudbuild.yaml`: chạy pytest, build/tag image, push lên Container Registry, rồi deploy Cloud Run. `service.yaml` cấu hình 1–10 instances, concurrency 80, tài nguyên, probes và lấy API key từ Secret Manager.

## Part 4: API Security

- Checker runtime xác nhận thiếu/sai `X-API-Key` trả **401**, key đúng trả **200**.
- Redis sliding-window limiter trả **429 sau 5 request thành công** khi `RATE_LIMIT_PER_MINUTE=5`; restart agent vẫn bị 429, chứng minh state nằm trong Redis.
- Cost guard với budget `0.000001 USD` trả **402 ở request đầu tiên**.
- Các kết quả nằm trong `reports/production-readiness-container.txt`; không có secret thật trong source hoặc report.

## Part 5: Scaling & Reliability

- `/health` vẫn 200 khi Redis down; `/ready` trả 503.
- Bài graceful shutdown trong Linux container gửi SIGTERM trong lúc có request: request trả 200 và process exit code 0.
- State rate-limit giữ qua restart nhờ Redis; benchmark scale 1/3 replica được đo qua Nginx.
- Nginx round-robin phân phối tới các container `agent`; Prometheus scrape metrics riêng từng instance.

## Part 6: Final Project

- `06-lab-complete/` có env config, API-key auth, Redis limiter/cost guard, liveness/readiness, JSON logs, graceful shutdown, Docker multi-stage/non-root/healthcheck, Compose agent+Redis và Render/Railway config.
- Checker gốc được khôi phục nguyên bản từ Git và chạy trong Linux container Python 3.11 với Docker socket, host network; Redis truy cập tại `redis://127.0.0.1:16379/0`.
- Lệnh: `python check_production_ready.py --redis-url redis://127.0.0.1:16379/0`.
- Kết quả: **PASS 12/12 tiêu chí, 43/43 checks passed**. Không cài gì trong WSL.
- Output: `reports/production-readiness-restored.txt`; diff và log từ lần chạy checker đã sửa được lưu riêng để đối chiếu.

## Part 7: Benchmark & Observability

- Eval qua API thật `http://nginx` trên 23 câu golden:
  - v1: **1/23 (4,3%)**, p50 167,2 ms, p95 1500,3 ms, 56,3 token/câu, $0,000393.
  - v2: **23/23 (100%)**, p50 197,9 ms, p95 217,8 ms, 114,9 token/câu, $0,000801; quality gate ≥80% **PASS**, regression 0, cải thiện 22 câu.
  - Artifact chuẩn: `reports/eval_v1.json`, `eval_v2.json`, `eval_v2_fixed.json`; v2 lấy trực tiếp từ `reports/eval_v2_api.json`.
- Load-test 300 request qua Nginx: concurrency 1/10/50/100 lần lượt đạt 4,77/34,28/111,32/72,88 RPS; p95 lần lượt 220,2/254,5/262,6/2367,7 ms. Ba mức đầu đạt p95 SLO 500 ms; c=100 fail p95 SLO, được giữ nguyên trong report.
- Tail latency, 300 request/concurrency 20, `MOCK_SLOW_RATE=0/0,03/0,1`: p95 **217,9/229,8/1700,2 ms**, error rate đều 0%; mức 0,1 fail p95 SLO.
- Scaling 300 request/concurrency 20: 1 replica **60,96 RPS, p95 339,0 ms, 1,00% lỗi**; 3 replicas **63,47 RPS, p95 229,1 ms, 0,67% lỗi**.
- Locust headless 30 users, ramp 5/s, 30 giây: CSV cuối ghi **570 request**, gồm 524 POST `/ask` và 46 GET `/health`; có 5 lỗi `/ask` (0,95% endpoint, 0,88% tổng), median 190 ms, p95 220 ms, max 1712 ms. CSV cuối là nguồn chuẩn; console summary cũ không dùng để tính. Artifact: `benchmark-results/v2_locust_final_*.csv`.
- Observability stack thực sự chạy: 2 agent replicas, Nginx, Prometheus, Grafana, Jaeger, Locust. Prometheus ready 200, Grafana health 200, Jaeger UI 200, agent `/metrics` có output; `promtool test rules` **SUCCESS**.
- Thí nghiệm chaos thật với `MOCK_ERROR_RATE=0.25`, `MOCK_SLOW_RATE=0.50`, 50 users/10 users/s/180 giây: CSV có 4.452 request, 1.016 lỗi, p95 1.700 ms. `AgentHighErrorRate` firing sau khoảng 64 giây (26,2% tại lần poll đầu tiên báo firing); `AgentHighLatencyP95` firing sau khoảng 124 giây (p95 khoảng 1,93 giây). Thời điểm và trạng thái được lưu trong `reports/alert-chaos-observations.txt`, `reports/alert-chaos-summary.json` và CSV Locust.
- Ảnh local đã chụp: `screenshots/grafana-dashboard.png`, `jaeger-slow-trace.png`, `jaeger-error-trace.png`, `prometheus-alert-firing.png`. Trace ID của trace chậm/lỗi khớp JSON log trong `reports/trace-log-correlation.json`.
- Ba ảnh triển khai public (`dashboard.png`, `running.png`, `test.png`) đã được lưu trong `screenshots/`; test screenshot che API key.

- Locust scaling riêng, cùng cấu hình 30 users/ramp 5/s/30 giây: 1 replica có 564 request, 8 lỗi, 19,38 RPS, p95 230 ms; 3 replicas có 548 request, 4 lỗi, 18,86 RPS, p95 220 ms. CSV: `benchmark-results/scale_1_stats.csv`, `scale_3_stats.csv`.

## AI log

- AI hỗ trợ hoàn thiện Part 6, retrieval KB và benchmark wiring.
- Kiểm chứng cuối gồm Docker Compose build, checker gốc PASS 12/12 trong Linux container, API smoke, eval v1/v2, load-test concurrency/tail/scaling, Locust, Prometheus/Grafana/Jaeger smoke, fault injection làm hai alert firing, ảnh observability, đối chiếu trace ID với JSON log, và deploy Render public đã xác minh tại https://day14-agent-gu5u.onrender.com với ba ảnh dashboard/running/test.
