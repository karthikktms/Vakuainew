"""Oracle BI Publisher SOAP helpers for the Reporting Agent module.

Catalog browsing, full catalog walk, report parameter discovery, report
execution (runReport) and data-model SQL extraction — all over the
PublicReportService / CatalogService SOAP endpoints (REST catalog is
disabled on many Fusion sandboxes).
"""
import base64
import io
import re
import zipfile
import xml.etree.ElementTree as ET

import httpx
from fastapi import HTTPException

from oracle_bip_catalog import _soap_get_folder, _SOAP_NS
from oracle_epm_client import _VERIFY_ORACLE_SSL

_CAT_NS = "http://xmlns.oracle.com/oxp/service/v2"

FORMAT_CONTENT_TYPES = {
    "pdf":  ("application/pdf", "pdf"),
    "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
    "excel": ("application/vnd.ms-excel", "xls"),
    "csv":  ("text/csv", "csv"),
    "html": ("text/html", "html"),
    "xml":  ("application/xml", "xml"),
    "rtf":  ("application/rtf", "rtf"),
    "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "pptx"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
}


def _esc(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;")
             .replace(">", "&gt;").replace('"', "&quot;"))


async def soap_folder(base_url: str, folder: str, user: str, pwd: str) -> list[dict]:
    """List one catalog folder. Raises HTTPException with a readable message."""
    return await _soap_get_folder(
        base_url, folder, auth=(user, pwd), timeout=40, verify_ssl=_VERIFY_ORACLE_SSL)


def classify_item(it: dict) -> dict:
    path = it.get("absolutePath") or ""
    typ = (it.get("type") or "").lower()
    if typ == "folder":
        kind = "folder"
    elif typ in ("report", "reportx") or path.lower().endswith(".xdo"):
        kind = "report"
    elif typ in ("datamodel", "xdmz") or path.lower().endswith((".xdm", ".xdmz")):
        kind = "data_model"
    else:
        kind = typ or "other"
    return {
        "name": it.get("displayName") or path.rsplit("/", 1)[-1],
        "path": path,
        "type": kind,
        "last_modified": it.get("lastModified", ""),
        "owner": it.get("owner", ""),
    }


async def walk_catalog(base_url: str, user: str, pwd: str, root: str = "/Custom",
                       max_folders: int = 150) -> dict:
    """BFS the catalog from ``root``. Returns reports, data models and folder count."""
    queue, seen = [root.rstrip("/") or "/"], set()
    reports, models = [], []
    while queue and len(seen) < max_folders:
        folder = queue.pop(0)
        if folder in seen:
            continue
        seen.add(folder)
        try:
            items = await soap_folder(base_url, folder, user, pwd)
        except HTTPException:
            if folder == (root.rstrip("/") or "/"):
                raise
            continue
        for it in items:
            entry = classify_item(it)
            entry["folder"] = folder
            if entry["type"] == "folder":
                queue.append(entry["path"])
            elif entry["type"] == "report":
                reports.append(entry)
            elif entry["type"] == "data_model":
                models.append(entry)
    return {"reports": reports, "data_models": models,
            "folders_scanned": len(seen), "truncated": bool(queue)}


# ---- Report parameters + execution (PublicReportService) --------------------

async def _public_service_call(base_url: str, body: str, user: str, pwd: str,
                               timeout: float = 90) -> str:
    envelope = f"""<?xml version='1.0'?>
<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'
                xmlns:pub='{_SOAP_NS}'>
  <soap:Body>{body}</soap:Body>
</soap:Envelope>"""
    url = f"{base_url.rstrip('/')}/xmlpserver/services/PublicReportService"
    try:
        async with httpx.AsyncClient(timeout=timeout, verify=_VERIFY_ORACLE_SSL) as cx:
            r = await cx.post(url, auth=(user, pwd), content=envelope,
                              headers={"Content-Type": "text/xml; charset=utf-8",
                                       "SOAPAction": '""'})
    except httpx.TimeoutException as e:
        raise HTTPException(504, f"BIP request timed out: {e}") from e
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Cannot reach BIP endpoint: {e}") from e
    if r.status_code >= 400 or "<faultstring" in r.text.lower():
        m = re.search(r"<faultstring[^>]*>(.*?)</faultstring>", r.text, re.I | re.S)
        raise HTTPException(502, f"BIP: {m.group(1)[:400] if m else (r.text or '')[:400]}")
    return r.text


