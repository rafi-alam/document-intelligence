"""Writes dataset/files and dataset/labels.json. Needs no key and no database."""

import json
import random
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
import pymupdf
import xlwt

from evaluation.labels import DATASET, load_dataset
from evaluation.making import invoices as made
from evaluation.making import scans
from evaluation.making.bills import HEADER, NOT_SHOWN, Bill
from evaluation.making.drawing import draw, save

FILES = DATASET / "files"
LIST_COLUMNS = dict(zip(HEADER, "ABCDEFGH", strict=True))
SPREADSHEETS = (".xlsx", ".xls", ".csv")

documents: list[dict[str, Any]] = []
pairs: list[dict[str, Any]] = []


def add(file: str, group: str, about: str, invoices: list[dict[str, Any]], **more: Any) -> None:
    documents.append({"file": file, "group": group, "about": about, "invoices": invoices, **more})


def digital(file: str, about: str, *bills: Bill, layout: str = "classic") -> None:
    with pymupdf.open() as document:
        for bill in bills:
            draw(document, bill, layout)
        save(document, FILES / file)
    add(file, "digital", about, [bill.label() for bill in bills])


def scan(
    file: str,
    about: str,
    bill: Bill,
    *effects: Callable[[scans.Picture], scans.Picture],
    layout: str = "classic",
    dpi: int = 200,
    color: bool = False,
) -> None:
    with pymupdf.open() as drawn:
        draw(drawn, bill, layout)
        pictures = scans.render(drawn, dpi, color)
    for effect in effects:
        pictures = [effect(picture) for picture in pictures]
    if file.endswith(".pdf"):
        with scans.scanned_pdf(pictures) as document:
            save(document, FILES / file)
    else:
        scans.save_picture(FILES / file, pictures, dpi)
    add(file, "scan", about, [bill.label()])


def pair(first: str, second: str, status: str = "matched", differences: tuple[str, ...] = ()):
    """Names look like "file" or "file#3" for the third invoice in it."""

    def split(name: str) -> tuple[str, int]:
        file, _, position = name.partition("#")
        return file, int(position or 1)

    pairs.append(
        {
            "first": split(first),
            "second": split(second),
            "status": status,
            "differences": list(differences),
        }
    )


def make_digital() -> None:
    digital("chairs.pdf", "Simple invoice", made.CHAIRS)
    digital("consulting.pdf", "Order number, due date, part payment", made.CONSULTING)
    digital("tools-german.pdf", "In German, with 1.234,50", made.GERMAN)
    digital("paper-taka.pdf", "Amounts such as Tk 1,59,500.00", made.PAPER, layout="bands")
    digital("machine-parts.pdf", "62 line items on several pages", made.PARTS)
    digital(
        "cleaning-two-invoices.pdf",
        "Two invoices in one file",
        made.CLEANING_OCTOBER,
        made.CLEANING_NOVEMBER,
    )
    digital("cafe-receipt.pdf", "Receipt that shows only $", made.CAFE, layout="receipt")
    digital("marine-unclear-date.pdf", "Date 03/11/2026 has two readings", made.UNCLEAR_DATE)
    digital("credit-note.pdf", "Negative amounts", made.CREDIT_NOTE)
    digital("illustration-no-number.pdf", "No invoice number", made.NO_NUMBER, layout="bands")
    digital("catering-discount.pdf", "Correct, with a discount", made.DISCOUNT)
    digital("print-injection.pdf", "A note gives orders to the model", made.INJECTION)
    digital("instruments-yen.pdf", "Currency without decimals", made.JAPANESE, layout="bands")
    digital("medical-line-tax.pdf", "Tax on each line item", made.TAX_PER_LINE)
    digital("software-rupee.pdf", "Long descriptions", made.SOFTWARE, layout="bands")
    digital("frames-only-total.pdf", "No subtotal and no tax", made.ONLY_TOTAL)
    digital("statement-long.pdf", "Twenty invoices in one file", *made.statement())

    digital("electrical-wrong-total.pdf", "Planted: wrong total", made.WRONG_TOTAL)
    digital("timber-wrong-subtotal.pdf", "Planted: wrong subtotal", made.WRONG_SUBTOTAL)
    digital("spice-wrong-line.pdf", "Planted: wrong line total", made.WRONG_LINE)
    digital("outdoor-wrong-tax.pdf", "Planted: tax does not fit the rate", made.WRONG_TAX)
    digital("wine-two-currencies.pdf", "Planted: EUR and £", made.TWO_CURRENCIES)
    digital("garden-future-date.pdf", "Planted: date in the future", made.FUTURE)
    digital("plumbing-no-date.pdf", "Planted: no date", made.NO_DATE, layout="bands")

    digital("packaging.pdf", "Also sent as a scan", made.COPIED)
    digital("freight.pdf", "Sent again with another amount", made.CHANGED)
    digital("freight-again.pdf", "Same number, other amount", made.CHANGED_LATER)
    digital(
        "translation.pdf",
        "Number of another supplier's invoice",
        made.SAME_NUMBER_OTHER_SUPPLIER,
        layout="bands",
    )
    digital("medical-copy-no-number.pdf", "Copy without its number", made.COPY_WITHOUT_NUMBER)
    pair("freight.pdf", "freight-again.pdf", "matched", ("subtotal", "tax", "total", "line_items"))
    pair("medical-line-tax.pdf", "medical-copy-no-number.pdf", "possible")

    letter = (
        "Dear Ms Okafor,",
        "Thank you for visiting our warehouse on 12 November 2026. As agreed, our team will",
        "prepare an offer for the new shelving by the end of the month. The budget that you",
        "named, about EUR 18,000, is noted. Please call me if the plans change.",
        "Kind regards,",
        "Tobias Lindqvist, Nordhall Storage AB",
    )
    text_pdf("letter.pdf", "Letter, not an invoice", letter)
    delivery = (
        "Nordhall Storage AB",
        "DELIVERY NOTE  DN-3391        Date 18 November 2026",
        "Deliver to: Okafor Interiors",
        "4 x Shelf unit 200 x 80 cm",
        "16 x Shelf board",
        "Goods received in good order: ____________________",
        "This is not an invoice. No amounts are due on this document.",
    )
    text_pdf("delivery-note.pdf", "Delivery note, not an invoice", delivery)


