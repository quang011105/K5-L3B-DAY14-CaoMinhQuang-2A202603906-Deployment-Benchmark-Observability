# Benchmark & Observability Report — Day 14

**Họ tên:** Cao Minh Quang  
**MSSV:** 2A202603906  
**Lớp:** K5-L3B  
**Ngày chạy:** 2026-11-26  
**Môi trường:** Windows 11 + WSL2 Ubuntu (Python 3.12.3, venv `~/.venvs/day14`), Docker Desktop 28.0.1  

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | ≤ 500 ms | Đảm bảo 95% người dùng nhận phản hồi trong dưới nửa giây (retrieval ~20ms + LLM base ~120-180ms), tránh trải nghiệm chờ đợi. |
| Error rate `/ask` | ≤ 2.0 % | Cho phép một phần nhỏ lỗi upstream tạm thời (`MOCK_ERROR_RATE=0.01` mặc định) nhưng vẫn giữ độ tin cậy cao cho hệ thống. |
| Accuracy trên golden dataset | ≥ 85 % (mục tiêu sau sửa KB: 100 %) | Đảm bảo agent trả lời chính xác kiến thức cốt lõi và không bị regression trước khi deploy lên production. |

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

### 2.1 Concurrency vs latency (agent v2)

Chạy `python load_test.py --url http://localhost:8002 --requests 300 --concurrency <c>` (300 requests mỗi mức):

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.07 | 192.7 | 226.4 | 1708.0 | 2.00% | ✅ PASS |
| 10 | 36.23 | 192.2 | 228.9 | 1699.7 | 1.00% | ✅ PASS |
| 50 | 103.78 | 198.7 | 272.4 | 1731.8 | 0.67% | ✅ PASS |
| 100 | 59.92 | 333.2 | 2837.6 | 3586.7 | 0.33% | ❌ FAIL |

**Nhận xét:** RPS **không** tăng tuyến tính mãi theo concurrency. Từ concurrency 1 → 10 → 50, vì tác vụ là async I/O (`asyncio.sleep`), RPS tăng mạnh từ `4.07` lên `36.23` rồi `103.78 req/s` trong khi p95 vẫn giữ ở mức `226–272 ms`. Tuy nhiên khi tăng lên concurrency `100`, event loop / single-process uvicorn bị quá tải context-switching và xếp hàng (queuing), làm RPS tụt xuống `59.92 req/s` và p95 vọt lên `2837.6 ms` (FAIL SLO ≤ 500ms).

### 2.2 Tail latency

Chạy `python load_test.py --url http://localhost:8002 --requests 300 --concurrency 20` với 3 mức `MOCK_SLOW_RATE`:

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 | 194.7 | 223.0 | 246.2 |
| 0.03 (mặc định) | 243.2 | 248.2 | 1700.7 |
| 0.1 | 408.3 | 1702.2 | 1717.8 |

**Nhận xét:** **p99** (và **p95** khi tỉ lệ slow ≥ 5–10%) nhạy nhất với các request chậm bất thường: ở `MOCK_SLOW_RATE=0.03`, `avg` chỉ tăng nhẹ từ `194.7 ms` lên `243.2 ms` (trông vẫn bình thường), nhưng `p99` đã nhảy vọt từ `246.2 ms` lên `1700.7 ms` (~7 lần). Đến `MOCK_SLOW_RATE=0.1`, `avg` vẫn dưới `500 ms` (`408.3 ms`), nhưng cả `p95` (`1702.2 ms`) lẫn `p99` (`1717.8 ms`) đều vượt ngưỡng 1.7 giây. Vì vậy không nên đặt SLO theo `average`, vì `average` bị làm phẳng bởi đa số request nhanh và che giấu trải nghiệm tệ của nhóm user gặp tail latency.

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3% (1/23) | 91.3% (21/23) | 100.0% (23/23) |
| Avg tokens / câu | 57.0 | 109.0 | 113.7 |
| Tổng cost (USD) | $0.000403 | $0.000759 | $0.000791 |
| Cost / câu đúng (USD) | $0.00040275 | $0.00003616 | $0.00003439 |
| Quality gate | ❌ FAIL | ✅ PASS (≥80%) | ✅ PASS (≥100%) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| `security-02` | `token`, `hết hạn`, `chữ ký` | Thêm entry `(["jwt", "api key", "xác thực"], ...)` vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` giải thích JWT là token có thời gian hết hạn và chữ ký số. |
| `scaling-03` | `cpu`, `memory`, `custom metrics` | Thêm entry `(["kubernetes", "hpa"], ...)` vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` mô tả HPA scale theo CPU, memory và custom metrics. |

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**
- **Chất lượng:** v2 (có RAG retrieval) tăng accuracy từ `4.3%` lên `91.3%` (và `100.0%` sau khi bổ sung KB).
- **Latency & Token/Cost:** Do v2 thêm bước retrieval và đưa context vào prompt, `avg_tokens` tăng gần gấp đôi (`57.0` → `109.0` → `113.7`), kéo tổng cost tăng từ `$0.000403` lên `$0.000791` và latency p95 tăng nhẹ từ `190.0 ms` lên `225.8 ms`.
- **Hiệu quả thực tế (`cost_per_correct_usd`):** Dù tổng cost của v2 cao hơn gần 2 lần, nhưng **chi phí trên mỗi câu trả lời đúng** của v2 (`$0.00003439`) lại **rẻ hơn ~11.7 lần** so với v1 (`$0.00040275`), vì v1 trả lời sai tới 22/23 câu.

