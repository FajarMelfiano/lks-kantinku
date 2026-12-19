import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


order = load("order_app", "lambda/order-api/app.py")
menu = load("menu_app", "lambda/menu-api/app.py")
worker = load("worker_app", "lambda/kitchen-worker/app.py")


def test_valid_order():
    assert order.validate_order({"items": [{"menu_id": 1, "qty": 2}], "pickup_time": "10:15"}) == []


def test_invalid_order_reports_every_problem():
    errors = order.validate_order({"items": [{"menu_id": "x", "qty": 9}], "pickup_time": "16:00"})
    assert len(errors) == 3


def test_status_transitions():
    assert order.can_transition("QUEUED", "PREPARING")
    assert order.can_transition("PREPARING", "READY")
    assert not order.can_transition("READY", "PREPARING")
    assert not order.can_transition("PICKED_UP", "CANCELLED")


def test_menu_validation():
    assert menu.validate_menu({"name": "Es Degan", "category": "minuman", "price": 5000, "stock": 10}) == []
    assert menu.validate_menu({"name": "X", "category": "LAIN", "price": 10}) != []


def test_notification_text():
    subject, body = worker.build_notification(
        "ORDER_CREATED", {"order_code": "KTN-ABC123", "customer": "a@b.c", "pickup_time": "10:00", "total": 23000})
    assert "KTN-ABC123" in subject
    assert "Rp23.000" in body


def test_health_route_without_db_returns_500(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no db")
    monkeypatch.setattr(menu, "query", boom)
    res = menu.lambda_handler({"httpMethod": "GET", "resource": "/health"}, None)
    assert res["statusCode"] == 500
