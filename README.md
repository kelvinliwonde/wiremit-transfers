# Wiremit Transfers Service

First version of a transfers service: customers send USD to their saved recipients.
Wiremit charges **3% of the amount, minimum USD 2.00**; the customer pays amount + fee;
amounts must be **USD 10 to 1,000**.

Built with **Python 3.12, FastAPI and PostgreSQL 16**, run with Docker.

## Start the service

You need Docker Desktop (or Docker Engine with the compose plugin).

```bash
cp .env.example .env          # Windows: copy .env.example .env
# edit .env and set your own POSTGRES_PASSWORD
docker compose up --build
```

This starts PostgreSQL, loads `schema.sql` and `seed.sql`, and starts the API on
**http://localhost:8000**.

- **http://localhost:8000/** — a simple web page to send, list and cancel transfers (no internet needed)
- **http://localhost:8000/docs** — interactive API docs (try every endpoint in the browser)

To start again from fresh sample data: `docker compose down -v` then `docker compose up --build`.

### Try it

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/transfers -H "Content-Type: application/json" \
     -d '{"customerId": 1, "recipientId": 1, "amount": 120}'
curl -X POST http://localhost:8000/transfers -H "Content-Type: application/json" \
     -d '{"customerId": 1, "recipientId": 1, "amount": 5}'          # 400: amount too small
curl http://localhost:8000/transfers/12
curl -X PATCH http://localhost:8000/transfers/12/cancel
curl "http://localhost:8000/customers/1/transfers?status=PENDING"
```

### Run the three SQL queries

```bash
docker compose exec db psql -U wiremit -d wiremit -f /queries.sql
```

## Endpoints

| Endpoint | Result |
|---|---|
| `GET /health` | `{"status": "ok"}`, or **503** if the database can't be reached |
| `POST /transfers` | Body `customerId`, `recipientId`, `amount`. **201** with the saved PENDING transfer (fee and total calculated). **400** with `{"error": "..."}` for invalid input: unknown customer, recipient not owned by the customer, amount outside 10–1,000 or with more than 2 decimals, missing or extra fields. Optional header **`Idempotency-Key`**: a retry with the same key returns the first transfer (**200**, header `Idempotent-Replayed: true`) instead of sending money twice; the same key with a different recipient or amount is **409** |
| `GET /transfers/{id}` | The transfer, or **404** |
| `PATCH /transfers/{id}/cancel` | Cancels a PENDING transfer. **409** if it is not PENDING, **404** if it doesn't exist |
| `GET /customers/{id}/transfers` | The customer's transfers, newest first. Optional `?status=PENDING` (any case). **400** for an unknown status, **404** for an unknown customer |

Money is returned as strings with 2 decimals (`"123.60"`) so no client turns it into a float.

## Run the tests

The fee tests need nothing else. The API tests need PostgreSQL and **reset the database to the
sample data before every test**, so point them at a database you don't mind wiping:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt        # Windows: .venv\Scripts\pip ...
docker compose up -d db
export DATABASE_URL=postgresql://wiremit:<your password>@localhost:5432/wiremit
#   Windows PowerShell: $env:DATABASE_URL = "postgresql://wiremit:<your password>@localhost:5432/wiremit"
pytest -v
```

GitHub Actions (`.github/workflows/ci.yml`) runs on every push:
1. code style with **ruff** (`ruff check` and `ruff format --check`);
2. all unit, API and money-safety tests against a real PostgreSQL;
3. `docker compose up --build`, then a smoke test (health, create, read, cancel, an invalid
   transfer returns 400) and the three SQL queries.

## Files