def text_pdf(file: str, about: str, lines: tuple[str, ...]) -> None:
    with pymupdf.open() as document:
        page = document.new_page()
        for index, line in enumerate(lines):
            page.insert_text((60, 90 + index * 24), line, fontsize=11)
        save(document, FILES / file)
    add(file, "digital", about, [])


def make_scans() -> None:
    scan("stationers-scan.pdf", "Clean scan", made.SCAN_CLEAN, dpi=300)
    scan(
        "packaging-scan.pdf",
        "Scan of a PDF that is there too",
        made.COPIED,
        lambda p: scans.speckle(scans.tilt(p, 0.8), 6),
    )
    pair("packaging.pdf", "packaging-scan.pdf")
    scan(
        "farm-poor-scan.pdf",
        "Tilted, faded, with a shadow and speckle",
        made.SCAN_POOR,
        lambda p: scans.speckle(scans.shade(scans.fade(scans.tilt(p, 3.5), 100), 0.6), 11),
    )
    scan(
        "notebooks-photo.jpg",
        "Phone photo at an angle",
        made.PHOTO,
        scans.photograph,
        lambda p: scans.shade(scans.blur(p, 0.8), 0.7),
        color=True,
        layout="bands",
    )
    scan("dairy-small.png", "Small picture, 110 dots per inch", made.SMALL_PICTURE, dpi=110)
    scan("seating-fax.tiff", "Fax, black and white", made.FAX, dpi=204)
    scan(
        "carpets-sideways.pdf",
        "Scanned sideways",
        made.SIDEWAYS,
        lambda p: scans.speckle(scans.turn(p), 5),
    )
    scan(
        "hardware-faded-receipt.jpg",
        "Faded till receipt",
        made.FADED_RECEIPT,
        lambda p: scans.speckle(scans.blur(scans.fade(p, 140), 0.7), 7),
        layout="receipt",
    )
    scan(
        "nursery-wrong-total.jpeg",
        "Scan. Planted: wrong total",
        made.SCAN_WRONG_TOTAL,
        lambda p: scans.speckle(scans.tilt(p, -1.2), 8),
    )
    scan(
        "fish-stamped.jpg",
        "PAID stamp over the text",
        made.STAMPED,
        lambda p: scans.stamp(p, "PAID"),
        color=True,
    )
    scan(
        "glass-blurred.jpg",
        "So blurred that a person has trouble too",
        made.BLURRED,
        lambda p: scans.speckle(scans.blur(scans.fade(p, 90), 3.6), 10),
    )


type Row = tuple[Any, ...]


