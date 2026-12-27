import pytest

from app.semantic.passages import split_into_passages


def texts(content):
    return [content[passage.start : passage.end] for passage in split_into_passages(content)]


HEAD = (
    "Northwind Supplies Ltd\tINVOICE\n14 High Street\nInvoice number\tINV-20417\nCustomer\tHarbor"
)
ITEMS = (
    "Description\tQty\tAmount\nOak desk\t2\t600.00\nSwivel chair\t4\t360.00\nFiling cabinet\t1\t9"
)


def test_a_blank_line_separates_passages():
    assert texts(f"\n  {HEAD} \n\n \n{ITEMS}\n\n") == [HEAD, ITEMS]


def test_a_short_heading_stays_with_its_text():
    assert texts(f"INVOICE\n\n{ITEMS}") == [f"INVOICE\n\n{ITEMS}"]


def test_long_text_is_cut_between_lines():
    lines = [f"INV-{number}\tSupplier {number}\t{number}.00" for number in range(100)]
    found = texts("\n".join(lines))
    assert max(map(len, found)) <= 400
    assert "\n".join(found).split("\n") == lines


def test_a_long_line_is_cut_between_words():
    words = [f"word{number}" for number in range(300)]
    found = texts(" \t ".join(words))
    assert max(map(len, found)) <= 400
    assert " ".join(found).split() == words


def test_text_without_spaces():
    found = texts("x" * 1000)
    assert [len(text) for text in found] == [400, 400, 200]


@pytest.mark.parametrize("content", ["", " ", "\n\n\t\n"])
def test_nothing_to_find(content):
    assert texts(content) == []
