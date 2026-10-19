"""Tiny SMTP helper used for lead notification emails.

Reads SMTP config from environment variables (set in ``backend/.env``):
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM
The helper is intentionally minimal — STARTTLS on port 587 is the only mode
we support because every supported provider (M365, Gmail Workspace, Zoho)
uses that combination.
"""
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from typing import Optional

log = logging.getLogger("treasury.email")


def smtp_configured() -> bool:
    return all(os.environ.get(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))


def send_email(to: str, subject: str, html: str,
               text: Optional[str] = None, reply_to: Optional[str] = None) -> bool:
    """Send a single HTML email via STARTTLS. Returns True on success.

    Failures are logged but never raised — the caller (e.g., lead submission)
    must keep working even if the SMTP server is unreachable."""
    host = os.environ.get("SMTP_HOST")
    user = os.environ.get("SMTP_USER")
    pwd = os.environ.get("SMTP_PASSWORD")
    port = int(os.environ.get("SMTP_PORT", "587"))
    sender = os.environ.get("SMTP_FROM") or user
    if not (host and user and pwd):
        log.warning("SMTP not configured — email skipped (to=%s)", to)
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr(("Vakuai", sender))
    msg["To"] = to
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(text or "Please view this message in an HTML-capable mail client.")
    msg.add_alternative(html, subtype="html")

    try:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
            server.login(user, pwd)
            server.send_message(msg)
        log.info("Email sent to %s (subject=%r)", to, subject)
        return True
    except Exception as e:
        log.warning("SMTP send failed (to=%s): %s", to, e)
        return False


# ---------------------------------------------------------------------------
# Lead notification template
# ---------------------------------------------------------------------------
def _row(label: str, value: str) -> str:
    return (f'<tr><td style="padding:6px 10px;background:#F1F5F9;font:600 11px/1.5 -apple-system,sans-serif;'
            f'color:#475569;text-transform:uppercase;letter-spacing:0.1em;width:140px;">{label}</td>'
            f'<td style="padding:6px 10px;font:13px/1.55 -apple-system,sans-serif;color:#0F172A;">{value or "—"}</td></tr>')


_INDUSTRY_LABELS = {
    "banking":       "Banking & Financial Services",
    "manufacturing": "Manufacturing & Distribution",
    "retail":        "Retail & Consumer",
    "healthcare":    "Healthcare & Life Sciences",
    "tech":          "Technology & Professional Services",
}


def render_lead_email(lead: dict) -> tuple[str, str]:
    """Return ``(subject, html)`` for a freshly captured marketing lead."""
    source = lead.get("source", "book-a-demo")
    label = {
        "book-a-demo":             "Book-a-Demo",
        "tailored-quote":          "Tailored-Quote request",
        "partner-application":     "Partner application",
        "marketing_deck_download": "Marketing deck download",
    }.get(source, source)
    industry_label = _INDUSTRY_LABELS.get(lead.get("industry", ""), lead.get("industry", ""))

    subject = f"[Vakuai] New {label} — {lead.get('name') or lead.get('email')}"
    body_rows = "".join([
        _row("Source",   label),
        _row("Industry", industry_label),
        _row("Name",    lead.get("name", "")),
        _row("Email",   f'<a href="mailto:{lead.get("email", "")}" style="color:#0020C2;">{lead.get("email", "")}</a>'),
        _row("Company", lead.get("company", "")),
        _row("Role",    lead.get("role", "")),
        _row("Message", (lead.get("message") or "").replace("\n", "<br>")),
        _row("Submitted", lead.get("created_at", "")),
        _row("IP",        lead.get("ip", "")),
    ])
    html = f"""<!doctype html>
<html><body style="margin:0;padding:0;background:#F8FAFC;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F8FAFC;padding:24px 0;">
    <tr><td align="center">
      <table role="presentation" width="560" cellpadding="0" cellspacing="0"
        style="background:#fff;border:1px solid #E2E8F0;">
        <tr><td style="background:#0B1733;padding:18px 22px;">
          <span style="display:inline-block;width:28px;height:28px;background:#C9A84C;color:#0B1733;
            font:800 16px/28px -apple-system,sans-serif;text-align:center;vertical-align:middle;">V</span>
          <span style="font:800 16px/28px -apple-system,sans-serif;color:#fff;margin-left:10px;
            letter-spacing:1px;vertical-align:middle;">VĀ<span style="color:#C9A84C;">KU</span> · New lead</span>
        </td></tr>
        <tr><td style="padding:22px;">
          <div style="font:600 11px/1 -apple-system,sans-serif;color:#0020C2;letter-spacing:0.2em;
            text-transform:uppercase;margin-bottom:8px;">{label}</div>
          <h2 style="margin:0 0 18px 0;font:800 22px/1.2 -apple-system,sans-serif;color:#0F172A;">
            {lead.get("name") or lead.get("email")} just requested {label.lower()}
          </h2>
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
            style="border:1px solid #E2E8F0;border-collapse:collapse;">{body_rows}</table>
          <p style="margin:18px 0 0 0;font:13px/1.55 -apple-system,sans-serif;color:#475569;">
            Reply directly to this email to reach the prospect.
          </p>
        </td></tr>
        <tr><td style="background:#F1F5F9;padding:14px 22px;font:11px/1.5 -apple-system,sans-serif;color:#64748B;">
          Sent by vakuai.com · DigiTrans Partners
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""
    return subject, html