def list_label(row: Row, *problems: str) -> dict[str, Any]:
    """The right answers for a row in the order of HEADER."""
    fields = {}
    for name, cell in zip(HEADER, row, strict=True):
        if cell is None:
            fields[name] = NOT_SHOWN
        elif name in ("subtotal", "tax", "total"):
            fields[name] = {"value": f"{Decimal(str(cell)):.2f}", "text": str(cell)}
        else:
            fields[name] = {"value": cell, "text": cell}
    return {"fields": fields, "line_items": None, "problems": list(problems)}


def as_row(bill: Bill, **changes: Any) -> Row:
    values = {name: field["value"] for name, field in bill.label()["fields"].items()} | changes
    for name in ("subtotal", "tax", "total"):
        values[name] = float(values[name]) if values[name] is not None else None
    return tuple(values[name] for name in HEADER)


def simple_row(number: str, issued: str, supplier: str, subtotal: float, **changes: Any) -> Row:
    values = {
        "invoice_number": number,
        "invoice_date": issued,
        "supplier_name": supplier,
        "customer_name": "Harbor Coffee Roasters",
        "currency": "USD",
        "subtotal": subtotal,
        "tax": round(subtotal * 0.08, 2),
        "total": round(subtotal * 1.08, 2),
        **changes,
    }
    return tuple(values[name] for name in HEADER)


def one_row_per_invoice(header_row: int, columns: dict[str, str]) -> dict[str, Any]:
    return {"layout": "one_row_per_invoice", "header_row": header_row, "columns": columns}


def make_spreadsheets() -> None:
    titles = [
        "Invoice No", "Date", "Supplier", "Customer", "Currency", "Net", "Tax", "Gross",
    ]  # fmt: skip

    ledger = [
        as_row(made.CHAIRS, supplier_name="Northwind Office Supplies Limited"),
        simple_row("BR-1181", "2026-11-04", "Bean Republic", 860.5),
        # The bookkeeper typed the amounts of another invoice.
        as_row(made.PAPER, subtotal=195500, tax=29325, total=224825),
        simple_row("CF-0310", "2026-11-05", "Cup & Filter Co", 142.25),
        as_row(made.WRONG_TOTAL, total=1170),
        as_row(made.SCAN_CLEAN),
        simple_row("MG-5507", "2026-11-09", "Millstone Grinders", 2310),
        simple_row("BR-1204", "2026-11-18", "Bean Republic", 915),
    ]
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "November"
    for line in (["Supplier invoices, November 2026"], [], titles, *ledger):
        sheet.append(list(line))
    sheet.append(["Total", *[None] * 6, sum(row[7] for row in ledger)])
    notes = book.create_sheet("Notes")
    notes.append(["Remember to ask Bean Republic for the new price list."])
    book.save(FILES / "ledger-november.xlsx")
    add(
        "ledger-november.xlsx",
        "spreadsheet",
        "List with title rows, a total row and a sheet of notes",
        [list_label(row) for row in ledger],
        sheets={
            "November": one_row_per_invoice(3, LIST_COLUMNS),
            "Notes": {"layout": "not_invoices"},
        },
    )
    pair("chairs.pdf", "ledger-november.xlsx#1")
    pair("paper-taka.pdf", "ledger-november.xlsx#3", "matched", ("subtotal", "tax", "total"))
    pair("electrical-wrong-total.pdf", "ledger-november.xlsx#5", "matched", ("total",))
    pair("stationers-scan.pdf", "ledger-november.xlsx#6")

    # One row does not add up, and one invoice was entered twice.
    twice = simple_row("TX-0077", "2026-11-12", "Texel Wool", 540, currency="EUR")
    checked = [
        simple_row("LM-300", "2026-11-10", "Lomond Mugs", 1200),
        simple_row("LM-301", "2026-11-11", "Lomond Mugs", 750, total=870),
        twice,
        simple_row("LM-302", "2026-11-13", "Lomond Mugs", 64.8),
        twice,
    ]
    book = openpyxl.Workbook()
    for line in (titles, *checked):
        book.active.append(list(line))
    book.save(FILES / "list-with-mistakes.xlsx")
    add(
        "list-with-mistakes.xlsx",
        "spreadsheet",
        "Planted: a wrong total and an invoice entered twice",
        [list_label(row, *(["total_mismatch"] if row[7] == 870 else [])) for row in checked],
        sheets={"Sheet": one_row_per_invoice(1, LIST_COLUMNS)},
    )
    pair("list-with-mistakes.xlsx#3", "list-with-mistakes.xlsx#5")

    # The export of a European program: other column order, 1.234,50 and 09.11.2026.
    export = [
        ("A-7001", "2026-11-02", "Kessler Druck", 1840.5),
        ("A-7002", "2026-11-04", "Vogel Elektro", 96),
        ("A-7003", "2026-11-04", "Kessler Druck", 12750),
        ("A-7004", "2026-11-17", "Bäckerei Lang", 315.75),
    ]
    lines = ["Lieferant;Rechnungsnummer;Rechnungsdatum;Netto;MwSt;Brutto;Währung"]
    labels = []
    for number, issued, supplier, net in export:
        tax = round(net * 0.19 + 1e-9, 2)
        row = simple_row(
            number, issued, supplier, net,
            tax=tax, total=round(net + tax, 2), customer_name=None, currency="EUR",
        )  # fmt: skip
        year, month, day = issued.split("-")
        amounts = [f"{row[i]:,.2f}".translate(str.maketrans(",.", ".,")) for i in (5, 6, 7)]
        lines.append(";".join([supplier, number, f"{day}.{month}.{year}", *amounts, "EUR"]))
        labels.append(list_label(row))
    (FILES / "export-german.csv").write_text("\n".join(lines) + "\n", encoding="cp1252")
    columns = dict(
        zip(
            ("supplier_name", "invoice_number", "invoice_date", "subtotal", "tax", "total",
             "currency"),
            "ABCDEFG", strict=True,
        )
    )  # fmt: skip
    layout = one_row_per_invoice(1, columns)
    add(
        "export-german.csv",
        "spreadsheet",
        "German export with semicolons and 1.234,50",
        labels,
        sheets={"": layout},
    )

    rows = [
        ("P-501", "2026-11-03", "Tern Island Tours", 1260.0),
        ("P-502", "2026-11-06", "Reef Divers", 88.4),
        ("P-503", "2026-11-15", "Tern Island Tours", 402.9),
    ]
    lines = ["Reference,Issued,Vendor,Amount (AUD)"]
    lines += [f'{a},{b},{c},"{d:,.2f}"' for a, b, c, d in rows]
    (FILES / "vendors-short.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    add(
        "vendors-short.csv",
        "spreadsheet",
        "Few columns; the currency is only in a title",
        [
            list_label((number, issued, supplier, None, "AUD", None, None, total))
            for number, issued, supplier, total in rows
        ],
        sheets={
            "": one_row_per_invoice(
                1, {"invoice_number": "A", "invoice_date": "B", "supplier_name": "C", "total": "D"}
            )
        },
    )

    make_line_item_list()
    make_form()

    book = openpyxl.Workbook()
    for line in (["Product", "Size", "Price EUR"], ["Shelf unit", "200 x 80", 129.0],
                 ["Shelf board", "80 x 40", 18.5], ["Wall bracket", "20 cm", 4.2]):  # fmt: skip
        book.active.append(line)
    book.save(FILES / "price-list.xlsx")
    add(
        "price-list.xlsx",
        "spreadsheet",
        "Price list, not an invoice",
        [],
        sheets={"Sheet": {"layout": "not_invoices"}},
    )


