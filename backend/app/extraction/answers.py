"""The JSON that the model must return, and the JSON schema sent to it."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class _Answer(BaseModel):
    # Models sometimes write 1250 where text was asked for.
    model_config = ConfigDict(coerce_numbers_to_str=True)


class FieldAnswer(_Answer):
    status: Literal["found", "missing", "unreadable", "uncertain"]
    text: str | None = None
    line: int | None = None


class LineItemAnswer(_Answer):
    line: int | None = None
    is_uncertain: bool = False
    description: str | None = None
    quantity: str | None = None
    unit_price: str | None = None
    tax: str | None = None
    line_total: str | None = None


class InvoiceAnswer(_Answer):
    continues_previous: bool = False
    invoice_number: FieldAnswer
    invoice_date: FieldAnswer
    supplier_name: FieldAnswer
    customer_name: FieldAnswer
    currency: FieldAnswer
    subtotal: FieldAnswer
    tax: FieldAnswer
    total: FieldAnswer
    line_items: list[LineItemAnswer]


class InvoicesAnswer(_Answer):
    invoices: list[InvoiceAnswer]


class ColumnsAnswer(_Answer):
    """Column letters. Null when the sheet has no such column."""

    invoice_number: str | None = None
    invoice_date: str | None = None
    supplier_name: str | None = None
    customer_name: str | None = None
    currency: str | None = None
    subtotal: str | None = None
    tax: str | None = None
    total: str | None = None
    description: str | None = None
    quantity: str | None = None
    unit_price: str | None = None
    line_tax: str | None = None
    line_total: str | None = None


class SheetAnswer(_Answer):
    layout: Literal["one_row_per_invoice", "one_row_per_line_item", "form", "not_invoices"]
    header_row: int | None = None
    columns: ColumnsAnswer


def strict_schema(answer: type[BaseModel]) -> dict[str, Any]:
    """The schema in the form that providers' strict modes accept.

    They want every property required, no extra properties, and "string or null" as a list of
    types. References are written out, because not every provider follows them.
    """
    schema = answer.model_json_schema()
    definitions = schema.pop("$defs", {})

    def convert(node: dict[str, Any]) -> dict[str, Any]:
        if "$ref" in node:
            return convert(definitions[node["$ref"].rsplit("/", 1)[-1]])
        if "anyOf" in node:
            return {"type": [option["type"] for option in node["anyOf"]]}
        converted = {key: node[key] for key in ("type", "enum") if key in node}
        if "items" in node:
            converted["items"] = convert(node["items"])
        if "properties" in node:
            converted["properties"] = {
                name: convert(child) for name, child in node["properties"].items()
            }
            converted["required"] = list(node["properties"])
            converted["additionalProperties"] = False
        return converted

    return convert(schema)
