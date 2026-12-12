"""Statement parsing for CSV and PDF bank exports."""

from __future__ import annotations

import csv
import io
import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

logging.getLogger("pdfminer").setLevel(logging.ERROR)

CSV_EXTENSIONS = {".csv", ".txt"}
PDF_EXTENSIONS = {".pdf"}
MAX_FILE_BYTES = 10 * 1024 * 1024

DATE_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d/%m/%y",
    "%d-%m-%Y",
    "%d-%m-%y",
    "%d %b %Y",
    "%d %B %Y",
    "%d %b %y",
    "%d %B %y",
    "%b %d, %Y",
    "%B %d, %Y",
)

HEADER_ALIASES: dict[str, set[str]] = {
    "date": {
        "date",
        "transaction date",
        "completed date",
        "started date",
        "booking date",
        "value date",
        "posted date",
        "date completed",
    },
    "description": {
        "description",
        "details",
        "transaction description",
        "narrative",
        "merchant",
        "payee",
        "reference text",
        "type details",
    },
    "amount": {
        "amount",
        "transaction amount",
        "net amount",
        "amount gbp",
        "value",
    },
    "debit": {"debit", "money out", "paid out", "withdrawal", "debit amount"},
    "credit": {"credit", "money in", "paid in", "deposit", "credit amount"},
    "currency": {"currency", "ccy"},
    "type": {"type", "transaction type", "kind", "category type"},
    "status": {"state", "status"},
    "reference": {
        "reference",
        "transaction id",
        "provider id",
        "id",
        "transaction reference",
        "entry reference",
    },
    "fee": {"fee", "fees", "charge"},
}

BANK_HINTS = (
    ("Trading 212", ("trading 212", "trading212")),
    ("Revolut", ("revolut", "revo")),
    ("Lloyds", ("lloyds", "lloyds bank")),
    ("Monzo", ("monzo",)),
    ("Starling", ("starling",)),
    ("HSBC", ("hsbc",)),
    ("Barclays", ("barclays",)),
)


class StatementError(ValueError):
    """A user-facing statement parsing failure."""


@dataclass
class ParsedStatement:
    bank: str
    currency: str
    rows: list[dict[str, Any]]
    account_last4: str = ""
    notes: list[str] = field(default_factory=list)


def _text(value: Any) -> str:
    return str(value or "").strip()


def _normalise_header(value: Any) -> str:
    return re.sub(r"\s+", " ", _text(value).lower().replace("_", " ")).strip()


def _column_indexes(headers: list[str]) -> dict[str, int]:
    result: dict[str, int] = {}
    date_priority = (
        "completed date",
        "booking date",
        "transaction date",
        "value date",
        "date",
        "started date",
        "posted date",
    )
    for alias in date_priority:
        for index, header in enumerate(headers):
            if header == alias or alias in header:
                result["date"] = index
                break
        if "date" in result:
            break
    for key, aliases in HEADER_ALIASES.items():
        if key == "date":
            continue
        for index, header in enumerate(headers):
            if key == "amount" and "date" in header:
                continue
            if header in aliases or any(
                len(alias) >= 5 and alias in header for alias in aliases
            ):
                result[key] = index
                break
    return result


def _parse_date(value: Any) -> date | None:
    text = _text(value)
    if not text:
        return None
    text = re.sub(r"\s+", " ", text)
    candidates = [text, text.split("T")[0], text.split(" ")[0]]
    for candidate in candidates:
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    return None


def _parse_amount(value: Any) -> int | None:
    text = _text(value)
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = text.replace("(", "").replace(")", "")
    text = text.replace("£", "").replace("$", "").replace("€", "")
    text = text.replace("GBP", "").replace("USD", "").replace("EUR", "")
    text = text.replace(",", "").replace(" ", "")
    upper = text.upper()
    if upper.endswith("DR"):
        negative = True
        text = text[:-2]
    elif upper.endswith("CR"):
        text = text[:-2]
    try:
        amount = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if negative:
        amount = -abs(amount)
    return int((amount * 100).quantize(Decimal(1)))


def _parse_currency(value: Any, text: str = "") -> str:
    code = _text(value).upper()
    if code in {"GBP", "USD", "EUR", "NGN", "CAD", "AUD"}:
        return code
    if "£" in text:
        return "GBP"
    if "$" in text:
        return "USD"
    if "€" in text:
        return "EUR"
    return "GBP"


