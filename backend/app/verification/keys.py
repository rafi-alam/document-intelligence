"""Makes invoice numbers and company names comparable although they are written differently."""

import re
import unicodedata

_MAX_KEY = 128
_MAX_NAME = 200
# Characters that OCR confuses with each other.
_LOOK_ALIKES = str.maketrans("OILSBZ", "011582")
_LEGAL_FORMS = frozenset(
    """ltd limited inc incorporated llc llp plc corp corporation co company gmbh ag kg sa sarl srl
    spa bv nv oy ab as aps pvt pte pty private""".split()  # noqa: SIM905
)


def plain_number(number: str | None) -> str | None:
    """INV-0012 and inv 0012 are the same number."""
    text = unicodedata.normalize("NFKC", number or "").upper()
    return "".join(character for character in text if character.isalnum()) or None


def number_key(number: str | None) -> str | None:
    """Finds invoices whose numbers could be the same.

    Also ignores leading zeros, which Excel drops, and mistakes such as O for 0. None when the
    text has no digit: "N/A" is not a number that two invoices can share.
    """
    plain = plain_number(number)
    if plain is None or not any(character.isdigit() for character in plain):
        return None
    without_zeros = re.sub(r"^([A-Z]*)0+(?=\d)", r"\1", plain)
    return without_zeros.translate(_LOOK_ALIKES)[:_MAX_KEY]


def name_key(name: str | None) -> str | None:
    """Northwind Supplies Ltd. and NORTHWIND SUPPLIES LIMITED are the same name."""
    text = unicodedata.normalize("NFKD", (name or "")[:_MAX_NAME]).casefold()
    text = re.sub(r"[\u0300-\u036f.'’/]", "", text).replace("&", " and ")
    words = re.findall(r"\w+", text)
    while len(words) > 1 and words[-1] in _LEGAL_FORMS:
        words.pop()
    return " ".join(words) or None
