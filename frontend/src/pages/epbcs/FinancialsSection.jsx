/**
 * EPBCS Phase 5 — Budgeted Financial Statements & Approval Workflow.
 * Tabs: Income Statement (derived), Balance Sheet (input grid), Approvals.
 */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { CheckCircle, XCircle, PaperPlaneTilt, ArrowCounterClockwise } from "@phosphor-icons/react";
import BudgetGrid from "./BudgetGrid";
import { PovBar, useDims, fmtMonth, fmtNum } from "./povUtils";
import { useCapexPov, capexPovFields } from "./CapexSection";

export default function FinancialsSection() {
  const [tab, setTab] = useState("income");
  return (
    <div className="space-y-5" data-testid="epbcs-financials-section">
      <div className="flex flex-wrap gap-2" data-testid="financials-tabs">
        {[["income", "Income Statement"], ["balance", "Balance Sheet"], ["approvals", "Approval Workflow"]].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} data-testid={`financials-tabs-${k}`}
            className={`px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded-full border transition-colors ${
              tab === k ? "border-[#0020C2] bg-[#0020C2] text-white" : "border-gray-300 text-gray-600 hover:border-gray-500"
            }`}>{l}</button>
        ))}
      </div>
      {tab === "income" && <IncomeStatementTab />}
      {tab === "balance" && <BudgetGrid form="fin_balance_sheet" />}
      {tab === "approvals" && <ApprovalsTab />}
    </div>
  );
}

