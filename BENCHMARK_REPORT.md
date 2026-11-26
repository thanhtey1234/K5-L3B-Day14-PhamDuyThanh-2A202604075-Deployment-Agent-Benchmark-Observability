# Benchmark & Observability Report — Day 14

**Ngày chạy:** benchmark chính 2026-11-26; chaos/trace evidence 2026-11-27 (+07)

**Môi trường:** Docker Desktop 4.100.1, Docker Engine 29.9.3 (desktop-linux), Compose 5.7.1; benchmark agent chạy Linux containers trên Windows host.

**Endpoint đo:** http://nginx trong network day14-benchmark_obs_net; Nginx publish localhost:8080.
**Artifact:** JSON/log ở `reports/`, Locust CSV ở `benchmark-results/`. Tên chuẩn là bản sao trực tiếp từ JSON đo thật; nguồn eval v2 là `reports/eval_v2_api.json`.

## 1. SLO

| SLI | SLO | Kết quả dùng cho quality gate |
|---|---:|---|
| p95 latency /ask | ≤ 500 ms | Có thể fail ở tải cao/fault injection |
| Error rate /ask | ≤ 2% | Tải chuẩn nằm trong ngưỡng |
| Golden accuracy | ≥ 80% | v2 đạt 100% |

## 2. Benchmark hiệu năng

### 2.1 Concurrency vs latency — 300 request, v2, MOCK_SLOW_RATE=0.03, MOCK_ERROR_RATE=0.01

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO p95 |
|---:|---:|---:|---:|---:|---:|---|
| 1 | 4.77 | 191.1 | 220.2 | 1696.7 | 0.67% | PASS |
| 10 | 34.28 | 193.5 | 254.5 | 1702.7 | 0.67% | PASS |
| 50 | 111.32 | 197.9 | 262.6 | 1706.4 | 1.33% | PASS |
| 100 | 72.88 | 314.5 | 2367.7 | 2558.0 | 0.67% | **FAIL** |

JSON chuẩn: `reports/load_v2_c1.json`, `load_v2_c10.json`, `load_v2_c50.json`, `load_v2_c100.json`; mỗi file là bản sao của JSON `load_concurrency_*.json`.

### 2.2 Tail latency — 300 request, concurrency 20, MOCK_ERROR_RATE=0

| MOCK_SLOW_RATE | RPS | avg (ms) | p95 (ms) | p99 (ms) | Error rate | SLO p95 |
|---:|---:|---:|---:|---:|---:|---|
| 0 | 100.84 | 191.7 | 217.9 | 228.9 | 0% | PASS |
| 0.03 | 62.03 | 243.7 | 229.8 | 1699.1 | 0% | PASS |
| 0.1 | 44.74 | 375.4 | 1700.2 | 1718.4 | 0% | **FAIL** |

JSON chuẩn: `reports/load_v2_slow_0.json`, `load_v2_slow_0.03.json`, `load_v2_slow_0.1.json`; đây là bản sao của JSON `tail_slow_*.json`. Slow requests kéo p99/p95 tăng mạnh khi rate đạt 10%.

## 3. Benchmark chất lượng — eval qua API thật

Dataset có 23 câu; lệnh gọi qua Nginx tới các container agent, có X-API-Key.

| Chỉ số | Agent v1 | Agent v2 sau sửa KB |
|---|---:|---:|
| Accuracy | 4,3% (1/23) | **100% (23/23)** |
| p50 latency | 167,2 ms | 197,9 ms |
| p95 latency | 1500,3 ms | 217,8 ms |
| Avg tokens/câu | 56,3 | 114,9 |
| Tổng cost | $0,000393 | $0,000801 |
| Cost/câu đúng | $0,00039315 | $0,00003482 |
| Quality gate ≥80%, không regression | Reference fail | **PASS; 0 regression, 22 câu cải thiện** |

Artifact chuẩn: `reports/eval_v1.json`, `eval_v2.json`, `eval_v2_fixed.json`; v2 p50/p95 lấy từ nguồn duy nhất `reports/eval_v2_api.json` (197.9/217.8 ms).

Trade-off quan sát được: v2 dùng nhiều token và tổng cost cao hơn, nhưng accuracy tăng từ 4,3% lên 100% và p95 eval giảm mạnh nhờ retrieval/KB.

## 4. Benchmark scaling

300 request, concurrency 20, v2, cấu hình mặc định MOCK_SLOW_RATE=0.03, MOCK_ERROR_RATE=0.01.

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---:|---:|---:|---:|---:|---:|
| 1 | 60.96 | 198.5 | 339.0 | 1719.3 | 3/300 (1.00%) |
| 3 | 63.47 | 195.0 | 229.1 | 1711.8 | 2/300 (0.67%) |

