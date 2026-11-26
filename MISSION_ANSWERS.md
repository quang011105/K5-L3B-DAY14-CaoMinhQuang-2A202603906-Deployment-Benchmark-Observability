# Day 14 Lab - Mission Answers

> **Họ và tên:** Cao Minh Quang  
> **MSSV:** 2A202603906  
> **Lớp:** K5-L3B  

---

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns phát hiện trong `01-localhost-vs-production/develop/app.py`

1. **Hardcode secret trong source code** (`develop/app.py` dòng 17–18):
   - `OPENAI_API_KEY = "sk-hardcoded-fake-key-never-do-this"`
   - `DATABASE_URL = "postgresql://admin:password123@localhost:5432/mydb"`
   - *Nguy hiểm:* Đẩy lên Git sẽ làm lộ key/mật khẩu ngay lập tức.
   - *Cách `production` đã sửa:* Đọc từ biến môi trường qua `os.getenv(...)` trong `production/config.py` (dòng 27, 32) và kiểm tra bắt buộc khi `ENVIRONMENT=production` (dòng 42–43).
2. **Không có quản lý cấu hình tập trung theo môi trường** (`develop/app.py` dòng 21–22):
   - `DEBUG = True`, `MAX_TOKENS = 500` được gán cứng.
   - *Cách `production` đã sửa:* Tập trung toàn bộ vào `Settings` dataclass trong `production/config.py` (dòng 14–50), hỗ trợ đổi cấu hình giữa `development`/`staging`/`production` mà không sửa code.
3. **Dùng `print()` thay cho structured logging và làm lộ secret ra log** (`develop/app.py` dòng 33–34, 38):
   - `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` in thẳng API key ra stdout.
   - *Cách `production` đã sửa:* Dùng `logging` với format JSON (`production/app.py` dòng 28–32) và chỉ log metadata như `question_length`, `client_ip` (`production/app.py` dòng 111–115), tuyệt đối không log secret.
4. **Không có health check / readiness endpoint** (`develop/app.py` dòng 42–43):
   - Platform (Docker, Railway, Render, Kubernetes) không biết app còn sống hay đã sẵn sàng nhận traffic để tự restart hoặc route request.
   - *Cách `production` đã sửa:* Bổ sung `GET /health` (liveness probe, dòng 135–149) và `GET /ready` (readiness probe trả `503` khi chưa sẵn sàng, dòng 152–161) trong `production/app.py`.
5. **Bind `host="localhost"`, `port=8000` cứng và bật `reload=True`** (`develop/app.py` dòng 49–54):
   - `host="localhost"` chỉ nhận kết nối nội bộ, không truy cập được từ ngoài container; `port=8000` cứng bỏ qua biến `PORT` do cloud inject; `reload=True` tốn tài nguyên và không an toàn trên production.
   - *Cách `production` đã sửa:* Đọc `HOST` (mặc định `0.0.0.0`) và `PORT` (mặc định `8000`) từ env, chỉ bật `reload` khi `settings.debug=True` (`production/app.py` dòng 194–199).
6. **Không xử lý Graceful Shutdown** (`develop/app.py`):
   - Khi nhận tín hiệu dừng container, server tắt đột ngột làm rớt các request đang xử lý dở.
   - *Cách `production` đã sửa:* Đăng ký `signal.signal(signal.SIGTERM, handle_sigterm)` (`production/app.py` dòng 180–189) và `lifespan` context manager (`production/app.py` dòng 39–68) để hạ cờ `is_ready = False` và cho request in-flight hoàn thành trước khi thoát.

---

### Exercise 1.2: Kết quả chạy bản `develop`

Chạy `python app.py` trong `01-localhost-vs-production/develop` và gọi `curl -sS -i -X POST "http://localhost:8000/ask?question=Hello"`:

