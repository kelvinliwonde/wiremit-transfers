"""API tests. Sample data (seed.sql): customer 1 owns recipients 1 and 2, customer 2 owns
recipient 3, customer 4 has never sent a transfer. Transfer 2 is PENDING, transfer 1 is PAID."""

from app import db

# ---------- GET /health ----------


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_reports_database_down(client, monkeypatch):
    monkeypatch.setattr(db, "database_url", lambda: "postgresql://nobody:wrong@127.0.0.1:1/none")
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "error"


# ---------- POST /transfers ----------


def test_create_transfer(client):
    response = client.post("/transfers", json={"customerId": 1, "recipientId": 1, "amount": 120})
    assert response.status_code == 201
    body = response.json()
    assert body["amount"] == "120.00"
    assert body["fee"] == "3.60"
    assert body["total"] == "123.60"
    assert body["status"] == "PENDING"
    assert body["customerId"] == 1 and body["recipientId"] == 1

    saved = client.get(f"/transfers/{body['id']}")
    assert saved.status_code == 200
    assert saved.json()["total"] == "123.60"


def test_create_transfer_minimum_fee_with_string_amount(client):
    response = client.post("/transfers", json={"customerId": 2, "recipientId": 3, "amount": "66.67"})
    assert response.status_code == 201
    assert response.json()["fee"] == "2.00"
    assert response.json()["total"] == "68.67"


def test_amount_too_small_is_rejected(client):
    response = client.post("/transfers", json={"customerId": 1, "recipientId": 1, "amount": 9.99})
    assert response.status_code == 400
    assert "between" in response.json()["error"]


def test_amount_too_large_is_rejected(client):
    response = client.post("/transfers", json={"customerId": 1, "recipientId": 1, "amount": 1000.01})
    assert response.status_code == 400


def test_amount_with_fraction_of_a_cent_is_rejected(client):
    response = client.post("/transfers", json={"customerId": 1, "recipientId": 1, "amount": "10.005"})
    assert response.status_code == 400
    assert "2 decimal places" in response.json()["error"]


def test_missing_field_is_rejected(client):
    response = client.post("/transfers", json={"customerId": 1, "amount": 50})
    assert response.status_code == 400
    assert "recipientId" in response.json()["error"]


def test_unknown_customer_is_rejected(client):
    response = client.post("/transfers", json={"customerId": 999, "recipientId": 1, "amount": 50})
    assert response.status_code == 400
    assert "customer 999 does not exist" in response.json()["error"]


def test_recipient_of_another_customer_is_rejected(client):
    response = client.post("/transfers", json={"customerId": 1, "recipientId": 3, "amount": 50})
    assert response.status_code == 400
    assert "does not belong" in response.json()["error"]


def test_invalid_input_saves_nothing(client):
    before = len(client.get("/customers/1/transfers").json())
    client.post("/transfers", json={"customerId": 1, "recipientId": 3, "amount": 50})
    assert len(client.get("/customers/1/transfers").json()) == before


# ---------- GET /transfers/{id} ----------


def test_get_unknown_transfer_is_404(client):
    response = client.get("/transfers/99999")
    assert response.status_code == 404


# ---------- PATCH /transfers/{id}/cancel ----------


def test_cancel_pending_transfer_then_cancel_again_is_409(client):
    first = client.patch("/transfers/2/cancel")
    assert first.status_code == 200
    assert first.json()["status"] == "CANCELLED"

    second = client.patch("/transfers/2/cancel")
    assert second.status_code == 409


def test_cancel_paid_transfer_is_409(client):
    response = client.patch("/transfers/1/cancel")
    assert response.status_code == 409
    assert "PAID" in response.json()["error"]


def test_cancel_unknown_transfer_is_404(client):
    assert client.patch("/transfers/99999/cancel").status_code == 404


# ---------- GET /customers/{id}/transfers ----------


def test_list_is_newest_first(client):
    transfers = client.get("/customers/1/transfers").json()
    assert len(transfers) == 5
    dates = [t["createdAt"] for t in transfers]
    assert dates == sorted(dates, reverse=True)


def test_list_with_status_filter(client):
    transfers = client.get("/customers/1/transfers", params={"status": "pending"}).json()
    assert len(transfers) == 2
    assert all(t["status"] == "PENDING" for t in transfers)


def test_list_with_invalid_status_is_400(client):
    assert client.get("/customers/1/transfers", params={"status": "LOST"}).status_code == 400


def test_list_for_unknown_customer_is_404(client):
    assert client.get("/customers/999/transfers").status_code == 404


def test_customer_without_transfers_gets_empty_list(client):
    response = client.get("/customers/4/transfers")
    assert response.status_code == 200
    assert response.json() == []


# ---------- GET / (web page) ----------


def test_web_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Send transfer" in response.text
