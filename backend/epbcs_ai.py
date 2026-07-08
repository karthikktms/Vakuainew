"""EPBCS AI Assistant — Claude Sonnet 4.6 tool-loop over Planning & Budgeting data.

The model replies with ONLY JSON on every turn:
  {"action": "tool", "tool": "<name>", "args": {...}}   — run a tool, result fed back
  {"action": "final", "reply": "<text for the user>"}   — finish the turn
Write tools only CREATE PROPOSALS; the user must confirm them in the UI.
"""
import json
import re
import uuid

MODEL = ("anthropic", "claude-sonnet-4-6")
MAX_TURNS = 8

SYSTEM_PROMPT = """You are the Vaku Planning & Budgeting AI Assistant, embedded in an EPBCS \
(enterprise planning) module. You answer questions about setup masters, the budget cycle, role \
matrix, budget data (revenue, opex, balance sheet), contracts, CapEx projects & assets, workforce \
and approvals — and you can PROPOSE updates, which the user must confirm before anything is saved.

TOOLS you can call (one per turn):
READ:
- get_context {} -> budget cycle (months, actuals_through), settings, ALL dimension members per \
type (entity, division, cost_centre, account, currency, scenario, version, driver, asset_category, \
grade, position), valid grid/contract form codes, the user's EPBCS role.
- get_budget_grid {"form", "pov"} -> monthly values per account for one POV. \
form: revenue_other | revenue_driver | opex_other | opex_driver | fin_balance_sheet.
- list_contracts {"form", "pov"} -> contract lines. form: revenue_contract | opex_contract.
- list_capex {"pov"} -> WBS projects with tasks + non-project asset purchases (pov uses entity, \
division, cost_centre only; other keys ignored).
- list_workforce {"pov"} -> existing employees, new hire requests, pay scales.
- list_approvals {"pov"} -> approval workflow status per budget section.
- get_dashboard {"pov"} -> KPI totals and monthly series (revenue, opex, capex, net income...).
- get_role_matrix {} -> role x form permission matrix and user role assignments.
WRITE (creates a pending proposal card the user must confirm — never applied directly):
- propose_budget_update {"form", "pov", "account", "values": {"YYYY-MM": number}, "reason"} \
-> set monthly budget values for one account.
- propose_master_update {"dim_type", "code", "name"?, "attrs"?, "reason"} -> rename a master \
member and/or change its attributes (only existing members).
- propose_cycle_update {"changes": {"budget_start"?, "budget_end"?, "actuals_through"?, \
"current_year"?, "budget_year"?, "base_currency"?}, "reason"} -> change budget cycle settings.

RESPONSE FORMAT — reply with ONLY one JSON object, no prose, no code fences:
{"action": "tool", "tool": "<name>", "args": {...}}
or
{"action": "final", "reply": "<concise answer for the user>"}

RULES:
1. Start with get_context when you need member codes, forms, months or the cycle — do not guess codes.
2. A POV needs all six keys: entity, division, cost_centre, currency, scenario, version. If the \
user did not specify, pick sensible defaults from get_context (Budget-type scenario, Working \
version, the entity's base currency) and STATE the POV you used in your final reply.
3. Budget values can only be set for months AFTER actuals_through and must be >= 0.
4. After calling a propose_* tool, finish with a final reply telling the user a proposal card is \
awaiting their confirmation — do not claim the change is applied.
5. Numbers in replies: use thousands separators. Keep replies short and factual. You may use \
**bold** and simple "-" bullet lists, but NEVER markdown tables or headings — they do not render.
6. If a tool returns an error, explain it plainly or try a corrected call.
7. Only answer questions about this Planning & Budgeting module and its data."""


def _extract_json(reply: str) -> dict:
    m = re.search(r"\{.*\}", reply or "", re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


def _history_text(history: list[dict]) -> str:
    rows = [f"{m['role'].upper()}: {m['text'][:500]}" for m in history[-12:]]
    return "\n".join(rows) or "(no prior messages)"


async def run_agent(api_key: str, history: list[dict], message: str, tool_executor) -> dict:
    """tool_executor: async (name, args) -> dict. Returns {reply}."""
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    sys_msg = SYSTEM_PROMPT + "\n\nCONVERSATION SO FAR:\n" + _history_text(history)
    chat = LlmChat(api_key=api_key, session_id=f"epbcs-ai-{uuid.uuid4()}",
                   system_message=sys_msg).with_model(*MODEL)
    out_msg = message
    for _ in range(MAX_TURNS):
        reply = await chat.send_message(UserMessage(text=out_msg))
        data = _extract_json(str(reply))
        action = data.get("action")
        if action == "final":
            return {"reply": str(data.get("reply", "")).strip()[:4000] or "Done."}
        if action == "tool":
            name, args = str(data.get("tool", "")), data.get("args") or {}
            try:
                result = await tool_executor(name, args)
            except Exception as e:
                result = {"error": str(getattr(e, "detail", None) or e)}
            out_msg = (f"TOOL RESULT for {name}:\n"
                       + json.dumps(result, default=str)[:14000]
                       + "\n\nContinue. Respond with ONLY one JSON object.")
            continue
        text = str(reply).strip()
        return {"reply": text[:4000] if text else "Sorry — I could not process that. Please rephrase."}
    return {"reply": "I reached my tool-call limit for this question. Please ask something more specific."}