def detect_bank(*parts: str) -> str:
    haystack = " ".join(parts).lower()
    for bank, hints in BANK_HINTS:
        if any(hint in haystack for hint in hints):
            return bank
    return ""


def _last4(text: str) -> str:
    match = re.search(
        r"(?:account|acct|a/c|iban)[^0-9]{0,20}(?:[•x*\s]*)(\d{4,})(?!\d)",
        text,
        re.IGNORECASE,
    )
    return match.group(1)[-4:] if match else ""


def _kind(bank: str, description: str, amount_minor: int) -> str:
    text = description.lower()
    if re.search(r"\b(refund|reversal|return)\b", text):
        return "refund"
    if re.search(r"\b(fee|fees|charge|charges)\b", text):
        return "fee"
    if (bank == "Trading 212" and ("deposit" in text or "withdrawal" in text)) or (
        "trading" in text and "212" in text
    ):
        return "transfer"
    if "topup" in text or "top up" in text:
        return "income"
    if "dividend" in text or "interest" in text:
        return "income"
    if any(
        word in text
        for word in (
            "buy",
            "purchase",
            "card payment",
            "direct debit",
            "standing order",
            "debit",
            "payment",
        )
    ):
        return "purchase" if amount_minor < 0 else "income"
    if any(word in text for word in ("sell", "salary", "credit", "income")):
        return "income"
    return "purchase" if amount_minor < 0 else "income"


def _clean_description(*values: Any) -> str:
    parts = []
    for value in values:
        text = _text(value)
        if text and text.lower() not in {"nan", "none"}:
            parts.append(text)
    return " · ".join(dict.fromkeys(parts))[:200] or "Statement transaction"


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:40]


def _row(
    *,
    bank: str,
    value_on: date,
    amount_minor: int,
    merchant: str,
    currency: str,
    status: str,
    category: str,
    reference: str,
    bank_id: str,
    occurrence: int,
    key_text: str = "",
    kind_text: str = "",
) -> dict[str, Any]:
    if amount_minor == 0:
        raise StatementError("A statement row has a zero amount.")
    provider_id = (
        f"stmt-{value_on.isoformat()}-{abs(amount_minor)}-"
        f"{_slug(key_text or merchant)}-{occurrence}"
    )[:200]
    return {
        "provider_id": provider_id,
        "kind": _kind(bank, kind_text or merchant, amount_minor),
        "status": status,
        "value_on": value_on.isoformat(),
        "booked_on": value_on.isoformat() if status == "booked" else None,
        "amount_minor": abs(amount_minor),
        "currency": currency,
        "gbp_minor": abs(amount_minor),
        "merchant": merchant[:200],
        "reference": reference[:200],
        "category": category[:60],
    }


def _rows_from_records(
    records: list[dict[str, Any]], bank: str, source_text: str
) -> list[dict[str, Any]]:
    headers = [_normalise_header(key) for key in records[0]] if records else []
    indexes = _column_indexes(headers)
    if "date" not in indexes:
        raise StatementError("No date column was found in this statement.")
    rows: list[dict[str, Any]] = []
    occurrences: dict[str, int] = {}
    for record in records:
        values = list(record.values())
        value_on = _parse_date(values[indexes["date"]])
        if value_on is None:
            continue
        description_index = indexes.get("description")
        type_index = indexes.get("type")
        description_text = (
            _text(values[description_index]) if description_index is not None else ""
        )
        type_text = _text(values[type_index]) if type_index is not None else ""
        merchant = description_text or type_text or "Statement transaction"
        key_text = description_text or type_text
        kind_text = f"{description_text} {type_text}"
        amount_minor: int | None
        debit_index = indexes.get("debit")
        credit_index = indexes.get("credit")
        if debit_index is not None or credit_index is not None:
            debit = (
                _parse_amount(values[debit_index]) if debit_index is not None else None
            )
            credit = (
                _parse_amount(values[credit_index])
                if credit_index is not None
                else None
            )
            amount_minor = (credit or 0) - abs(debit or 0)
        else:
            amount_index = indexes.get("amount")
            amount_minor = (
                _parse_amount(values[amount_index])
                if amount_index is not None
                else None
            )
        if not amount_minor:
            continue
        status_text = (
            _text(values[indexes["status"]]).lower() if "status" in indexes else ""
        )
        status = (
            "pending"
            if "pending" in status_text or "authoris" in status_text
            else "booked"
        )
        currency_index = indexes.get("currency")
        currency = _parse_currency(
            values[currency_index] if currency_index is not None else "",
            source_text,
        )
        reference_index = indexes.get("reference")
        reference = (
            _text(values[reference_index]) if reference_index is not None else ""
        )
        bank_id = reference if reference_index is not None and reference else ""
        category = "investments" if bank == "Trading 212" else ""
        base = f"{value_on.isoformat()}|{abs(amount_minor)}|{_slug(key_text)}"
        occurrences[base] = occurrences.get(base, 0) + 1
        rows.append(
            _row(
                bank=bank,
                value_on=value_on,
                amount_minor=amount_minor,
                merchant=merchant,
                currency=currency,
                status=status,
                category=category,
                reference=reference,
                bank_id=bank_id,
                occurrence=occurrences[base],
                key_text=key_text,
                kind_text=kind_text,
            )
        )
    return rows


