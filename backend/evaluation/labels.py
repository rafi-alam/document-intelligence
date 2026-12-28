"""The right answers for the dataset, in dataset/labels.json."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

DATASET = Path(__file__).parent / "dataset"


class _Label(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Value(_Label):
    """value is what the system should store. text is what is printed.

    Both are null when the document does not show the field. Only value is null when the text can
    be read in more than one way, such as the date 03/11/2026: then a guess would be a mistake.
    """

    value: str | None = None
    text: str | None = None


class LabelledInvoice(_Label):
    fields: dict[str, Value]
    # None where line items are not part of the question, as in a list with one row per invoice.
    line_items: list[dict[str, Value]] | None = None
    # The validation rules that should report something. Doubts about reading are not listed.
    problems: list[str] = []


class SheetLayout(_Label):
    layout: str
    header_row: int | None = None
    columns: dict[str, str] = {}


class LabelledDocument(_Label):
    file: str
    group: Literal["digital", "scan", "spreadsheet", "broken"]
    about: str
    # The error code that a broken file should give.
    error: str | None = None
    invoices: list[LabelledInvoice] = []
    # Spreadsheets only: how each sheet is laid out, by its name.
    sheets: dict[str, SheetLayout] = {}


class LabelledPair(_Label):
    """Two invoices, as [file, position], that are or may be the same one."""

    first: tuple[str, int]
    second: tuple[str, int]
    status: Literal["matched", "possible"]
    differences: list[str] = []


class Dataset(_Label):
    documents: list[LabelledDocument]
    pairs: list[LabelledPair]

    def only(self, *files: str) -> "Dataset":
        """A smaller dataset. Leave out no file that a kept one is compared with."""
        return Dataset(
            documents=[document for document in self.documents if document.file in files],
            pairs=[p for p in self.pairs if p.first[0] in files and p.second[0] in files],
        )


def load_dataset(folder: Path = DATASET) -> Dataset:
    return Dataset.model_validate_json((folder / "labels.json").read_text(encoding="utf-8"))
