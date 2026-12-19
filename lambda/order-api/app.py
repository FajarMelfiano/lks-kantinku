"""kantin-order-api: pre-orders of the school canteen.

GET   /orders               logged in; kitchen sees all, students see their own (?status=)
POST  /orders               logged in, {"items":[{"menu_id":1,"qty":2}], "pickup_time":"10:15", "note":"..."}
GET   /orders/{id}          logged in
PATCH /orders/{id}/status   kitchen group only, {"status":"PREPARING|READY|PICKED_UP|CANCELLED"}

Every new order and every status change is sent to the SQS queue KANTIN_ORDER_QUEUE_URL;
the kitchen worker broadcasts it to WebSocket clients.
"""
import json
import os
import re
import uuid

from kantin_common import claims, get_connection, log, parse_body, query, response, user_groups

ALLOWED_TRANSITIONS = {
    "QUEUED": {"PREPARING", "CANCELLED"},
    "PENDING": {"QUEUED", "CANCELLED"},
    "PREPARING": {"READY", "CANCELLED"},
    "READY": {"PICKED_UP"},
    "PICKED_UP": set(),
    "CANCELLED": set(),
}
PICKUP_RE = re.compile(r"^(0[7-9]|1[0-4]):[0-5][0-9]$")  # school hours 07:00-14:59
MAX_ITEMS = 10


def can_transition(current, new):
    return new in ALLOWED_TRANSITIONS.get(current, set())


def validate_order(data):
    errors = []
    items = data.get("items")
    if not isinstance(items, list) or not items:
        errors.append("items must be a non-empty list")
        items = []
    if len(items) > MAX_ITEMS:
        errors.append(f"maximum {MAX_ITEMS} items per order")
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            errors.append(f"items[{i}] must be an object")
            continue
        if not isinstance(it.get("menu_id"), int):
            errors.append(f"items[{i}].menu_id must be an integer")
        if not isinstance(it.get("qty"), int) or not 1 <= it["qty"] <= 5:
            errors.append(f"items[{i}].qty must be 1-5")
    pickup = str(data.get("pickup_time", ""))
    if not PICKUP_RE.match(pickup):
        errors.append("pickup_time must be HH:MM between 07:00 and 14:59")
    if len(str(data.get("note", ""))) > 200:
        errors.append("note must be at most 200 characters")
    return errors


def send_event(event_type, order):
    queue_url = os.environ.get("KANTIN_ORDER_QUEUE_URL")
    message = {"type": event_type, "order": order}
    if not queue_url:
        log("info", "queue not configured, event skipped (local mode)", type=event_type)
        return
    import boto3
    boto3.client("sqs").send_message(QueueUrl=queue_url, MessageBody=json.dumps(message, default=str))


def create_order(event):
    data = parse_body(event)
    errors = validate_order(data)
    if errors:
        return response(400, {"errors": errors})
    who = claims(event)
    customer = who.get("email") or who.get("cognito:username") or "guest"
    conn = get_connection()
    import psycopg2.extras
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            total = 0
            lines = []
            for it in data["items"]:
                cur.execute("SELECT id, name, price, stock FROM menus WHERE id = %s AND is_active FOR UPDATE",
                            (it["menu_id"],))
                menu = cur.fetchone()
                if not menu:
                    conn.rollback()
                    return response(400, {"error": f"menu {it['menu_id']} not found"})
                if menu["stock"] < it["qty"]:
                    conn.rollback()
                    return response(409, {"error": f"stock of {menu['name']} is not enough",
                                          "available": menu["stock"]})
                cur.execute("UPDATE menus SET stock = stock - %s, updated_at = now() WHERE id = %s",
                            (it["qty"], menu["id"]))
                total += menu["price"] * it["qty"]
                lines.append((menu["id"], menu["name"], it["qty"], menu["price"]))
            order_code = "KTN-" + uuid.uuid4().hex[:6].upper()
            cur.execute(
                """INSERT INTO orders (order_code, customer, pickup_time, note, total, status)
                   VALUES (%s, %s, %s, %s, %s, 'PENDING') RETURNING *""",
                (order_code, customer, data["pickup_time"], data.get("note", ""), total),
            )
            order = cur.fetchone()
            psycopg2.extras.execute_values(
                cur,
                "INSERT INTO order_items (order_id, menu_id, menu_name, qty, price) VALUES %s",
                [(order["id"], *line) for line in lines],
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    order["items"] = [{"menu_id": m, "menu_name": n, "qty": q, "price": p} for m, n, q, p in lines]
    send_event("ORDER_CREATED", order)
    log("info", "order created", order_code=order["order_code"], total=total)
    return response(201, order)


def lambda_handler(event, context):
    method = event.get("httpMethod", "GET")
    resource = event.get("resource", "")
    params = event.get("pathParameters") or {}
    qs = event.get("queryStringParameters") or {}
    try:
        if method == "OPTIONS":
            return response(200, {})
        if resource == "/orders" and method == "POST":
            return create_order(event)
        if resource == "/orders" and method == "GET":
            sql, args = "SELECT * FROM orders WHERE 1=1", []
            if "kitchen" not in user_groups(event):
                who = claims(event)
                sql += " AND customer = %s"
                args.append(who.get("email") or who.get("cognito:username") or "guest")
            if qs.get("status"):
                sql += " AND status = %s"
                args.append(qs["status"].upper())
            sql += " ORDER BY created_at DESC LIMIT 100"
            rows = query(sql, tuple(args))
            return response(200, {"items": rows, "count": len(rows)})
        if resource == "/orders/{id}" and method == "GET":
            order = query("SELECT * FROM orders WHERE id = %s", (int(params["id"]),), fetch="one")
            if not order:
                return response(404, {"error": "order not found"})
            order["items"] = query("SELECT menu_id, menu_name, qty, price FROM order_items WHERE order_id = %s",
                                   (order["id"],))
            return response(200, order)
        if resource == "/orders/{id}/status" and method == "PATCH":
            if "kitchen" not in user_groups(event):
                return response(403, {"error": "only kitchen staff can change the status"})
            new_status = str(parse_body(event).get("status", "")).upper()
            order = query("SELECT * FROM orders WHERE id = %s", (int(params["id"]),), fetch="one")
            if not order:
                return response(404, {"error": "order not found"})
            if not can_transition(order["status"], new_status):
                return response(409, {"error": f"cannot change {order['status']} to {new_status}"})
            order = query("UPDATE orders SET status = %s, updated_at = now() WHERE id = %s RETURNING *",
                          (new_status, order["id"]), fetch="one")
            send_event("ORDER_STATUS_CHANGED", order)
            return response(200, order)
        return response(404, {"error": f"route {method} {resource} not found"})
    except ValueError as exc:
        return response(400, {"error": str(exc)})
    except Exception as exc:  # noqa: BLE001
        log("error", "unhandled error", error=str(exc))
        return response(500, {"error": "internal server error"})
