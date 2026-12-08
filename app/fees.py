"""Fee rules for transfers.

Wiremit charges 3% of the amount, with a minimum fee of USD 2.00.
The customer pays the amount plus the fee.

Bugs fixed from the original version:
1. It used 0.3 (30%) instead of 0.03 (3%).
2. `fee == 2` compares and throws the result away; it never set the minimum. It must be `fee = 2`.
3. `round(fee)` rounded to whole dollars (3.60 became 4). Money needs cents.
4. It used floats. Floats can't store most cents exactly (0.1 + 0.2 != 0.3), so money uses Decimal.
5. It accepted any amount. Amounts outside 10..1000, negative, or with fractions of a cent are now refused.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

FEE_RATE = Decimal("0.03")
MIN_FEE = Decimal("2.00")
MIN_AMOUNT = Decimal("10.00")
MAX_AMOUNT = Decimal("1000.00")
CENT = Decimal("0.01")


def to_money(value) -> Decimal:
    """Turn a number or string into an exact Decimal with at most 2 decimal places."""
    if isinstance(value, float):
        value = str(value)  # str(66.67) is "66.67", so we avoid the float's binary error
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("amount must be a number") from None
    if not amount.is_finite():
        raise ValueError("amount must be a number")
    if amount != amount.quantize(CENT):
        raise ValueError("amount can have at most 2 decimal places")
    return amount.quantize(CENT)


def validate_amount(value) -> Decimal:
    amount = to_money(value)
    if amount < MIN_AMOUNT or amount > MAX_AMOUNT:
        raise ValueError(f"amount must be between {MIN_AMOUNT} and {MAX_AMOUNT} USD")
    return amount


def calculate_fee(amount) -> Decimal:
    """Fee for a transfer: 3% of the amount, at least 2.00, rounded to the cent."""
    amount = validate_amount(amount)
    fee = (amount * FEE_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
    if fee < MIN_FEE:
        fee = MIN_FEE
    return fee


def calculate_total(amount) -> Decimal:
    amount = validate_amount(amount)
    return amount + calculate_fee(amount)
