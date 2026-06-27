"""Safe formula evaluator for Planning & Budgeting line items.

A line item's formula is a small arithmetic expression that may reference:

* ``@driver_key``   — value of a driver in the current period
* ``#1110``         — value of another line item in the current period
                       (the digit string must match a line's ``account``)
* literals and basic operators ``+ - * / **`` and parentheses
* helper functions ``min``, ``max``, ``abs``, ``round``

We compile each formula through ``ast.parse(mode='eval')`` and walk the tree
with a whitelist — anything outside the whitelist raises ``FormulaError``.
This is the well-known "safe subset of Python expressions" pattern; the AST
walk refuses attribute access, calls to unknown names, ``__dunder__`` traps,
list/dict comprehensions, lambdas and every other escape hatch.

The evaluator computes ONE period at a time. Topological ordering across
lines is done by the caller; we just raise ``CycleError`` if a line still
references something whose value hasn't been resolved for that period.
"""
from __future__ import annotations

import ast
import operator as _op
import re
from typing import Optional


class FormulaError(ValueError):
    """Raised when a formula uses forbidden syntax or unresolved refs."""


class CycleError(FormulaError):
    """Raised when line-level evaluation order can't be resolved."""


# AST node → operator function. Kept tiny on purpose: anything outside the
# whitelist (e.g. Mod, FloorDiv, BitAnd) is rejected at compile time.
_BIN_OPS = {
    ast.Add: _op.add, ast.Sub: _op.sub,
    ast.Mult: _op.mul, ast.Div: _op.truediv, ast.Pow: _op.pow,
}
_UN_OPS = {ast.UAdd: _op.pos, ast.USub: _op.neg}

# Safe builtin functions exposed inside formulas. Note: ``sum`` deliberately
# omitted — it would invite users to type ``sum([…])`` and we want to keep
# the language flat (one period at a time).
_SAFE_FUNCS = {"min": min, "max": max, "abs": abs, "round": round}


# Quick textual pre-pass: turn @driver / #1110 tokens into Python identifiers
# the AST can parse cleanly. ``__d_`` / ``__a_`` prefixes keep them disjoint
# from real names so a user variable can't collide.
_DRIVER_RE  = re.compile(r"@([A-Za-z_][A-Za-z0-9_]*)")
_ACCOUNT_RE = re.compile(r"#([A-Za-z0-9_]+)")


def _rewrite(source: str) -> tuple[str, set[str], set[str]]:
    """Return ``(rewritten_source, driver_keys_used, account_refs_used)``."""
    drivers: set[str] = set()
    accounts: set[str] = set()

    def _drv(m: "re.Match[str]") -> str:
        drivers.add(m.group(1))
        return f"__d_{m.group(1)}"

    def _acc(m: "re.Match[str]") -> str:
        accounts.add(m.group(1))
        return f"__a_{m.group(1)}"

    src = _DRIVER_RE.sub(_drv, source)
    src = _ACCOUNT_RE.sub(_acc, src)
    return src, drivers, accounts


def references(source: str) -> tuple[set[str], set[str]]:
    """Public: return ``(driver_keys, account_refs)`` referenced by ``source``.

    Used by the route layer to topologically order line evaluation without
    actually computing values."""
    _, d, a = _rewrite(source or "")
    return d, a