def parse_csv(data: bytes, filename: str) -> ParsedStatement:
    text = ""
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if not text.strip():
        raise StatementError("The CSV file is empty.")
    bank = detect_bank(text, filename)
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    all_rows = [row for row in reader if any(_text(cell) for cell in row)]
    if not all_rows:
        raise StatementError("The CSV file has no rows.")
    header_index = 0
    for index, row in enumerate(all_rows[:20]):
        normalised = {_normalise_header(cell) for cell in row}
        if any(alias in normalised for alias in HEADER_ALIASES["date"]):
            header_index = index
            break
    headers = [_text(cell) for cell in all_rows[header_index]]
    records = []
    for row in all_rows[header_index + 1 :]:
        if len(row) < len(headers):
            row = row + [""] * (len(headers) - len(row))
        records.append(dict(zip(headers, row, strict=False)))
    if not records:
        raise StatementError("The CSV file has no transactions.")
    rows = _rows_from_records(records, bank or "Statement", text)
    if not rows:
        raise StatementError("No transactions with a date and amount were found.")
    currency = rows[0]["currency"]
    return ParsedStatement(
        bank=bank or "Statement",
        currency=currency,
        rows=rows,
        account_last4=_last4(text),
    )


def _table_rows(table: list[list[Any]], bank: str, text: str) -> list[dict[str, Any]]:
    if not table:
        return []
    normalised = [[_normalise_header(cell) for cell in row] for row in table]
    header_index = None
    for index, row in enumerate(normalised[:5]):
        if any("date" in cell for cell in row) and any(
            cell
            and any(
                word in cell
                for word in ("amount", "paid out", "money out", "debit", "credit")
            )
            for cell in row
        ):
            header_index = index
            break
    if header_index is None:
        return []
    headers = normalised[header_index]
    indexes = _column_indexes(headers)
    if "date" not in indexes:
        return []
    used = set(indexes.values())
    description_indexes = [
        index
        for index, header in enumerate(headers)
        if index not in used and header and header not in {"balance", "time"}
    ]
    rows: list[dict[str, Any]] = []
    occurrences: dict[str, int] = {}
    for raw in table[header_index + 1 :]:
        cells = list(raw) + [""] * (len(headers) - len(raw))
        value_on = _parse_date(cells[indexes["date"]])
        if value_on is None:
            continue
        amount_minor: int | None
        debit_index = indexes.get("debit")
        credit_index = indexes.get("credit")
        if debit_index is not None or credit_index is not None:
            debit = (
                _parse_amount(cells[debit_index]) if debit_index is not None else None
            )
            credit = (
                _parse_amount(cells[credit_index]) if credit_index is not None else None
            )
            amount_minor = (credit or 0) - abs(debit or 0)
        else:
            amount_index = indexes.get("amount")
            amount_minor = (
                _parse_amount(cells[amount_index]) if amount_index is not None else None
            )
        if not amount_minor:
            continue
        merchant = _clean_description(*(cells[index] for index in description_indexes))
        currency_index = indexes.get("currency")
        currency = _parse_currency(
            cells[currency_index] if currency_index is not None else "", text
        )
        category = "investments" if bank == "Trading 212" else ""
        base = f"{value_on.isoformat()}|{abs(amount_minor)}|{_slug(merchant)}"
        occurrences[base] = occurrences.get(base, 0) + 1
        rows.append(
            _row(
                bank=bank,
                value_on=value_on,
                amount_minor=amount_minor,
                merchant=merchant,
                currency=currency,
                status="booked",
                category=category,
                reference="",
                bank_id="",
                occurrence=occurrences[base],
                key_text=merchant,
            )
        )
    return rows


