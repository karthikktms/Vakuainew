"""Walk Oracle BI Publisher's catalog over SOAP (the REST catalog endpoint is
disabled on many Fusion sandboxes — SOAP is universally available).

We use the legacy ``PublicReportService.getFolderContents`` operation to list
folder + report items, then recursively dive into sub-folders up to a bounded
depth. Reports whose display name matches one of the trial-balance keywords
are returned as ``{name, absolute_path, run_url, last_modified}`` rows that
the frontend can drop straight into a ``<select>``.

This module intentionally has **zero** Mongo / FastAPI dependencies — easy to
unit-test in isolation. The route layer just calls ``list_tb_reports(...)``.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Optional

import httpx
from fastapi import HTTPException


# A pragmatic set of phrases that almost always appear in a Fusion TB report
# name. The match is whole-substring, case-insensitive. Operators can pass
# their own ``keywords`` list at call-time to override.
DEFAULT_TB_KEYWORDS = (
    "trial balance",
    "trial bal",
    " tb ",
    "tb report",
    "general ledger balance",
    "gl balance",
    "ledger balance",
    "account balance",
)

_SOAP_NS = "http://xmlns.oracle.com/oxp/service/PublicReportService"


def _build_envelope(folder: str, user: str, pwd: str) -> str:
    """Return the SOAP envelope for ``getFolderContents``. Folder path uses a
    leading slash (``/``, ``/Custom``, …) — Fusion is strict about this."""
    # Inline-encode special XML chars in the credentials (slashes are fine).
    def esc(s: str) -> str:
        return (s.replace("&", "&amp;").replace("<", "&lt;")
                  .replace(">", "&gt;").replace('"', "&quot;"))
    return (f"""<?xml version='1.0'?>
<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'
                xmlns:pub='{_SOAP_NS}'>
  <soap:Body>
    <pub:getFolderContents>
      <pub:folderAbsolutePath>{esc(folder)}</pub:folderAbsolutePath>
      <pub:userID>{esc(user)}</pub:userID>
      <pub:password>{esc(pwd)}</pub:password>
    </pub:getFolderContents>
  </soap:Body>
</soap:Envelope>""")


def _parse_items(xml_text: str) -> list[dict]:
    """Extract every ``<item>`` block from a SOAP response into a list of
    dicts. Element tags are stripped of their namespace prefix for ease."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    items: list[dict] = []
    for el in root.iter():
        # `el.tag` looks like '{namespace}item'
        if el.tag.split("}")[-1] != "item":
            continue
        d: dict[str, str] = {}
        for child in el:
            tag = child.tag.split("}")[-1]
            d[tag] = (child.text or "").strip()
        items.append(d)
    return items


def _build_run_url(base_url: str, absolute_path: str) -> str:
    """Translate ``/Custom/Finance/Trial Balance.xdo`` into the BIP REST run
    URL. The standard pattern is::

        {base}/xmlpserver/services/rest/v1/reports{path-without-xdo}/run

    where any spaces in the path are URL-encoded. We deliberately keep the
    folder slashes — Fusion accepts them literally."""
    p = absolute_path.strip()
    if p.lower().endswith(".xdo"):
        p = p[:-4]
    if not p.startswith("/"):
        p = "/" + p
    # Encode spaces (and only spaces — slashes are part of the path).
    p_enc = p.replace(" ", "%20")
    return f"{base_url.rstrip('/')}/xmlpserver/services/rest/v1/reports{p_enc}/run"


async def _soap_get_folder(
    base_url: str, folder: str, *, auth: tuple[str, str], timeout: float,
    verify_ssl: bool,
) -> list[dict]:
    envelope = _build_envelope(folder, auth[0], auth[1])
    url = f"{base_url.rstrip('/')}/xmlpserver/services/PublicReportService"
    try:
        async with httpx.AsyncClient(timeout=timeout, verify=verify_ssl) as cx:
            r = await cx.post(url, auth=auth, content=envelope,
                               headers={"Content-Type": "text/xml; charset=utf-8",
                                         "SOAPAction": '""'})
    except httpx.TimeoutException as e:
        raise HTTPException(504, f"BIP catalog timed out: {e}") from e
    except httpx.ConnectError as e:
        raise HTTPException(502, f"Cannot reach BIP catalog: {e}") from e
    if r.status_code >= 400:
        raise HTTPException(502,
            f"BIP catalog {r.status_code}: {(r.text or '')[:300]}")
    # SOAP faults come back as HTTP 200 with a fault body — surface them as 502
    # so the frontend shows a readable message instead of an "empty list".
    if "<soapenv:Fault" in r.text or "<soap:Fault" in r.text:
        m = re.search(r"<faultstring>([^<]+)</faultstring>", r.text)
        raise HTTPException(502, f"BIP catalog: {m.group(1) if m else 'SOAP fault'}")
    return _parse_items(r.text)


