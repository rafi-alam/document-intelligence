"""Turns printed text into amounts, dates and currency codes.

Each function returns a value only when the text can be read in one way. Otherwise it raises
UnclearValueError with a reason, and the field goes to a person.
"""

import re
import unicodedata
from collections.abc import Iterable
from datetime import date
from decimal import Decimal


class UnclearValueError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# ISO 4217 codes of money in circulation.
CURRENCY_CODES = frozenset(
    """AED AFN ALL AMD AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN
    BZD CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS
    GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW
    KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD
    NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD
    SHP SLE SOS SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES
    VND VUV WST XAF XCD XCG XOF XPF YER ZAR ZMW ZWG""".split()  # noqa: SIM905
)
_CURRENCY_NAMES = {
    "€": "EUR", "euro": "EUR", "euros": "EUR",
    "£": "GBP", "pound sterling": "GBP", "pounds sterling": "GBP",
    "৳": "BDT", "tk": "BDT", "taka": "BDT", "টাকা": "BDT",
    "₹": "INR", "indian rupee": "INR", "indian rupees": "INR",
    "us$": "USD", "us dollar": "USD", "us dollars": "USD",
    "a$": "AUD", "au$": "AUD", "ca$": "CAD", "c$": "CAD", "nz$": "NZD", "s$": "SGD", "hk$": "HKD",
    "₩": "KRW", "₺": "TRY", "₫": "VND", "₴": "UAH", "₦": "NGN", "₱": "PHP", "฿": "THB",
    "zł": "PLN", "r$": "BRL", "₪": "ILS",
}  # fmt: skip
# Used by several countries, so the symbol alone does not say which currency it is.
_SHARED_CURRENCY_NAMES = frozenset(
    ["$", "¥", "kr", "kr.", "rs", "₨", "dollar", "dollars", "rupee", "rupees", "krone", "krona",
     "kroner", "kronor", "pound", "pounds", "yen", "yuan", "dirham", "dirhams", "dinar", "riyal"]
)  # fmt: skip


def parse_currency(text: str) -> str:
    codes = {code for code in re.findall(r"[A-Z]{3}", text) if code in CURRENCY_CODES}
    if len(codes) == 1:
        return codes.pop()
    if len(codes) > 1:
        raise UnclearValueError("several_currencies")
    name = " ".join(text.casefold().split()).strip("()[]:")
    if name.upper() in CURRENCY_CODES:
        return name.upper()
    if found := _CURRENCY_NAMES.get(name) or _CURRENCY_NAMES.get(name.rstrip(".")):
        return found
    if name in _SHARED_CURRENCY_NAMES:
        raise UnclearValueError("currency_symbol_is_shared")
    raise UnclearValueError("not_a_known_currency")


_SPACES = " \u00a0\u202f\u2009"
_NUMBER = re.compile(rf"\d(?:[\d.,'’{_SPACES}]*\d)?")


def _plain_digits(text: str) -> str:
    """Write digits of any script as 0 to 9."""
    return "".join(str(unicodedata.digit(c)) if c.isdecimal() else c for c in text)


def detect_decimal_mark(texts: Iterable[str]) -> str | None:
    """Whether the document writes 1,250.50 or 1.250,50, judged from all its numbers."""
    votes = {".": 0, ",": 0}
    for text in texts:
        for number in re.findall(r"(?<![\d.,])\d[\d.,]*\d(?![\d.,]*\d)", _plain_digits(text)):
            marks = [character for character in number if character in ".,"]
            if len(set(marks)) == 2:
                votes[marks[-1]] += 1
            elif len(marks) == 1 and len(number.rpartition(marks[0])[2]) != 3:
                votes[marks[0]] += 1
            elif len(marks) > 1 and _is_grouped(number, marks[0]):
                votes["." if marks[0] == "," else ","] += 1
    best, other = sorted(votes, key=lambda mark: votes[mark], reverse=True)
    # A few stray hits, such as "v1.2" or a date, must not hide a clear majority.
    return best if votes[best] > 4 * votes[other] else None


def _is_grouped(number: str, mark: str) -> bool:
    """1,250,000 or, as in South Asia, 12,50,000."""
    first, *middle, last = number.split(mark)
    if not 1 <= len(first) <= 3 or len(last) != 3:
        return False
    return all(len(g) == 3 for g in middle) or (
        len(first) <= 2 and all(len(g) == 2 for g in middle)
    )


def parse_amount(text: str, decimal_mark: str | None, allow_unit: bool = False) -> Decimal:
    """decimal_mark is what detect_decimal_mark found. allow_unit accepts "2 pcs"."""
    text = _plain_digits(text).strip()
    if "%" in text:
        raise UnclearValueError("percentage_not_amount")
    # "5,000/-" and "5,000/=" are common ways to write a round amount.
    text = re.sub(r"/[-=]$", "", text)
    numbers = _NUMBER.findall(text)
    if len(numbers) != 1:
        raise UnclearValueError("not_a_single_number")
    [number] = numbers
    before, _, after = text.partition(number)
    around = f"{before} {after}"
    is_negative = bool(re.search(r"[-−–]", around)) or (
        before.strip().startswith("(") and after.strip().endswith(")")
    )
    unit = re.sub(r"[-−–+()\s]", "", around).strip(".:")
    if unit and not allow_unit and not _is_currency_word(unit):
        raise UnclearValueError("unexpected_text_in_number")
    value = _parse_number(re.sub(rf"['’{_SPACES}]", " ", number), decimal_mark)
    return -value if is_negative else value


