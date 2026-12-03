/** Consolidation — Processing: run execution, intercompany reconciliation, adjustments. */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Play, CheckCircle, Plus, Trash } from "@phosphor-icons/react";
import { Field, Input, Select, Card, Btn, fmtNum } from "./common";

export default function ProcessingSection({ sub }) {
  const view = ["run", "reconciliation", "adjustments"].includes(sub) ? sub : "run";
  return (
    <div className="space-y-6">
      {view === "run" && <RunTab />}
      {view === "reconciliation" && <ReconciliationTab />}
      {view === "adjustments" && <AdjustmentsTab />}
    </div>
  );
}

const RunTab = () => {
  const [entities, setEntities] = useState([]);
  const [pov, setPov] = useState({ entity: "", year: "", period: "" });
  const [validation, setValidation] = useState(null);
  const [run, setRun] = useState(null);
  const [runs, setRuns] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/consolidation/dimensions/entity").then((r) => { setEntities(r.data); if (r.data[0]) setPov((p) => ({ ...p, entity: r.data[0].code })); }); }, []);
  const loadRuns = () => { if (pov.entity) api.get("/consolidation/runs", { params: { entity: pov.entity, year: pov.year, period: pov.period } }).then((r) => setRuns(r.data)); };
  useEffect(() => { loadRuns(); }, [pov]); // eslint-disable-line

  const validate = async () => {
    try { const { data } = await api.post("/consolidation/runs/validate", pov); setValidation(data); }
    catch (e) { toast.error(e?.response?.data?.detail || "Validation failed"); }
  };
  const execute = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/consolidation/runs", pov);
      setRun(data);
      toast.success(`Consolidation run completed — ${data.exceptions.length} intercompany exception(s)`);
      loadRuns();
    } catch (e) { toast.error(e?.response?.data?.detail || "Run failed"); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-5" data-testid="cons-run-section">
      <Card title="Run Consolidation" testid="cons-run-card"
        subtitle="Consolidates the selected Entity's full ownership tree, applies ownership %/NCI, approved adjustments, and checks intercompany balances.">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Field label="Top Entity *">
            <Select data-testid="cons-run-entity" value={pov.entity} onChange={(e) => setPov({ ...pov, entity: e.target.value })}>
              <option value="">—</option>{entities.map((e) => <option key={e.code} value={e.code}>{e.code} — {e.name}</option>)}
            </Select>
          </Field>
          <Field label="Year *"><Input data-testid="cons-run-year" value={pov.year} onChange={(e) => setPov({ ...pov, year: e.target.value })} placeholder="2026" /></Field>
          <Field label="Period *"><Input data-testid="cons-run-period" value={pov.period} onChange={(e) => setPov({ ...pov, period: e.target.value })} placeholder="Jan" /></Field>
        </div>
        <div className="mt-3 flex gap-2">
          <button onClick={validate} disabled={!pov.entity || !pov.year || !pov.period} data-testid="cons-run-validate-btn"
            className="inline-flex items-center gap-1.5 border border-slate-300 text-slate-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded hover:border-[#0B1E3F] disabled:opacity-50">
            <CheckCircle size={13} /> Validate
          </button>
          <Btn onClick={execute} disabled={busy || !pov.entity || !pov.year || !pov.period} data-testid="cons-run-execute-btn">
            <Play size={12} className="inline mr-1" />{busy ? "Running…" : "Run Consolidation"}
          </Btn>
        </div>
        {validation && (
          <div className={`mt-3 rounded-sm border px-3 py-2 text-[12px] ${validation.ready ? "border-green-200 bg-green-50 text-green-800" : "border-amber-200 bg-amber-50 text-amber-800"}`} data-testid="cons-run-validation">
            <b>{validation.ready ? "Ready to run." : "Not ready:"}</b>
            {!validation.ready && <ul className="list-disc ml-5 mt-1">{validation.issues.map((i, idx) => <li key={idx}>{i}</li>)}</ul>}
            <div className="mt-1 text-slate-500">Entity tree: {validation.tree.join(" → ")}</div>
          </div>
        )}
      </Card>

      {run && (
        <Card title="Latest Run Result" testid="cons-run-result">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200"><th className="py-2 pr-3">Line Item</th><th className="py-2 pr-3 text-right">Consolidated Amount</th></tr></thead>
            <tbody>{Object.entries(run.results).map(([k, v]) => (
              <tr key={k} className="border-b border-slate-50" data-testid={`cons-run-result-row-${k}`}><td className="py-1 pr-3">{k}</td><td className="py-1 pr-3 text-right font-mono">{fmtNum(v)}</td></tr>
            ))}</tbody>
          </table>
          <div className="mt-2 text-[12px] font-semibold">Non-Controlling Interest (NCI): {fmtNum(run.nci_total)}</div>
          <div className="mt-1 text-[12px]">Intercompany exceptions: <b className={run.exceptions.length ? "text-amber-700" : "text-green-700"}>{run.exceptions.length}</b></div>
        </Card>
      )}

      <Card title={`Run History (${runs.length})`} testid="cons-run-history">
        {runs.length === 0 ? <p className="text-sm text-slate-400">No runs yet for this POV.</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200"><th className="py-2 pr-3">Executed At</th><th className="py-2 pr-3">By</th><th className="py-2 pr-3">Status</th><th className="py-2 pr-3">Exceptions</th></tr></thead>
            <tbody>{runs.map((r) => (
              <tr key={r.id} className="border-b border-slate-100" data-testid={`cons-run-history-row-${r.id}`}>
                <td className="py-2 pr-3">{new Date(r.executed_at).toLocaleString()}</td><td className="py-2 pr-3">{r.executed_by}</td>
                <td className="py-2 pr-3 text-green-700 font-semibold">{r.execution_status}</td><td className="py-2 pr-3">{r.exceptions.length}</td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
};

const ReconciliationTab = () => {
  const [entities, setEntities] = useState([]);
  const [filters, setFilters] = useState({ run_entity: "", year: "", period: "", status: "" });
  const [rows, setRows] = useState([]);
  useEffect(() => { api.get("/consolidation/dimensions/entity").then((r) => { setEntities(r.data); if (r.data[0]) setFilters((f) => ({ ...f, run_entity: r.data[0].code })); }); }, []);
  const load = () => { if (filters.run_entity) api.get("/consolidation/ic-reconciliation", { params: filters }).then((r) => setRows(r.data)); };
  useEffect(() => { load(); }, [filters]); // eslint-disable-line
  const update = async (id, resolution_status, comments) => {
    try { await api.post(`/consolidation/ic-reconciliation/${id}`, { resolution_status, comments }); toast.success("Updated"); load(); }
    catch (e) { toast.error(e?.response?.data?.detail || "Could not update"); }
  };
  return (
    <div className="space-y-5" data-testid="cons-recon-section">
      <Card title="Intercompany Reconciliation" testid="cons-recon-card" subtitle="Matches intercompany-tagged GL balances between the reporting entity and its counterparty for the latest run.">
        <div className="flex flex-wrap gap-3 mb-3">
          <Select value={filters.run_entity} data-testid="cons-recon-filter-entity" onChange={(e) => setFilters({ ...filters, run_entity: e.target.value })} className="w-44">
            {entities.map((e) => <option key={e.code} value={e.code}>{e.code}</option>)}
          </Select>
          <Input placeholder="Year" value={filters.year} data-testid="cons-recon-filter-year" onChange={(e) => setFilters({ ...filters, year: e.target.value })} className="w-24" />
          <Input placeholder="Period" value={filters.period} data-testid="cons-recon-filter-period" onChange={(e) => setFilters({ ...filters, period: e.target.value })} className="w-24" />
          <Select value={filters.status} data-testid="cons-recon-filter-status" onChange={(e) => setFilters({ ...filters, status: e.target.value })} className="w-40">
            <option value="">All statuses</option><option>Matched</option><option>Mismatched</option><option>Unmatched</option>
          </Select>
        </div>
        {rows.length === 0 ? <p className="text-sm text-slate-400">No reconciliation data. Run a consolidation first.</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
              <th className="py-2 pr-3">Reporting Entity</th><th className="py-2 pr-3">Counterparty</th><th className="py-2 pr-3">Account</th>
              <th className="py-2 pr-3 text-right">Reporting Bal.</th><th className="py-2 pr-3 text-right">Counterparty Bal.</th>
              <th className="py-2 pr-3 text-right">Difference</th><th className="py-2 pr-3">Match</th><th className="py-2 pr-3">Resolution</th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100" data-testid={`cons-recon-row-${r.id}`}>
                <td className="py-2 pr-3 font-mono">{r.reporting_entity}</td><td className="py-2 pr-3 font-mono">{r.counterparty_entity}</td>
                <td className="py-2 pr-3">{r.account}</td><td className="py-2 pr-3 text-right">{fmtNum(r.reporting_balance)}</td>
                <td className="py-2 pr-3 text-right">{r.counterparty_balance === null ? "—" : fmtNum(r.counterparty_balance)}</td>
                <td className="py-2 pr-3 text-right">{fmtNum(r.difference)}</td>
                <td className="py-2 pr-3"><span className={`px-2 py-0.5 rounded-sm text-[10px] font-bold uppercase ${r.matching_status === "Matched" ? "bg-green-100 text-green-800" : "bg-amber-100 text-amber-800"}`}>{r.matching_status}</span></td>
                <td className="py-2 pr-3">
                  <Select data-testid={`cons-recon-resolution-${r.id}`} value={r.resolution_status} onChange={(e) => update(r.id, e.target.value, r.comments)} className="text-[11px]">
                    <option>Pending</option><option>Under Review</option><option>Resolved</option><option>Approved</option>
                  </Select>
                </td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
};

const AdjustmentsTab = () => {
  const [entities, setEntities] = useState([]);
  const [intercompanies, setIntercompanies] = useState([]);
  const [filters, setFilters] = useState({ entity: "", year: "", period: "" });
  const [rows, setRows] = useState([]);
  const empty = { account: "", intercompany_entity: "", debit: "", credit: "", description: "" };
  const [draft, setDraft] = useState(empty);
  useEffect(() => {
    api.get("/consolidation/dimensions/entity").then((r) => { setEntities(r.data); if (r.data[0]) setFilters((f) => ({ ...f, entity: r.data[0].code })); });
    api.get("/consolidation/dimensions/intercompany").then((r) => setIntercompanies(r.data));
  }, []);
  const load = () => { if (filters.entity) api.get("/consolidation/adjustments", { params: filters }).then((r) => setRows(r.data)); };
  useEffect(() => { load(); }, [filters]); // eslint-disable-line
  const save = async () => {
    try {
      await api.post("/consolidation/adjustments", { ...filters, ...draft, debit: +draft.debit || 0, credit: +draft.credit || 0 });
      toast.success("Adjustment saved");
      setDraft(empty);
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
  };
  const action = async (id, act) => {
    try { await api.post(`/consolidation/adjustments/${id}/action`, { action: act }); toast.success(`${act} done`); load(); }
    catch (e) { toast.error(e?.response?.data?.detail || "Action failed"); }
  };
  const del = async (id) => { await api.delete(`/consolidation/adjustments/${id}`); load(); };

  return (
    <div className="space-y-5" data-testid="cons-adj-section">
      <div className="flex flex-wrap gap-3">
        <Select value={filters.entity} data-testid="cons-adj-filter-entity" onChange={(e) => setFilters({ ...filters, entity: e.target.value })} className="w-44">
          {entities.map((e) => <option key={e.code} value={e.code}>{e.code}</option>)}
        </Select>
        <Input placeholder="Year" value={filters.year} data-testid="cons-adj-filter-year" onChange={(e) => setFilters({ ...filters, year: e.target.value })} className="w-24" />
        <Input placeholder="Period" value={filters.period} data-testid="cons-adj-filter-period" onChange={(e) => setFilters({ ...filters, period: e.target.value })} className="w-24" />
      </div>
      <Card title="New Consolidation-Level Adjustment" testid="cons-adj-editor">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Field label="Account *"><Input data-testid="cons-adj-account" value={draft.account} onChange={(e) => setDraft({ ...draft, account: e.target.value })} /></Field>
          <Field label="Intercompany Entity">
            <Select data-testid="cons-adj-ic" value={draft.intercompany_entity} onChange={(e) => setDraft({ ...draft, intercompany_entity: e.target.value })}>
              <option value="">—</option>{intercompanies.map((ic) => <option key={ic.code} value={ic.code}>{ic.code}</option>)}
            </Select>
          </Field>
          <Field label="Debit"><Input type="number" data-testid="cons-adj-debit" value={draft.debit} onChange={(e) => setDraft({ ...draft, debit: e.target.value })} /></Field>
          <Field label="Credit"><Input type="number" data-testid="cons-adj-credit" value={draft.credit} onChange={(e) => setDraft({ ...draft, credit: e.target.value })} /></Field>
          <Field label="Description *"><Input data-testid="cons-adj-description" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></Field>
        </div>
        <div className="mt-3 flex justify-end">
          <Btn onClick={save} data-testid="cons-adj-save" disabled={!filters.entity || !filters.year || !filters.period || !draft.account || !draft.description}>
            <Plus size={12} className="inline mr-1" />Save adjustment
          </Btn>
        </div>
      </Card>
      <Card title={`Adjustments (${rows.length})`} testid="cons-adj-list">
        {rows.length === 0 ? <p className="text-sm text-slate-400">No adjustments yet.</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
              <th className="py-2 pr-3">Account</th><th className="py-2 pr-3 text-right">Debit</th><th className="py-2 pr-3 text-right">Credit</th>
              <th className="py-2 pr-3">Description</th><th className="py-2 pr-3">Status</th><th className="py-2">Actions</th></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100" data-testid={`cons-adj-row-${r.id}`}>
                <td className="py-2 pr-3 font-mono">{r.account}</td><td className="py-2 pr-3 text-right">{fmtNum(r.debit)}</td><td className="py-2 pr-3 text-right">{fmtNum(r.credit)}</td>
                <td className="py-2 pr-3">{r.description}</td>
                <td className="py-2 pr-3"><span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-sm bg-slate-100 text-slate-600">{r.status}</span></td>
                <td className="py-2">
                  <div className="flex flex-wrap gap-1.5">
                    {r.status === "Draft" && <button onClick={() => action(r.id, "submit")} data-testid={`cons-adj-submit-${r.id}`} className="text-[10px] font-bold uppercase border border-slate-300 rounded px-1.5 py-0.5 hover:border-[#0B1E3F]">Submit</button>}
                    {r.status === "Submitted" && <>
                      <button onClick={() => action(r.id, "approve")} data-testid={`cons-adj-approve-${r.id}`} className="text-[10px] font-bold uppercase border border-green-300 text-green-700 rounded px-1.5 py-0.5">Approve</button>
                      <button onClick={() => action(r.id, "reject")} data-testid={`cons-adj-reject-${r.id}`} className="text-[10px] font-bold uppercase border border-red-300 text-red-700 rounded px-1.5 py-0.5">Reject</button>
                    </>}
                    {r.status === "Draft" && <button onClick={() => del(r.id)} data-testid={`cons-adj-delete-${r.id}`} className="text-slate-400 hover:text-red-600"><Trash size={13} /></button>}
                  </div>
                </td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
};