// ------------------------------------------------------ Income statement ---
const IncomeStatementTab = () => {
  const dims = useDims();
  const [pov, setPov] = useCapexPov(dims);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    if (!pov) return;
    setError(null);
    api.post("/epbcs/income-statement", { pov })
      .then((r) => setData(r.data))
      .catch((e) => { setData(null); setError(e?.response?.data?.detail || e.message); });
  }, [pov]); // eslint-disable-line

  if (!dims || !pov) return <p className="text-sm text-gray-400">Loading masters…</p>;
  if (error) return <p className="text-sm text-red-600" data-testid="income-error">{error}</p>;

  return (
    <div className="space-y-4" data-testid="fin-income-tab">
      <PovBar testid="pov-fin_income" pov={pov} setPov={setPov} fields={capexPovFields(dims)} />
      <p className="text-[11px] text-gray-500">
        Fully derived — consolidates Revenue and OpEx grids, contracts, workforce costs and CapEx
        depreciation across all cost centres of the selected POV. Grey months are actuals.
      </p>
      {!data ? <p className="text-sm text-gray-400">Loading…</p> : (
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm overflow-x-auto">
          <table className="text-[12px] w-full">
            <thead>
              <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-gray-500 border-b border-gray-200 bg-gray-50">
                <th className="py-2 px-3 min-w-[210px] sticky left-0 bg-gray-50 z-10">Line</th>
                {data.months.map((m) => (
                  <th key={m} className={`py-2 px-2 text-right min-w-[76px] whitespace-nowrap ${m <= data.actuals_through ? "text-gray-400" : ""}`}>
                    {fmtMonth(m)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.sections.map((sec) => (
                <React.Fragment key={sec.key}>
                  <tr><td colSpan={1 + data.months.length}
                    className="pt-3 pb-1 px-3 text-[10px] tracking-[0.2em] uppercase font-bold text-[#0020C2]">{sec.title}</td></tr>
                  {sec.rows.map((r) => (
                    <tr key={r.code} className="border-b border-gray-100" data-testid={`is-row-${r.code}`}>
                      <td className="py-1.5 px-3 pl-6 sticky left-0 bg-white z-10 whitespace-nowrap">{r.code} — {r.name}</td>
                      {data.months.map((m) => (
                        <td key={m} className={`py-1.5 px-2 text-right whitespace-nowrap ${m <= data.actuals_through ? "text-gray-400 bg-gray-50/60" : r.values[m] ? "" : "text-gray-300"}`}>
                          {fmtNum(r.values[m] || 0)}
                        </td>
                      ))}
                    </tr>
                  ))}
                  <tr className="border-b border-gray-200 bg-gray-50 font-bold" data-testid={`is-total-${sec.key}`}>
                    <td className="py-1.5 px-3 sticky left-0 bg-gray-50 z-10">Total {sec.title}</td>
                    {data.months.map((m) => (
                      <td key={m} className="py-1.5 px-2 text-right whitespace-nowrap">{fmtNum(sec.total[m] || 0)}</td>
                    ))}
                  </tr>
                </React.Fragment>
              ))}
              <tr className="border-t-2 border-[#0020C2] bg-blue-50 font-bold" data-testid="is-net-income">
                <td className="py-2 px-3 sticky left-0 bg-blue-50 z-10 text-[#0020C2]">Net Income</td>
                {data.months.map((m) => (
                  <td key={m} className={`py-2 px-2 text-right whitespace-nowrap ${data.net_income[m] < 0 ? "text-red-600" : "text-[#0020C2]"}`}>
                    {fmtNum(data.net_income[m] || 0)}
                  </td>
                ))}
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

// ------------------------------------------------------------ Approvals ----
const STATUS_STYLE = {
  first_pass:   "bg-gray-100 text-gray-600",
  under_review: "bg-amber-50 text-amber-700 border border-amber-200",
  approved:     "bg-green-50 text-green-700 border border-green-200",
  rejected:     "bg-red-50 text-red-700 border border-red-200",
};
const STATUS_LABEL = {
  first_pass: "First Pass", under_review: "Under Review",
  approved: "Approved", rejected: "Rejected",
};
const SECTION_LABEL = {
  revenue: "Revenue Budget", opex: "OpEx Budget", capex: "CapEx Budget",
  workforce: "Workforce Budget", financials: "Financial Statements",
};

const ApprovalsTab = () => {
  const dims = useDims();
  const [pov, setPov] = useCapexPov(dims);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [comment, setComment] = useState({});
  const [open, setOpen] = useState(null);

  const load = () => {
    if (!pov) return;
    api.post("/epbcs/approvals/list", { pov }).then((r) => setData(r.data));
  };
  useEffect(load, [pov]); // eslint-disable-line

  if (!dims || !pov) return <p className="text-sm text-gray-400">Loading masters…</p>;

  const act = async (section, action) => {
    setError(null);
    try {
      await api.post("/epbcs/approvals/action", { pov, section, action, comment: comment[section] || "" });
      setComment({ ...comment, [section]: "" });
      load();
    } catch (e) { setError(e?.response?.data?.detail || e.message); }
  };

  const role = data?.role;
  const canSubmit = ["admin", "preparer", "alt_preparer"].includes(role);
  const canApprove = ["admin", "reviewer"].includes(role);

  return (
    <div className="space-y-4" data-testid="fin-approvals-tab">
      <PovBar testid="pov-approvals" pov={pov} setPov={setPov} fields={capexPovFields(dims)} />
      <p className="text-[11px] text-gray-500">
        First Pass → Under Review → Approved / Rejected. Approved sections are <b>locked for editing</b> in
        their budgeting forms for this POV. Your role: <b className="uppercase text-[#0020C2]">{role?.replace("_", " ")}</b>
      </p>
      {error && <p className="text-sm text-red-600" data-testid="approval-error">{error}</p>}
      {!data ? <p className="text-sm text-gray-400">Loading…</p> : (
        <div className="grid gap-3">
          {data.approvals.map((a) => (
            <div key={a.section} className="rounded-xl border border-gray-200 bg-white shadow-sm p-4" data-testid={`approval-card-${a.section}`}>
              <div className="flex flex-wrap items-center gap-3">
                <span className="font-bold">{SECTION_LABEL[a.section]}</span>
                <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider ${STATUS_STYLE[a.status]}`}
                  data-testid={`approval-status-${a.section}`}>
                  {STATUS_LABEL[a.status]}
                </span>
                {a.owner && <span className="text-[11px] text-gray-400">last action by {a.owner}</span>}
                <div className="ml-auto flex items-center gap-2">
                  <input value={comment[a.section] || ""} placeholder="Comment…"
                    data-testid={`approval-comment-${a.section}`}
                    onChange={(e) => setComment({ ...comment, [a.section]: e.target.value })}
                    className="border border-gray-200 px-2 py-1 text-[11px] rounded w-40" />
                  {canSubmit && ["first_pass", "rejected"].includes(a.status) && (
                    <button onClick={() => act(a.section, "submit")} data-testid={`approval-submit-${a.section}`}
                      className="inline-flex items-center gap-1 bg-[#0020C2] text-white px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider rounded">
                      <PaperPlaneTilt size={11} weight="fill" /> Submit
                    </button>
                  )}
                  {canApprove && a.status === "under_review" && (<>
                    <button onClick={() => act(a.section, "approve")} data-testid={`approval-approve-${a.section}`}
                      className="inline-flex items-center gap-1 bg-green-700 text-white px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider rounded">
                      <CheckCircle size={11} weight="fill" /> Approve
                    </button>
                    <button onClick={() => act(a.section, "reject")} data-testid={`approval-reject-${a.section}`}
                      className="inline-flex items-center gap-1 bg-red-700 text-white px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider rounded">
                      <XCircle size={11} weight="fill" /> Reject
                    </button>
                  </>)}
                  {role === "admin" && ["approved", "rejected"].includes(a.status) && (
                    <button onClick={() => act(a.section, "reopen")} data-testid={`approval-reopen-${a.section}`}
                      className="inline-flex items-center gap-1 border border-gray-300 text-gray-600 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider rounded">
                      <ArrowCounterClockwise size={11} /> Reopen
                    </button>
                  )}
                </div>
              </div>
              {(a.history || []).length > 0 && (
                <div className="mt-2">
                  <button onClick={() => setOpen(open === a.section ? null : a.section)}
                    data-testid={`approval-history-toggle-${a.section}`}
                    className="text-[10px] font-bold uppercase tracking-wider text-gray-400 hover:text-gray-700">
                    Audit trail ({a.history.length})
                  </button>
                  {open === a.section && (
                    <ul className="mt-1 space-y-0.5">
                      {[...a.history].reverse().map((h, i) => (
                        <li key={i} className="text-[11px] text-gray-500">
                          <b className="uppercase">{h.action}</b> ({h.from} → {h.to}) by {h.by} · {h.at?.slice(0, 16).replace("T", " ")}
                          {h.comment && <span className="italic"> — “{h.comment}”</span>}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
