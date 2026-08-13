"""
Tests for the restocking order endpoint (POST /api/orders/restock) and the
unit_cost/lead_time_days fields added to /api/demand for the Restocking tab.
"""
import pytest


class TestDemandForecastRestockFields:
    """The Restocking tab prices and schedules recommendations off /api/demand."""

    def test_demand_forecasts_include_restock_fields(self, client):
        """Every forecast must carry the fields the budget allocator depends on."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0

        for forecast in data:
            assert "unit_cost" in forecast
            assert "lead_time_days" in forecast
            assert isinstance(forecast["unit_cost"], (int, float))
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["unit_cost"] > 0
            assert forecast["lead_time_days"] > 0


def _sample_line(sku="WDG-001", name="Industrial Widget Type A", quantity=10,
                  unit_cost=42.5, lead_time_days=21, category="Actuators",
                  warehouse="San Francisco"):
    """One restock line item, matching the CreateRestockOrderRequest schema."""
    return {
        "sku": sku,
        "name": name,
        "quantity": quantity,
        "unit_cost": unit_cost,
        "lead_time_days": lead_time_days,
        "category": category,
        "warehouse": warehouse,
    }


class TestCreateRestockOrder:
    """Test suite for POST /api/orders/restock."""

    def test_create_restock_order_success(self, client):
        """A well-formed single-line order is accepted and priced correctly."""
        payload = {"items": [_sample_line(quantity=10, unit_cost=42.5)], "budget": 1000}
        response = client.post("/api/orders/restock", json=payload)
        assert response.status_code == 201

        order = response.json()
        assert order["total_value"] == 425.0
        assert order["status"] == "Processing"
        assert order["order_type"] == "restock"
        assert order["customer"] == "Internal Restock"
        assert order["lead_time_days"] == 21
        assert len(order["items"]) == 1
        assert order["items"][0]["sku"] == "WDG-001"
        assert order["items"][0]["unit_price"] == 42.5
        assert order["items"][0]["quantity"] == 10

    def test_restock_order_number_prefixed(self, client):
        """Restock order numbers are distinguishable from seeded ORD-* numbers."""
        response = client.post("/api/orders/restock", json={"items": [_sample_line()]})
        assert response.status_code == 201
        assert response.json()["order_number"].startswith("RST-")

    def test_restock_order_appears_in_orders_list(self, client):
        """Submitted orders must show up via the existing GET /api/orders."""
        create_response = client.post("/api/orders/restock", json={"items": [_sample_line()]})
        assert create_response.status_code == 201
        created_id = create_response.json()["id"]

        list_response = client.get("/api/orders")
        assert list_response.status_code == 200
        all_ids = [order["id"] for order in list_response.json()]
        assert created_id in all_ids

    def test_restock_order_retrievable_by_id(self, client):
        """The order is fetchable through the existing GET /api/orders/{id} route."""
        created = client.post("/api/orders/restock", json={"items": [_sample_line()]}).json()

        response = client.get(f"/api/orders/{created['id']}")
        assert response.status_code == 200
        assert response.json()["order_type"] == "restock"

    def test_expected_delivery_uses_slowest_line(self, client):
        """expected_delivery must track the longest lead time, not the shortest or the sum."""
        payload = {
            "items": [
                _sample_line(sku="FAST-1", lead_time_days=5),
                _sample_line(sku="SLOW-1", lead_time_days=20),
            ]
        }
        response = client.post("/api/orders/restock", json=payload)
        assert response.status_code == 201

        order = response.json()
        assert order["lead_time_days"] == 20

        from datetime import datetime
        order_date = datetime.fromisoformat(order["order_date"])
        expected_delivery = datetime.fromisoformat(order["expected_delivery"])
        assert (expected_delivery - order_date).days == 20

    def test_multi_line_total_value(self, client):
        """total_value must sum quantity * unit_cost across every line."""
        payload = {
            "items": [
                _sample_line(sku="A", quantity=10, unit_cost=5.0),
                _sample_line(sku="B", quantity=3, unit_cost=100.0),
            ]
        }
        response = client.post("/api/orders/restock", json=payload)
        assert response.status_code == 201
        assert response.json()["total_value"] == pytest.approx(350.0)

    def test_single_warehouse_and_category_are_stamped(self, client):
        """When every line shares one warehouse/category, the order inherits it."""
        payload = {"items": [
            _sample_line(sku="A", warehouse="Tokyo", category="Sensors"),
            _sample_line(sku="B", warehouse="Tokyo", category="Sensors"),
        ]}
        response = client.post("/api/orders/restock", json=payload)
        order = response.json()
        assert order["warehouse"] == "Tokyo"
        assert order["category"] == "Sensors"

    def test_mixed_warehouse_leaves_field_null(self, client):
        """A restock spanning warehouses must not be mis-attributed to just one."""
        payload = {"items": [
            _sample_line(sku="A", warehouse="Tokyo"),
            _sample_line(sku="B", warehouse="London"),
        ]}
        response = client.post("/api/orders/restock", json=payload)
        order = response.json()
        assert order["warehouse"] is None

    def test_empty_items_rejected(self, client):
        """An order with no line items is not a valid restock order."""
        response = client.post("/api/orders/restock", json={"items": []})
        assert response.status_code == 400
        assert "detail" in response.json()

    def test_zero_quantity_rejected(self, client):
        """A zero-quantity line is meaningless and must be rejected."""
        response = client.post("/api/orders/restock", json={"items": [_sample_line(quantity=0)]})
        assert response.status_code == 400

    def test_negative_quantity_rejected(self, client):
        """A negative quantity must be rejected, not silently subtracted."""
        response = client.post("/api/orders/restock", json={"items": [_sample_line(quantity=-5)]})
        assert response.status_code == 400

    def test_order_exceeding_budget_rejected(self, client):
        """The server must re-validate budget, not trust the client's allocation."""
        payload = {
            "items": [_sample_line(quantity=100, unit_cost=42.5)],  # $4,250
            "budget": 100,
        }
        response = client.post("/api/orders/restock", json=payload)
        assert response.status_code == 400
        assert "budget" in response.json()["detail"].lower()

    def test_order_within_budget_accepted(self, client):
        """A total at or under budget must succeed."""
        payload = {"items": [_sample_line(quantity=1, unit_cost=42.5)], "budget": 42.5}
        response = client.post("/api/orders/restock", json=payload)
        assert response.status_code == 201

    def test_missing_items_field_is_validation_error(self, client):
        """Pydantic should reject a payload missing the required items field."""
        response = client.post("/api/orders/restock", json={"budget": 500})
        assert response.status_code == 422

    def test_dashboard_pending_orders_includes_restock(self, client):
        """A freshly submitted restock order is 'Processing', so it must count as pending."""
        before = client.get("/api/dashboard/summary").json()["pending_orders"]
        client.post("/api/orders/restock", json={"items": [_sample_line()]})
        after = client.get("/api/dashboard/summary").json()["pending_orders"]
        assert after == before + 1
