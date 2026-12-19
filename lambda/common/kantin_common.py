"""Shared helpers for every KantinKu Lambda function.

Database credentials are NEVER stored in environment variables. Each function only
receives DB_SECRET_ARN and reads the secret from AWS Secrets Manager at runtime.
For local development (no AWS), set DB_HOST/DB_NAME/DB_USER/DB_PASSWORD instead.
"""
import json
import logging
import os
import time
from decimal import Decimal

logger = logging.getLogger("kantin")
logger.setLevel(os.environ.get("LOG_LEVEL", "INFO"))

_secret_cache = {"value": None, "loaded_at": 0.0}
_conn = None
SECRET_TTL_SECONDS = 300

CORS_HEADERS = {
    "Access-Control-Allow-Origin": os.environ.get("ALLOWED_ORIGIN", "*"),
    "Access-Control-Allow-Headers": "Content-Type,Authorization",
    "Access-Control-Allow-Methods": "GET,POST,PATCH,PUT,OPTIONS",
}


def log(level, message, **fields):
    """Structured JSON logging (searchable with CloudWatch Logs Insights)."""
    logger.log(getattr(logging, level.upper()), json.dumps({"message": message, **fields}, default=str))


def _json_default(value):
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json", **CORS_HEADERS},
        "body": json.dumps(body, default=_json_default),
    }


def parse_body(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64
        raw = base64.b64decode(raw).decode()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("body must be valid JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("body must be a JSON object")
    return data


def claims(event):
    """Cognito claims injected by the API Gateway Cognito authorizer (empty when public)."""
    return ((event.get("requestContext") or {}).get("authorizer") or {}).get("claims") or {}


def user_groups(event):
    groups = claims(event).get("cognito:groups", "")
    if isinstance(groups, list):
        return set(groups)
    return {g.strip() for g in str(groups).strip("[]").replace(",", " ").split() if g.strip()}


def get_db_settings():
    secret_arn = os.environ.get("DB_SECRET_ARN")
    if not secret_arn:
        return {
            "host": os.environ.get("DB_HOST", "localhost"),
            "port": int(os.environ.get("DB_PORT", "5432")),
            "dbname": os.environ.get("DB_NAME", "kantindb"),
            "username": os.environ.get("DB_USER", "kantinadmin"),
            "password": os.environ.get("DB_PASSWORD", ""),
        }
    now = time.time()
    if _secret_cache["value"] and now - _secret_cache["loaded_at"] < SECRET_TTL_SECONDS:
        return _secret_cache["value"]
    import boto3
    raw = boto3.client("secretsmanager").get_secret_value(SecretId=secret_arn)["SecretString"]
    value = json.loads(raw)
    value["port"] = int(value.get("port", 5432))
    _secret_cache.update(value=value, loaded_at=now)
    return value


def get_connection(retries=3):
    """Re-uses one connection per execution environment, with retry and backoff."""
    global _conn
    import psycopg2
    import psycopg2.extras  # noqa: F401
    if _conn is not None and not _conn.closed:
        return _conn
    s = get_db_settings()
    last = None
    for attempt in range(1, retries + 1):
        try:
            _conn = psycopg2.connect(
                host=s["host"], port=s["port"], dbname=s["dbname"], user=s["username"],
                password=s["password"], connect_timeout=5,
                sslmode=os.environ.get("DB_SSLMODE", "prefer"),
            )
            _conn.autocommit = False
            return _conn
        except psycopg2.OperationalError as exc:
            last = exc
            log("warning", "db connect failed", attempt=attempt, error=str(exc))
            time.sleep(0.5 * (2 ** attempt))
    raise last


def query(sql, params=None, fetch="all"):
    import psycopg2.extras
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            result = None
            if fetch == "all":
                result = cur.fetchall()
            elif fetch == "one":
                result = cur.fetchone()
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
