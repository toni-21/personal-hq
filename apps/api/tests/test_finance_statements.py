from typing import Any

from app.finance_statements import (
    StatementError,
    _lloyds_rows,
    _table_rows,
    _text_rows,
    _trading_212_rows,
    parse_csv,
    parse_statement,
)

REVOLUT = """Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance
Card Payment,Current,2026-01-31 13:34:08,2026-02-01 01:37:26,Kennys Menu,-9.00,0.00,GBP,COMPLETED,29.63
Topup,Current,2026-02-01 20:15:20,2026-02-01 20:15:21,Payment from D OREOLUWA,1293.82,0.00,GBP,COMPLETED,1303.76
Transfer,Current,2026-02-03 07:44:31,2026-02-03 07:44:31,Transfer to AUBREY,-200.00,0.00,GBP,COMPLETED,1099.77
"""

LLOYDS = """Transaction Date,Transaction Type,Transaction Description,Debit Amount,Credit Amount,Balance
01/02/2026,Card Payment,COFFEE SHOP,3.50,,100.00
02/02/2026,Salary,ACME LTD,,2000.00,2100.00
"""

TRADING_212 = """Date,Time,Type,Details,Amount
2026-02-03,10:00,Market buy,Bought 1 AAPL,-100.00
2026-02-04,11:00,Dividend,AAPL dividend,1.25
"""


def test_revolut_csv_parses_purchases_and_income() -> None:
    parsed = parse_csv(REVOLUT.encode(), "revolut.csv")
    assert parsed.bank == "Revolut"
    assert len(parsed.rows) == 3
    assert parsed.rows[0]["kind"] == "purchase"
    assert parsed.rows[0]["amount_minor"] == 900
    assert parsed.rows[0]["value_on"] == "2026-02-01"
    assert parsed.rows[1]["kind"] == "income"
    assert parsed.rows[1]["amount_minor"] == 129382


def test_lloyds_csv_uses_debit_and_credit_columns() -> None:
    parsed = parse_csv(LLOYDS.encode(), "lloyds.csv")
    assert parsed.bank == "Lloyds"
    assert parsed.rows[0]["kind"] == "purchase"
    assert parsed.rows[0]["amount_minor"] == 350
    assert parsed.rows[1]["kind"] == "income"
    assert parsed.rows[1]["amount_minor"] == 200000


def test_trading_212_csv_keeps_investment_labels() -> None:
    parsed = parse_csv(TRADING_212.encode(), "trading212.csv")
    assert parsed.bank == "Trading 212"
    assert parsed.rows[0]["kind"] == "purchase"
    assert parsed.rows[0]["category"] == "investments"
    assert parsed.rows[1]["kind"] == "income"


def test_parser_keys_are_stable_across_reimports() -> None:
    first = parse_csv(REVOLUT.encode(), "revolut.csv")
    second = parse_csv(REVOLUT.encode(), "revolut.csv")
    assert [row["provider_id"] for row in first.rows] == [
        row["provider_id"] for row in second.rows
    ]


def test_table_and_text_fallbacks_read_statement_rows() -> None:
    table = [
        ["Date", "Description", "Money out", "Money in", "Balance"],
        ["01/02/2026", "COFFEE SHOP", "3.50", "", "100.00"],
        ["02/02/2026", "SALARY", "", "2000.00", "2100.00"],
    ]
    rows = _table_rows(table, "Lloyds", "")
    assert len(rows) == 2
    assert rows[0]["kind"] == "purchase"
    assert rows[1]["kind"] == "income"
    text = _text_rows("01 Feb 2026 COFFEE SHOP 3.50 100.00", "Lloyds")
    assert len(text) == 1
    assert text[0]["merchant"] == "COFFEE SHOP"


def test_unknown_file_type_is_rejected() -> None:
    try:
        parse_statement(b"hello", "statement.txtx")
    except StatementError as error:
        assert "CSV or PDF" in str(error)
    else:
        raise AssertionError("expected StatementError")


class _FakePage:
    def __init__(self, words: list[dict[str, Any]]) -> None:
        self.words = words

    def extract_words(self, **_kwargs: Any) -> list[dict[str, Any]]:
        return self.words


def _word(text: str, x0: float, x1: float, top: float) -> dict[str, Any]:
    return {"text": text, "x0": x0, "x1": x1, "top": top}


def test_lloyds_positioned_words_are_read_by_column() -> None:
    page = _FakePage(
        [
            _word("Date", 57, 57.1, 339.7),
            _word("Description", 122, 122.4, 339.7),
            _word("Type", 270, 270.9, 339.7),
            _word("Money", 453, 453.1, 339.7),
            _word("Out", 453.1, 453.2, 339.7),
            _word("01", 57, 67, 341.6),
            _word("Dec", 69.5, 85.5, 341.6),
            _word("26", 88, 98, 341.6),
            _word("COFFEE", 122.2, 146.2, 341.6),
            _word("SHOP", 148.7, 184.2, 341.6),
            _word("SO", 270.8, 283.8, 341.6),
            _word("250.00", 425.8, 453.3, 341.6),
            _word("1,000.00", 503, 538, 341.6),
            _word("Money", 374.8, 375, 344.2),
            _word("In", 375, 375, 344.2),
            _word("02", 57, 67, 367.6),
            _word("Dec", 69.5, 85.5, 367.6),
            _word("26", 88, 98, 367.6),
            _word("SALARY", 122.2, 171.7, 367.6),
            _word("DEP", 270.8, 288.8, 367.6),
            _word("2,000.00", 357.6, 375.1, 367.6),
            _word("2,000.00", 503, 538, 367.6),
        ]
    )
    rows = _lloyds_rows(page)
    assert len(rows) == 2
    assert rows[0]["merchant"] == "COFFEE · SHOP"
    assert rows[0]["amount_minor"] == 25000
    assert rows[0]["kind"] == "purchase"
    assert rows[1]["amount_minor"] == 200000
    assert rows[1]["kind"] == "income"


def test_trading_212_trades_and_cash_events_parse() -> None:
    text = """2026-12-07 08:00:31 VALL IE000VAHT5T0 61501158697 Buy 206.13 £3.624 £747.02 Market OTC Regular hours
2026-12-07 08:00:31 VUAG IE00BFMXXD54 61501172970 Buy 2.32 £108.68 £252.99 Market OTC Regular hours
2026-12-05 08:12:23 TRUELAYER_RECURRING £1,000
2026-12-06 02:20:59 Interest on cash £0.11
"""
    rows = _trading_212_rows(text)
    assert len(rows) == 4
    assert rows[0]["merchant"] == "Buy VALL"
    assert rows[0]["amount_minor"] == 74702
    assert rows[0]["kind"] == "transfer"
    assert rows[1]["merchant"] == "Buy VUAG"
    assert rows[2]["merchant"] == "TRUELAYER_RECURRING"
    assert rows[2]["kind"] == "transfer"
    assert rows[3]["kind"] == "income"
    assert rows[3]["amount_minor"] == 11