def _parse_params(root: ET.Element) -> list[dict]:
    params, seen = [], set()
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] not in ("listOfParamNameValues", "reportParameterNameValues"):
            continue
        for item in list(el):
            d, lov_labels, lov_values = {}, [], []
            for child in item:
                tag = child.tag.rsplit("}", 1)[-1]
                if tag == "lovLabels":
                    lov_labels = [(c.text or "").strip() for c in child]
                elif tag == "values":
                    lov_values = [(c.text or "").strip() for c in child]
                else:
                    d[tag] = (child.text or "").strip()
            name = d.get("name", "")
            if not name or name in seen:
                continue
            seen.add(name)
            if lov_labels and len(lov_labels) == len(lov_values):
                lov = [{"label": l, "value": v} for l, v in zip(lov_labels, lov_values)]
            elif lov_labels:
                lov = [{"label": l, "value": l} for l in lov_labels]
            else:
                lov = []
            default = d.get("defaultValue", "")
            if not default and not lov and len(lov_values) == 1:
                default = lov_values[0]
            params.append({
                "name": name,
                "label": d.get("label") or name,
                "data_type": d.get("dataType", ""),
                "default_value": default,
                "multi_values": (d.get("multiValuesAllowed", "") or "").lower() == "true",
                "ui_type": d.get("UIType", ""),
                "lov": lov,
            })
    return params


async def get_report_parameters(base_url: str, path: str, user: str, pwd: str) -> list[dict]:
    body = f"""<pub:getReportParameters>
      <pub:reportRequest>
        <pub:attributeFormat>xml</pub:attributeFormat>
        <pub:reportAbsolutePath>{_esc(path)}</pub:reportAbsolutePath>
        <pub:sizeOfDataChunkDownload>-1</pub:sizeOfDataChunkDownload>
      </pub:reportRequest>
      <pub:userID>{_esc(user)}</pub:userID>
      <pub:password>{_esc(pwd)}</pub:password>
    </pub:getReportParameters>"""
    xml_text = await _public_service_call(base_url, body, user, pwd, timeout=60)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    return _parse_params(root)


async def get_report_definition(base_url: str, path: str, user: str, pwd: str) -> dict:
    """Returns {parameters, formats, default_format} via getReportDefinition."""
    body = f"""<pub:getReportDefinition>
      <pub:reportAbsolutePath>{_esc(path)}</pub:reportAbsolutePath>
      <pub:userID>{_esc(user)}</pub:userID>
      <pub:password>{_esc(pwd)}</pub:password>
    </pub:getReportDefinition>"""
    xml_text = await _public_service_call(base_url, body, user, pwd, timeout=60)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return {"parameters": [], "formats": [], "default_format": "pdf"}
    formats, default_format = [], ""
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "defaultOutputFormat":
            default_format = (el.text or "").strip().lower()
        elif tag == "templateFormatValue":
            v = (el.text or "").strip().lower()
            if v and v not in formats:
                formats.append(v)
    if default_format and default_format not in formats and formats:
        default_format = formats[0]
    return {"parameters": _parse_params(root), "formats": formats,
            "default_format": default_format or (formats[0] if formats else "pdf")}


def output_to_text(blob: bytes, fmt: str) -> str:
    """Convert a report output blob into plain text for LLM analysis."""
    if fmt in ("csv", "xml", "html"):
        text = blob.decode("utf-8", errors="replace")
        if fmt == "html":
            text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.S | re.I)
            text = re.sub(r"<[^>]+>", " ", text)
            text = re.sub(r"[ \t]{2,}", " ", text)
        return text
    if fmt == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
        lines = []
        for ws in wb.worksheets[:2]:
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i >= 500:
                    break
                lines.append(",".join("" if c is None else str(c) for c in row))
        return "\n".join(lines)
    if fmt == "excel":
        import xlrd
        wb = xlrd.open_workbook(file_contents=blob)
        lines = []
        for sh in wb.sheets()[:2]:
            for i in range(min(sh.nrows, 500)):
                lines.append(",".join(
                    "" if c.value is None else str(c.value) for c in sh.row(i)))
        return "\n".join(lines)
    raise HTTPException(400, f"Cannot extract analyzable data from '{fmt}' output")


def _param_xml(parameters: dict) -> str:
    if not parameters:
        return ""
    items = []
    for name, val in parameters.items():
        vals = val if isinstance(val, list) else [val]
        vals = [str(v) for v in vals if str(v).strip() != ""]
        if not vals:
            continue
        vals_xml = "".join(f"<pub:item>{_esc(v)}</pub:item>" for v in vals)
        items.append(f"<pub:item><pub:name>{_esc(str(name))}</pub:name>"
                     f"<pub:values>{vals_xml}</pub:values></pub:item>")
    if not items:
        return ""
    return f"<pub:parameterNameValues>{''.join(items)}</pub:parameterNameValues>"


