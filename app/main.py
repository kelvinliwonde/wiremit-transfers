"""Wiremit transfers API (FastAPI + PostgreSQL)."""

from decimal import Decimal
from pathlib import Path
from typing import Optional

import psycopg
from fastapi import Depends, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app import db
from app.fees import calculate_fee, validate_amount

STATUSES = ("PENDING", "PAID", "FAILED", "CANCELLED")

app = FastAPI(title="Wiremit Transfers API", version="1.0.0")


# ---------- errors: always JSON {"error": "..."} with the right status code ----------

class ApiError(Exception):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        self.message = message


@app.exception_handler(ApiError)
def api_error_handler(_: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.message})


@app.exception_handler(RequestValidationError)
def validation_error_handler(_: Request, exc: RequestValidationError):
    # FastAPI answers 422 by default; the brief asks for 400 with a clear message
    problems = []
    for err in exc.errors():
        field = ".".join(str(part) for part in err["loc"] if part not in ("body", "query", "path"))
        problems.append(f"{field}: {err['msg']}" if field else err["msg"])
    return JSONResponse(status_code=400, content={"error": "; ".join(problems) or "invalid request"})


# ---------- request body and response shape ----------

class TransferIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields are refused, not silently ignored

    customerId: int = Field(gt=0)
    recipientId: int = Field(gt=0)
    amount: Decimal | str  # checked by validate_amount so numbers and strings behave the same


def money(value: Decimal) -> str:
    return f"{value:.2f}"  # money goes out as a string ("52.00") so no client turns it into a float


def transfer_json(row: dict) -> dict:
    return {
        "id": row["id"],
        "customerId": row["customer_id"],
        "recipientId": row["recipient_id"],
        "amount": money(row["amount"]),
        "fee": money(row["fee"]),
        "total": money(row["total"]),
        "currency": "USD",
        "status": row["status"],
        "createdAt": row["created_at"].isoformat(),
        "updatedAt": row["updated_at"].isoformat(),
    }


def get_conn():
    try:
        conn = db.connect()
    except psycopg.OperationalError:
        raise ApiError(503, "database unavailable") from None
    try:
        yield conn
    finally:
        conn.close()


# ---------- endpoints ----------

WEB_PAGE = Path(__file__).parent / "static" / "index.html"


@app.get("/", include_in_schema=False)
def web_page():
    """A small web page for creating, viewing and cancelling transfers (no internet needed)."""
    return FileResponse(WEB_PAGE)


@app.get("/health")
def health():
    try:
        with db.connect() as conn:
            conn.execute("SELECT 1")
    except psycopg.Error:
        return JSONResponse(status_code=503, content={"status": "error", "error": "database unavailable"})
    return {"status": "ok"}


@app.post("/transfers", status_code=201)
def create_transfer(
    body: TransferIn,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    conn=Depends(get_conn),
):
    try:
        amount = validate_amount(body.amount)
    except ValueError as exc:
        raise ApiError(400, str(exc)) from None
    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()
        if not 1 <= len(idempotency_key) <= 100:
            raise ApiError(400, "Idempotency-Key must be 1 to 100 characters")

    with conn.transaction():
        if conn.execute("SELECT 1 FROM customers WHERE id = %s", (body.customerId,)).fetchone() is None:
            raise ApiError(400, f"customer {body.customerId} does not exist")
        recipient = conn.execute(
            "SELECT customer_id FROM recipients WHERE id = %s", (body.recipientId,)
        ).fetchone()
        if recipient is None:
            raise ApiError(400, f"recipient {body.recipientId} does not exist")
        if recipient["customer_id"] != body.customerId:
            raise ApiError(400, f"recipient {body.recipientId} does not belong to customer {body.customerId}")

        fee = calculate_fee(amount)
        # With a key, a second request with the same key inserts nothing (ON CONFLICT DO NOTHING),
        # even if both arrive at the same moment: the unique constraint decides who wins.
        row = conn.execute(
            """INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, idempotency_key)
               VALUES (%s, %s, %s, %s, %s, 'PENDING', %s)
               ON CONFLICT (customer_id, idempotency_key) DO NOTHING
               RETURNING *""",
            (body.customerId, body.recipientId, amount, fee, amount + fee, idempotency_key),
        ).fetchone()
        if row is None:
            # The key was used before: return the first transfer instead of sending money twice
            first = conn.execute(
                "SELECT * FROM transfers WHERE customer_id = %s AND idempotency_key = %s",
                (body.customerId, idempotency_key),
            ).fetchone()
            if first["recipient_id"] != body.recipientId or first["amount"] != amount:
                raise ApiError(409, "this Idempotency-Key was already used for a different transfer")
            return JSONResponse(
                status_code=200, content=transfer_json(first), headers={"Idempotent-Replayed": "true"}
            )
    return transfer_json(row)


@app.get("/transfers/{transfer_id}")
def get_transfer(transfer_id: int, conn=Depends(get_conn)):
    row = conn.execute("SELECT * FROM transfers WHERE id = %s", (transfer_id,)).fetchone()
    if row is None:
        raise ApiError(404, f"transfer {transfer_id} not found")
    return transfer_json(row)


@app.patch("/transfers/{transfer_id}/cancel")
def cancel_transfer(transfer_id: int, conn=Depends(get_conn)):
    with conn.transaction():
        # One statement checks and changes the status together, so two cancels at the same
        # moment (or a cancel racing a payment) can never both succeed.
        row = conn.execute(
            """UPDATE transfers SET status = 'CANCELLED', updated_at = now()
               WHERE id = %s AND status = 'PENDING'
               RETURNING *""",
            (transfer_id,),
        ).fetchone()
        if row is None:
            current = conn.execute("SELECT status FROM transfers WHERE id = %s", (transfer_id,)).fetchone()
            if current is None:
                raise ApiError(404, f"transfer {transfer_id} not found")
            raise ApiError(409, f"only PENDING transfers can be cancelled; this one is {current['status']}")
    return transfer_json(row)


@app.get("/customers/{customer_id}/transfers")
def list_customer_transfers(customer_id: int, status: Optional[str] = None, conn=Depends(get_conn)):
    if status is not None:
        status = status.upper()
        if status not in STATUSES:
            raise ApiError(400, f"status must be one of {', '.join(STATUSES)}")
    if conn.execute("SELECT 1 FROM customers WHERE id = %s", (customer_id,)).fetchone() is None:
        raise ApiError(404, f"customer {customer_id} not found")

    sql = "SELECT * FROM transfers WHERE customer_id = %s"
    params: list = [customer_id]
    if status:
        sql += " AND status = %s"
        params.append(status)
    sql += " ORDER BY created_at DESC, id DESC"
    rows = conn.execute(sql, params).fetchall()
    return [transfer_json(r) for r in rows]