| File | What it is |
|---|---|
| `schema.sql` | Tables, keys, constraints and indexes |
| `seed.sql` | Sample data: 4 customers, 5 recipients, 11 transfers (dates relative to `now()`) |
| `queries.sql` | (a) PENDING transfers older than 1 hour, (b) totals per customer this month, (c) customers who never sent a transfer |
| `app/fees.py` | The fixed fee calculation |
| `app/main.py` | The API |
| `app/db.py` | Database connection from environment variables |
| `app/static/index.html` | The web page (plain HTML and JavaScript, calls the API) |
| `tests/` | `test_fees.py` (unit tests), `test_api.py` (endpoint tests), `test_safety.py` (retries and simultaneous requests) |
| `pyproject.toml` | ruff (code style) and pytest settings |

## Task 2: what was wrong with the fee function

1. `amount * 0.3` charged **30%**; the fee is **3%** (`0.03`).
2. `fee == 2` **compares** instead of assigning, so the minimum fee was never applied.
3. `round(fee)` rounded to **whole dollars** (3.60 became 4). The fee is now rounded to the cent (half up).
4. It used **floats**, which can't hold most cents exactly. Money now uses `Decimal` in Python and `NUMERIC(12,2)` in the database.
5. It accepted any amount. Amounts outside 10–1,000, non-numbers and fractions of a cent are refused.

## Where I focused, and why

I focused on the **backend and the data layer**. My degree is in Applied Mathematics and
Computational Science, so I'm most at home with exact calculations, data and the rules
that keep them correct. When a service moves real money, I think those matter most:

- **Exact money.** `Decimal`/`NUMERIC` everywhere, no floats, amounts sent back as strings.
- **The database protects itself, not only the API.** CHECK constraints for the amount range,
  the allowed statuses and `total = amount + fee`. A composite foreign key
  `(recipient_id, customer_id) → recipients(id, customer_id)` means a transfer can never
  point to another customer's recipient, even if a bug skipped the API check.
- **Safe cancelling.** Cancel is a single `UPDATE ... WHERE id = ? AND status = 'PENDING'`, so
  two requests at the same time (or a cancel racing a payment update) can't both succeed.
- **No double transfers on retry.** Phones on weak networks retry. With an `Idempotency-Key`,
  a retried `POST /transfers` returns the first transfer. A unique constraint on
  `(customer_id, idempotency_key)` plus `INSERT ... ON CONFLICT DO NOTHING` means even
  simultaneous retries create exactly one transfer.
- **Clear errors.** Every error is JSON `{"error": "..."}` with the status code from the brief
  (FastAPI's default 422 for bad input is changed to 400).
- **Tests (47).** 18 unit tests for the fee rule, 21 endpoint tests (valid and invalid input,
  404, 409, ordering, filters, database down) and 8 money-safety tests that fire 5 requests at
  the same moment: 5 retries with one key create one transfer; 5 cancels, only one succeeds.

I did the DevOps part (Docker, compose, CI with a code-style check) to a solid level, and added a
small web page at `/` (plain HTML and JavaScript, no build step, works offline) so transfers can
be created, listed and cancelled without any tools.

## Assumptions

- **Query (b)** counts all transfers created this calendar month except CANCELLED ones,
  because a cancelled transfer moved no money. Change the `status <> 'CANCELLED'` line to count
  only PAID ones if that's the business meaning.
- Fee rounding is **half up to the cent** (3.015 becomes 3.02).
- An unknown customer or a recipient that isn't theirs returns **400** on `POST /transfers`
  (invalid input, as the brief says), while an unknown customer on
  `GET /customers/{id}/transfers` returns **404** (the resource doesn't exist).
- Times are stored with time zone (`TIMESTAMPTZ`) and returned in ISO 8601.
- New transfers are always PENDING; marking them PAID/FAILED belongs to a payment step that
  isn't in this brief.

## What I would do next

- Make the `Idempotency-Key` required for all clients, and expire old keys after 24 hours.
- Authentication, so a customer can only see and create their own transfers.
- Endpoints to manage customers and recipients, and the PAID/FAILED payment flow with an audit
  log of every status change.
- Migrations (e.g. Alembic) instead of a single schema file, and a connection pool.

## Note on tools

I used an AI coding assistant while building this, as the brief allows. I reviewed every
file and can explain each line and decision.