Artifact của load-test: `reports/scale_1.json`, `reports/scale_3.json`. Scale 3 giảm tail p95 khoảng 110 ms trong lần đo này; throughput không tăng tuyến tính vì mock LLM latency và fault injection.

Locust scaling riêng (30 users, ramp 5/s, 30 giây, qua Nginx); CSV là lượt chạy thật ở từng số replica:

| Replicas | Requests | Failures | RPS | Median (ms) | p95 (ms) | Max (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 564 | 8 (1.42%) | 19.38 | 190 | 230 | 1713 |
| 3 | 548 | 4 (0.73%) | 18.86 | 190 | 220 | 1722 |


## 5. Locust và observability

Lượt benchmark CSV cuối chạy headless trong container Locust: 30 users, ramp 5 users/s, 30 giây, host http://nginx.

- CSV Locust cuối (nguồn chuẩn duy nhất): **570 request**, gồm 524 POST /ask và 46 GET /health.
- /ask: 5 lỗi 503 (0,95% trên /ask), median 190 ms, p95 220 ms, max 1712 ms.
- Aggregated: 5 lỗi/570 request (0,88%); lỗi là fault injection 1% từ mock.
- CSV: benchmark-results/v2_locust_final_stats.csv, v2_locust_final_stats_history.csv, v2_locust_final_failures.csv, v2_locust_final_exceptions.csv.

Stack đã được xác nhận bằng HTTP/container:

| Thành phần | Kiểm chứng |
|---|---|
| Nginx | localhost:8080/health 200 |
| Prometheus | /-/ready 200; targets API trả success |
| Grafana | /api/health 200, database ok, version 13.2.4 |
| Jaeger | UI localhost:16686/ 200 |
| Agent metrics | /metrics trả Prometheus exposition text |
| Alert rules | promtool test rules **SUCCESS** (reports/promtool-alert-rules.txt) |

Prometheus/Grafana/Jaeger smoke output: `reports/observability-smoke.txt`. Chaos run thật dùng `MOCK_ERROR_RATE=0.25`, `MOCK_SLOW_RATE=0.50`, 50 users, ramp 10 users/s trong 180 giây. CSV cuối là nguồn chuẩn: 4.452 request tổng (4.015 POST /ask, 437 GET /health), 1.016 lỗi /ask (25,30%), p95 /ask 1.700 ms, max 1.778 ms.

| Alert | Ngưỡng | Giá trị quan sát | Bắt đầu pending | Firing quan sát lần đầu | Thời gian tới firing |
|---|---:|---:|---|---|---:|
| AgentHighErrorRate | lỗi > 5%, for 1m | 26,15% | 00:04:57.402 +07 | 00:06:01.317 +07 | 63,9 s |
| AgentHighLatencyP95 | p95 > 1 s, for 2m | 1,933 s | 00:04:57.402 +07 | 00:07:01.481 +07 | 124,1 s |

Ảnh `screenshots/prometheus-alert-firing.png` cho thấy cả hai alert đang firing. Trace chậm (1,7 s) và trace lỗi (HTTP 503) có ảnh riêng ở `screenshots/jaeger-slow-trace.png` và `jaeger-error-trace.png`. Trace IDs lần lượt là `78a7a91e698193ff2b2b26850f2fecd0` và `0242c012052dfadf5fed11bffed99201`; cả hai khớp JSON log theo `reports/trace-log-correlation.json`. Grafana dashboard có tải được lưu ở `screenshots/grafana-dashboard.png`.

Sau khi thu bằng chứng, stack được phục hồi về mặc định (`MOCK_ERROR_RATE=0.01`, `MOCK_SLOW_RATE=0.03`) và 2 agent replicas khỏe mạnh. Thời gian firing tính từ `activeAt` trong Prometheus đến lần poll đầu tiên thấy `firing`; bước polling là 10 giây.

## 6. Kết luận

1. v2 đạt quality gate 100% và không regression so với v1; chi phí/câu đúng thấp hơn dù tổng prompt dài hơn.
2. Tải 1–50 concurrency giữ p95 dưới 500 ms; c=100 và slow-rate 10% vi phạm p95, cho thấy cần capacity planning và theo dõi tail latency.
3. Scale 3 cải thiện p95 so với 1 replica nhưng không tăng RPS tuyến tính; mock LLM là nút thắt chính.

Các metric nên giữ khi triển khai thật: p95/p99 theo route, error rate theo status, in-flight requests, LLM latency/tokens/cost, instance availability và quality-gate accuracy.
