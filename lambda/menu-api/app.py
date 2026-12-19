"""kantin-menu-api: menu catalogue of the school canteen.

GET  /menus                 public, ?category=MAKANAN|MINUMAN|SNACK
GET  /menus/{id}            public
POST /menus                 kitchen group only
PUT  /menus/{id}/stock      kitchen group only, {"stock": 25}
GET  /health                public
"""
import os

from kantin_common import log, parse_body, query, response, user_groups

CATEGORIES = {"MAKANAN", "MINUMAN", "SNACK"}


def validate_menu(data):
    errors = []
    name = str(data.get("name", "")).strip()
    if not 2 <= len(name) <= 80:
        errors.append("name must be 2-80 characters")
    if str(data.get("category", "")).upper() not in CATEGORIES:
        errors.append("category must be one of " + ", ".join(sorted(CATEGORIES)))
    try:
        price = int(data.get("price", -1))
        if price < 500 or price > 100000:
            errors.append("price must be between 500 and 100000")
    except (TypeError, ValueError):
        errors.append("price must be an integer")
    try:
        stock = int(data.get("stock", 0))
        if stock < 0:
            errors.append("stock must be >= 0")
    except (TypeError, ValueError):
        errors.append("stock must be an integer")
    return errors


def lambda_handler(event, context):
    method = event.get("httpMethod", "GET")
    resource = event.get("resource", "")
    params = event.get("pathParameters") or {}
    qs = event.get("queryStringParameters") or {}
    try:
        if method == "OPTIONS":
            return response(200, {})
        if resource == "/health":
            query("SELECT 1", fetch="one")
            return response(200, {"status": "healthy", "service": "kantin-menu-api",
                                  "version": os.environ.get("APP_VERSION", "1.0.0")})
        if resource == "/menus" and method == "GET":
            category = qs.get("category")
            if category:
                rows = query("SELECT * FROM menus WHERE is_active AND category = %s ORDER BY id",
                             (category.upper(),))
            else:
                rows = query("SELECT * FROM menus WHERE is_active ORDER BY category, id")
            return response(200, {"items": rows, "count": len(rows)})
        if resource == "/menus/{id}" and method == "GET":
            row = query("SELECT * FROM menus WHERE id = %s", (int(params["id"]),), fetch="one")
            return response(200, row) if row else response(404, {"error": "menu not found"})
        if resource == "/menus" and method == "POST":
            if "kitchen" not in user_groups(event):
                return response(403, {"error": "only kitchen staff can add menus"})
            data = parse_body(event)
            errors = validate_menu(data)
            if errors:
                return response(400, {"errors": errors})
            row = query(
                "INSERT INTO menus (name, category, price, stock) VALUES (%s, %s, %s, %s) RETURNING *",
                (data["name"].strip(), data["category"].upper(), int(data["price"]), int(data.get("stock", 0))),
                fetch="one",
            )
            log("info", "menu created", menu_id=row["id"])
            return response(201, row)
        if resource == "/menus/{id}/stock" and method == "PUT":
            if "kitchen" not in user_groups(event):
                return response(403, {"error": "only kitchen staff can update stock"})
            data = parse_body(event)
            stock = int(data.get("stock", -1))
            if stock < 0:
                return response(400, {"error": "stock must be >= 0"})
            row = query("UPDATE menus SET stock = %s, updated_at = now() WHERE id = %s RETURNING *",
                        (stock, int(params["id"])), fetch="one")
            return response(200, row) if row else response(404, {"error": "menu not found"})
        return response(404, {"error": f"route {method} {resource} not found"})
    except ValueError as exc:
        return response(400, {"error": str(exc)})
    except Exception as exc:  # noqa: BLE001
        log("error", "unhandled error", error=str(exc))
        return response(500, {"error": "internal server error"})
