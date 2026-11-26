# Deployment Information

## Public URL
https://k5-l3b-day14-caominhquang-2a202603906.onrender.com

## Platform
Render (Web Service Docker + Key Value Redis)

## Test Commands

### Health Check
```bash
curl https://k5-l3b-day14-caominhquang-2a202603906.onrender.com/health
# Expected: {"status": "ok", ...}
```

### Readiness Check
```bash
curl https://k5-l3b-day14-caominhquang-2a202603906.onrender.com/ready
# Expected: {"ready": true}
```

### API Test (without key → 401, with key → 200)
```bash
curl -sS -o /dev/null -w '%{http_code}\n' -X POST https://k5-l3b-day14-caominhquang-2a202603906.onrender.com/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
# Expected: 401

curl -X POST https://k5-l3b-day14-caominhquang-2a202603906.onrender.com/ask \
  -H "X-API-Key: YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "question": "Hello"}'
# Expected: 200
```

## Environment Variables Set
- PORT (auto-injected by Render)
- REDIS_URL (Internal URL from Render Key Value)
- AGENT_API_KEY (configured on Render Environment)
- ENVIRONMENT=production
- RATE_LIMIT_PER_MINUTE=10
- DAILY_BUDGET_USD=1.0

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)