def _eval_node(node: ast.AST, env: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return float(node.value)
        raise FormulaError(f"only numeric literals allowed, got {node.value!r}")
    if isinstance(node, ast.Name):
        if node.id in env:
            return float(env[node.id])
        raise FormulaError(f"unknown reference {node.id!r}")
    if isinstance(node, ast.BinOp):
        op = _BIN_OPS.get(type(node.op))
        if not op:
            raise FormulaError(f"operator {type(node.op).__name__} not allowed")
        return op(_eval_node(node.left, env), _eval_node(node.right, env))
    if isinstance(node, ast.UnaryOp):
        op = _UN_OPS.get(type(node.op))
        if not op:
            raise FormulaError(f"unary {type(node.op).__name__} not allowed")
        return op(_eval_node(node.operand, env))
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCS:
            raise FormulaError(f"function not allowed: {ast.dump(node.func)}")
        if node.keywords:
            raise FormulaError("keyword arguments not allowed")
        args = [_eval_node(a, env) for a in node.args]
        # ``round`` is the one whitelisted function whose second arg must be
        # an int — coerce so users can write ``round(@v, 2)`` naturally.
        if node.func.id == "round" and len(args) == 2:
            return float(round(args[0], int(args[1])))
        return float(_SAFE_FUNCS[node.func.id](*args))
    raise FormulaError(f"node type not allowed: {type(node).__name__}")


def evaluate(
    formula: str,
    *,
    drivers: dict[str, float],
    accounts: dict[str, float],
) -> float:
    """Evaluate ``formula`` in the context of one period.

    ``drivers`` maps driver key → current-period value.
    ``accounts`` maps account ref (the digit/string after ``#``) → current-
    period value.

    A blank formula evaluates to 0.0 — this lets the UI distinguish
    "computed empty" from a hard NaN.
    """
    if not (formula or "").strip():
        return 0.0
    rewritten, drv_used, acc_used = _rewrite(formula)
    # Validate refs early so the error names what's missing instead of
    # blowing up on "unknown reference __d_foo" mid-walk.
    missing_d = drv_used - set(drivers.keys())
    if missing_d:
        raise FormulaError(f"driver(s) not found: {', '.join(sorted(missing_d))}")
    missing_a = acc_used - set(accounts.keys())
    if missing_a:
        raise CycleError(f"account ref(s) not yet resolved: {', '.join(sorted(missing_a))}")
    try:
        tree = ast.parse(rewritten, mode="eval")
    except SyntaxError as e:
        raise FormulaError(f"syntax error: {e.msg}") from e
    env = {f"__d_{k}": float(v) for k, v in drivers.items()}
    env.update({f"__a_{k}": float(v) for k, v in accounts.items()})
    return float(_eval_node(tree, env))


# ---------------------------------------------------------------------------
# Topological ordering of lines
# ---------------------------------------------------------------------------

def order_lines(lines: list[dict]) -> list[dict]:
    """Return ``lines`` reordered so each line's ``#account`` references are
    fully resolved before that line is evaluated. Lines without references
    come first; the rest are ordered by dependency.

    Raises ``CycleError`` if a cycle is detected — the caller surfaces this
    to the user pointing at the offending lines.
    """
    by_account = {l["account"]: l for l in lines if l.get("account")}
    deps: dict[str, set[str]] = {}
    for l in lines:
        _, accs = references(l.get("formula", "") or "")
        deps[l["id"]] = {by_account[a]["id"] for a in accs if a in by_account}
    ordered: list[dict] = []
    seen: set[str] = set()
    # Iterative Kahn-ish — repeatedly emit any line whose deps are satisfied.
    remaining = list(lines)
    progress = True
    while remaining and progress:
        progress = False
        next_round: list[dict] = []
        for l in remaining:
            if deps[l["id"]] <= seen:
                ordered.append(l)
                seen.add(l["id"])
                progress = True
            else:
                next_round.append(l)
        remaining = next_round
    if remaining:
        names = ", ".join(l.get("label") or l.get("account") or l["id"]
                            for l in remaining)
        raise CycleError(f"circular formula dependency among: {names}")
    return ordered


# ---------------------------------------------------------------------------
# Bulk compute helpers
# ---------------------------------------------------------------------------

def compute_plan(
    *,
    periods: list[str],
    drivers: list[dict],
    lines: list[dict],
) -> dict:
    """Evaluate every line across every period of a plan.

    ``drivers``: ``[{key, values_by_period: {period: float}}]``
    ``lines``:   ``[{id, account, label, type, formula}]``

    Returns ``{values: {line_id: {period: float}}, totals: {period: float},
    errors: [{line_id, period, error}]}`` — at most one error per line is
    captured so partial failures don't kill the whole compute.
    """
    drv_index = {d["key"]: d.get("values_by_period", {}) for d in drivers}
    ordered = order_lines(lines)
    out_values: dict[str, dict[str, float]] = {l["id"]: {} for l in lines}
    errors: list[dict] = []
    for period in periods:
        drv_ctx = {k: float(v.get(period, 0)) for k, v in drv_index.items()}
        acc_ctx: dict[str, float] = {}
        for line in ordered:
            try:
                value = evaluate(line.get("formula", ""),
                                  drivers=drv_ctx, accounts=acc_ctx)
            except FormulaError as e:
                if not any(err["line_id"] == line["id"] for err in errors):
                    errors.append({"line_id": line["id"], "period": period,
                                    "error": str(e)})
                value = 0.0
            out_values[line["id"]][period] = round(value, 4)
            if line.get("account"):
                acc_ctx[line["account"]] = value
    # Totals = sum(income lines) − sum(expense lines). Anything else
    # (memo lines etc.) is ignored from totals on purpose.
    totals: dict[str, float] = {p: 0.0 for p in periods}
    for line in lines:
        sign = 1.0 if line.get("type") == "income" else (-1.0 if line.get("type") == "expense" else 0.0)
        if sign == 0.0:
            continue
        for p in periods:
            totals[p] += sign * out_values[line["id"]].get(p, 0.0)
    return {
        "values": out_values,
        "totals": {p: round(v, 4) for p, v in totals.items()},
        "errors": errors,
    }