def _matches_tb(name: str, keywords: tuple[str, ...]) -> bool:
    n = name.lower()
    # Surround with spaces so " tb " keyword matches word-boundaries cleanly.
    n_padded = f" {n} "
    return any(k in n_padded for k in keywords)


async def list_tb_reports(
    base_url: str, user: str, password: str,
    *,
    root_folder: str = "/Custom",
    max_depth: int = 3,
    max_folders: int = 200,
    keywords: Optional[tuple[str, ...]] = None,
    timeout: float = 12.0,
    verify_ssl: bool = False,
    time_budget_s: float = 40.0,
    concurrency: int = 6,
) -> list[dict]:
    """Recursively walk the BIP catalog under ``root_folder`` and return every
    report whose ``displayName`` matches at least one of ``keywords`` (default:
    trial-balance variants). Each returned row carries the constructed run
    URL so the frontend can hand it straight to the TB pull endpoint.

    The walk fans out one BFS level at a time, fetching up to ``concurrency``
    folders in parallel. It is bounded by ``max_depth`` / ``max_folders`` /
    ``time_budget_s`` — whichever bound trips first we stop and return what
    we have. Per-folder ``timeout`` is also enforced. Sub-folders that fail
    are skipped silently so one bad permission doesn't kill the run.
    """
    import asyncio
    import time
    deadline = time.monotonic() + time_budget_s
    kws = keywords if keywords is not None else DEFAULT_TB_KEYWORDS
    auth = (user, password)
    results: list[dict] = []
    visited_folders = 0
    current_level: list[str] = [root_folder]
    next_level: list[str] = []
    sem = asyncio.Semaphore(concurrency)

    async def _fetch(folder: str) -> list[dict]:
        async with sem:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return []
            try:
                return await asyncio.wait_for(
                    _soap_get_folder(base_url, folder, auth=auth,
                                      timeout=min(timeout, remaining),
                                      verify_ssl=verify_ssl),
                    timeout=min(timeout, remaining),
                )
            except (HTTPException, asyncio.TimeoutError):
                return []

    for depth in range(max_depth + 1):
        if not current_level or time.monotonic() > deadline:
            break
        # Bound the level by remaining folder budget.
        slice_size = max(0, max_folders - visited_folders)
        level = current_level[:slice_size]
        # First call (root folder) — bubble up errors so a wrong base URL or
        # bad credentials fail loudly instead of returning an empty list.
        if depth == 0 and level:
            try:
                items_lists = [await _soap_get_folder(
                    base_url, level[0], auth=auth,
                    timeout=timeout, verify_ssl=verify_ssl)]
            except HTTPException:
                raise
        else:
            items_lists = await asyncio.gather(*(_fetch(f) for f in level))
        visited_folders += len(level)
        for items in items_lists:
            for it in items:
                kind = (it.get("type") or "").lower()
                path = it.get("absolutePath", "")
                name = it.get("displayName") or path.rsplit("/", 1)[-1]
                if kind == "report":
                    if _matches_tb(name, kws):
                        results.append({
                            "name":          name,
                            "absolute_path": path,
                            "run_url":       _build_run_url(base_url, path),
                            "last_modified": it.get("lastModified", ""),
                            "owner":         it.get("owner", ""),
                        })
                elif kind in ("folder", ""):
                    if path and path not in current_level and depth + 1 <= max_depth:
                        next_level.append(path)
        current_level, next_level = next_level, []
    # Stable, name-ordered listing for a nicer dropdown
    results.sort(key=lambda r: r["name"].lower())
    return results
