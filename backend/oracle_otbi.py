"""Parse Oracle OTBI / BI Publisher report output into Vakuai TB rows.

Operators in real Fusion deployments rarely enumerate account combinations
one by one — they have a pre-built **Trial Balance report** (OTBI analysis or
BIP RTF/CSV/XML template) and share the report's *Run URL*. We do an
authenticated GET on that URL and parse whatever shape the report returns:

* JSON  — common when the operator runs an OTBI REST analysis.
* CSV   — most BIP "Detail Trial Balance" templates expose this.
* XML   — the default BIP output (``<DATA><G_TB>…rows…</G_TB></DATA>``).

We tolerate column-name variation (case-insensitive, common aliases like
``DEBIT_AMOUNT`` / ``Debit`` / ``Dr``) so the operator doesn't have to tweak
their report just to work with Vakuai.

Returned shape per row::

    {company, cost_center, intercompany, account, sub_account,
     description, debit, credit}
"""
from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
from typing import Iterable


# Each canonical Vakuai field maps to a tuple of accepted aliases. Matching
# is case-insensitive on a normalised key (alphanumerics only).
_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "company":      ("company", "balancingsegment", "balsegment", "ledger",
                     "le", "legalentity", "co"),
    "cost_center":  ("costcenter", "cc", "costcentersegment", "department",
                     "dept"),
    "intercompany": ("intercompany", "ic", "intercompanysegment", "icp"),
    "account":      ("account", "accountcombination", "accountcombo",
                     "naturalaccount", "naturalaccountsegment",
                     "accountsegment", "accountnumber", "glcombination"),
    "sub_account":  ("subaccount", "subaccountsegment", "sub"),
    "description":  ("description", "accountname", "accountdescription",
                     "natlaccdesc", "name"),
    "debit":        ("debit", "debitamount", "dr", "periodactivitydr",
                     "periodnetdr", "beginningbalancedr"),
    "credit":       ("credit", "creditamount", "cr", "periodactivitycr",
                     "periodnetcr", "beginningbalancecr"),
}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _build_column_index(headers: Iterable[str]) -> dict[str, str]:
    """Return a header → canonical-field mapping for the columns we recognise.

    Unknown columns are silently ignored — the report can carry as many extra
    columns (period, ledger name, currency…) as the operator wants without us
    raising.
    """
    norm_to_canon: dict[str, str] = {}
    for canon, aliases in _FIELD_ALIASES.items():
        for a in aliases:
            norm_to_canon[_norm(a)] = canon
    out: dict[str, str] = {}
    for h in headers:
        if not h:
            continue
        canon = norm_to_canon.get(_norm(h))
        if canon:
            out[h] = canon
    return out


def _as_float(v) -> float:
    """Coerce strings like ``"1,234.56"`` / ``"(123)"`` / ``""`` into a float."""
    if v in (None, "", "—"):
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if s.startswith("(") and s.endswith(")"):  # accountant negative
        s = "-" + s[1:-1]
    try:
        return float(s)
    except ValueError:
        return 0.0


def _row_from_dict(d: dict, column_index: dict[str, str]) -> dict | None:
    """Map a single source-record dict into our TB-line shape using the
    pre-built ``column_index``. Returns ``None`` if both debit and credit are
    zero **and** the account field is missing — those are usually subtotals."""
    out = {"company": "", "cost_center": "", "intercompany": "",
            "account": "", "sub_account": "", "description": "",
            "debit": 0.0, "credit": 0.0}
    for src_col, canon in column_index.items():
        v = d.get(src_col)
        if canon in ("debit", "credit"):
            out[canon] = _as_float(v)
        else:
            out[canon] = "" if v is None else str(v).strip()
    if not out["account"] and out["debit"] == 0 and out["credit"] == 0:
        return None
    return out


# --------------------------- public entry points -----------------------------