```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:16:13 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

---

### Exercise 1.3: So sánh `develop` vs `production`

Chạy bản `production` với `.env` copy từ `.env.example` và kiểm tra các endpoint:
- `GET /health`: `{"status":"ok","uptime_seconds":1.7,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:16:17.156674+00:00"}`
- `GET /ready`: `{"ready":true}`
- `POST /ask` (`{"question":"Hello"}`): `{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","model":"gpt-4o-mini"}`

| Feature | Develop (`develop/app.py`) | Production (`production/app.py`) | Tại sao quan trọng? |
|---|---|---|---|
| **Config & Secrets** | Hardcode `OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG`, `PORT` trong code | Đọc từ biến môi trường qua `Settings` (`config.py`), validate fail-fast khi thiếu `AGENT_API_KEY` ở production | Tránh lộ secret lên Git; dùng chung 1 codebase cho dev/staging/prod theo nguyên tắc 12-Factor. |
| **Health check** | Không có `/health` hay `/ready` | Có `GET /health` (liveness) và `GET /ready` (readiness, trả 503 khi chưa sẵn sàng) | Giúp cloud platform/load balancer biết khi nào container chết để restart và khi nào sẵn sàng để route traffic. |
| **Logging** | Dùng `print()` plain text, còn in cả `OPENAI_API_KEY` | Dùng `logging` format JSON có `time`, `level`, `msg`; không log secret | Log aggregator (Loki, Datadog...) parse được JSON dễ dàng để tìm kiếm, cảnh báo và không bị rò rỉ thông tin nhạy cảm. |
| **Shutdown** | Tắt đột ngột, không bắt `SIGTERM` | Bắt `SIGTERM` + `lifespan` hạ `is_ready = False` trước khi thoát | Khi rolling deploy hoặc scale down, các request đang xử lý không bị cắt ngang gây lỗi 502 cho người dùng. |
| **Network & Server** | `host="localhost"`, `port=8000`, `reload=True` | `host="0.0.0.0"`, `port=int(PORT)`, `reload=settings.debug` | `0.0.0.0` mới nhận được traffic từ ngoài container; đọc `PORT` để tương thích Railway/Render; tắt `reload` để ổn định. |

---

## Part 2: Docker

### Exercise 2.1: Dockerfile cơ bản (`02-docker/develop/Dockerfile`)

1. **Base image là gì?**
   - `python:3.11` (dòng 8) — bản Python đầy đủ kèm nhiều công cụ hệ thống, dung lượng lớn (~1 GB).
2. **Working directory là gì?**
   - `/app` (dòng 11, `WORKDIR /app`). Mọi lệnh `COPY`, `RUN`, `CMD` sau đó đều chạy tương đối trong `/app`.
3. **Tại sao `COPY requirements.txt` phải đứng trước `COPY . .` / `COPY app.py`?**
   - Để tận dụng **Docker layer cache**. `requirements.txt` ít thay đổi hơn source code; nếu đặt trước, khi sửa code (`app.py`), Docker dùng lại layer đã `pip install` từ cache mà không cần cài lại toàn bộ thư viện.
4. **`CMD` vs `ENTRYPOINT` khác nhau thế nào?**
   - `CMD` định nghĩa lệnh mặc định (hoặc tham số mặc định) khi container khởi động và **dễ bị ghi đè** khi truyền lệnh ở cuối `docker run <image> <command>`.
   - `ENTRYPOINT` cố định executable chính của container; các tham số truyền thêm khi `docker run` sẽ được nối vào sau `ENTRYPOINT` thay vì thay thế hoàn toàn.

---

### Exercise 2.2: Build và chạy container `my-agent:develop`

Build từ gốc repo: `docker build -f 02-docker/develop/Dockerfile -t my-agent:develop .` và chạy `docker run -d --rm -p 8000:8000 my-agent:develop`.

Kết quả test `curl -sS -i -X POST "http://localhost:8000/ask?question=What%20is%20Docker%3F"`:

```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:32:46 GMT
server: uvicorn
content-length: 103
content-type: application/json

{"answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!"}
```

---

### Exercise 2.3: Multi-stage build & So sánh kích thước image

- **Stage 1 (`builder` — `python:3.11-slim`):** Cài đặt build tools (`gcc`, `libpq-dev`) và chạy `pip install --no-cache-dir --user -r requirements.txt` để biên dịch/cài đặt thư viện vào `/root/.local`.
- **Stage 2 (`runtime` — `python:3.11-slim`):** Tạo user non-root `appuser`, chỉ `COPY --from=builder /root/.local /home/appuser/.local` cùng source code (`main.py`, `utils/mock_llm.py`), thêm `HEALTHCHECK` và chạy `uvicorn` bằng `appuser`.
- **Tại sao image nhỏ hơn?** Vì không dùng base image `python:3.11` đầy đủ, đồng thời loại bỏ hoàn toàn `gcc`, `libpq-dev`, `apt` cache và công cụ build ở Stage 1 khỏi image cuối cùng.

Kết quả đo bằng `docker images my-agent`:

```text
REPOSITORY   TAG        IMAGE ID       CREATED          SIZE
my-agent     advanced   63e35d82013b   3 seconds ago    240MB
my-agent     develop    07951223c7a8   37 seconds ago   1.67GB
```

- **Develop (`my-agent:develop`):** `1.67 GB` (~`1670 MB`)
- **Production (`my-agent:advanced`):** `240 MB`
- **Chênh lệch:** Giảm `1430 MB`, nhỏ hơn **85.6%** (`(1670 - 240) / 1670 × 100% ≈ 85.6%`).

### Exercise 2.4: Docker Compose stack (`02-docker/production/`)

**Sơ đồ kiến trúc các service:**

```text
Client (HTTP :80 / HTTPS :443)
   │
   ▼
[ nginx (nginx:alpine) ]  ──(network: internal)──▶  [ agent (FastAPI :8000) ]
   (Reverse proxy, rate limit 10r/s,                   │               │
    security headers)                                  ▼               ▼
                                             [ redis:7-alpine ]  [ qdrant:v1.9.0 ]
                                             (port 6379,         (port 6333,
                                              vol: redis_data)    vol: qdrant_data)
```

- Chỉ `nginx` mở port `80` và `443` ra ngoài host; `agent`, `redis`, `qdrant` nằm cô lập trong bridge network `internal` và giao tiếp qua tên service (`redis://redis:6379/0`, `http://qdrant:6333`). `agent` dùng `depends_on` với `condition: service_healthy` đợi `redis` và `qdrant` healthy trước khi khởi động.

**Kết quả test qua Nginx** (khởi chạy với `docker compose -p k5-day14-docker up -d --build`):
- `GET http://localhost/health`:
  ```http
  HTTP/1.1 200 OK
  Server: nginx
  X-Frame-Options: DENY
  X-Content-Type-Options: nosniff
  X-XSS-Protection: 1; mode=block

  {"status":"ok","uptime_seconds":1.0,"version":"2.0.0","timestamp":"2026-11-26T07:33:21.931504"}
  ```
- `POST http://localhost/ask` (`{"question":"Explain microservices"}`):
  ```http
  HTTP/1.1 200 OK
  Server: nginx

  {"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
  ```
(Sau khi test đã chạy `docker compose -p k5-day14-docker down -v` để dọn dẹp container và trả cổng.)

---

## Part 3: Cloud Deployment

### Exercise 3.1 / 3.2: Deploy Agent Part 6 (`06-lab-complete/`)
- **Nền tảng chính:** Render (Web Service Docker + Key Value Redis)
- **Public URL:** `https://k5-l3b-day14-caominhquang-2a202603906.onrender.com`
- **Kết quả 4 lệnh kiểm tra CP6:**
  - `GET /health` → `200` (`{"status":"ok","uptime_seconds":648.3,"environment":"production"}`)
  - `GET /ready` → `200` (`{"ready":true}`)
  - `POST /ask` (không có `X-API-Key`) → `401`
  - `POST /ask` (có `X-API-Key`) → `200` (`{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","cost_usd":2.1e-05}`)
- **Screenshots:** [dashboard.png](screenshots/dashboard.png), [running.png](screenshots/running.png), [test.png](screenshots/test.png)

### So sánh `railway.toml` vs `render.yaml` (`06-lab-complete/`)
- **Điểm giống nhau:** Đều khai báo cấu hình build bằng `Dockerfile` và đặt health check endpoint là `/health` để nền tảng tự động kiểm tra sức khỏe container khi deploy.
- **Điểm khác nhau:**
  - `railway.toml` dùng định dạng **TOML** tối giản (`[build] builder = "DOCKERFILE"`, `[deploy] healthcheckPath = "/health"`), chỉ mô tả cách build và healthcheck cho một service; biến môi trường và Redis được gắn trực tiếp trên Railway project (CLI hoặc dashboard).
  - `render.yaml` là **Blueprint (Infrastructure as Code)** dùng định dạng **YAML**, cho phép khai báo đầy đủ danh sách `services`, `runtime: docker`, `healthCheckPath: /health` và khai báo sẵn `envVars` (trong đó secret như `AGENT_API_KEY` dùng `generateValue: true` để Render tự sinh, hoặc `sync: false` như `REDIS_URL` để nhập tay trên dashboard mà không lộ vào Git).

### Exercise 3.3: Cloud Run CI/CD Pipeline (`03-cloud-deployment/production-cloud-run/`)
Pipeline trong `cloudbuild.yaml` tự động chạy khi push lên nhánh `main` qua 4 bước tuần tự (`waitFor`):
1. **`test` (`python:3.11-slim`):** Cài `requirements.txt` + `pytest` và chạy `pytest tests/ -v --tb=short` để chặn code lỗi trước khi build.
2. **`build` (`gcr.io/cloud-builders/docker`):** Build Docker image gắn tag `$COMMIT_SHA` và `latest` (tận dụng `--cache-from` để nhanh hơn).
3. **`push` (`gcr.io/cloud-builders/docker`):** Đẩy cả 2 tag lên Google Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **`deploy` (`gcr.io/cloud-builders/gcloud`):** Chạy `gcloud run deploy ai-agent` lên region `asia-southeast1` (`--min-instances=1`, `--max-instances=10`, `--memory=512Mi`, `--cpu=1`, nạp secret từ Secret Manager). File `service.yaml` định nghĩa cấu hình Knative/Cloud Run tương ứng (concurrency 80, `livenessProbe` `/health`, `startupProbe` `/ready`).

---

## Part 4: API Security

### Exercise 4.1: API Key Authentication (`04-api-gateway/develop/app.py`)

Chạy `AGENT_API_KEY=secret-key-123 python app.py` và test với `curl -i`:

1. **Không có API key (trả `401 Unauthorized`):**
```http
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 07:34:54 GMT
server: uvicorn
content-length: 67
content-type: application/json

{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```

2. **Sai API key (trả `403 Forbidden`):**
```http
HTTP/1.1 403 Forbidden
date: Thu, 26 Nov 2026 07:34:54 GMT
server: uvicorn
content-length: 29
content-type: application/json

{"detail":"Invalid API key."}
```

3. **Đúng API key `X-API-Key: secret-key-123` (trả `200 OK`):**
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:34:54 GMT
server: uvicorn
content-length: 122
content-type: application/json

{"question":"hello","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}
```

---

### Exercise 4.2 & 4.3: JWT Authentication & Rate Limiting (`04-api-gateway/production/app.py`)

1. **Lấy JWT token:** `POST /auth/token` với `{"username":"student","password":"demo123"}` (tài khoản `student` có giới hạn 10 request/phút). Token đã được che khi lưu log (`<REDACTED_JWT_TOKEN>`).
2. **Gọi `POST /ask` không có token (`401 Unauthorized`):**
```http
HTTP/1.1 401 Unauthorized
date: Thu, 26 Nov 2026 07:34:57 GMT
server: uvicorn
www-authenticate: Bearer
content-length: 76
content-type: application/json
x-content-type-options: nosniff
x-frame-options: DENY
x-xss-protection: 1; mode=block
referrer-policy: strict-origin-when-cross-origin

{"detail":"Authentication required. Include: Authorization: Bearer <token>"}
```

3. **Vòng lặp 12 request liên tiếp với `Authorization: Bearer <REDACTED_JWT_TOKEN>`:**
- Request 1 (`200 OK`):
```http
HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 07:34:57 GMT
server: uvicorn
content-length: 196
content-type: application/json

{"question":"what is docker?","answer":"Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!","usage":{"requests_remaining":9,"budget_remaining_usd":1.9e-05}}
```
- Request 2 → 10: `HTTP 200`
- Request 11 (`429 Too Many Requests`):
```http
HTTP/1.1 429 Too Many Requests
date: Thu, 26 Nov 2026 07:34:58 GMT
server: uvicorn
x-ratelimit-limit: 10
x-ratelimit-remaining: 0
x-ratelimit-reset: 1795678558
retry-after: 59
content-length: 98
content-type: application/json

{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```
- Request 12: `HTTP 429`

---

### Exercise 4.4: Cost Guard (`04-api-gateway/production/cost_guard.py`)

- **Cách hoạt động của `CostGuard`:**
  1. **Trước khi gọi LLM (`cost_guard.check_budget(username)`):**
     - Kiểm tra ngân sách toàn hệ thống (`_global_cost >= global_daily_budget_usd`, mặc định `$10.0/ngày`) → nếu vượt trả `503 Service Unavailable`.
     - Kiểm tra ngân sách theo user trong ngày (`record.total_cost_usd >= daily_budget_usd`, mặc định `$1.0/ngày`) → nếu vượt trả `402 Payment Required` (`Daily budget exceeded`).
     - Nếu chi phí đạt ngưỡng cảnh báo (`warn_at_pct = 80%`) thì ghi `logger.warning`.
  2. **Sau khi gọi LLM (`cost_guard.record_usage(username, input_tokens, output_tokens)`):**
     - Tính tiền theo đơn giá input/output token (`PRICE_PER_1K_INPUT_TOKENS = 0.00015`, `PRICE_PER_1K_OUTPUT_TOKENS = 0.0006`) rồi cộng dồn vào `UsageRecord` của user và `_global_cost`.
     - Lưu ý: trong bản demo `04-api-gateway/production/` dùng dict trong RAM; lên production (Part 6) cần lưu vào **Redis** để không bị mất khi restart hoặc chạy nhiều instance.
- **Vì sao cần cả Rate Limit và Cost Guard?**
  - **Rate limit** bảo vệ **tốc độ / hạ tầng** (chống spam, DDoS, quá tải CPU/worker theo số request/phút).
  - **Cost guard** bảo vệ **tiền / ngân sách LLM** (vì một request hợp lệ với prompt rất dài hoặc output rất dài vẫn có thể tốn nhiều token và đốt sạch tiền dù vẫn nằm dưới ngưỡng rate limit).

---

## Part 5: Scaling & Reliability

### Exercise 5.1–5.3: Health Checks (`/health` vs `/ready`) & Graceful Shutdown (`05-scaling-reliability/develop/app.py`)

1. **Sự khác nhau giữa Liveness (`/health`) và Readiness (`/ready`):**
   - **`GET /health` (Liveness probe):** Trả lời câu hỏi *"Process còn sống không?"*. Nếu fail hoặc timeout, platform (Docker, K8s, Railway/Render) sẽ **restart container**.
   - **`GET /ready` (Readiness probe):** Trả lời câu hỏi *"Agent có sẵn sàng nhận traffic chưa?"*. Trả về `503` khi đang khởi động, đang shutdown (`_is_ready = False`), hoặc mất kết nối dependency (như Redis). Load balancer dựa vào `/ready` để **ngừng route traffic mới** vào instance đó mà không kill container.

2. **Kết quả kiểm thử `GET /health`, `GET /ready` và Graceful Shutdown:**
   - `GET /health`:
     ```json
     {"status":"ok","uptime_seconds":1.7,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T07:35:57.168140+00:00","checks":{"memory":{"status":"ok","note":"psutil not installed"}}}
     ```
   - `GET /ready`:
     ```json
     {"ready":true,"in_flight_requests":1}
     ```
   - **Graceful shutdown (`POST /ask?question=hello` + gửi `SIGTERM` ngay sau 0.3s):**
     - Request đang xử lý vẫn nhận được `HTTP/1.1 200 OK`:
       `{"answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận."}`
     - Log server ghi nhận đúng thứ tự: hoàn thành request `200 OK` → `🔄 Graceful shutdown initiated...` → `✅ Shutdown complete` → `Finished server process` (thoát an toàn, không cắt ngang request).

---

### Exercise 5.4–5.5: Stateless Scaling với Redis & Nginx (`05-scaling-reliability/production/`)

1. **Vì sao state trong RAM hỏng khi chạy nhiều instance?**
   - Khi có nhiều instance đứng sau load balancer (round-robin), request 1 của user có thể vào `instance-1` (lưu session vào RAM của `instance-1`), nhưng request 2 lại vào `instance-2` (RAM không có session đó) → mất ngữ cảnh hội thoại, rate limit và cost guard bị đếm sai theo từng máy.
   - **Giải pháp:** Tách state ra **Redis** dùng chung để mọi instance đều **stateless** và đọc/ghi cùng một nguồn dữ liệu.

2. **Kết quả chạy stack 3 instances (`docker compose -p k5-day14-scaling up -d --build --scale agent=3` + `python test_stateless.py`):**

```text
============================================================
Stateless Scaling Demo
============================================================

Session ID: 2338c016-1fd0-415a-9577-d89084d8e8c9

Request 1: [instance-f4a4f0]
  Q: What is Docker?
Request 2: [instance-aad0e8]
  Q: Why do we need containers?
Request 3: [instance-3a18d1]
  Q: What is Kubernetes?
Request 4: [instance-f4a4f0]
  Q: How does load balancing work?
Request 5: [instance-aad0e8]
  Q: What is Redis used for?

------------------------------------------------------------
Total requests: 5
Instances used: {'instance-3a18d1', 'instance-aad0e8', 'instance-f4a4f0'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
✅ Session history preserved across all instances via Redis!
```

- **Giải thích:** Nginx phân phối 5 request liên tiếp qua đủ cả 3 container (`instance-f4a4f0`, `instance-aad0e8`, `instance-3a18d1`), nhưng khi gọi `GET /chat/{session_id}/history`, toàn bộ 10 message (5 câu hỏi + 5 câu trả lời) vẫn nguyên vẹn nhờ được lưu trong Redis. (Đã chạy `docker compose -p k5-day14-scaling down -v` sau khi test xong.)

---

## Part 6: Final Project (`06-lab-complete/`)

Kết quả chạy đầy đủ `python check_production_ready.py` trong WSL2 Ubuntu (có Docker `28.0.1` + container `redis:7-alpine`):

- **Docker image size:** `56 MB` (< 500 MB)
- **Graceful shutdown (`docker stop`):** `exit code 0, 0.5s` (< 10s)

```text
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 43/43 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
```

---

## Part 7: Benchmark & Observability (Bước 1: Benchmark Local — Exercise 7.1–7.3)

> Báo cáo chi tiết đã được lưu trong [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md) và các file JSON trong `06-lab-complete/benchmark-observability/develop/reports/`.

### 1. Load Test — Concurrency vs Latency (agent v2, 300 requests)
- `concurrency=1`: `4.07 req/s`, `p50=192.7ms`, `p95=226.4ms`, `p99=1708.0ms`, `error=2.00%` (✅ PASS SLO)
- `concurrency=10`: `36.23 req/s`, `p50=192.2ms`, `p95=228.9ms`, `p99=1699.7ms`, `error=1.00%` (✅ PASS SLO)
- `concurrency=50`: `103.78 req/s`, `p50=198.7ms`, `p95=272.4ms`, `p99=1731.8ms`, `error=0.67%` (✅ PASS SLO)
- `concurrency=100`: `59.92 req/s`, `p50=333.2ms`, `p95=2837.6ms`, `p99=3586.7ms`, `error=0.33%` (❌ FAIL SLO p95 ≤ 500ms do quá tải 1 process uvicorn).

### 2. Tail Latency (`MOCK_SLOW_RATE`, 300 requests, concurrency=20)
- `MOCK_SLOW_RATE=0`: `avg=194.7ms`, `p95=223.0ms`, `p99=246.2ms`
- `MOCK_SLOW_RATE=0.03`: `avg=243.2ms`, `p95=248.2ms`, `p99=1700.7ms`
- `MOCK_SLOW_RATE=0.1`: `avg=408.3ms`, `p95=1702.2ms`, `p99=1717.8ms`
- **Kết luận:** `p95`/`p99` nhạy với tail latency; nếu chỉ đo `avg` (`243ms` hay `408ms`) sẽ bỏ sót việc 1%–10% người dùng phải chờ >1.7s.

### 3. Eval & Quality Gate (`eval/run_eval.py` trên 23 câu golden dataset)
- **Agent v1:** Accuracy `4.3%` (`1/23`), `avg_tokens=57.0`, `total_cost=$0.000403`, `cost_per_correct=$0.00040275` (❌ FAIL).
- **Agent v2 (trước khi sửa KB):** Accuracy `91.3%` (`21/23`), `avg_tokens=109.0`, `total_cost=$0.000759`, `cost_per_correct=$0.00003616` (✅ PASS ngưỡng 80%, 0 regression). Hai câu thiếu là `security-02` (JWT vs API key) và `scaling-03` (Kubernetes HPA).
- **Agent v2 (sau khi bổ sung `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py`):** Accuracy `100.0%` (`23/23`), `avg_tokens=113.7`, `total_cost=$0.000791`, `cost_per_correct=$0.00003439`, chạy với `--min-accuracy 1.0 --baseline reports/eval_v2.json` đạt `Quality gate ... ✅ PASS`.
- **CI/CD Quality Gate:** Việc chạy `run_eval.py --min-accuracy <ngưỡng> --baseline <file>` trả về exit code `1` nếu accuracy tụt dưới ngưỡng hoặc có bất kỳ câu nào bị regression, giúp chặn deploy tự động trong pipeline CI trước khi code lỗi lọt ra production.

---

## Part 7: Benchmark & Observability (Bước 2: Full Stack — Exercise 7.4–7.7)

> Báo cáo đầy đủ kèm bảng số liệu và phân tích được lưu tại [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md), kết quả Locust CSV tại `06-lab-complete/benchmark-observability/production/benchmark-results/` (`scale_1_stats.csv`, `scale_3_stats.csv`) và 4 ảnh chụp tại `screenshots/`.

### 1. Kiểm thử Alert Rules & Stack (`production/`)
- **Unit test alert rules (`promtool test rules /p/alert_rules_test.yml`):** `SUCCESS`.
- **Test gateway Nginx (`http://localhost:8080`):**
  - `POST /ask` có `X-API-Key: day14-lab-key` → `200 OK`, trả header `x-trace-id`, `x-request-id`, `X-Served-By`.
  - `GET /metrics` qua Nginx → `404 Not Found` (được chặn từ bên ngoài, chỉ Prometheus nội bộ scrape).
- **4 Screenshots đã chụp:**
  - [grafana_dashboard.png](screenshots/grafana_dashboard.png) — Golden Signals + Latency/Traffic + LLM panels khi đang có tải Locust.
  - [jaeger_slow_trace.png](screenshots/jaeger_slow_trace.png) — Trace chậm `64dc1a902a90a2b843c3d8449968bccd` (`1.7s`, span `chat mock-llm-small` chiếm `1682.3 ms` ~99%).
  - [jaeger_error_trace.png](screenshots/jaeger_error_trace.png) — Trace lỗi `3ae1f852832b8ddd03db2a677c895fd6` (`HTTP 503`, span `chat mock-llm-small` có lỗi `Upstream LLM error`).
  - [prometheus_alerts_firing.png](screenshots/prometheus_alerts_firing.png) — `AgentInstanceDown` ở trạng thái **`FIRING (1)`** sau khi `docker pause` `agent-1`.

### 2. Trả lời câu hỏi thảo luận (Part 7)
1. **Agent v2 dashboard toàn màu xanh nhưng trả lời sai — observability hạ tầng có bắt được không?**
   - Không, vì HTTP 200, latency và CPU đều bình thường. Cần thêm **eval tự động trên golden dataset** (quality gate trong CI/CD), theo dõi `retrieval_hit_ratio`, feedback người dùng hoặc online LLM-as-judge.
2. **Vì sao Prometheus dùng mô hình pull? Cloud Run (scale về 0) có phù hợp không?**
   - Pull giúp Prometheus chủ động kiểm soát tần suất scrape, tự phát hiện target chết (`up == 0`) và không bị target đẩy quá tải. Tuy nhiên với Cloud Run (scale về 0, không giữ IP cố định), pull không phù hợp vì container có thể tắt trước khi bị scrape → nên dùng mô hình **push** (ví dụ OpenTelemetry Collector / Cloud Monitoring / Pushgateway).
3. **Thêm label `user_id` vào `http_requests_total` với 100.000 user?**
   - Gây **bùng nổ cardinality** (hàng trăm nghìn time series mới cho mỗi tổ hợp route/status), làm Prometheus tốn RAM nghiêm trọng, chậm query và có thể OOM crash.
4. **Trace mọi request vs sampling (10%) đánh đổi điều gì?**
   - Trace 100% tốn CPU, băng thông mạng và dung lượng lưu trữ Jaeger khi traffic lớn. Sampling 10% tiết kiệm tài nguyên nhưng đánh đổi khả năng bắt các lỗi hiếm gặp (<1%) nếu không dùng tail-based sampling (luôn giữ trace lỗi/chậm).
5. **Alert error rate dùng `for: 1m` — đặt `for: 0s` hoặc `for: 30m` có vấn đề gì?**
   - `for: 0s` gây **alert fatigue** (báo động giả ngay khi có spike ngắn vài giây); `for: 30m` lại quá chậm, lỗi kéo dài nửa tiếng ảnh hưởng nhiều người dùng mới báo động.

---

## AI log

- **CP1 (Part 1):** Hỏi AI đọc code `01-localhost-vs-production/develop/app.py` và `01-localhost-vs-production/production/app.py`, chạy thử cả hai bản trong WSL2 Ubuntu và tổng hợp kết quả vào `MISSION_ANSWERS.md`. Đã kiểm tra lại từng dòng code tham chiếu và chạy `curl` lấy output thực tế.
- **CP2 (Part 2):** Hỏi AI đọc `02-docker/develop/Dockerfile`, `02-docker/production/Dockerfile`, `docker-compose.yml`, `nginx.conf`; chạy build 2 image, đo `docker images`, test container `develop` và stack `docker compose` với `-p k5-day14-docker`, rồi ghi số liệu thực đo vào `MISSION_ANSWERS.md`.
- **CP3 (Part 4):** Hỏi AI đọc `04-api-gateway/develop/app.py`, `04-api-gateway/production/app.py`, `cost_guard.py`; chạy kiểm thử API Key (401/403/200) và JWT + vòng lặp Rate Limit (401/200/429) trong WSL2 Ubuntu, che token rồi ghi output thực tế và giải thích vào `MISSION_ANSWERS.md`.
- **CP4 (Part 5):** Hỏi AI đọc `05-scaling-reliability/README.md`, `develop/app.py`, `production/docker-compose.yml`, `test_stateless.py`; chạy kiểm thử health/ready, graceful shutdown (SIGTERM) và stack 3 instance với Redis + Nginx (`-p k5-day14-scaling`), rồi ghi output thực tế vào `MISSION_ANSWERS.md`.
- **CP5 (Part 6):** Hỏi AI hoàn thiện các file TODO trong `06-lab-complete/` (`app/*.py`, `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `.env.example`, `railway.toml`, `render.yaml`). Đã chạy lại `check_production_ready.py` chế độ đầy đủ trong WSL2 Ubuntu với Docker đang chạy và xác nhận đạt `PASS 12/12` (43/43 checks).
- **CP6 (Part 3):** Hỏi AI đọc `03-cloud-deployment/production-cloud-run/cloudbuild.yaml` và `service.yaml`, so sánh `railway.toml` vs `render.yaml`, kiểm thử Public URL trên Render qua 4 lệnh CP6 + `check_production_ready.py --public-url`, rồi cập nhật `DEPLOYMENT.md`, `MISSION_ANSWERS.md` và lưu 3 ảnh trong `screenshots/`.
- **CP7 (Part 7 Bước 1):** Hỏi AI hỗ trợ chạy `load_test.py` (4 mức concurrency, 3 mức `MOCK_SLOW_RATE`) và `eval/run_eval.py` cho agent v1/v2 trong WSL2 Ubuntu, bổ sung 2 entry còn thiếu (`jwt/api key`, `kubernetes/hpa`) vào `KNOWLEDGE_BASE` trong `develop/utils/mock_llm.py` để đạt 100% accuracy (23/23), rồi tổng hợp số liệu thực đo vào `BENCHMARK_REPORT.md` và `MISSION_ANSWERS.md`.
- **CP8 (Part 7 Bước 2):** Hỏi AI hỗ trợ chạy `promtool test rules`, sửa `PYTHONUSERBASE` trong `production/Dockerfile` để container agent khởi động đúng, chạy stack `docker compose -p k5-day14-observability`, benchmark Locust headless 100 users trong 2 phút cho 1 vs 3 instance, debug `trace_id` qua log và Jaeger, thực nghiệm `docker pause` kích hoạt alert `AgentInstanceDown` firing, chụp 4 ảnh vào `screenshots/` rồi dọn dẹp stack (`down -v`) và cập nhật `BENCHMARK_REPORT.md` + `MISSION_ANSWERS.md`.



