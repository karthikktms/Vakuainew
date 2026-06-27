"""Unit tests for the EPM Planning formula evaluator.

Two pillars:
  • Functional — drivers, account refs, arithmetic, built-ins.
  • Security  — every Python escape hatch is rejected at compile time
                (no attribute access, no calls to non-whitelisted names,
                no comprehensions / lambdas / dunders).
"""
import pytest

from epm_planning import (
    evaluate, references, order_lines, compute_plan,
    FormulaError, CycleError,
)


# ----------------------------- functional -----------------------------------

def test_blank_formula_evaluates_to_zero():
    assert evaluate("", drivers={}, accounts={}) == 0.0
    assert evaluate("   ", drivers={}, accounts={}) == 0.0


def test_arithmetic_and_parens():
    assert evaluate("(2 + 3) * 4", drivers={}, accounts={}) == 20.0
    assert evaluate("10 / 4", drivers={}, accounts={}) == 2.5
    assert evaluate("2 ** 3", drivers={}, accounts={}) == 8.0
    assert evaluate("-5 + +2", drivers={}, accounts={}) == -3.0


def test_driver_reference():
    assert evaluate("@headcount * 5000",
                     drivers={"headcount": 12}, accounts={}) == 60000.0


def test_account_reference():
    assert evaluate("#1110 + #2200",
                     drivers={}, accounts={"1110": 100, "2200": 50}) == 150.0


def test_mixed_driver_and_account():
    assert evaluate("@arpu * @customers - #5000",
                     drivers={"arpu": 200, "customers": 50},
                     accounts={"5000": 1000}) == 200 * 50 - 1000


def test_built_in_functions():
    assert evaluate("max(@a, @b)", drivers={"a": 3, "b": 7}, accounts={}) == 7.0
    assert evaluate("min(10, @cap)", drivers={"cap": 4}, accounts={}) == 4.0
    assert evaluate("round(@v, 2)", drivers={"v": 1.23456}, accounts={}) == 1.23
    assert evaluate("abs(-@x)", drivers={"x": 12}, accounts={}) == 12.0


# ----------------------------- reference parsing ----------------------------

def test_references_extracts_both_kinds():
    d, a = references("@headcount * 12 + #1110 - @growth_rate * #5000")
    assert d == {"headcount", "growth_rate"}
    assert a == {"1110", "5000"}


def test_references_handles_blank_or_none():
    assert references("") == (set(), set())
    assert references(None) == (set(), set())


# ----------------------------- error paths ----------------------------------

def test_unknown_driver_raises():
    with pytest.raises(FormulaError, match="driver.*ghost"):
        evaluate("@ghost + 1", drivers={"real": 1}, accounts={})


def test_unknown_account_reference_is_cycle_error():
    """Account refs that aren't in the env are treated as 'not yet resolved'
    so the caller can attempt to re-order. ``CycleError`` is a subclass of
    ``FormulaError`` so handlers that catch the parent still work."""
    with pytest.raises(CycleError, match="9999"):
        evaluate("#9999 + 1", drivers={}, accounts={"1110": 5})


def test_syntax_error_is_formula_error():
    with pytest.raises(FormulaError, match="syntax error"):
        evaluate("@a +", drivers={"a": 1}, accounts={})


# ----------------------------- security -------------------------------------

@pytest.mark.parametrize("evil", [
    "__import__('os').system('echo pwned')",
    "().__class__",
    "open('/etc/passwd').read()",
    "[x for x in range(10)]",
    "lambda x: x",
    "{k: v for k, v in {}.items()}",
    "1 % 2",          # modulo deliberately out of whitelist
    "1 // 2",         # floor-div same
    "True and False",
    "a if 1 else b",  # ternary (no IfExp in whitelist)
    "1 < 2",          # comparisons not supported
])
def test_unsafe_or_unsupported_inputs_rejected(evil):
    with pytest.raises(FormulaError):
        evaluate(evil, drivers={"a": 1, "b": 1}, accounts={})


def test_unknown_function_rejected():
    with pytest.raises(FormulaError):
        evaluate("len(@a)", drivers={"a": 1}, accounts={})


def test_attribute_access_rejected():
    with pytest.raises(FormulaError):
        evaluate("(1).__class__", drivers={}, accounts={})


def test_keyword_args_rejected():
    with pytest.raises(FormulaError):
        evaluate("round(@v, ndigits=2)", drivers={"v": 1.234}, accounts={})


# ----------------------------- topological ordering -------------------------

def test_order_lines_resolves_in_dependency_order():
    lines = [
        {"id": "L3", "account": "9000", "formula": "#5000 + #2200", "label": "Net"},
        {"id": "L1", "account": "5000", "formula": "@rev",          "label": "Revenue"},
        {"id": "L2", "account": "2200", "formula": "@opex * -1",    "label": "Opex"},
    ]
    out = order_lines(lines)
    names = [l["label"] for l in out]
    assert names.index("Revenue") < names.index("Net")
    assert names.index("Opex") < names.index("Net")


def test_order_lines_detects_cycle():
    lines = [
        {"id": "A", "account": "1", "formula": "#2 + 1"},
        {"id": "B", "account": "2", "formula": "#1 + 1"},
    ]
    with pytest.raises(CycleError):
        order_lines(lines)


# ----------------------------- compute_plan ---------------------------------

def test_compute_plan_full_p_and_l():
    drivers = [
        {"key": "headcount", "values_by_period": {"2026-01": 10, "2026-02": 12}},
        {"key": "salary",    "values_by_period": {"2026-01": 5000, "2026-02": 5100}},
        {"key": "arpu",      "values_by_period": {"2026-01": 200, "2026-02": 220}},
        {"key": "customers", "values_by_period": {"2026-01": 100, "2026-02": 110}},
    ]
    lines = [
        {"id": "rev", "account": "4000", "label": "Revenue",
         "type": "income", "formula": "@arpu * @customers"},
        {"id": "pay", "account": "5000", "label": "Payroll",
         "type": "expense", "formula": "@headcount * @salary"},
        {"id": "marg", "account": "9000", "label": "Gross Margin",
         "type": "memo", "formula": "#4000 - #5000"},
    ]
    out = compute_plan(periods=["2026-01", "2026-02"],
                        drivers=drivers, lines=lines)
    # Per-line values
    assert out["values"]["rev"]["2026-01"] == 20000.0  # 200 * 100
    assert out["values"]["pay"]["2026-01"] == 50000.0  # 10 * 5000
    assert out["values"]["marg"]["2026-01"] == -30000.0  # 20000 - 50000
    assert out["values"]["rev"]["2026-02"] == 220 * 110
    # Totals = sum(income) − sum(expense). Memo lines excluded.
    assert out["totals"]["2026-01"] == 20000.0 - 50000.0
    assert out["errors"] == []


def test_compute_plan_records_per_line_errors_but_continues():
    drivers = []  # intentionally empty
    lines = [
        {"id": "bad",  "account": "1", "type": "income",  "formula": "@nonexistent"},
        {"id": "good", "account": "2", "type": "income",  "formula": "100"},
    ]
    out = compute_plan(periods=["2026-01"], drivers=drivers, lines=lines)
    # Good line still computed
    assert out["values"]["good"]["2026-01"] == 100.0
    # Bad line: defaulted to 0, error logged once
    assert out["values"]["bad"]["2026-01"] == 0.0
    assert len(out["errors"]) == 1
    assert out["errors"][0]["line_id"] == "bad"
