"""AI layer for the Reporting Agent — natural language → BIP report run plan.

Two LLM phases (Emergent universal key, emergentintegrations):
1. pick_report  — choose the best report from the scanned catalog index.
2. fill_params  — map the user's request onto the report's real parameter names.
Then resolve_hints matches hint text against live LOV label/value pairs in Python.
"""
import json
import re
import uuid

from erp_agents_catalog import LLM_DEFAULTS


def _extract_json(reply: str) -> dict:
    m = re.search(r"\{.*\}", reply, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


async def _llm_json(api_key: str, sys_msg: str, user_msg: str) -> dict:
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    d = LLM_DEFAULTS["parse"]
    chat = LlmChat(api_key=api_key, session_id=f"reporting-ai-{uuid.uuid4()}",
                   system_message=sys_msg).with_model(d["provider"], d["id"])
    reply = await chat.send_message(UserMessage(text=user_msg))
    return _extract_json(reply)


def _history_text(history: list[dict]) -> str:
    rows = []
    for m in history[-8:]:
        rows.append(f"{m['role'].upper()}: {m['text'][:400]}")
    return "\n".join(rows) or "(no prior messages)"


async def pick_report(api_key: str, reports: list[dict], history: list[dict],
                      message: str) -> dict:
    """Returns {action: run|clarify|chat, report_path, format, reply}."""
    index = "\n".join(f"- {r['name']} :: {r['path']}" for r in reports[:400])
    sys_msg = (
        "You are the Vaku Reporting Agent AI for Oracle Fusion BI Publisher. "
        "The user asks for business data in plain English; you pick the single best "
        "matching report from the catalog index below.\n\n"
        f"REPORT CATALOG INDEX (name :: path):\n{index}\n\n"
        f"CONVERSATION SO FAR:\n{_history_text(history)}\n\n"
        "Respond with ONLY a valid JSON object, no prose, no code fences:\n"
        "{\n"
        '  "action": "run" | "clarify" | "chat",\n'
        '  "report_path": "<exact path from the index, or null>",\n'
        '  "format": "pdf" | "xlsx" | "csv" | "html" | "xml",\n'
        '  "reply": "<one or two short sentences to show the user>"\n'
        "}\n"
        "Rules:\n"
        "1. action='run' when a report clearly matches — put its EXACT path in report_path.\n"
        "2. action='clarify' when several reports could match or the request is too vague — "
        "ask ONE short question in reply and list the 2-3 candidate report names.\n"
        "3. action='chat' for greetings/general questions — answer briefly in reply.\n"
        "4. format: honour explicit wishes (excel→xlsx, spreadsheet→xlsx, csv, html); default pdf.\n"
        "5. Follow-ups like 'same but for June' refer to the previous report in the conversation."
    )
    out = await _llm_json(api_key, sys_msg, message)
    if not out:
        return {"action": "chat", "reply": "Sorry — I could not process that. Please rephrase."}
    return out


async def fill_params(api_key: str, report_name: str, params: list[dict],
                      history: list[dict], message: str) -> dict:
    """Returns {param_hints: {name: text|[texts]}, reply}."""
    plist = "\n".join(
        f"- {p['name']} (label: {p['label']}, type: {p['data_type'] or 'string'}, "
        f"{'multi-value' if p['multi_values'] else 'single'}, "
        f"{'has value list' if p.get('lov') else 'free text'})"
        for p in params)
    sys_msg = (
        f"You are filling in the input parameters of the Oracle BI Publisher report "
        f"'{report_name}'. Extract values ONLY from what the user asked for.\n\n"
        f"REPORT PARAMETERS:\n{plist}\n\n"
        f"CONVERSATION SO FAR:\n{_history_text(history)}\n\n"
        "Respond with ONLY a valid JSON object, no prose, no code fences:\n"
        "{\n"
        '  "param_hints": {"<exact_param_name>": "<text as the user said it>" or ["v1","v2"]},\n'
        '  "reply": "<one short sentence summarising what you filled in>"\n'
        "}\n"
        "Rules:\n"
        "1. Keys MUST be exact parameter names from the list above.\n"
        "2. Values are short text fragments taken from the user's request (e.g. '201 Ledger', "
        "'May-26', 'FY 2026'). Do NOT invent values the user never mentioned.\n"
        "3. Periods like 'May 2026' should be written in Mon-YY form, e.g. 'May-26'.\n"
        "4. If a from/to period pair exists and the user gave one period, use it for both.\n"
        "5. Omit parameters the user said nothing about — leave param_hints minimal."
    )
    out = await _llm_json(api_key, sys_msg, message)
    return out or {"param_hints": {}, "reply": ""}


def trim_csv(text: str, max_lines: int = 250, max_chars: int = 14000) -> tuple[str, bool]:
    lines = text.splitlines()
    truncated = len(lines) > max_lines
    out = "\n".join(lines[:max_lines])
    if len(out) > max_chars:
        out, truncated = out[:max_chars], True
    return out, truncated


async def summarize_output(api_key: str, report_name: str, params_desc: str,
                           csv_text: str, truncated: bool) -> dict:
    """Returns {headline, bullets[], top_items[{label,value}]}."""
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    d = LLM_DEFAULTS["insights"]
    sys_msg = (
        f"You are a senior financial analyst reading the raw CSV output of the Oracle "
        f"BI Publisher report '{report_name}' (parameters: {params_desc or 'defaults'}). "
        "Write a tight, factual management summary: key balances, variances/movements, "
        "concentrations and anything notable. Use ONLY data visible in the CSV.\n\n"
        "Respond with ONLY a valid JSON object, no prose, no code fences:\n"
        "{\n"
        '  "headline": "one sentence with the single most important finding (<=140 chars)",\n'
        '  "bullets": ["3 to 6 short findings with figures"],\n'
        '  "top_items": [{"label": "account/entity/category", "value": "amount or %"}]\n'
        "}\n"
        + ("NOTE: the CSV was truncated — say figures are based on a sample.\n" if truncated else "")
        + "If the CSV is empty or has no data rows, say so in the headline with bullets=[] and top_items=[]."
    )
    chat = LlmChat(api_key=api_key, session_id=f"reporting-analyze-{uuid.uuid4()}",
                   system_message=sys_msg).with_model(d["provider"], d["id"])
    reply = await chat.send_message(UserMessage(text=f"CSV OUTPUT:\n{csv_text}"))
    out = _extract_json(reply)
    if not out or not out.get("headline"):
        return {"headline": (reply or "No summary produced.")[:300], "bullets": [], "top_items": []}
    return {"headline": str(out.get("headline", ""))[:300],
            "bullets": [str(b) for b in (out.get("bullets") or [])][:8],
            "top_items": [{"label": str(t.get("label", "")), "value": str(t.get("value", ""))}
                          for t in (out.get("top_items") or []) if isinstance(t, dict)][:10]}


def resolve_hints(param_hints: dict, params: list[dict]) -> tuple[dict, list[dict], list[dict]]:
    """Match hint text against LOV labels/values.
    Returns (values_payload, resolved_display, unresolved)."""
    by_name = {p["name"]: p for p in params}
    payload, display, unresolved = {}, [], []
    for name, hint in (param_hints or {}).items():
        p = by_name.get(name)
        if not p:
            continue
        hints = hint if isinstance(hint, list) else [hint]
        hints = [str(h).strip() for h in hints if str(h).strip()]
        if not hints:
            continue
        lov = p.get("lov") or []
        if not lov:
            val = hints if (p["multi_values"] and len(hints) > 1) else hints[0]
            payload[name] = val
            display.append({"name": name, "label": p["label"],
                            "display": ", ".join(hints)})
            continue
        vals, labels = [], []
        for h in hints:
            hl = h.lower()
            exact = [o for o in lov if o["label"].lower() == hl or o["value"].lower() == hl]
            match = exact or [o for o in lov if hl in o["label"].lower() or hl in o["value"].lower()]
            if match:
                vals.append(match[0]["value"])
                labels.append(match[0]["label"])
            else:
                unresolved.append({"name": name, "label": p["label"], "hint": h})
        if vals:
            payload[name] = vals if p["multi_values"] else vals[0]
            display.append({"name": name, "label": p["label"], "display": ", ".join(labels)})
    return payload, display, unresolved
