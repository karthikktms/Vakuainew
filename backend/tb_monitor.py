"""Trial Balance change-monitor.

Given a saved monitor config (ledger + period + report URL or account list +
thresholds + webhook), we re-run the pull on a schedule, compute the diff
vs the previous run, and POST to a Slack or Teams webhook **only** when at
least one threshold is exceeded. Quiet pulls leave the operator's channels
alone.

The pure helpers (``threshold_breached``, ``format_slack_message``,
``format_teams_card``) are unit-tested in isolation; the route layer and the
scheduler tick are thin wrappers over them.
"""
from __future__ import annotations

import os
from typing import Optional

import httpx


# Conservative HTTP timeout for outbound webhooks — Slack and Teams normally
# answer in <1s. Anything longer is a clear sign of a misconfigured URL.
_WEBHOOK_TIMEOUT_S = 10.0
_VERIFY_SSL: bool = os.environ.get("ORACLE_VERIFY_SSL", "false").lower() not in (
    "0", "false", "no",
)  # reuse the same flag — operators tend to put webhooks behind the same proxy


def threshold_breached(diff: dict, monitor: dict) -> tuple[bool, list[str]]:
    """Return ``(breached, reasons)``. ``reasons`` lists each threshold that
    fired so the webhook message can be specific."""
    reasons: list[str] = []
    new_t = int(monitor.get("alert_on_new", 0) or 0)
    chg_t = int(monitor.get("alert_on_changed", 0) or 0)
    rem_t = int(monitor.get("alert_on_removed", 0) or 0)
    if new_t > 0 and int(diff.get("new", 0)) >= new_t:
        reasons.append(f"{diff['new']} new account(s) (≥ {new_t})")
    if chg_t > 0 and int(diff.get("changed", 0)) >= chg_t:
        reasons.append(f"{diff['changed']} changed account(s) (≥ {chg_t})")
    if rem_t > 0 and int(diff.get("removed", 0)) >= rem_t:
        reasons.append(f"{diff['removed']} removed account(s) (≥ {rem_t})")
    return (len(reasons) > 0, reasons)


def _summary_line(monitor: dict, header: dict, reasons: list[str]) -> str:
    """One-line subject used in both Slack and Teams payloads."""
    return (f"⚠️ Vakuai · {monitor.get('name', 'TB monitor')} · "
            f"{header.get('ledger_name', '')} {header.get('period', '')} · "
            f"{', '.join(reasons)}")


def format_slack_message(monitor: dict, header: dict, diff: dict,
                         reasons: list[str]) -> dict:
    """Slack incoming-webhook payload. Uses Block Kit so the channel rendering
    stays readable even with long ledger / monitor names."""
    return {
        "text": _summary_line(monitor, header, reasons),
        "blocks": [
            {"type": "section", "text": {"type": "mrkdwn",
                "text": f"*⚠️ TB drift detected* — _{monitor.get('name', '')}_"}},
            {"type": "section", "fields": [
                {"type": "mrkdwn", "text": f"*Ledger*\n{header.get('ledger_name', '')}"},
                {"type": "mrkdwn", "text": f"*Period*\n{header.get('period', '')}"},
                {"type": "mrkdwn", "text": f"*New*\n{diff.get('new', 0)}"},
                {"type": "mrkdwn", "text": f"*Changed*\n{diff.get('changed', 0)}"},
                {"type": "mrkdwn", "text": f"*Removed*\n{diff.get('removed', 0)}"},
                {"type": "mrkdwn", "text": f"*Unchanged*\n{diff.get('unchanged', 0)}"},
            ]},
            {"type": "context", "elements": [
                {"type": "mrkdwn",
                 "text": f"Source: {header.get('fetch_mode', 'oracle')} · "
                         f"DR {header.get('total_debit', 0):.2f} · "
                         f"CR {header.get('total_credit', 0):.2f} · "
                         f"{'balanced' if header.get('balanced') else 'UNBALANCED'}"}
            ]},
        ],
    }


def format_teams_card(monitor: dict, header: dict, diff: dict,
                       reasons: list[str]) -> dict:
    """Microsoft Teams legacy connector card (MessageCard schema). Works on
    every Teams channel webhook without requiring an Adaptive Card app."""
    return {
        "@type": "MessageCard",
        "@context": "https://schema.org/extensions",
        "summary": "Vakuai TB drift detected",
        "themeColor": "F59E0B",  # amber — matches the UI's "changed" pill
        "title": _summary_line(monitor, header, reasons),
        "sections": [{
            "activityTitle": monitor.get("name", "TB monitor"),
            "facts": [
                {"name": "Ledger",    "value": header.get("ledger_name", "")},
                {"name": "Period",    "value": header.get("period", "")},
                {"name": "New",       "value": str(diff.get("new", 0))},
                {"name": "Changed",   "value": str(diff.get("changed", 0))},
                {"name": "Removed",   "value": str(diff.get("removed", 0))},
                {"name": "Unchanged", "value": str(diff.get("unchanged", 0))},
                {"name": "Totals",    "value": (f"DR {header.get('total_debit', 0):.2f} · "
                                                f"CR {header.get('total_credit', 0):.2f}")},
            ],
        }],
    }


def build_webhook_payload(monitor: dict, header: dict, diff: dict,
                           reasons: list[str]) -> dict:
    kind = (monitor.get("webhook_kind") or "slack").lower()
    if kind == "teams":
        return format_teams_card(monitor, header, diff, reasons)
    return format_slack_message(monitor, header, diff, reasons)


async def post_webhook(url: str, payload: dict, *,
                        timeout: float = _WEBHOOK_TIMEOUT_S) -> tuple[bool, str]:
    """POST the payload to the webhook URL. Returns ``(ok, detail)``. We never
    raise — a misconfigured webhook should not abort the scheduler tick."""
    try:
        async with httpx.AsyncClient(timeout=timeout, verify=True) as cx:
            r = await cx.post(url, json=payload,
                               headers={"Content-Type": "application/json"})
        if r.status_code >= 400:
            return False, f"HTTP {r.status_code}: {(r.text or '')[:200]}"
        return True, "ok"
    except httpx.TimeoutException as e:
        return False, f"timeout: {e}"
    except httpx.HTTPError as e:
        return False, f"http error: {e}"


async def maybe_alert(monitor: dict, header: dict, diff: dict) -> Optional[dict]:
    """If any threshold is breached, post the webhook and return a small
    audit record. ``None`` means the pull was below all thresholds (quiet)."""
    breached, reasons = threshold_breached(diff, monitor)
    if not breached:
        return None
    url = (monitor.get("webhook_url") or "").strip()
    if not url:
        return {"alerted": False, "reasons": reasons, "error": "no webhook_url"}
    payload = build_webhook_payload(monitor, header, diff, reasons)
    ok, detail = await post_webhook(url, payload)
    return {"alerted": ok, "reasons": reasons, "detail": detail}
