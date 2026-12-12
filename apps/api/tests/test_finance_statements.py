from app.finance_statements import (
    StatementError,
    _table_rows,
    _text_rows,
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
