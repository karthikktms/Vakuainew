"""Unit tests for the BIP catalog walker helpers.

These hit no network — we feed pre-baked SOAP envelopes through the pure
parser functions in ``oracle_bip_catalog``.
"""
import pytest

from oracle_bip_catalog import (
    _parse_items, _matches_tb, _build_run_url, DEFAULT_TB_KEYWORDS,
)


SAMPLE_FOLDER_RESPONSE = """<?xml version="1.0"?>
<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/">
 <soapenv:Body>
  <getFolderContentsResponse xmlns="http://xmlns.oracle.com/oxp/service/PublicReportService">
   <getFolderContentsReturn>
    <catalogContents>
     <item>
       <absolutePath>/Custom/Financials/Trial Balances</absolutePath>
       <displayName>Trial Balances</displayName>
       <type>Folder</type>
     </item>
     <item>
       <absolutePath>/Custom/Financials/Trial Balances/GlTrialBalance.xdo</absolutePath>
       <displayName>General Ledger Trial Balance Report</displayName>
       <type>Report</type>
       <lastModified>2026-05-01T10:00:00Z</lastModified>
       <owner>fin.admin</owner>
     </item>
     <item>
       <absolutePath>/Custom/HR/Absence Report.xdo</absolutePath>
       <displayName>Absence Report</displayName>
       <type>Report</type>
     </item>
    </catalogContents>
   </getFolderContentsReturn>
  </getFolderContentsResponse>
 </soapenv:Body>
</soapenv:Envelope>"""


def test_parse_items_extracts_three_entries():
    items = _parse_items(SAMPLE_FOLDER_RESPONSE)
    assert len(items) == 3
    types = [it.get("type") for it in items]
    assert types.count("Report") == 2 and types.count("Folder") == 1


def test_parse_items_returns_empty_on_garbage():
    assert _parse_items("not xml at all") == []
    assert _parse_items("<DATA>") == []  # truncated


def test_matches_tb_default_keywords():
    assert _matches_tb("General Ledger Trial Balance Report", DEFAULT_TB_KEYWORDS)
    assert _matches_tb("Detail Trial Balance", DEFAULT_TB_KEYWORDS)
    assert _matches_tb("GL Balance Snapshot", DEFAULT_TB_KEYWORDS)
    assert not _matches_tb("Absence Entry Email", DEFAULT_TB_KEYWORDS)
    assert not _matches_tb("Cost Control Report", DEFAULT_TB_KEYWORDS)


def test_matches_tb_is_case_insensitive():
    assert _matches_tb("TRIAL BALANCE", DEFAULT_TB_KEYWORDS)
    assert _matches_tb("trial balance", DEFAULT_TB_KEYWORDS)
    assert _matches_tb("Trial Balance", DEFAULT_TB_KEYWORDS)


def test_build_run_url_strips_xdo_and_keeps_slashes():
    base = "https://erp.example.com"
    url = _build_run_url(
        base, "/Custom/Financials/Trial Balances/GlTrialBalance.xdo")
    assert url == (
        "https://erp.example.com/xmlpserver/services/rest/v1/reports"
        "/Custom/Financials/Trial%20Balances/GlTrialBalance/run"
    )


def test_build_run_url_normalises_missing_leading_slash():
    base = "https://erp.example.com/"  # trailing slash on base too
    url = _build_run_url(base, "Custom/X.xdo")
    assert url == (
        "https://erp.example.com/xmlpserver/services/rest/v1/reports"
        "/Custom/X/run"
    )


# ============== Diff helper inside routes/epm.py ============================

def test_diff_lines_new_changed_unchanged_removed():
    from routes.epm import _diff_lines
    prev = [
        {"account": "1110", "debit": 100, "credit": 0, "description": "Cash"},
        {"account": "2200", "debit": 0, "credit": 200, "description": "AP"},
        {"account": "3000", "debit": 50, "credit": 0, "description": "Equity"},
    ]
    new = [
        # unchanged
        {"account": "1110", "debit": 100, "credit": 0, "description": "Cash"},
        # changed (debit shifted)
        {"account": "2200", "debit": 0, "credit": 250, "description": "AP"},
        # new
        {"account": "4000", "debit": 75, "credit": 0, "description": "Revenue"},
        # 3000 dropped → removed
    ]
    d = _diff_lines(prev, new)
    assert d == {"new": 1, "changed": 1, "unchanged": 1, "removed": 1}


def test_diff_lines_empty_previous():
    from routes.epm import _diff_lines
    d = _diff_lines([], [{"account": "1110", "debit": 1, "credit": 0}])
    assert d == {"new": 1, "changed": 0, "unchanged": 0, "removed": 0}


def test_line_hash_is_stable_across_dict_orderings():
    from routes.epm import _line_hash
    a = {"company": "01", "cost_center": "100", "intercompany": "",
         "account": "1110", "sub_account": "", "description": "Cash",
         "debit": 100, "credit": 0}
    b = dict(reversed(list(a.items())))  # same data, different key order
    assert _line_hash(a) == _line_hash(b)


def test_line_hash_changes_when_amount_changes():
    from routes.epm import _line_hash
    a = {"account": "1110", "debit": 100, "credit": 0}
    b = {"account": "1110", "debit": 101, "credit": 0}
    assert _line_hash(a) != _line_hash(b)
