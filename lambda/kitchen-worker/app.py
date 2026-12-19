"""kantin-kitchen-worker: triggered by SQS kantin-order-queue (batch size 10, partial batch response).

ORDER_CREATED        -> order status PENDING -> QUEUED, e-mail to the kitchen (SNS), broadcast "order_created"
ORDER_STATUS_CHANGED -> broadcast "order_status" (and SNS when READY)
Broadcast = post to every WebSocket connection stored in DynamoDB WS_CONNECTIONS_TABLE.
"""
import json
import os

from kantin_common import log, query


def build_notification(event_type, order):
    code = order.get("order_code")
    if event_type == "ORDER_CREATED":
        subject = f"[KantinKu] Pesanan baru {code}"
        body = (f"Pesanan {code} dari {order.get('customer')} untuk diambil pukul {order.get('pickup_time')}. "
                f"Total Rp{int(order.get('total', 0)):,}".replace(",", "."))
    else:
        subject = f"[KantinKu] {code} sekarang {order.get('status')}"
        body = f"Status pesanan {code} berubah menjadi {order.get('status')}."
    return subject[:100], body


def ws_client():
    endpoint = os.environ.get("WS_CALLBACK_URL")
    if not endpoint:
        return None
    import boto3
    return boto3.client("apigatewaymanagementapi", endpoint_url=endpoint)


def broadcast(payload):
    table_name = os.environ.get("WS_CONNECTIONS_TABLE")
    client = ws_client()
    if not table_name or client is None:
        log("info", "websocket not configured, broadcast skipped")
        return 0
    import boto3
    table = boto3.resource("dynamodb").Table(table_name)
    sent = 0
    scan = table.scan(ProjectionExpression="connection_id")
    for item in scan.get("Items", []):
        cid = item["connection_id"]
        try:
            client.post_to_connection(ConnectionId=cid, Data=json.dumps(payload, default=str).encode())
            sent += 1
        except client.exceptions.GoneException:
            table.delete_item(Key={"connection_id": cid})
    return sent


def notify(subject, body):
    topic = os.environ.get("KANTIN_TOPIC_ARN")
    if not topic:
        return
    import boto3
    boto3.client("sns").publish(TopicArn=topic, Subject=subject, Message=body,
                                MessageAttributes={"event": {"DataType": "String", "StringValue": subject}})


def process(message):
    event_type = message["type"]
    order = message["order"]
    if event_type == "ORDER_CREATED":
        row = query("UPDATE orders SET status = 'QUEUED', updated_at = now() "
                    "WHERE id = %s AND status = 'PENDING' RETURNING *", (order["id"],), fetch="one")
        if row:
            row["items"] = order.get("items", [])
            order = row
        notify(*build_notification(event_type, order))
        broadcast({"event": "order_created", "order": order})
    elif event_type == "ORDER_STATUS_CHANGED":
        if order.get("status") == "READY":
            notify(*build_notification(event_type, order))
        broadcast({"event": "order_status", "order": order})
    else:
        raise ValueError(f"unknown event type {event_type}")


def lambda_handler(event, context):
    failures = []
    for record in event.get("Records", []):
        try:
            process(json.loads(record["body"]))
        except Exception as exc:  # noqa: BLE001
            log("error", "record failed", message_id=record.get("messageId"), error=str(exc))
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
