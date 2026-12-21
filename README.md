# KantinKu — DevOps CI/CD with GitHub Self-Hosted Runners

**LKS Jawa Timur 2027 (practice) · Cloud Computing · Modul 2 · Duration 4 hours**

KantinKu is the pre-order system of the SMK canteen: students order food before the break, the kitchen sees new orders in real time and updates their status, and students are notified when their food is ready. Read the module document for the complete specification of every task.

## Project Structure

```
.
├── .github/
│   ├── actionlint.yaml          # Self-hosted runner labels for actionlint
│   └── workflows/
│       ├── ci.yml               # CI: flake8 + pytest + cfn-lint on pull requests (GitHub-hosted)
│       ├── runner-check.yml     # Verify both self-hosted runners (workflow_dispatch)
│       └── deploy.yml           # CD on self-hosted runners (TODO)
├── frontend/                    # Static SPA for AWS Amplify (index.html, app.js, config.js, style.css)
├── infra/
│   └── network.yaml             # CloudFormation: VPC, subnets, NAT, route tables, flow logs
├── lambda/
│   ├── common/                  # kantin_common.py shared by every function (+ requirements.txt)
│   ├── menu-api/                # REST /menus, /health
│   ├── order-api/               # REST /orders  -> SQS
│   ├── kitchen-worker/          # SQS trigger  -> SNS + WebSocket broadcast
│   └── ws-api/                  # WebSocket $connect/$disconnect/$default/ping/subscribe
├── local/server.py              # Local stand-in for the REST API (development only)
├── scripts/
│   ├── setup-runner.sh          # Install + register a self-hosted runner on Amazon Linux 2023
│   └── smoke-test.sh            # Post-deployment smoke test
├── sql/schema.sql               # Tables + seed menu
└── tests/                       # Unit tests (pytest)
```

## Lambda Functions (container images, Python 3.12)

| Function | ECR repository | Memory | Timeout | Trigger |
|----------|----------------|--------|---------|---------|
| `kantin-menu-api` | `kantin/menu-api` | 256 MB | 15 s | REST `/menus`, `/health` |
| `kantin-order-api` | `kantin/order-api` | 512 MB | 30 s | REST `/orders` |
| `kantin-kitchen-worker` | `kantin/kitchen-worker` | 256 MB | 60 s | SQS `kantin-order-queue` |
| `kantin-ws-api` | `kantin/ws-api` | 256 MB | 15 s | WebSocket API `kantin-ws-api` |

Every image is built with the **`lambda/` directory as build context**:

```bash
docker build --provenance=false -f lambda/order-api/Dockerfile -t kantin/order-api lambda/
```

> **Tip (slow local upload):** If pushing container images from your laptop is slow, launch the EC2 runners (Section 5) first and build/push the initial images from `kantin-runner-1` over Session Manager using AWS's internal network.

## Environment Variables

| Variable | Functions | Description |
|----------|-----------|-------------|
| `DB_SECRET_ARN` | menu-api, order-api, kitchen-worker | ARN of the secret `kantin/db-credentials` (JSON: host, port, dbname, username, password) |
| `DB_SSLMODE` | menu-api, order-api, kitchen-worker | `require` in AWS |
| `KANTIN_ORDER_QUEUE_URL` | order-api | URL of `kantin-order-queue` |
| `KANTIN_TOPIC_ARN` | kitchen-worker | ARN of `kantin-order-topic` |
| `WS_CONNECTIONS_TABLE` | kitchen-worker, ws-api | `kantin-ws-connections` |
| `WS_CALLBACK_URL` | kitchen-worker | `https://{ws-api-id}.execute-api.us-east-1.amazonaws.com/prod` |
| `ALLOWED_ORIGIN` | menu-api, order-api | Amplify URL (CORS) |
| `APP_VERSION` | menu-api | Shown by `/health` |

Credentials are **never** placed in environment variables: functions read `DB_SECRET_ARN` and call Secrets Manager at runtime.

## Run Locally

```bash
docker compose up -d                       # PostgreSQL 16 with the schema and seed data
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q tests && .venv/bin/flake8 lambda tests local
export DB_HOST=localhost DB_NAME=kantindb DB_USER=kantinadmin DB_PASSWORD='KantinKu-Jatim27!'
.venv/bin/python local/server.py           # http://localhost:8000/menus
```

The local server simulates Cognito with the headers `X-Local-User` and `X-Local-Groups: kitchen`.

## Sample Requests

```bash
API=https://{rest-api-id}.execute-api.us-east-1.amazonaws.com/prod
curl $API/health
curl "$API/menus?category=MINUMAN"
curl -X POST $API/orders -H "Authorization: $ID_TOKEN" -H "Content-Type: application/json" \
  -d '{"items":[{"menu_id":1,"qty":2},{"menu_id":5,"qty":1}],"pickup_time":"10:15","note":"tidak pedas"}'
curl -X PATCH $API/orders/1/status -H "Authorization: $KITCHEN_ID_TOKEN" -H "Content-Type: application/json" \
  -d '{"status":"PREPARING"}'
```

WebSocket (`wscat -c "wss://{ws-api-id}.execute-api.us-east-1.amazonaws.com/prod?role=kitchen"`):

| Action | Message | Response |
|--------|---------|----------|
| ping | `{"action":"ping"}` | `{"event":"pong",...}` |
| subscribe | `{"action":"subscribe","role":"kitchen"}` | `{"event":"subscribed",...}` |
| (server push) | — | `{"event":"order_created",...}` / `{"event":"order_status",...}` |

---

*LKS Jawa Timur 2027 (practice) · Cloud Computing · Modul 2*
