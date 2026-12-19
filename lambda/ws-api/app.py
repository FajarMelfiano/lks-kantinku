"""kantin-ws-api: WebSocket API kantin-ws-api.

Routes: $connect, $disconnect, $default, ping, subscribe
Connections are stored in DynamoDB WS_CONNECTIONS_TABLE (partition key connection_id, TTL expires_at).
"""
import json
import os
import time


def table():
    import boto3
    return boto3.resource("dynamodb").Table(os.environ["WS_CONNECTIONS_TABLE"])


def reply(event, payload):
    ctx = event["requestContext"]
    import boto3
    client = boto3.client("apigatewaymanagementapi",
                          endpoint_url=f"https://{ctx['domainName']}/{ctx['stage']}")
    client.post_to_connection(ConnectionId=ctx["connectionId"], Data=json.dumps(payload).encode())


def lambda_handler(event, context):
    ctx = event.get("requestContext", {})
    route = ctx.get("routeKey")
    cid = ctx.get("connectionId")
    if route == "$connect":
        qs = event.get("queryStringParameters") or {}
        table().put_item(Item={
            "connection_id": cid,
            "role": qs.get("role", "student"),
            "connected_at": int(time.time()),
            "expires_at": int(time.time()) + 2 * 60 * 60,
        })
        return {"statusCode": 200}
    if route == "$disconnect":
        table().delete_item(Key={"connection_id": cid})
        return {"statusCode": 200}
    body = {}
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        pass
    if route == "ping":
        reply(event, {"event": "pong", "time": int(time.time())})
    elif route == "subscribe":
        role = body.get("role", "student")
        table().update_item(Key={"connection_id": cid}, UpdateExpression="SET #r = :r",
                            ExpressionAttributeNames={"#r": "role"}, ExpressionAttributeValues={":r": role})
        reply(event, {"event": "subscribed", "role": role})
    else:
        reply(event, {"event": "error", "message": "unknown action, use ping or subscribe"})
    return {"statusCode": 200}
