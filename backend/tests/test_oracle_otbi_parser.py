"""Unit tests for the OTBI / BIP report parser.

Pure-function tests — no HTTP, no FastAPI, just feed sample payloads through
``parse_csv`` / ``parse_json`` / ``parse_xml`` / ``parse_report`` and assert
the canonical TB-line shape comes back correctly.
"""
import pytest

from oracle_otbi import (
    parse_csv, parse_json, parse_xml, parse_report,
    _as_float, _build_column_index,
)


# ---------------------------- helpers ---------------------------------------

def test_as_float_strips_thousands_and_parens():
    assert _as_float("1,234.56") == 1234.56
    assert _as_float("(123.00)") == -123.0
    assert _as_float("") == 0.0
    assert _as_float(None) == 0.0
    assert _as_float("—") == 0.0
    assert _as_float(42) == 42.0
    assert _as_float("garbage") == 0.0


def test_build_column_index_is_case_and_separator_insensitive():
    idx = _build_column_index([
        "Account Number", "DEBIT_AMOUNT", "Credit", "Cost Center",
        "Random Extra Col", "AccountDescription",
    ])
    # canonical names that should be recognised
    assert "Account Number" in idx and idx["Account Number"] == "account"
    assert "DEBIT_AMOUNT" in idx and idx["DEBIT_AMOUNT"] == "debit"
    assert "Credit" in idx and idx["Credit"] == "credit"
    assert "Cost Center" in idx and idx["Cost Center"] == "cost_center"
    assert "AccountDescription" in idx and idx["AccountDescription"] == "description"
    # unknown column ignored
    assert "Random Extra Col" not in idx


# ----------------------------- CSV ------------------------------------------

def test_parse_csv_happy_path():
    csv_text = (
        "Company,Cost Center,Account,Description,Debit,Credit\n"
        "01,100,1110,Cash & Equivalents,\"1,500.00\",0\n"
        "01,100,2200,Trade Payables,0,\"(750.50)\"\n"
        "\n"  # blank line in the middle — should be ignored
        "02,200,5000,Operating Expenses,250,0\n"
    )
    rows = parse_csv(csv_text)
    assert len(rows) == 3
    assert rows[0] == {
        "company": "01", "cost_center": "100", "intercompany": "",
        "account": "1110", "sub_account": "",
        "description": "Cash & Equivalents",
        "debit": 1500.0, "credit": 0.0,
    }
    # The accounting "(750.50)" becomes a negative credit
    assert rows[1]["credit"] == -750.5
    assert rows[1]["debit"] == 0.0


def test_parse_csv_skips_subtotal_rows():
    # Subtotal rows usually have a blank account + zero amounts, e.g. BIP's
    # "Total" line. We drop those.
    csv_text = (
        "Account,Debit,Credit\n"
        "1110,100,0\n"
        ",0,0\n"
        "Total,100,0\n"
    )
    rows = parse_csv(csv_text)
    accounts = [r["account"] for r in rows]
    # First real row and "Total" both have non-empty account/amounts, only the
    # truly empty middle row is dropped.
    assert "1110" in accounts
    assert "" not in accounts


def test_parse_csv_returns_empty_for_unrecognised_headers():
    csv_text = "Foo,Bar,Baz\n1,2,3\n"
    assert parse_csv(csv_text) == []


# ----------------------------- JSON -----------------------------------------

def test_parse_json_list_payload():
    rows = parse_json([
        {"account": "1110", "debit": 100, "credit": 0,
         "company": "01", "AccountName": "Cash"},
        {"account": "2200", "debit": 0, "credit": 50},
    ])
    assert len(rows) == 2
    assert rows[0]["description"] == "Cash"
    assert rows[0]["company"] == "01"
    assert rows[1]["credit"] == 50.0


def test_parse_json_items_wrapped_payload():
    rows = parse_json({"items": [
        {"AccountCombination": "01-100-1110", "DebitAmount": "1,200.00",
         "CreditAmount": "0"},
    ]})
    assert len(rows) == 1
    assert rows[0]["account"] == "01-100-1110"
    assert rows[0]["debit"] == 1200.0


# ----------------------------- XML ------------------------------------------

def test_parse_xml_bip_style_payload():
    xml_text = """<?xml version="1.0"?>
<DATA>
  <G_TB>
    <Account>1110</Account>
    <Debit>250.00</Debit>
    <Credit>0</Credit>
    <Company>01</Company>
  </G_TB>
  <G_TB>
    <Account>2200</Account>
    <Debit>0</Debit>
    <Credit>250.00</Credit>
    <Company>01</Company>
  </G_TB>
</DATA>"""
    rows = parse_xml(xml_text)
    assert len(rows) == 2
    assert rows[0]["account"] == "1110"
    assert rows[0]["debit"] == 250.0
    assert rows[1]["credit"] == 250.0


def test_parse_xml_malformed_returns_empty():
    assert parse_xml("<DATA><G_TB><Account>1110") == []


# --------------------------- parse_report -----------------------------------

def test_parse_report_sniffs_csv():
    rows = parse_report(
        "Account,Debit,Credit\n1110,10,0\n",
        content_type="text/csv",
    )
    assert len(rows) == 1
    assert rows[0]["account"] == "1110"


def test_parse_report_sniffs_json_without_type_hint():
    # No Content-Type header — sniffer should see the leading '[' or '{'.
    rows = parse_report('[{"account":"1110","debit":5,"credit":0}]')
    assert len(rows) == 1
    assert rows[0]["debit"] == 5.0


def test_parse_report_sniffs_xml_without_type_hint():
    xml_text = "<DATA><R><Account>1110</Account><Debit>1</Debit><Credit>0</Credit></R></DATA>"
    rows = parse_report(xml_text)
    assert len(rows) == 1


def test_parse_report_empty_body_returns_empty():
    assert parse_report("") == []


# ----------------------------- regression -----------------------------------

@pytest.mark.parametrize("debit_col", ["Debit", "DEBIT_AMOUNT", "Dr",
                                          "PeriodActivityDr"])
def test_parse_csv_debit_aliases(debit_col):
    csv_text = f"Account,{debit_col},Credit\n1110,42,0\n"
    rows = parse_csv(csv_text)
    assert len(rows) == 1
    assert rows[0]["debit"] == 42.0