def _text_rows(text: str, bank: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    occurrences: dict[str, int] = {}
    amount_pattern = re.compile(r"[-−]?£?\d[\d,]*\.\d{2}")
    date_pattern = re.compile(
        r"^\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4})"
    )
    for line in text.splitlines():
        date_match = date_pattern.match(line)
        if not date_match:
            continue
        value_on = _parse_date(date_match.group(1))
        if value_on is None:
            continue
        amounts = amount_pattern.findall(line)
        if not amounts:
            continue
        amount_minor = _parse_amount(amounts[0])
        if not amount_minor:
            continue
        rest = line[date_match.end() :]
        merchant = (
            amount_pattern.sub("", rest).strip(" .-·|")[:200] or "Statement transaction"
        )
        base = f"{value_on.isoformat()}|{amount_minor}|{merchant.lower()}"
        occurrences[base] = occurrences.get(base, 0) + 1
        category = "investments" if bank == "Trading 212" else ""
        rows.append(
            _row(
                bank=bank,
                value_on=value_on,
                amount_minor=amount_minor,
                merchant=merchant,
                currency=_parse_currency("", line),
                status="booked",
                category=category,
                reference="",
                bank_id="",
                occurrence=occurrences[base],
            )
        )
    return rows


def _lloyds_rows(page: Any) -> list[dict[str, Any]]:
    words = page.extract_words(use_text_flow=True, keep_blank_chars=False)
    groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for word in words:
        groups[round(float(word["top"]))].append(word)
    labels = {
        "date",
        "description",
        "type",
        "money",
        "in",
        "out",
        "balance",
        "(£)",
        "column",
        "blank.",
        ".",
        "..",
    }
    amount_re = re.compile(r"^[-−]?£?\d[\d,]*\.\d{2}$")
    rows: list[dict[str, Any]] = []
    occurrences: dict[str, int] = {}
    for top in sorted(groups):
        line = [
            word
            for word in groups[top]
            if _text(word.get("text")).lower() not in labels
        ]
        if not line:
            continue
        date_words = [word for word in line if float(word["x1"]) < 115]
        date_text = " ".join(str(word["text"]) for word in date_words).strip()
        date_match = re.search(r"(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4})", date_text)
        if date_match:
            date_text = date_match.group(1)
        value_on = _parse_date(date_text)
        if value_on is None:
            continue
        description_words = [word for word in line if 115 <= float(word["x0"]) < 260]
        type_words = [word for word in line if 260 <= float(word["x0"]) < 315]
        in_words = [
            word
            for word in line
            if 315 <= float(word["x0"]) < 385 and amount_re.match(str(word["text"]))
        ]
        out_words = [
            word
            for word in line
            if 390 <= float(word["x0"]) < 460 and amount_re.match(str(word["text"]))
        ]
        if not in_words and not out_words:
            continue
        description = _clean_description(*(word["text"] for word in description_words))
        type_text = _clean_description(*(word["text"] for word in type_words))
        incoming = _parse_amount(in_words[0]["text"]) if in_words else 0
        outgoing = _parse_amount(out_words[0]["text"]) if out_words else 0
        amount_minor = (incoming or 0) - abs(outgoing or 0)
        if not amount_minor:
            continue
        kind_text = f"{description} {type_text}"
        text = kind_text.lower()
        is_trading_212 = "trading" in text and "212" in text
        category = "investments" if is_trading_212 else ""
        base = f"{value_on.isoformat()}|{abs(amount_minor)}|{_slug(description)}"
        occurrences[base] = occurrences.get(base, 0) + 1
        rows.append(
            _row(
                bank="Lloyds",
                value_on=value_on,
                amount_minor=amount_minor,
                merchant=description or type_text or "Statement transaction",
                currency="GBP",
                status="booked",
                category=category,
                reference=type_text,
                bank_id="",
                occurrence=occurrences[base],
                key_text=description or type_text,
                kind_text=kind_text,
            )
        )
    return rows


def _trading_212_rows(text: str) -> list[dict[str, Any]]:
    trade_re = re.compile(
        r"^\s*(\d{4}-\d{2}-\d{2})\s+\d{2}:\d{2}:\d{2}\s+"
        r"(\S+)\s+([A-Z0-9]+)\s+(\d+)\s+(Buy|Sell)\s+"
        r"([\d.]+)\s+£([\d,.]+)\s+£([\d,.]+)"
    )
    event_re = re.compile(
        r"^\s*(\d{4}-\d{2}-\d{2})\s+\d{2}:\d{2}:\d{2}\s+"
        r"(.+?)\s+£([\d,]+(?:\.\d{1,2})?)\s*$"
    )
    rows: list[dict[str, Any]] = []
    occurrences: dict[str, int] = {}
    for line in text.splitlines():
        trade = trade_re.match(line)
        if trade:
            value_on = _parse_date(trade.group(1))
            if value_on is None:
                continue
            amount_minor = _parse_amount(trade.group(8))
            if not amount_minor:
                continue
            merchant = f"{trade.group(5)} {trade.group(2)}"
            reference = trade.group(4)
            base = f"{value_on.isoformat()}|{abs(amount_minor)}|{_slug(merchant)}"
            occurrences[base] = occurrences.get(base, 0) + 1
            rows.append(
                _row(
                    bank="Trading 212",
                    value_on=value_on,
                    amount_minor=amount_minor,
                    merchant=merchant,
                    currency="GBP",
                    status="booked",
                    category="investments",
                    reference=reference,
                    bank_id="",
                    occurrence=occurrences[base],
                    key_text=merchant,
                    kind_text="trading 212 buy sell",
                )
            )
            continue
        event = event_re.match(line)
        if not event:
            continue
        value_on = _parse_date(event.group(1))
        if value_on is None:
            continue
        amount_minor = _parse_amount(event.group(3))
        if not amount_minor:
            continue
        merchant = _clean_description(event.group(2))
        text_value = merchant.lower()
        kind_text = (
            "interest"
            if "interest" in text_value or "dividend" in text_value
            else "trading 212 deposit"
        )
        base = f"{value_on.isoformat()}|{abs(amount_minor)}|{_slug(merchant)}"
        occurrences[base] = occurrences.get(base, 0) + 1
        rows.append(
            _row(
                bank="Trading 212",
                value_on=value_on,
                amount_minor=amount_minor,
                merchant=merchant,
                currency="GBP",
                status="booked",
                category="investments",
                reference="",
                bank_id="",
                occurrence=occurrences[base],
                key_text=merchant,
                kind_text=kind_text,
            )
        )
    return rows


def parse_pdf(data: bytes, filename: str) -> ParsedStatement:
    try:
        import pdfplumber
    except ImportError as error:
        raise StatementError("PDF support is not installed.") from error
    rows: list[dict[str, Any]] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            pages = list(pdf.pages)
            text = "\n".join(page.extract_text() or "" for page in pages)
            tables = [
                table for page in pages for table in (page.extract_tables() or [])
            ]
            bank = detect_bank(text, filename)
            if bank == "Lloyds":
                for page in pages:
                    rows.extend(_lloyds_rows(page))
            elif bank == "Trading 212":
                rows.extend(_trading_212_rows(text))
    except Exception as error:
        raise StatementError("This PDF could not be read.") from error
    bank = bank or ""
    if not rows:
        for table in tables:
            rows.extend(_table_rows(table, bank or "Statement", text))
    if not rows:
        rows = _text_rows(text, bank or "Statement")
    if not rows:
        raise StatementError(
            "No transactions were found. Send a CSV export or a supported PDF."
        )
    return ParsedStatement(
        bank=bank or "Statement",
        currency=rows[0]["currency"],
        rows=rows,
        account_last4=_last4(text),
    )


def parse_statement(data: bytes, filename: str) -> ParsedStatement:
    if len(data) > MAX_FILE_BYTES:
        raise StatementError("The statement is larger than 10 MB.")
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix in CSV_EXTENSIONS:
        return parse_csv(data, filename)
    if suffix in PDF_EXTENSIONS:
        return parse_pdf(data, filename)
    raise StatementError("Send a CSV or PDF statement.")