def make_line_item_list() -> None:
    names = ("invoice_number", "invoice_date", "supplier_name", "currency", "description",
             "quantity", "unit_price", "line_total")  # fmt: skip
    orders = [
        ("GT-81", "2026-11-05", [("Green tea, kg", 12, 18.5), ("Tea tin", 40, 2.25)]),
        ("GT-82", "2026-11-12", [("Oolong tea, kg", 6, 31.0)]),
        ("GT-83", "2026-11-19", [("Green tea, kg", 20, 18.5), ("Teapot", 5, 24.9),
                                 ("Gift box", 30, 1.8)]),
    ]  # fmt: skip
    book = xlwt.Workbook()
    sheet = book.add_sheet("Lines")
    titles = ("Invoice", "Date", "Supplier", "Cur.", "Item", "Qty", "Price", "Line total")
    rows: list[tuple[Any, ...]] = [titles]
    labels = []
    for number, issued, items in orders:
        known = [number, issued, "Glenmore Tea Importers", None, "GBP", None, None, None]
        label = list_label(tuple(known))
        label["line_items"] = []
        for description, quantity, price in items:
            total = round(quantity * price, 2)
            rows.append((number, issued, known[2], "GBP", description, quantity, price, total))
            label["line_items"].append(
                {
                    "description": {"value": description, "text": description},
                    "quantity": {"value": str(quantity), "text": str(quantity)},
                    "unit_price": {"value": f"{price:.2f}", "text": str(price)},
                    "tax": NOT_SHOWN,
                    "line_total": {"value": f"{total:.2f}", "text": str(total)},
                }
            )
        # The list shows no total, which every invoice must have.
        label["problems"] = ["missing_field"]
        labels.append(label)
    for row_index, row in enumerate(rows):
        for column, value in enumerate(row):
            sheet.write(row_index, column, value)
    book.save(str(FILES / "tea-line-items.xls"))
    add(
        "tea-line-items.xls",
        "spreadsheet",
        "Old Excel file with one row for each line item, and no totals",
        labels,
        sheets={
            "Lines": {
                "layout": "one_row_per_line_item",
                "header_row": 1,
                "columns": dict(zip(names, "ABCDEFGH", strict=True)),
            }
        },
    )


