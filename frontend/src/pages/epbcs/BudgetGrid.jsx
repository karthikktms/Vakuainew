/**
 * EPBCS Phase 2 — budgeting grid for Other / Driver based forms.
 * Handles Manual, Increment %, Driver and Trend calculation methods live.
 */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { Sparkle } from "@phosphor-icons/react";
import { PovBar, useDims, defaultPov, dimOptions, fmtMonth, fmtNum, ExportButton } from "./povUtils";
import { ActionButton, sectionForForm } from "./WorkflowActions";

const BASELINE_LABELS = {
  prior_month: "Prior Month", cy_budget: "Current Year Budget",
  cy_actual: "Current Year Value", cy_avg: "Average of CY Value",
};
const POV_KEYS = ["entity", "division", "cost_centre", "currency", "scenario", "version"];

export default function BudgetGrid({ form, exportReport }) {
  const dims = useDims();
  const [pov, setPov] = useState(null);
  const [grid, setGrid] = useState(null);
  const [error, setError] = useState(null);
  const [saving, setSaving] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);

  useEffect(() => { api.get("/epbcs/my-access").then((r) => setIsAdmin(r.data.role === "admin")); }, []);
  useEffect(() => { if (dims && !pov) setPov(defaultPov(dims, POV_KEYS)); }, [dims]); // eslint-disable-line

  const load = () => {
    if (!pov) return;
    setError(null);
    api.post("/epbcs/budget-grid", { form, pov })
      .then((r) => setGrid(r.data))
      .catch((e) => { setGrid(null); setError(e?.response?.data?.detail || e.message); });
  };
  useEffect(load, [pov, form]); // eslint-disable-line

  if (!dims || !pov) return <p className="text-sm text-slate-400">Loading masters…</p>;
  if (error) return <p className="text-sm text-red-600" data-testid={`grid-error-${form}`}>{error}</p>;

  const canEdit = grid && (grid.perm === "input" || grid.perm === "full");

  const saveRow = async (row, patch = {}) => {
    setSaving(true);
    try {
      await api.post("/epbcs/budget-line", {
        form, pov, code: row.code, row_type: row.row_type,
        method: patch.method ?? row.method,
        baseline: patch.baseline ?? row.baseline,
        increment_pct: patch.increment_pct ?? row.increment_pct,
        values: patch.values ?? row.values,
      });
      load();
    } finally { setSaving(false); }
  };

  const updLocal = (code, upd) => setGrid((g) => ({
    ...g, rows: g.rows.map((r) => (r.code === code ? { ...r, ...upd } : r)),
  }));
  const updCell = (code, m, v) => setGrid((g) => ({
    ...g, rows: g.rows.map((r) => (r.code === code
      ? { ...r, values: { ...r.values, [m]: v } } : r)),
  }));

  const seedActuals = async () => {
    await api.post("/epbcs/actuals/seed-demo");
    load();
  };

  return (
    <div className="space-y-4" data-testid={`budget-grid-${form}`}>
      <PovBar testid={`pov-${form}`} pov={pov} setPov={setPov} fields={[
        { k: "entity", label: "Entity", options: dimOptions(dims, "entity") },
        { k: "division", label: "Division", options: dimOptions(dims, "division") },
        { k: "cost_centre", label: "Cost Centre", options: dimOptions(dims, "cost_centre") },
        { k: "currency", label: "Currency", options: dimOptions(dims, "currency") },
        { k: "scenario", label: "Scenario", options: dimOptions(dims, "scenario") },
        { k: "version", label: "Version", options: dimOptions(dims, "version") },
      ]} extra={<ActionButton section={sectionForForm(form)} pov={pov} onChanged={load} />} />

      {!grid ? <p className="text-sm text-slate-400">Loading grid…</p> : (
        <div className="rounded-sm border border-slate-200 bg-white shadow-sm">
          <div className="flex items-center gap-3 px-4 py-2.5 border-b border-slate-100">
            <span className="text-[11px] text-slate-500">
              Actuals through <b>{fmtMonth(grid.actuals_through)}</b> (grey) · open months are plannable
              {saving && <span className="ml-2 text-[#0B1E3F] font-semibold">Saving…</span>}
            </span>
            {exportReport && <span className="ml-auto"><ExportButton report={exportReport} pov={pov} /></span>}
            {!grid.has_actuals && isAdmin && (
              <button onClick={seedActuals} data-testid={`seed-actuals-${form}`}
                className="ml-auto inline-flex items-center gap-1 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider rounded border border-amber-300 text-amber-700 bg-amber-50 hover:bg-amber-100">
                <Sparkle size={11} weight="fill" /> Seed demo actuals
              </button>
            )}
            {!canEdit && <span className="ml-auto text-[10px] font-bold uppercase text-slate-400">Read-only ({grid.perm})</span>}
          </div>
          <div className="relative overflow-auto max-h-[calc(100vh-300px)]">
            <table className="text-[12px] w-full border-collapse">
              <thead>
                <tr className="text-left text-[10px] tracking-[0.12em] uppercase text-slate-600">
                  <th className="py-2.5 px-3 min-w-[200px] sticky left-0 top-0 bg-[#F1F5F9] z-30 border-b border-r border-slate-200 shadow-[2px_0_5px_-2px_rgba(0,0,0,0.08)]">Account / Driver</th>
                  <th className="py-2.5 px-2 min-w-[110px] sticky top-0 bg-[#F1F5F9] z-20 border-b border-slate-200">Method</th>
                  <th className="py-2.5 px-2 min-w-[120px] sticky top-0 bg-[#F1F5F9] z-20 border-b border-slate-200">Baseline</th>
                  <th className="py-2.5 px-2 min-w-[70px] sticky top-0 bg-[#F1F5F9] z-20 border-b border-slate-200">Incr %</th>
                  {grid.months.map((m) => (
                    <th key={m} className={`py-2.5 px-2 text-right min-w-[76px] whitespace-nowrap sticky top-0 bg-[#F1F5F9] z-20 border-b border-slate-200 ${m <= grid.actuals_through ? "text-slate-400" : ""}`}>
                      {fmtMonth(m)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {grid.rows.map((row) => (
                  <GridRow key={row.code} row={row} grid={grid} canEdit={canEdit}
                    onLocal={updLocal} onCell={updCell} onSave={saveRow} form={form} />
                ))}
                {grid.rows.length === 0 && (
                  <tr><td colSpan={4 + grid.months.length} className="py-6 text-center text-slate-400">
                    No accounts configured for this form. Set the account&apos;s Budget Method in Setup → Dimension Masters.
                  </td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

const GridRow = ({ row, grid, canEdit, onLocal, onCell, onSave, form }) => {
  const isCalc = row.method === "calculated";
  const editableCells = canEdit && !row.derived && !isCalc;
  return (
    <tr className="border-b border-slate-100 odd:bg-white even:bg-[#F8FAFC] hover:bg-[#0B1E3F]/[0.03] transition-colors" data-testid={`grid-row-${form}-${row.code}`}>
      <td className="py-1.5 px-3 sticky left-0 bg-inherit z-10 border-r border-slate-200 shadow-[2px_0_5px_-2px_rgba(0,0,0,0.06)]">
        <div className="font-semibold whitespace-nowrap">{row.name}</div>
        <div className="text-[10px] text-slate-400 font-mono">
          {row.code}
          {row.row_type === "driver" && <span className="ml-1 px-1 rounded bg-amber-50 text-amber-700 font-sans font-bold uppercase text-[9px]">driver{row.unit ? ` · ${row.unit}` : ""}</span>}
          {row.derived && <span className="ml-1 px-1 rounded bg-[#0B1E3F]/5 text-[#0B1E3F] font-sans font-bold text-[9px]">{row.formula}</span>}
        </div>
      </td>
      <td className="py-1.5 px-2">
        {row.derived ? (
          <span className="text-[10px] font-bold uppercase text-[#0B1E3F]">Driver formula</span>
        ) : canEdit ? (
          <select value={row.method} data-testid={`method-${form}-${row.code}`}
            onChange={(e) => { onLocal(row.code, { method: e.target.value }); onSave(row, { method: e.target.value }); }}
            className="border border-slate-300 px-1 py-0.5 text-[11px] bg-white rounded">
            <option value="manual">Manual</option>
            <option value="calculated">Calculated</option>
          </select>
        ) : <span className="text-[11px] capitalize">{row.method}</span>}
      </td>
      <td className="py-1.5 px-2">
        {row.derived || !isCalc ? <span className="text-slate-300">—</span> : canEdit ? (
          <select value={row.baseline} data-testid={`baseline-${form}-${row.code}`}
            onChange={(e) => { onLocal(row.code, { baseline: e.target.value }); onSave(row, { baseline: e.target.value }); }}
            className="border border-slate-300 px-1 py-0.5 text-[11px] bg-white rounded">
            {grid.baselines.map((b) => <option key={b} value={b}>{BASELINE_LABELS[b]}</option>)}
          </select>
        ) : <span className="text-[11px]">{BASELINE_LABELS[row.baseline]}</span>}
      </td>
      <td className="py-1.5 px-2">
        {row.derived || !isCalc ? <span className="text-slate-300">—</span> : canEdit ? (
          <input type="number" value={row.increment_pct} data-testid={`incr-${form}-${row.code}`}
            onChange={(e) => onLocal(row.code, { increment_pct: e.target.value })}
            onBlur={(e) => onSave(row, { increment_pct: +e.target.value || 0 })}
            className="w-16 border border-slate-300 px-1 py-0.5 text-[11px] text-right rounded" />
        ) : <span className="text-[11px]">{row.increment_pct}%</span>}
      </td>
      {grid.months.map((m) => {
        const isActual = m <= grid.actuals_through;
        const inCy = +m.slice(0, 4) === grid.cy_year;
        const v = row.values[m];
        if (isActual) {
          return <td key={m} className="py-1.5 px-2 text-right text-slate-400 bg-slate-100/70 whitespace-nowrap font-tabular-nums">{fmtNum(v)}</td>;
        }
        const cellEditable = editableCells ||
          (canEdit && !row.derived && isCalc && inCy && ["cy_budget", "cy_actual"].includes(row.baseline));
        if (cellEditable) {
          return (
            <td key={m} className="py-1 px-1">
              <input type="number" value={v ?? ""} data-testid={`cell-${form}-${row.code}-${m}`}
                onChange={(e) => onCell(row.code, m, e.target.value)}
                onBlur={() => onSave(row)}
                className="w-[72px] border border-transparent hover:border-slate-300 bg-transparent px-1 py-0.5 text-[12px] text-right rounded-sm font-tabular-nums focus:border-[#C8A24B] focus:bg-[#FFFBEB] focus:ring-1 focus:ring-[#C8A24B] outline-none transition-all" />
            </td>
          );
        }
        return (
          <td key={m} className={`py-1.5 px-2 text-right whitespace-nowrap font-medium font-tabular-nums ${row.derived || isCalc ? "text-[#0B1E3F]" : "text-slate-700"}`}>
            {fmtNum(v)}
          </td>
        );
      })}
    </tr>
  );
};