---

## 4. Observability stack (production)

### 4.1 Screenshot

- [x] Dashboard Grafana khi đang có tải (thấy rõ Golden Signals): [grafana_dashboard.png](screenshots/grafana_dashboard.png)
- [x] Một trace chậm trong Jaeger (thấy span nào chiếm thời gian): [jaeger_slow_trace.png](screenshots/jaeger_slow_trace.png)
- [x] Một trace lỗi trong Jaeger (có event `exception`): [jaeger_error_trace.png](screenshots/jaeger_error_trace.png)
- [x] Trang Alerts của Prometheus với ít nhất 1 alert đang **firing**: [prometheus_alerts_firing.png](screenshots/prometheus_alerts_firing.png)

### 4.2 Thí nghiệm "phá hệ thống"

*(Đã kiểm chứng trực tiếp alert rule bằng `promtool test rules /p/alert_rules_test.yml` → `SUCCESS`, và chạy thực nghiệm live cho **D** (`AgentInstanceDown` firing) và **B** (`AgentHighLatencyP95` quan sát ở trạng thái `pending` tại `1.573s`); các ngưỡng thời gian của A, B, C tham chiếu từ `prometheus/alert_rules.yml`.)*

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | `AgentHighErrorRate` (`> 5%`) | `for: 1m` (theo rule) | `Error rate` & `Requests/s theo status code` (`503`) |
| B | `MOCK_SLOW_RATE=0.3` | `AgentHighLatencyP95` (`> 1s`) | `for: 2m` (đã thấy `pending` ở `1.573s`) | `Latency /ask — p50 / p95 / p99` |
| C | `LLM_MODEL=mock-llm-large` | `LLMCostBurnRateHigh` (`> $2/giờ`) | `for: 2m` (theo rule) | `Cost burn rate (USD/giờ)` & `LLM cost` |
| D | `docker pause` 1 instance | `AgentInstanceDown` (`up == 0`) | ~30s (`for: 30s`, **đã chụp firing**) | `Instances` (giảm 2 → 1) |
| E | `AGENT_VERSION=v1` | *(Không có alert)* | Không firing | `Retrieval hit ratio` về 0, `Tokens/s` giảm, bảng version đổi `v1` |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

- Các metric hạ tầng (CPU, RAM, HTTP 2xx, latency, error rate) đều xanh vì hệ thống vẫn trả HTTP 200 nhanh, nhưng chất lượng câu trả lời bị tụt nghiêm trọng. Để phát hiện sớm trong production cần:
  1. Chạy **eval tự động trên golden dataset** (`run_eval.py --min-accuracy ... --baseline ...`) làm quality gate trong CI/CD trước mỗi lần deploy.
  2. Giám sát **business/quality metrics** ở tầng ứng dụng (ví dụ `retrieval_hit_ratio`, tỷ lệ fallback/generic response, feedback thumbs-up/down của người dùng, hoặc chạy **online eval / LLM-as-judge** trên một mẫu traffic thực tế).

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất tìm được trong Jaeger + `docker compose logs agent`:

