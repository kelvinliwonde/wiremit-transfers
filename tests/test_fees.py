from decimal import Decimal

import pytest

from app.fees import calculate_fee, calculate_total


# The five cases from the brief
@pytest.mark.parametrize(
    "amount, expected_fee",
    [
        ("10.00", "2.00"),
        ("50.00", "2.00"),
        ("66.67", "2.00"),   # 3% is 2.0001, rounds to 2.00, which equals the minimum
        ("100.00", "3.00"),
        ("1000.00", "30.00"),
    ],
)
def test_fee_matches_the_brief(amount, expected_fee):
    assert calculate_fee(amount) == Decimal(expected_fee)


def test_fee_keeps_cents_instead_of_rounding_to_whole_dollars():
    assert calculate_fee("120.00") == Decimal("3.60")   # the old code returned 4
    assert calculate_fee("450.00") == Decimal("13.50")


def test_fee_rounds_half_up_to_the_cent():
    assert calculate_fee("100.50") == Decimal("3.02")   # 3.015 -> 3.02


def test_minimum_fee_applies_just_below_the_break_even_amount():
    assert calculate_fee("66.66") == Decimal("2.00")
    assert calculate_fee("66.84") == Decimal("2.01")    # 2.0052 -> 2.01, above the minimum


def test_numbers_and_strings_give_the_same_fee():
    assert calculate_fee(66.67) == calculate_fee("66.67") == Decimal("2.00")
    assert calculate_fee(100) == Decimal("3.00")


def test_total_is_amount_plus_fee():
    assert calculate_total("50.00") == Decimal("52.00")
    assert calculate_total("1000.00") == Decimal("1030.00")


@pytest.mark.parametrize("bad", ["9.99", "1000.01", "0", "-50", "10.001", "abc", None, "NaN"])
def test_invalid_amounts_are_refused(bad):
    with pytest.raises(ValueError):
        calculate_fee(bad)
