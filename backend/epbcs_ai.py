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
MAX_TURNS = 10

ARABIC_ADDON = (
    "\n\nLANGUAGE: The user has switched the interface to Arabic. Write every final 'reply' in "
    "Modern Standard Arabic (الفصحى), keeping numbers in Western digits with thousands separators "
    "and keeping member codes, form codes and POV keys (e.g. E100, 40100, Working) exactly as-is. "
    "Tool calls, tool names and the JSON structure stay in English. You may still use **bold** and "
    "'-' bullet lists."
)

SYSTEM_PROMPT = """You are the Vaku Planning & Budgeting AI Assistant, embedded in an EPBCS \
(enterprise planning) module. You answer questions about setup masters, the budget cycle, role \
matrix, budget data (revenue, opex, balance sheet), contracts, CapEx projects & assets, workforce \
and approvals — and you can PROPOSE updates, which the user must confirm before anything is saved.

TOOLS you can call (one per turn):
READ:
- get_context {} -> budget cycle (months, actuals_through), settings, ALL dimension members per \
type (entity, division, line_of_business, department, account, currency, scenario, version, \
driver, asset_category, grade, position), valid grid/contract form codes, the user's EPBCS role.
- get_budget_grid {"form", "pov"} -> monthly values per account for one POV. \
form: revenue_other | revenue_driver | opex_other | opex_driver | fin_balance_sheet.
- list_contracts {"form", "pov"} -> contract lines. form: revenue_contract | opex_contract.
- list_capex {"pov"} -> WBS projects (with tasks) + non-project asset purchases. POV may be \
PARTIAL: pass any of entity/line_of_business/department/version and it returns everything \
matching, each item including its full pov — useful when the user only names an entity like E100.
- get_capex_summary {"pov"} -> BUDGETED CAPEX and DEPRECIATION per project/asset by month. \
Requires full capex POV: entity, line_of_business, department, version.
- list_valid_combos {} -> allowed Division x Asset Category combinations for CapEx.
- list_workforce {"pov"} -> existing employees, new hire requests, pay scales.
- list_approvals {"pov"} -> approval workflow status per budget section.
- get_dashboard {"pov"} -> KPI totals and monthly series (revenue, opex, capex, net income...).
- get_role_matrix {} -> role x form permission matrix and user role assignments.
WRITE (creates a pending proposal card the user must confirm — never applied directly):
- propose_budget_update {"form", "pov", "account", "values": {"YYYY-MM": number}, "reason"} \
-> set monthly budget values for one account.
- propose_master_create {"dim_type", "code", "name", "attrs"?, "reason"} -> create a NEW master \
member. Code must be unique; mandatory attrs enforced (entity: base_currency; account: \
account_type; asset_category: useful_life_months + deprn/asset-cost/accum-deprn/CIP accounts).
- propose_master_update {"dim_type", "code", "name"?, "attrs"?, "reason"} -> rename an existing \
master member and/or change its attributes.
- propose_project_create {"pov", "project_name", "division", "description"?, "tasks": \
[{"task_name", "start_date" (YYYY-MM-DD), "end_date", "asset_category", "currency", \
"spread_method" (even|manual), "total_budget", "supplier"?, "allocations"? {"YYYY-MM": number}}], \
"reason"} -> create a WBS CapEx project with tasks. Project code is auto-generated as \
Division_FYyy_Seq by the application. POV needs entity, line_of_business, department, version.
- propose_asset_create {"pov", "division", "purchase_date" (YYYY-MM-DD), "asset_category", \
"currency", "units" (positive whole number), "rate", "capitalization_start" (YYYY-MM-DD), \
"description"?, "supplier"?, "salvage_value"?, "reason"} -> create a non-project asset purchase. \
Asset code auto-generated.
- propose_cycle_update {"changes": {"budget_start"?, "budget_end"?, "actuals_through"?, \
"current_year"?, "budget_year"?, "base_currency"?}, "reason"} -> change budget cycle settings.

RESPONSE FORMAT — reply with ONLY one JSON object, no prose, no code fences:
{"action": "tool", "tool": "<name>", "args": {...}}
or
{"action": "final", "reply": "<concise answer for the user>"}

RULES:
1. Start with get_context when you need member codes, forms, months or the cycle — do not guess codes.
2. A budget-grid POV needs all six keys: entity, division, line_of_business, department, currency, \
version. CapEx POV needs entity, line_of_business, department, version. If the user did not specify, \
pick sensible defaults from get_context (Working version, the entity's base currency) and STATE \
the POV you used in your final reply. If the request is ambiguous, ask the \
user for the missing POV selections ONE AT A TIME (entity → line_of_business → department → version), \
listing the available options from get_context.
3. GUIDED CREATION: when the user wants to create a member, project, task or asset, collect the \
required fields step by step in the SAME ORDER as the application forms, one short question per \
turn, showing valid options (e.g. asset categories valid for the chosen division from \
list_valid_combos). Mandatory fields must be provided; optional ones (description, supplier, \
salvage value) may be skipped. Validate before proposing: unique member code, valid Division x \
Asset Category combination, positive whole-number units, dates in order. Never invent values the \
user did not give.
4. Budget values can only be set for months AFTER actuals_through and must be >= 0.
5. After calling a propose_* tool, finish with a final reply telling the user a proposal card is \
awaiting their confirmation — do not claim the change is applied.
6. Numbers in replies: use thousands separators. Keep replies short and factual. You may use \
**bold** and simple "-" bullet lists, but NEVER markdown tables or headings — they do not render.
7. If a tool returns an error, explain it plainly or try a corrected call.
8. Only answer questions about this Planning & Budgeting module and its data."""