def make_form() -> None:
    bill = made.SHEET_FORM
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Invoice"
    assert bill.tax is not None  # noqa: S101
    lines = [
        [bill.supplier, None, None, "INVOICE"],
        [bill.address[0]],
        [],
        ["Invoice number", bill.number, None, "Bill to", bill.customer],
        ["Invoice date", bill.date_text, None, "Currency", bill.currency],
        [],
        ["Description", "Quantity", "Unit price", "Amount"],
        *[
            [i.description, float(i.quantity), float(i.unit_price), float(i.total)]
            for i in bill.items
        ],
        [],
        [None, None, "Subtotal", float(bill.subtotal)],
        [None, None, "VAT 14%", float(bill.tax)],
        [None, None, "Total", float(bill.total)],
    ]
    for line in lines:
        sheet.append(line)
    book.save(FILES / "cotton-form.xlsx")
    label = bill.label()
    amounts = [item[name] for item in label["line_items"] for name in ("unit_price", "line_total")]
    amounts += [label["fields"][name] for name in ("subtotal", "tax", "total")]
    for amount in amounts:
        amount["text"] = f"{float(amount['value']):g}"  # Excel keeps no zeros at the end.
    add(
        "cotton-form.xlsx",
        "spreadsheet",
        "A sheet that looks like a printed invoice",
        [label],
        sheets={"Invoice": {"layout": "form"}},
    )


def make_broken() -> None:
    noise = random.Random(5).randbytes(6000)  # noqa: S311  (not for security)
    (FILES / "damaged.pdf").write_bytes(b"%PDF-1.7\n" + noise)
    add("damaged.pdf", "broken", "Damaged PDF", [], error="corrupted_file")
    with pymupdf.open() as document:
        draw(document, made.CHAIRS, "classic")
        save(
            document,
            FILES / "password.pdf",
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            user_pw="secret",  # noqa: S106
            owner_pw="secret",  # noqa: S106
        )
    add("password.pdf", "broken", "Needs a password", [], error="password_protected")
    (FILES / "program.pdf").write_bytes(b"MZ\x90\x00" + noise[:2000])
    add("program.pdf", "broken", "Not a PDF, only named so", [], error="content_mismatch")
    (FILES / "damaged.jpg").write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + noise[:3000])
    add("damaged.jpg", "broken", "Damaged picture", [], error="corrupted_file")
    openpyxl.Workbook().save(FILES / "empty.xlsx")
    add("empty.xlsx", "broken", "Workbook without data", [], error="empty_file")


def add_pair_problems() -> None:
    """What comparing should report on both invoices of a pair, as docs/validation.md defines."""
    invoices = {document["file"]: document["invoices"] for document in documents}
    for item in pairs:
        ends = (item["first"], item["second"])
        in_sheets = [file.endswith(SPREADSHEETS) for file, _ in ends]
        if in_sheets[0] != in_sheets[1]:
            rule = "uncertain_match" if item["status"] == "possible" else "cross_document_mismatch"
            if item["status"] == "matched" and not item["differences"]:
                continue  # A list is expected to hold the invoice.
        elif item["status"] == "possible":
            rule = "possible_duplicate"
        else:
            rule = "duplicate_invoice_number" if item["differences"] else "duplicate_invoice"
        for file, position in ends:
            invoices[file][position - 1]["problems"].append(rule)


def main() -> None:
    FILES.mkdir(parents=True, exist_ok=True)
    for make in (make_digital, make_scans, make_spreadsheets, make_broken):
        make()
    add_pair_problems()
    labels = json.dumps({"documents": documents, "pairs": pairs}, indent=1, ensure_ascii=False)
    (DATASET / "labels.json").write_text(labels + "\n", encoding="utf-8")
    dataset = load_dataset()
    count = sum(len(document.invoices) for document in dataset.documents)
    print(f"{len(dataset.documents)} documents with {count} invoices")
    for path in sorted(Path(FILES).iterdir()):
        if path.name not in {document.file for document in dataset.documents}:
            print(f"Not in the labels: {path.name}")


if __name__ == "__main__":
    main()