def _is_currency_word(text: str) -> bool:
    try:
        parse_currency(text)
    except UnclearValueError as error:
        return error.reason == "currency_symbol_is_shared"
    return True


def _parse_number(number: str, decimal_mark: str | None) -> Decimal:
    if len(number) > 40:
        raise UnclearValueError("not_a_single_number")
    if " " in number:
        whole = re.split(r"[.,]", number)[0]
        if not _is_grouped(whole, " "):
            raise UnclearValueError("not_a_single_number")
        number = number.replace(" ", "")
        # Spaces already group the thousands, so a mark can only be the decimal one.
        return _join(*re.split(r"[.,]", number))
    marks = [character for character in number if character in ".,"]
    if not marks:
        return Decimal(number)
    if len(set(marks)) == 2:
        whole, _, decimals = number.rpartition(marks[-1])
        if marks[-1] in whole or not _is_grouped(whole, marks[0]):
            raise UnclearValueError("unclear_number_format")
        return _join(whole.replace(marks[0], ""), decimals)
    [mark] = set(marks)
    if len(marks) > 1:
        if not _is_grouped(number, mark):
            raise UnclearValueError("unclear_number_format")
        return Decimal(number.replace(mark, ""))
    whole, decimals = number.split(mark)
    if len(decimals) != 3 or len(whole) > 3 or whole == "0":
        return _join(whole, decimals)
    # One mark and three digits: 1,250 or 1.250. The rest of the document decides.
    if decimal_mark is None:
        if mark == ",":
            return Decimal(whole + decimals)
        raise UnclearValueError("unclear_number_format")
    return _join(whole, decimals) if mark == decimal_mark else Decimal(whole + decimals)


def _join(whole: str, decimals: str = "", *more: str) -> Decimal:
    if more:
        raise UnclearValueError("unclear_number_format")
    return Decimal(f"{whole}.{decimals or 0}") if decimals else Decimal(whole)


_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH_NAMES = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
)  # fmt: skip


def _month_number(name: str) -> int | None:
    name = name.casefold()
    for number, (short, full) in enumerate(zip(_MONTHS, _MONTH_NAMES, strict=True), start=1):
        if name in (short, full) or (name == "sept" and short == "sep"):
            return number
    return None


def parse_date(text: str) -> date:
    text = _plain_digits(text).strip()
    # A time of day after the date does not matter.
    text = re.sub(r"[T\s,]+\d{1,2}:\d{2}.*$", "", text)

    if match := re.fullmatch(r"(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})", text):
        year, month, day = map(int, match.groups())
        return _only_reading([(year, month, day)])

    if match := re.fullmatch(
        r"(?:[^\W\d]+\.?,?\s+)??(\d{1,2})(?:st|nd|rd|th)?[\s.\-/]*(?:of\s+)?([^\W\d]+)[\s.,\-/']*(\d{4}|\d{2})",
        text,
        re.IGNORECASE,
    ):
        day, month_name, year = match.groups()
        if month := _month_number(month_name):
            return _only_reading([(_full_year(year), month, int(day))])

    if match := re.fullmatch(
        r"(?:[^\W\d]+,?\s+)??([^\W\d]+)[\s.\-/]*(\d{1,2})(?:st|nd|rd|th)?[\s.,\-/']+(\d{4}|\d{2})",
        text,
        re.IGNORECASE,
    ):
        month_name, day, year = match.groups()
        if month := _month_number(month_name):
            return _only_reading([(_full_year(year), month, int(day))])

    if match := re.fullmatch(r"(\d{1,2})\s*([-/.])\s*(\d{1,2})\s*\2\s*(\d{4}|\d{2})", text):
        first, mark, second, year_text = match.groups()
        year = _full_year(year_text)
        readings = [(year, int(second), int(first))]
        if mark != ".":  # Dates with dots always start with the day.
            readings.append((year, int(first), int(second)))
        found = _only_reading(readings)
        # 26/11/03 may well be 2026-11-03.
        if len(year_text) == 2 and found.year < date.today().year - 10:
            raise UnclearValueError("day_and_month_unclear")
        return found
    raise UnclearValueError("not_a_known_date_format")


def _full_year(year: str) -> int:
    return int(year) if len(year) == 4 else 2000 + int(year)


def _only_reading(readings: list[tuple[int, int, int]]) -> date:
    dates = set()
    for year, month, day in readings:
        try:
            dates.add(date(year, month, day))
        except ValueError:
            continue
    if not dates:
        raise UnclearValueError("not_a_valid_date")
    if len(dates) > 1:
        raise UnclearValueError("day_and_month_unclear")
    [found] = dates
    if not 1970 <= found.year <= 2100:
        raise UnclearValueError("not_a_valid_date")
    return found
