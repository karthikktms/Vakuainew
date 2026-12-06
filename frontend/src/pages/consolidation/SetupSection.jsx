/** Consolidation — Setup: Fiscal Configuration, Dimension Masters, Ownership & NCI. */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Plus, Trash, FloppyDisk } from "@phosphor-icons/react";
import { Field, Input, Select, Card, Btn } from "./common";

const EDITABLE_DIMS = {
  entity: { label: "Entities", needsCurrency: true },
  account: { label: "Accounts", needsType: true },
  scenario: { label: "Scenarios" },
  version: { label: "Versions" },
  currency: { label: "Currencies" },
};
const READONLY_DIMS = { data_source: "Data Source", movement: "Movement", intercompany: "Intercompany" };
const ACCOUNT_TYPES = ["Asset", "Liability", "Equity", "Income", "Expense"];

export default function SetupSection({ sub }) {
  const view = ["config", "masters", "ownership"].includes(sub) ? sub : "config";
  return (
    <div className="space-y-6">
      {view === "config" && <ConfigTab />}
      {view === "masters" && <MastersTab />}
      {view === "ownership" && <OwnershipTab />}
    </div>
  );
}

const ConfigTab = () => {
  const [cfg, setCfg] = useState(null);
  useEffect(() => { api.get("/consolidation/config").then((r) => setCfg(r.data)); }, []);
  if (!cfg) return <p className="text-sm text-slate-400">Loading…</p>;
  const save = async () => {
    try {
      const { data } = await api.post("/consolidation/config", cfg);
      setCfg(data);
      toast.success("Fiscal configuration saved");
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
  };
  return (
    <Card title="Fiscal Year Configuration" subtitle="Defines the calendar used across every Consolidation screen." testid="cons-config-card">
      <div className="grid grid-cols-2 md:grid-cols-3 gap-4 max-w-2xl">
        <Field label="Fiscal Year Start Month">
          <Select data-testid="cons-config-fy-start" value={cfg.fiscal_year_start}
            onChange={(e) => setCfg({ ...cfg, fiscal_year_start: e.target.value })}>
            {["January", "April", "July", "October"].map((m) => <option key={m}>{m}</option>)}
          </Select>
        </Field>
        <Field label="Number of Periods">
          <Select data-testid="cons-config-periods" value={cfg.number_of_periods}
            onChange={(e) => setCfg({ ...cfg, number_of_periods: +e.target.value })}>
            <option value={12}>12 (standard)</option>
            <option value={13}>13 (with Adjustment period)</option>
          </Select>
        </Field>
      </div>
      <div className="mt-4">
        <Btn onClick={save} data-testid="cons-config-save"><FloppyDisk size={12} className="inline mr-1" />Save configuration</Btn>
      </div>
    </Card>
  );
};

const MastersTab = () => {
  const [dimType, setDimType] = useState("entity");
  const [items, setItems] = useState([]);
  const [currencies, setCurrencies] = useState([]);
  const emptyDraft = { code: "", name: "", currency: "", type: "", parent: "" };
  const [draft, setDraft] = useState(emptyDraft);
  const [codeLocked, setCodeLocked] = useState(false);
  const isReadonly = dimType in READONLY_DIMS;
  const cfg = EDITABLE_DIMS[dimType];

  const load = (t) => api.get(`/consolidation/dimensions/${t}`).then((r) => setItems(r.data));
  useEffect(() => { load(dimType); setDraft(emptyDraft); setCodeLocked(false); }, [dimType]); // eslint-disable-line
  useEffect(() => { api.get("/consolidation/dimensions/currency").then((r) => setCurrencies(r.data)); }, []);

  const openEdit = async (it) => {
    setDraft({ ...it });
    try {
      const { data } = await api.get(`/consolidation/dimensions/${dimType}/${it.id}/in-use`);
      setCodeLocked(data.in_use);
    } catch { setCodeLocked(true); }
  };

  const save = async () => {
    try {
      await api.post(`/consolidation/dimensions/${dimType}`, draft);
      toast.success(draft.id ? "Member updated" : "Member created");
      setDraft(emptyDraft); setCodeLocked(false);
      load(dimType);
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save member"); }
  };
  const del = async (id) => {
    try { await api.delete(`/consolidation/dimensions/${dimType}/${id}`); load(dimType); }
    catch (e) { toast.error(e?.response?.data?.detail || "Delete failed"); }
  };

  // Tree-order (parent immediately followed by its children) for the taxonomy dims.
  const ordered = (() => {
    if (dimType !== "data_source" && dimType !== "movement") return items;
    const byParent = {};
    items.forEach((it) => { (byParent[it.parent || ""] = byParent[it.parent || ""] || []).push(it); });
    const out = [];
    const visit = (parentCode, depth) => {
      (byParent[parentCode] || []).forEach((it) => { out.push({ ...it, depth }); visit(it.code, depth + 1); });
    };
    visit("", 0);
    return out;
  })();

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-1.5" data-testid="cons-dim-chips">
        {[...Object.entries(EDITABLE_DIMS), ...Object.entries(READONLY_DIMS).map(([k, l]) => [k, { label: l }])].map(([k, c]) => (
          <button key={k} onClick={() => setDimType(k)} data-testid={`cons-dim-chip-${k}`}
            className={`px-2.5 py-1 text-[11px] font-semibold rounded border transition-colors ${
              dimType === k ? "border-[#0B1E3F] text-[#0B1E3F] bg-[#0B1E3F]/5" : "border-slate-200 text-slate-600 hover:border-gray-400"
            }`}>{c.label}</button>
        ))}
      </div>

      {!isReadonly && (
        <Card title={draft.id ? `Edit member — ${cfg.label}` : `Add member — ${cfg.label}`} testid="cons-dim-editor">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Field label={draft.id && codeLocked ? "Code * (locked — in use)" : "Code *"}>
              <Input data-testid="cons-dim-code" value={draft.code} disabled={!!draft.id && codeLocked}
                className={draft.id && codeLocked ? "bg-slate-100 text-slate-500" : ""}
                onChange={(e) => setDraft({ ...draft, code: e.target.value })} />
            </Field>
            <Field label="Name *">
              <Input data-testid="cons-dim-name" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
            </Field>
            {cfg.needsCurrency && (
              <Field label="Currency *">
                <Select data-testid="cons-dim-currency" value={draft.currency} onChange={(e) => setDraft({ ...draft, currency: e.target.value })}>
                  <option value="">— select —</option>
                  {currencies.map((c) => <option key={c.code} value={c.code}>{c.code} — {c.name}</option>)}
                </Select>
              </Field>
            )}
            {cfg.needsType && (
              <Field label="Account Type *">
                <Select data-testid="cons-dim-type" value={draft.type} onChange={(e) => setDraft({ ...draft, type: e.target.value })}>
                  <option value="">— select —</option>
                  {ACCOUNT_TYPES.map((t) => <option key={t}>{t}</option>)}
                </Select>
              </Field>
            )}
          </div>
          <div className="mt-3 flex justify-end gap-2">
            {draft.id && (
              <button onClick={() => { setDraft(emptyDraft); setCodeLocked(false); }} className="border border-slate-300 text-slate-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded">Cancel</button>
            )}
            <Btn onClick={save} data-testid="cons-dim-save"
              disabled={!draft.code || !draft.name || (cfg.needsCurrency && !draft.currency) || (cfg.needsType && !draft.type)}>
              <Plus size={12} className="inline mr-1" />{draft.id ? "Update member" : "Save member"}
            </Btn>
          </div>
        </Card>
      )}

      <Card title={`${(EDITABLE_DIMS[dimType] || { label: READONLY_DIMS[dimType] }).label} (${items.length})`} testid="cons-dim-list">
        {items.length === 0 ? <p className="text-sm text-slate-400" data-testid="cons-dim-empty">No members yet{isReadonly ? "" : " — add one above"}.</p> : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
                <th className="py-2 pr-3">Code</th><th className="py-2 pr-3">Name</th>
                {dimType === "entity" && <th className="py-2 pr-3">Currency</th>}
                {dimType === "account" && <th className="py-2 pr-3">Type</th>}
                {(dimType === "data_source" || dimType === "movement") && <th className="py-2 pr-3">Parent</th>}
                {!isReadonly && <th className="py-2 w-8" />}
              </tr>
            </thead>
            <tbody>
              {ordered.map((it) => (
                <tr key={it.id} className="border-b border-slate-100 hover:bg-slate-50" data-testid={`cons-dim-row-${it.code}`}>
                  <td className="py-2 pr-3 font-mono text-[12px]" style={it.depth ? { paddingLeft: `${it.depth * 18 + 12}px` } : undefined}>
                    {it.depth > 0 && <span className="text-slate-300 mr-1">└</span>}{it.code}
                  </td>
                  <td className="py-2 pr-3 font-medium">{it.name}</td>
                  {dimType === "entity" && <td className="py-2 pr-3 text-slate-600">{it.currency}</td>}
                  {dimType === "account" && <td className="py-2 pr-3 text-slate-600">{it.type}</td>}
                  {(dimType === "data_source" || dimType === "movement") && <td className="py-2 pr-3 text-slate-500 font-mono text-[12px]">{it.parent || "—"}</td>}
                  {!isReadonly && (
                    <td className="py-2">
                      <div className="flex items-center gap-2">
                        <button onClick={() => openEdit(it)} data-testid={`cons-dim-edit-${it.code}`} className="text-slate-400 hover:text-[#0B1E3F]"><Plus size={13} className="rotate-45" /></button>
                        <button onClick={() => del(it.id)} data-testid={`cons-dim-delete-${it.code}`} className="text-slate-400 hover:text-red-600"><Trash size={14} /></button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
};

const OwnershipTab = () => {
  const [rows, setRows] = useState([]);
  const [entities, setEntities] = useState([]);
  const empty = { entity: "", parent_entity: "", direct_ownership_pct: "", effective_from: "" };
  const [draft, setDraft] = useState(empty);
  const load = () => api.get("/consolidation/ownership").then((r) => setRows(r.data));
  useEffect(() => {
    load();
    api.get("/consolidation/dimensions/entity").then((r) => setEntities(r.data));
  }, []);
  const save = async () => {
    try {
      await api.post("/consolidation/ownership", { ...draft, direct_ownership_pct: +draft.direct_ownership_pct });
      toast.success("Ownership record saved");
      setDraft(empty);
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
  };
  const del = async (id) => { await api.delete(`/consolidation/ownership/${id}`); load(); };

  return (
    <div className="space-y-5">
      <Card title="Ownership & Minority Interest" testid="cons-ownership-editor"
        subtitle="Direct ownership of 51% and above consolidates the subsidiary at 100%, with the remainder recognised as Non-Controlling Interest (NCI).">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Field label="Entity (subsidiary) *">
            <Select data-testid="cons-own-entity" value={draft.entity} onChange={(e) => setDraft({ ...draft, entity: e.target.value })}>
              <option value="">— select —</option>
              {entities.map((e) => <option key={e.code} value={e.code}>{e.code} — {e.name}</option>)}
            </Select>
          </Field>
          <Field label="Parent Entity *">
            <Select data-testid="cons-own-parent" value={draft.parent_entity} onChange={(e) => setDraft({ ...draft, parent_entity: e.target.value })}>
              <option value="">— select —</option>
              {entities.map((e) => <option key={e.code} value={e.code}>{e.code} — {e.name}</option>)}
            </Select>
          </Field>
          <Field label="Direct Ownership % *">
            <Input type="number" min="0" max="100" data-testid="cons-own-pct" value={draft.direct_ownership_pct}
              onChange={(e) => setDraft({ ...draft, direct_ownership_pct: e.target.value })} />
          </Field>
          <Field label="Effective From">
            <Input type="date" data-testid="cons-own-date" value={draft.effective_from}
              onChange={(e) => setDraft({ ...draft, effective_from: e.target.value })} />
          </Field>
        </div>
        <div className="mt-3 flex justify-end">
          <Btn onClick={save} data-testid="cons-own-save" disabled={!draft.entity || !draft.parent_entity || draft.direct_ownership_pct === ""}>
            <Plus size={12} className="inline mr-1" />Save ownership record
          </Btn>
        </div>
      </Card>
      <Card title={`Ownership Structure (${rows.length})`} testid="cons-own-list">
        {rows.length === 0 ? <p className="text-sm text-slate-400">No ownership records yet.</p> : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
                <th className="py-2 pr-3">Entity</th><th className="py-2 pr-3">Parent Entity</th>
                <th className="py-2 pr-3">Direct Own. %</th><th className="py-2 pr-3">Consolidation %</th>
                <th className="py-2 pr-3">NCI %</th><th className="py-2 pr-3">Effective From</th><th className="py-2 w-8" />
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-b border-slate-100" data-testid={`cons-own-row-${r.entity}`}>
                  <td className="py-2 pr-3 font-mono">{r.entity}</td>
                  <td className="py-2 pr-3 font-mono">{r.parent_entity}</td>
                  <td className="py-2 pr-3">{r.direct_ownership_pct}%</td>
                  <td className="py-2 pr-3 font-semibold text-[#0B1E3F]">{r.consolidation_pct}%</td>
                  <td className="py-2 pr-3 text-amber-700">{r.nci_pct}%</td>
                  <td className="py-2 pr-3 text-slate-500" data-testid={`cons-own-effective-${r.entity}`}>{r.effective_from || "—"}</td>
                  <td className="py-2"><button onClick={() => del(r.id)} data-testid={`cons-own-delete-${r.entity}`} className="text-slate-400 hover:text-red-600"><Trash size={14} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
};