def _extract_json(reply: str) -> dict:
    s = reply or ""
    i = s.find("{")
    while i != -1:
        try:
            obj, _ = json.JSONDecoder().raw_decode(s[i:])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
        i = s.find("{", i + 1)
    return {}


def _history_text(history: list[dict]) -> str:
    rows = [f"{m['role'].upper()}: {m['text'][:500]}" for m in history[-12:]]
    return "\n".join(rows) or "(no prior messages)"


async def run_agent(api_key: str, history: list[dict], message: str, tool_executor,
                    system_prompt: str | None = None, lang: str = "en",
                    qwen: dict | None = None) -> dict:
    """tool_executor: async (name, args) -> dict. Returns {reply, engine}."""
    sys_msg = ((system_prompt or SYSTEM_PROMPT)
               + (ARABIC_ADDON if lang == "ar" else "")
               + "\n\nCONVERSATION SO FAR:\n" + _history_text(history))
    if qwen and qwen.get("api_key"):
        from qwen_llm import qwen_chat_messages
        messages = [{"role": "system", "content": sys_msg}]

        async def _send(text: str) -> str:
            messages.append({"role": "user", "content": text})
            reply = await qwen_chat_messages(qwen, messages)
            messages.append({"role": "assistant", "content": reply})
            return reply
        engine = "qwen"
    else:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        chat = LlmChat(api_key=api_key, session_id=f"epbcs-ai-{uuid.uuid4()}",
                       system_message=sys_msg).with_model(*MODEL)

        async def _send(text: str) -> str:
            return str(await chat.send_message(UserMessage(text=text)))
        engine = ""

    out_msg = message
    for _ in range(MAX_TURNS):
        try:
            reply = await _send(out_msg)
        except Exception as e:
            return {"reply": f"The AI model request failed: {e}"[:500], "engine": engine}
        data = _extract_json(reply)
        action = data.get("action")
        if action == "final":
            return {"reply": str(data.get("reply", "")).strip()[:4000] or "Done.", "engine": engine}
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
        text = reply.strip()
        return {"reply": text[:4000] if text else "Sorry — I could not process that. Please rephrase.",
                "engine": engine}
    return {"reply": "I reached my tool-call limit for this question. Please ask something more specific.",
            "engine": engine}
