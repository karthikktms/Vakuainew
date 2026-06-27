"""Unit tests for the Trial Balance change-monitor helpers.

Pure-function tests — no HTTP, no FastAPI. Validates the threshold logic and
both webhook payload shapes (Slack Block Kit + Teams MessageCard).
"""
import pytest

from tb_monitor import (
    threshold_breached, format_slack_message, format_teams_card,
    build_webhook_payload, maybe_alert,
)


# ----------------------- threshold_breached ---------------------------------

def test_no_thresholds_means_never_breached():
    diff = {"new": 100, "changed": 100, "unchanged": 0, "removed": 100}
    monitor = {}  # zero / missing thresholds → treated as "off"
    breached, reasons = threshold_breached(diff, monitor)
    assert breached is False
    assert reasons == []


def test_changed_threshold_fires():
    diff = {"new": 0, "changed": 7, "unchanged": 100, "removed": 0}
    monitor = {"alert_on_changed": 5}
    breached, reasons = threshold_breached(diff, monitor)
    assert breached is True
    assert any("7 changed" in r for r in reasons)


def test_multiple_thresholds_fire_concurrently():
    diff = {"new": 3, "changed": 8, "unchanged": 0, "removed": 2}
    monitor = {"alert_on_new": 1, "alert_on_changed": 5, "alert_on_removed": 1}
    breached, reasons = threshold_breached(diff, monitor)
    assert breached is True
    assert len(reasons) == 3


def test_threshold_exactly_equal_fires():
    """``>=`` not ``>``: hitting the threshold exactly counts as breach."""
    diff = {"new": 5, "changed": 0, "unchanged": 0, "removed": 0}
    monitor = {"alert_on_new": 5}
    breached, _ = threshold_breached(diff, monitor)
    assert breached is True


def test_diff_below_thresholds_quiet():
    diff = {"new": 0, "changed": 2, "unchanged": 200, "removed": 0}
    monitor = {"alert_on_changed": 5, "alert_on_new": 1, "alert_on_removed": 1}
    breached, reasons = threshold_breached(diff, monitor)
    assert breached is False
    assert reasons == []


# ----------------------- webhook payloads -----------------------------------

@pytest.fixture
def sample():
    monitor = {"name": "AED Primary Monitor", "webhook_kind": "slack"}
    header = {"ledger_name": "AED 201 Ledger", "period": "2026-01",
               "total_debit": 1234.50, "total_credit": 1234.50,
               "balanced": True, "fetch_mode": "report"}
    diff = {"new": 2, "changed": 7, "unchanged": 240, "removed": 1}
    reasons = ["7 changed account(s) (≥ 5)"]
    return monitor, header, diff, reasons


def test_format_slack_message_has_blocks_and_text(sample):
    monitor, header, diff, reasons = sample
    payload = format_slack_message(monitor, header, diff, reasons)
    assert "text" in payload and "AED Primary Monitor" in payload["text"]
    assert isinstance(payload["blocks"], list) and len(payload["blocks"]) >= 2
    # Find the section with field counts
    section = next((b for b in payload["blocks"] if b.get("type") == "section"
                     and "fields" in b), None)
    assert section is not None
    raw = " ".join(f["text"] for f in section["fields"])
    assert "7" in raw and "Changed" in raw


def test_format_teams_card_uses_messagecard_schema(sample):
    monitor, header, diff, reasons = sample
    payload = format_teams_card(monitor, header, diff, reasons)
    assert payload["@type"] == "MessageCard"
    assert "AED Primary Monitor" in payload["title"]
    facts = {f["name"]: f["value"] for f in payload["sections"][0]["facts"]}
    assert facts["Changed"] == "7"
    assert facts["New"] == "2"
    assert facts["Removed"] == "1"
    assert "AED 201 Ledger" in facts["Ledger"]


def test_build_webhook_payload_dispatches_by_kind(sample):
    monitor, header, diff, reasons = sample
    slack = build_webhook_payload({**monitor, "webhook_kind": "slack"},
                                    header, diff, reasons)
    assert "blocks" in slack
    teams = build_webhook_payload({**monitor, "webhook_kind": "teams"},
                                    header, diff, reasons)
    assert teams["@type"] == "MessageCard"
    # Missing kind defaults to slack
    default = build_webhook_payload({**monitor, "webhook_kind": None},
                                      header, diff, reasons)
    assert "blocks" in default


# ----------------------- maybe_alert (integration) --------------------------

# We have ``anyio`` (not ``pytest-asyncio``) available — use a plain wrapper
# that runs the coroutine on a fresh event loop. Lighter than introducing a
# new pytest plugin just for three tests.
import asyncio


def test_maybe_alert_returns_none_when_below_threshold(sample):
    monitor, header, _, _ = sample
    quiet_diff = {"new": 0, "changed": 1, "unchanged": 100, "removed": 0}
    out = asyncio.run(maybe_alert(
        {**monitor, "alert_on_changed": 5,
         "webhook_url": "https://example.com"},
        header, quiet_diff))
    assert out is None


def test_maybe_alert_skips_when_no_webhook_url(sample):
    monitor, header, diff, _ = sample
    out = asyncio.run(maybe_alert(
        {**monitor, "alert_on_changed": 5, "webhook_url": ""},
        header, diff))
    assert out is not None and out["alerted"] is False
    assert "webhook_url" in out["error"]


def test_maybe_alert_posts_to_webhook(sample, monkeypatch):
    """Stub ``post_webhook`` to confirm we'd call it with the right payload."""
    monitor, header, diff, _ = sample
    captured = {}

    async def fake_post(url, payload, **_):
        captured["url"] = url
        captured["payload"] = payload
        return True, "ok"

    import tb_monitor
    monkeypatch.setattr(tb_monitor, "post_webhook", fake_post)

    out = asyncio.run(tb_monitor.maybe_alert(
        {**monitor, "alert_on_changed": 5,
         "webhook_url": "https://hooks.slack.com/services/X/Y/Z"},
        header, diff))
    assert out is not None and out["alerted"] is True
    assert captured["url"].startswith("https://hooks.slack.com/")
    assert "text" in captured["payload"]
    assert "AED Primary Monitor" in captured["payload"]["text"]
