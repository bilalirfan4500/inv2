import os
import tempfile
from io import BytesIO

import pytest
from openpyxl import load_workbook

_test_database = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{_test_database.name}/operations.sqlite3"
os.environ["SECRET_KEY"] = "tests-only-key-with-adequate-random-looking-length"
os.environ["INITIAL_ADMIN_USERNAME"] = "test-admin"
os.environ["INITIAL_ADMIN_EMAIL"] = "test-admin@example.com"
os.environ["INITIAL_ADMIN_PASSWORD"] = "test-password-only"

from fastapi.testclient import TestClient

from container_management_system.main import Base, app, engine


@pytest.fixture(scope="module", autouse=True)
def dispose_test_database():
    yield
    engine.dispose()
    _test_database.cleanup()


def test_container_destuffing_inventory_reconciliation_and_dispatch():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as client:
        login = client.post(
            "/api/auth/login",
            json={"username": "test-admin", "password": "test-password-only"},
        )
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        management = client.post(
            "/api/auth/users",
            json={
                "username": "report-viewer",
                "email": "report-viewer@example.com",
                "password": "management-password",
                "role": "Management / Reporting",
            },
            headers=headers,
        )
        assert management.status_code == 201
        viewer_login = client.post(
            "/api/auth/login",
            json={"username": "report-viewer", "password": "management-password"},
        )
        viewer_headers = {"Authorization": f"Bearer {viewer_login.json()['access_token']}"}
        assert client.get("/api/dashboard", headers=viewer_headers).status_code == 200
        assert client.get("/api/auth/users", headers=viewer_headers).status_code == 403
        assert client.post(
            "/api/shipping-lines",
            json={"name": "Forbidden Line", "code": "NOPE"},
            headers=viewer_headers,
        ).status_code == 403

        line = client.post(
            "/api/shipping-lines",
            json={"name": "North Star Shipping", "code": "NSS"},
            headers=headers,
        )
        warehouse = client.post(
            "/api/warehouses",
            json={"name": "Warehouse A", "code": "WH-A", "location": "Terminal east"},
            headers=headers,
        )
        assert line.status_code == 201
        assert warehouse.status_code == 201

        container = client.post(
            "/api/containers",
            json={
                "number": "NLCU1234567",
                "size": "20ft",
                "shipping_line_id": line.json()["id"],
                "vessel": "NLC Pioneer",
            },
            headers=headers,
        )
        assert container.status_code == 201
        assert container.json()["status"] == "Inside"
        invalid_cargo = client.post(
            "/api/destuffing",
            json={
                "container_id": container.json()["id"],
                "items": [{
                    "item_name": "Invalid count",
                    "quantity": 2,
                    "damaged_quantity": 3,
                    "warehouse_id": warehouse.json()["id"],
                }],
            },
            headers=headers,
        )
        assert invalid_cargo.status_code == 422
        assert client.post("/api/containers", json={
            "number": "nlcu 1234567",
            "size": "20ft",
            "shipping_line_id": line.json()["id"],
        }, headers=headers).status_code == 409

        destuffing = client.post(
            "/api/destuffing",
            json={
                "container_id": container.json()["id"],
                "status": "Completed",
                "items": [
                    {
                        "item_name": "Industrial fasteners",
                        "item_code": "FAST-01",
                        "quantity": 12,
                        "damaged_quantity": 1,
                        "unit": "cartons",
                        "warehouse_id": warehouse.json()["id"],
                        "rack": "04",
                    },
                    {
                        "item_name": "Industrial fasteners",
                        "item_code": "FAST-01",
                        "quantity": 3,
                        "unit": "cartons",
                        "warehouse_id": warehouse.json()["id"],
                        "rack": "05",
                    },
                ],
            },
            headers=headers,
        )
        assert destuffing.status_code == 201
        excel = client.get("/api/containers/export.xlsx", headers=headers)
        assert excel.status_code == 200
        workbook = load_workbook(BytesIO(excel.content), read_only=True)
        assert workbook.active["A2"].value == "NLCU1234567"
        inventory = client.get("/api/inventory?search=FAST-01", headers=headers).json()
        assert len(inventory) == 2
        assert sum(float(item["quantity"]) for item in inventory) == 15
        assert sum(float(item["damaged_quantity"]) for item in inventory) == 1
        assert len(client.get("/api/inventory/transactions", headers=headers).json()) == 2

        reconciliation = client.post(
            "/api/reconciliations",
            json={
                "stock_id": inventory[0]["id"],
                "physical_quantity": 10,
                "reason": "Physical count",
            },
            headers=headers,
        )
        assert reconciliation.status_code == 201
        assert reconciliation.json()["status"] == "Pending Verification"
        approved = client.post(
            f"/api/reconciliations/{reconciliation.json()['id']}/approve",
            headers=headers,
        )
        assert approved.status_code == 200
        assert client.get("/api/reconciliations", headers=headers).json()[0]["status"] == "Shortage"
        stale_count = client.post(
            "/api/reconciliations",
            json={"stock_id": inventory[0]["id"], "physical_quantity": 9},
            headers=headers,
        )
        assert stale_count.status_code == 201
        assert client.post(
            "/api/inventory/stock-in",
            json={"stock_id": inventory[0]["id"], "quantity": 1},
            headers=headers,
        ).status_code == 200
        assert client.post(
            f"/api/reconciliations/{stale_count.json()['id']}/approve",
            headers=headers,
        ).status_code == 409

        assert client.post(
            "/api/inventory/stock-out",
            json={"stock_id": inventory[0]["id"], "quantity": 11},
            headers=headers,
        ).status_code == 409
        assert client.post(
            "/api/containers/999999/gate-out", json={}, headers=headers
        ).status_code == 404
        dispatch = client.post(
            f"/api/containers/{container.json()['id']}/gate-out",
            json={"destination": "North depot", "truck_number": "TRK-21"},
            headers=headers,
        )
        assert dispatch.status_code == 201
        assert dispatch.json()["status"] == "Dispatched"
        history = client.get(
            f"/api/containers/{container.json()['id']}/history",
            headers=headers,
        )
        assert history.status_code == 200
        assert [event["type"] for event in history.json()["timeline"]][-1] == "Gate Out"
        assert client.post(
            f"/api/containers/{container.json()['id']}/gate-out",
            json={},
            headers=headers,
        ).status_code == 409

        duplicate_number_after_dispatch = client.post(
            "/api/containers",
            json={
                "number": "NLCU1234567",
                "size": "20ft",
                "shipping_line_id": line.json()["id"],
            },
            headers=headers,
        )
        assert duplicate_number_after_dispatch.status_code == 201
        dashboard = client.get("/api/dashboard", headers=headers).json()
        assert len(dashboard["inventory_movement"]) == 6
        assert client.get("/api/reports/container-sizes", headers=headers).status_code == 200
        assert client.get("/api/reports/pending-containers", headers=headers).status_code == 200