def parse_csv(text: str) -> list[dict]:
    """Parse a CSV report payload into TB lines. The first non-empty row is
    treated as the header. Empty rows and rows where every recognised field is
    blank are skipped."""
    reader = csv.reader(io.StringIO(text))
    rows = [r for r in reader if any(c.strip() for c in r)]
    if len(rows) < 2:
        return []
    headers, *data_rows = rows
    column_index = _build_column_index(headers)
    if not column_index:
        return []
    out: list[dict] = []
    for r in data_rows:
        rec = {h: (r[i] if i < len(r) else "") for i, h in enumerate(headers)}
        line = _row_from_dict(rec, column_index)
        if line:
            out.append(line)
    return out


def parse_json(payload) -> list[dict]:
    """Parse JSON output. We accept either a top-level list of records or a
    dict with an ``items`` / ``records`` / ``rows`` key. Unknown shapes return
    an empty list (caller surfaces that as ``line_count=0``)."""
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        records = (payload.get("items") or payload.get("records")
                   or payload.get("rows") or [])
    else:
        return []
    if not records:
        return []
    headers = list({k for r in records if isinstance(r, dict) for k in r.keys()})
    column_index = _build_column_index(headers)
    if not column_index:
        return []
    out: list[dict] = []
    for r in records:
        if not isinstance(r, dict):
            continue
        line = _row_from_dict(r, column_index)
        if line:
            out.append(line)
    return out


def parse_xml(text: str) -> list[dict]:
    """Parse BIP XML output. BIP's default template wraps each row in a child
    element under a root container (e.g. ``<DATA><G_TB>…</G_TB></DATA>``).

    We walk every grand-child of the root and treat any element whose child
    tags include a recognised TB field as a data row.
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    # Collect candidate row elements: any element that has at least one child
    # whose tag normalises to a recognised TB field.
    norm_to_canon: dict[str, str] = {}
    for canon, aliases in _FIELD_ALIASES.items():
        for a in aliases:
            norm_to_canon[_norm(a)] = canon

    def is_row(el: ET.Element) -> bool:
        for child in el:
            if norm_to_canon.get(_norm(child.tag.split("}")[-1])):
                return True
        return False

    rows: list[ET.Element] = [el for el in root.iter() if is_row(el)]
    if not rows:
        return []
    # Build the column index from the first row's child tags.
    sample_tags = [child.tag.split("}")[-1] for child in rows[0]]
    column_index = _build_column_index(sample_tags)
    if not column_index:
        return []
    out: list[dict] = []
    for el in rows:
        rec = {child.tag.split("}")[-1]: (child.text or "") for child in el}
        line = _row_from_dict(rec, column_index)
        if line:
            out.append(line)
    return out


def parse_report(text: str, content_type: str = "") -> list[dict]:
    """Sniff the response body and dispatch to the right parser. ``content_type``
    is a hint — if it's missing or wrong we fall back to content sniffing.

    Order of attempts: JSON → XML → CSV. We pick the first one that yields at
    least one row, otherwise return whatever the type hint said."""
    ct = (content_type or "").lower()
    stripped = text.lstrip()[:1]
    # Strong type hint wins.
    if "json" in ct or stripped in ("{", "["):
        import json
        try:
            return parse_json(json.loads(text))
        except (ValueError, TypeError):
            pass
    if "xml" in ct or stripped == "<":
        rows = parse_xml(text)
        if rows:
            return rows
    if "csv" in ct or "," in text.splitlines()[0] if text else False:
        rows = parse_csv(text)
        if rows:
            return rows
    # Last-ditch: try them in turn.
    for fn in (parse_json, parse_xml, parse_csv):  # type: ignore[list-item]
        try:
            if fn is parse_json:
                import json
                rows = parse_json(json.loads(text))
            else:
                rows = fn(text)  # type: ignore[arg-type]
            if rows:
                return rows
        except Exception:  # noqa: BLE001
            continue
    return []
