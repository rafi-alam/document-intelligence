"""How far two amounts may lie apart and still agree."""

from decimal import Decimal

# Decimals of currencies that do not have two (ISO 4217).
_NO_DECIMALS = frozenset(
    "BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX VND VUV XAF XOF XPF".split()  # noqa: SIM905
)
_THREE_DECIMALS = frozenset("BHD IQD JOD KWD LYD OMR TND".split())  # noqa: SIM905


def _decimals(currency: str | None) -> int:
    if currency in _NO_DECIMALS:
        return 0
    return 3 if currency in _THREE_DECIMALS else 2


def tolerance_for(currency: str | None, base: Decimal) -> Decimal:
    """0.01 for dollars means 1 for yen and 0.001 for Kuwaiti dinars."""
    return base.scaleb(2 - _decimals(currency))


def rounding_per_amount(currency: str | None) -> Decimal:
    """The most that rounding can change one printed amount: half of its smallest unit."""
    return Decimal(5).scaleb(-_decimals(currency) - 1)


def printed_precision(value: Decimal) -> Decimal:
    """Half of the last printed digit: 0.005 for 10.33, and 0 for a whole number."""
    exponent = value.as_tuple().exponent
    return (
        Decimal(5).scaleb(exponent - 1)
        if isinstance(exponent, int) and exponent < 0
        else Decimal(0)
    )


def agree(first: Decimal, second: Decimal, tolerance: Decimal) -> bool:
    return abs(first - second) <= tolerance
