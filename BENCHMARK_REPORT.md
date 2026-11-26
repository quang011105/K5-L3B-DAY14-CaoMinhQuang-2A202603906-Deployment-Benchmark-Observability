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

## 4. Observability stack (production) — *(Sẽ hoàn thiện ở CP8)*

### 4.1 Screenshot

- [ ] Dashboard Grafana khi đang có tải (thấy rõ Golden Signals)
- [ ] Một trace chậm trong Jaeger (thấy span nào chiếm thời gian)
- [ ] Một trace lỗi trong Jaeger (có event `exception`)
- [ ] Trang Alerts của Prometheus với ít nhất 1 alert đang **firing**

### 4.2 Thí nghiệm "phá hệ thống"

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | | | |
| B | `MOCK_SLOW_RATE=0.3` | | | |
| C | `LLM_MODEL=mock-llm-large` | | | |
| D | `docker pause` 1 instance | | | |
| E | `AGENT_VERSION=v1` | | | |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

*(Sẽ điền ở CP8)*

### 4.3 Debug bằng trace

*(Sẽ điền ở CP8)*

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút) — *(Sẽ điền ở CP8)*

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | | | | | |
| 3 | | | | | |

---

## 6. Kết luận — *(Sẽ điền sau CP8)*