- `trace_id`: `64dc1a902a90a2b843c3d8449968bccd`
- Tổng thời gian: `1699.9 ms` (`1.7s` hiển thị trên Jaeger UI)
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (`1682.3 ms`, chiếm `99.0%` tổng thời gian; bước `agent.retrieve_context` chỉ mất `15.3 ms`)
- Dòng log tương ứng (grep theo `trace_id`):

```json
{"ts": "2026-11-26T08:55:12.897377+00:00", "level": "INFO", "service": "observable-agent", "instance": "9829be115b69", "event": "llm_call", "trace_id": "64dc1a902a90a2b843c3d8449968bccd", "span_id": "75f6122401b2b2e7", "request_id": "11987e554f3f", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 74, "output_tokens": 37, "cost_usd": 3.3e-05, "llm_ms": 1682.3}
{"ts": "2026-11-26T08:55:12.899005+00:00", "level": "INFO", "service": "observable-agent", "instance": "9829be115b69", "event": "http_request", "trace_id": "64dc1a902a90a2b843c3d8449968bccd", "span_id": "75f6122401b2b2e7", "request_id": "11987e554f3f", "method": "POST", "route": "/ask", "status": 200, "ms": 1699.9}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

Số liệu lấy từ `benchmark-results/scale_1_stats.csv` và `benchmark-results/scale_3_stats.csv` (dòng `POST /ask`):

| Số instance | RPS (`POST /ask`) | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | 105.29 | 190 | 240 | 1700 | 66 / 7102 (0.93%) |
| 3 | 59.36 | 190 | 240 | 1700 | 65 / 7103 (0.92%) |

**Giải thích kết quả:** Scale từ 1 lên 3 instance **không** cải thiện `p95` (`240 ms` ở cả 2 lần chạy) và `p99` (`1700 ms`). Lý do:
1. **Nút thắt nằm ở lời gọi LLM upstream (`mock-llm-small`):** Mỗi request đều chờ `asyncio.sleep` ~120–180ms (và ~1.7s cho tail latency), nên `p50/p95/p99` bị chi phối bởi latency của LLM chứ không phải CPU của FastAPI.
2. **Async I/O trên 1 instance đã chịu được 100 concurrent users:** `uvicorn` bất đồng bộ phục vụ 100 user trên 1 container mà chưa bão hòa; khi chạy 3 container trên cùng 1 máy local Docker Desktop (mỗi container giới hạn 0.5 CPU), overhead chuyển ngữ cảnh và chia sẻ tài nguyên làm RPS thực tế không tăng tuyến tính (65.76 req/s tổng so với 116.49 req/s tổng ở bản 1 instance).

---

## 6. Kết luận

- **3 điều học được về benchmark & observability:**
  1. **p95/p99 quan trọng hơn average:** `average` che giấu tail latency; trong test `MOCK_SLOW_RATE=0.1`, `avg` vẫn là `408ms` nhưng `p95` đã vọt lên `1702ms`.
  2. **Observability hạ tầng không bắt được lỗi chất lượng:** Hệ thống vẫn trả HTTP 200 và xanh toàn bộ dashboard ngay cả khi đổi sang `v1` (accuracy tụt từ 100% xuống 4.3%) — bắt buộc phải có **eval trên golden dataset** làm quality gate.
  3. **3 trụ cột Metrics – Traces – Logs liên kết chặt chẽ:** Dashboard Grafana báo latency tăng → mở Jaeger tìm trace chậm (`64dc1a90...`) thấy span `chat mock-llm-small` chiếm 99% thời gian → grep `trace_id` trong log để xem chính xác `input_tokens`, `output_tokens`, `cost_usd`.
- **Nếu đưa agent này lên production thật, sẽ thêm metric / alert:**
  - Alert cho **tỷ lệ lỗi từ phía Nginx/Load Balancer** (ví dụ HTTP `502`/`504` khi upstream agent treo mà agent không tự ghi nhận được).
  - Metric **retrieval hit ratio / empty context rate** và **tổng chi phí tích lũy theo ngày** (kết hợp Redis cost guard alert khi đạt 80% budget).
  - **Synthetic monitoring** (health/ask probe định kỳ từ bên ngoài) + **online eval** trên mẫu traffic thật.