async def run_report(base_url: str, path: str, user: str, pwd: str,
                     fmt: str = "pdf", parameters: dict | None = None) -> tuple[bytes, str, str]:
    """Execute a BIP report. Returns (bytes, content_type, extension)."""
    fmt = (fmt or "pdf").lower()
    default_ct, ext = FORMAT_CONTENT_TYPES.get(fmt, ("application/octet-stream", fmt))
    body = f"""<pub:runReport>
      <pub:reportRequest>
        <pub:attributeFormat>{fmt}</pub:attributeFormat>
        <pub:reportAbsolutePath>{_esc(path)}</pub:reportAbsolutePath>
        <pub:sizeOfDataChunkDownload>-1</pub:sizeOfDataChunkDownload>
        {_param_xml(parameters or {})}
      </pub:reportRequest>
      <pub:userID>{_esc(user)}</pub:userID>
      <pub:password>{_esc(pwd)}</pub:password>
    </pub:runReport>"""
    xml_text = await _public_service_call(base_url, body, user, pwd, timeout=180)
    m = re.search(r"<[^>]*reportBytes[^>]*>(.*?)</[^>]*reportBytes>", xml_text, re.S)
    if not m or not m.group(1).strip():
        raise HTTPException(502, "BIP runReport returned no report bytes")
    blob = base64.b64decode(m.group(1).strip())
    ct = re.search(r"<[^>]*reportContentType[^>]*>(.*?)</[^>]*reportContentType>", xml_text, re.S)
    content_type = (ct.group(1).strip() if ct and ct.group(1).strip() else default_ct)
    return blob, content_type, ext


# ---- Data model download + SQL extraction (CatalogService v2) ---------------

def _download_envelope(path: str, user: str, pwd: str) -> str:
    return f"""<soapenv:Envelope xmlns:soapenv='http://schemas.xmlsoap.org/soap/envelope/'
                xmlns:v2='{_CAT_NS}'>
  <soapenv:Body>
    <v2:downloadObject>
      <v2:reportObjectAbsolutePathURL>{_esc(path)}</v2:reportObjectAbsolutePathURL>
      <v2:userID>{_esc(user)}</v2:userID>
      <v2:password>{_esc(pwd)}</v2:password>
    </v2:downloadObject>
  </soapenv:Body>
</soapenv:Envelope>"""


async def download_object(base_url: str, path: str, user: str, pwd: str) -> bytes:
    url = f"{base_url.rstrip('/')}/xmlpserver/services/v2/CatalogService"
    try:
        async with httpx.AsyncClient(timeout=60, verify=_VERIFY_ORACLE_SSL) as cx:
            r = await cx.post(url, auth=(user, pwd),
                              content=_download_envelope(path, user, pwd),
                              headers={"Content-Type": "text/xml; charset=utf-8",
                                       "SOAPAction": '""'})
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Cannot reach BIP CatalogService: {e}") from e
    if r.status_code >= 400 or "<faultstring" in r.text.lower():
        m = re.search(r"<faultstring[^>]*>(.*?)</faultstring>", r.text, re.I | re.S)
        raise HTTPException(502, f"BIP downloadObject: {m.group(1)[:300] if m else r.text[:300]}")
    m = re.search(r"<[^>]*downloadObjectReturn[^>]*>(.*?)</[^>]*downloadObjectReturn>",
                  r.text, re.S)
    if not m:
        raise HTTPException(502, "BIP downloadObject: empty response")
    return base64.b64decode(m.group(1).strip())


def extract_sql_queries(blob: bytes) -> list[dict]:
    """Pull every <sql> / <sql91> data set out of a .xdm (or .xdmz zip) blob."""
    xml_docs = []
    if blob[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as z:
                for n in z.namelist():
                    if n.endswith((".xdm", ".xml")):
                        xml_docs.append(z.read(n))
        except zipfile.BadZipFile:
            pass
    else:
        xml_docs.append(blob)
    queries = []
    for doc in xml_docs:
        try:
            root = ET.fromstring(doc)
        except ET.ParseError:
            continue
        for ds in root.iter():
            tag = ds.tag.rsplit("}", 1)[-1]
            if tag != "dataSet":
                continue
            name = ds.get("name") or "dataset"
            for child in ds.iter():
                ctag = child.tag.rsplit("}", 1)[-1]
                if ctag in ("sql", "sql91") and (child.text or "").strip():
                    queries.append({"dataset": name, "sql": child.text.strip(),
                                    "data_source": child.get("dataSourceRef", "")})
    seen, out = set(), []
    for q in queries:
        if q["sql"] not in seen:
            seen.add(q["sql"])
            out.append(q)
    return out
