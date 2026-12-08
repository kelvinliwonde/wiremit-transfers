"""Money-safety tests: retries must not send money twice, and requests that arrive at the
same moment must not both succeed."""

import threading


def _run_together(count, action):
    """Start `count` copies of `action` at exactly the same moment and collect their results."""
    barrier = threading.Barrier(count)
    results = [None] * count

    def worker(i):
        barrier.wait()
        results[i] = action()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


# ---------- Idempotency-Key on POST /transfers ----------


def test_retry_with_same_key_returns_the_first_transfer(client):
    body = {"customerId": 1, "recipientId": 1, "amount": 120}
    headers = {"Idempotency-Key": "phone-123-order-1"}

    first = client.post("/transfers", json=body, headers=headers)
    retry = client.post("/transfers", json=body, headers=headers)

    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.headers["Idempotent-Replayed"] == "true"
    assert retry.json()["id"] == first.json()["id"]


def test_retry_does_not_create_a_second_transfer(client):
    before = len(client.get("/customers/1/transfers").json())
    body = {"customerId": 1, "recipientId": 1, "amount": 50}
    for _ in range(3):
        client.post("/transfers", json=body, headers={"Idempotency-Key": "same-key"})
    assert len(client.get("/customers/1/transfers").json()) == before + 1


def test_same_key_with_a_different_amount_is_409(client):
    headers = {"Idempotency-Key": "key-A"}
    client.post("/transfers", json={"customerId": 1, "recipientId": 1, "amount": 50}, headers=headers)
    response = client.post(
        "/transfers", json={"customerId": 1, "recipientId": 1, "amount": 60}, headers=headers
    )
    assert response.status_code == 409
    assert "different transfer" in response.json()["error"]


def test_same_key_for_different_customers_are_separate(client):
    headers = {"Idempotency-Key": "shared-key"}
    a = client.post("/transfers", json={"customerId": 1, "recipientId": 1, "amount": 50}, headers=headers)
    b = client.post("/transfers", json={"customerId": 2, "recipientId": 3, "amount": 50}, headers=headers)
    assert a.status_code == b.status_code == 201
    assert a.json()["id"] != b.json()["id"]


def test_without_a_key_every_request_is_a_new_transfer(client):
    body = {"customerId": 1, "recipientId": 1, "amount": 50}
    assert (
        client.post("/transfers", json=body).json()["id"] != client.post("/transfers", json=body).json()["id"]
    )


def test_empty_key_is_400(client):
    response = client.post(
        "/transfers",
        json={"customerId": 1, "recipientId": 1, "amount": 50},
        headers={"Idempotency-Key": "  "},
    )
    assert response.status_code == 400


# ---------- requests at the same moment ----------


def test_simultaneous_retries_with_one_key_create_one_transfer(client):
    body = {"customerId": 2, "recipientId": 3, "amount": 75}
    before = len(client.get("/customers/2/transfers").json())

    results = _run_together(
        5, lambda: client.post("/transfers", json=body, headers={"Idempotency-Key": "burst-1"})
    )

    assert sorted(r.status_code for r in results) == [200, 200, 200, 200, 201]
    assert len({r.json()["id"] for r in results}) == 1
    assert len(client.get("/customers/2/transfers").json()) == before + 1


def test_simultaneous_cancels_only_one_succeeds(client):
    results = _run_together(5, lambda: client.patch("/transfers/2/cancel"))

    codes = sorted(r.status_code for r in results)
    assert codes == [200, 409, 409, 409, 409]
    assert client.get("/transfers/2").json()["status"] == "CANCELLED"
