/**
 * EPM — Entity Consolidation.
 *
 * One container page with 6 tabs:
 *   1. Chart of Accounts (segments + qualifiers)
 *   2. Segment Values
 *   3. Ledgers
 *   4. Trial Balances (CSV upload + manual entry + Oracle stub)
 *   5. Consolidation Setup + Elimination Rules
 *   6. Run + Output
 */
import React, { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import { PageHeader } from "@/components/layout/PageHeader";
import { Plus, Trash, Play, UploadSimple, CheckCircle } from "@phosphor-icons/react";

const QUALIFIERS = ["Company", "Cost Center", "Intercompany", "Account", "Sub-Account", "Reporting"];
const SOURCES = ["manual", "fusion", "ebs"];

export default function EpmPage() {
  const [tab, setTab] = useState("coa");

  return (
    <div>
      <PageHeader eyebrow="EPM" title="Entity Consolidation"
        subtitle="Define your chart of accounts, ledgers, trial balances, consolidation rules, and run multi-currency consolidations with intercompany eliminations."
        testid="epm-title" />
      <div className="px-8 pt-4 flex flex-wrap gap-1 bg-gradient-to-b from-white to-gray-50 border-b border-gray-200" data-testid="epm-tabs">
        {[
          ["coa", "1 · Chart of Accounts"], ["values", "2 · Segment Values"],
          ["ledgers", "3 · Ledgers"], ["tb", "4 · Trial Balances"],
          ["cons", "5 · Consolidation Setup"], ["run", "6 · Run & Output"],
        ].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} data-testid={`epm-tab-${k}`}
            className={`px-4 py-2.5 text-[12px] font-bold uppercase tracking-wider rounded-t-lg border-b-2 transition-colors ${
              tab === k
                ? "border-[#0020C2] text-[#0020C2] bg-white shadow-sm"
                : "border-transparent text-gray-500 hover:text-gray-800 hover:bg-white/60"
            }`}>{l}</button>
        ))}
      </div>
      <div className="p-8">
        {tab === "coa" && <CoaTab />}
        {tab === "values" && <ValuesTab />}
        {tab === "ledgers" && <LedgerTab />}
        {tab === "tb" && <TbTab />}
        {tab === "cons" && <ConsTab />}
        {tab === "run" && <RunTab />}
      </div>
    </div>
  );
}

// --------------------------------------------------------------------- CoA --
const CoaTab = () => {
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState({ name: "", source: "manual",
    segments: [{ key: "company", label: "Company", qualifier: "Company", order: 1 }] });
  const load = () => api.get("/epm/coa").then((r) => setItems(r.data));
  useEffect(() => { load(); }, []);
  const save = async () => {
    await api.post("/epm/coa", draft);
    setDraft({ name: "", source: "manual", segments: [{ key: "company", label: "Company", qualifier: "Company", order: 1 }] });
    load();
  };
  const addSeg = () => setDraft({ ...draft, segments: [...draft.segments, { key: "", label: "", qualifier: "Account", order: draft.segments.length + 1 }] });
  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5" data-testid="coa-editor">
        <h3 className="font-bold tracking-tight mb-3">New / edit chart of accounts</h3>
        <div className="grid grid-cols-2 gap-3 mb-3">
          <Field label="COA name"><input value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            data-testid="coa-name" className="w-full border border-gray-300 px-2 py-1.5 text-sm" /></Field>
          <Field label="Source">
            <select value={draft.source} onChange={(e) => setDraft({ ...draft, source: e.target.value })}
              data-testid="coa-source" className="w-full border border-gray-300 px-2 py-1.5 text-sm bg-white">
              {SOURCES.map((s) => <option key={s}>{s}</option>)}
            </select>
          </Field>
        </div>
        <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-1">Segments</div>
        {draft.segments.map((s, i) => (
          <div key={i} className="grid grid-cols-[1fr_1fr_1fr_60px_30px] gap-2 mb-2 items-center">
            <input placeholder="key" value={s.key} onChange={(e) => updateSeg(draft, setDraft, i, "key", e.target.value)} className="border border-gray-300 px-2 py-1 text-[12px]" />
            <input placeholder="label" value={s.label} onChange={(e) => updateSeg(draft, setDraft, i, "label", e.target.value)} className="border border-gray-300 px-2 py-1 text-[12px]" />
            <select value={s.qualifier} onChange={(e) => updateSeg(draft, setDraft, i, "qualifier", e.target.value)} className="border border-gray-300 px-2 py-1 text-[12px] bg-white">
              {QUALIFIERS.map((q) => <option key={q}>{q}</option>)}
            </select>
            <input type="number" placeholder="order" value={s.order} onChange={(e) => updateSeg(draft, setDraft, i, "order", +e.target.value)} className="border border-gray-300 px-2 py-1 text-[12px]" />
            <button onClick={() => setDraft({ ...draft, segments: draft.segments.filter((_, j) => j !== i) })} className="text-gray-400 hover:text-[#DC2626]"><Trash size={14} /></button>
          </div>
        ))}
        <div className="flex items-center gap-2 mt-2">
          <button onClick={addSeg} className="text-[11px] font-bold uppercase tracking-wider text-[#0020C2] hover:underline inline-flex items-center gap-1"><Plus size={12} /> Add segment</button>
          <button onClick={save} disabled={!draft.name} data-testid="coa-save" className="ml-auto bg-[#0020C2] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider disabled:opacity-60">Save COA</button>
        </div>
      </div>
      <List title="Existing chart of accounts" items={items} render={(c) => (
        <div className="flex items-center justify-between gap-3">
          <div className="flex-1 min-w-0">
            <div className="font-semibold text-sm">{c.name} <span className="text-[10px] text-gray-400 font-mono">{c.source}</span></div>
            <div className="text-[11px] text-gray-500 truncate">{(c.segments || []).map((s) => `${s.label}(${s.qualifier})`).join(" · ")}</div>
          </div>
          <button onClick={async () => { await api.delete(`/epm/coa/${c.id}`); load(); }} className="text-gray-400 hover:text-[#DC2626]"><Trash size={14} /></button>
        </div>
      )} />
    </div>
  );
};
const updateSeg = (draft, setDraft, i, k, v) => {
  const next = [...draft.segments]; next[i] = { ...next[i], [k]: v }; setDraft({ ...draft, segments: next });
};

// ------------------------------------------------------------- Segment Vals --
const ValuesTab = () => {
  const [coas, setCoas] = useState([]);
  const [selected, setSelected] = useState("");
  const [values, setValues] = useState([]);
  const [draft, setDraft] = useState({ segment_key: "", code: "", description: "" });
  useEffect(() => { api.get("/epm/coa").then((r) => { setCoas(r.data); if (r.data[0]) setSelected(r.data[0].id); }); }, []);
  const load = () => selected && api.get(`/epm/coa/${selected}/values`).then((r) => setValues(r.data));
  useEffect(() => { load(); }, [selected]);
  const coa = coas.find((c) => c.id === selected);
  const add = async () => { if (!draft.code || !draft.segment_key) return; await api.post(`/epm/coa/${selected}/values`, draft); setDraft({ ...draft, code: "", description: "" }); load(); };
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <label className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">COA</label>
        <select value={selected} onChange={(e) => setSelected(e.target.value)} data-testid="values-coa" className="border border-gray-300 px-2 py-1.5 text-sm bg-white">
          {coas.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </div>
      {coa && (
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5">
          <h3 className="font-bold tracking-tight mb-3">Add segment value</h3>
          <div className="grid grid-cols-[1fr_1fr_2fr_60px] gap-2 items-center">
            <select value={draft.segment_key} onChange={(e) => setDraft({ ...draft, segment_key: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm bg-white">
              <option value="">— segment —</option>
              {(coa.segments || []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
            </select>
            <input placeholder="code" value={draft.code} onChange={(e) => setDraft({ ...draft, code: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm" />
            <input placeholder="description" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm" />
            <button onClick={add} data-testid="values-add" className="bg-[#0020C2] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider">Add</button>
          </div>
        </div>
      )}
      <List title="Segment values" items={values} render={(v) => (
        <div className="flex items-center justify-between text-sm">
          <div><span className="font-mono text-[#0020C2]">{v.segment_key}</span> · <span className="font-mono">{v.code}</span> — {v.description}</div>
          <button onClick={async () => { await api.delete(`/epm/coa/${selected}/values/${v.id}`); load(); }} className="text-gray-400 hover:text-[#DC2626]"><Trash size={14} /></button>
        </div>
      )} />
    </div>
  );
};

// ------------------------------------------------------------------- Ledgers --
const LedgerTab = () => {
  const [items, setItems] = useState([]);
  const [coas, setCoas] = useState([]);
  const [draft, setDraft] = useState({ name: "", coa_id: "", currency: "USD", company_code: "", source: "manual" });
  const load = () => api.get("/epm/ledgers").then((r) => setItems(r.data));
  useEffect(() => { load(); api.get("/epm/coa").then((r) => setCoas(r.data)); }, []);
  const save = async () => { if (!draft.name || !draft.coa_id) return; await api.post("/epm/ledgers", draft); setDraft({ name: "", coa_id: draft.coa_id, currency: "USD", company_code: "", source: "manual" }); load(); };
  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5">
        <h3 className="font-bold tracking-tight mb-3">Add ledger</h3>
        <div className="grid grid-cols-5 gap-2">
          <input placeholder="name" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} data-testid="ledger-name" className="border border-gray-300 px-2 py-1.5 text-sm" />
          <select value={draft.coa_id} onChange={(e) => setDraft({ ...draft, coa_id: e.target.value })} data-testid="ledger-coa" className="border border-gray-300 px-2 py-1.5 text-sm bg-white">
            <option value="">— COA —</option>
            {coas.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <input placeholder="currency" value={draft.currency} onChange={(e) => setDraft({ ...draft, currency: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm uppercase" maxLength={3} />
          <input placeholder="company code" value={draft.company_code} onChange={(e) => setDraft({ ...draft, company_code: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm" />
          <button onClick={save} data-testid="ledger-save" className="bg-[#0020C2] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider">Save</button>
        </div>
      </div>
      <List title="Ledgers" items={items} render={(l) => (
        <div className="flex items-center justify-between text-sm">
          <div>{l.name} <span className="text-[10px] font-mono text-gray-500">{l.currency} · {l.company_code || "—"} · {l.source}</span></div>
          <button onClick={async () => { await api.delete(`/epm/ledgers/${l.id}`); load(); }} className="text-gray-400 hover:text-[#DC2626]"><Trash size={14} /></button>
        </div>
      )} />
    </div>
  );
};

// -------------------------------------------------------------- Trial Balances --
const TbTab = () => {
  const [ledgers, setLedgers] = useState([]);
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState({ ledger_id: "", period: "2026-04", currency: "USD", source: "manual",
    lines: [{ company: "", cost_center: "", intercompany: "", account: "", sub_account: "", debit: 0, credit: 0 }] });
  const load = () => api.get("/epm/trial-balances").then((r) => setItems(r.data));
  useEffect(() => { load(); api.get("/epm/ledgers").then((r) => setLedgers(r.data)); }, []);
  const save = async () => { if (!draft.ledger_id || !draft.period) return; await api.post("/epm/trial-balances", draft); load(); };
  const onCsv = async (e) => {
    const file = e.target.files?.[0]; if (!file) return;
    const text = await file.text();
    const [header, ...rows] = text.split(/\r?\n/).filter(Boolean);
    const cols = header.split(",").map((c) => c.trim().toLowerCase().replace(/\s+/g, "_"));
    const lines = rows.map((r) => {
      const parts = r.split(","); const obj = {};
      cols.forEach((c, i) => { obj[c] = (parts[i] || "").trim(); });
      obj.debit = parseFloat(obj.debit || 0) || 0; obj.credit = parseFloat(obj.credit || 0) || 0;
      return obj;
    });
    setDraft({ ...draft, source: "csv", lines });
  };
  const upd = (i, k, v) => { const next = [...draft.lines]; next[i] = { ...next[i], [k]: v }; setDraft({ ...draft, lines: next }); };
  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5">
        <h3 className="font-bold tracking-tight mb-3">Load / enter trial balance</h3>
        <div className="grid grid-cols-4 gap-3 mb-4">
          <select value={draft.ledger_id} onChange={(e) => setDraft({ ...draft, ledger_id: e.target.value })} data-testid="tb-ledger" className="border border-gray-300 px-2 py-1.5 text-sm bg-white">
            <option value="">— Ledger —</option>
            {ledgers.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
          </select>
          <input placeholder="period YYYY-MM" value={draft.period} onChange={(e) => setDraft({ ...draft, period: e.target.value })} data-testid="tb-period" className="border border-gray-300 px-2 py-1.5 text-sm" />
          <input placeholder="currency" value={draft.currency} onChange={(e) => setDraft({ ...draft, currency: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm uppercase" maxLength={3} />
          <select value={draft.source} onChange={(e) => setDraft({ ...draft, source: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm bg-white">
            <option value="manual">manual</option><option value="csv">csv</option><option value="oracle">oracle</option>
          </select>
        </div>
        <div className="flex items-center gap-2 mb-3">
          <label className="inline-flex items-center gap-1.5 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider border border-[#0020C2] text-[#0020C2] hover:bg-blue-50 cursor-pointer">
            <UploadSimple size={12} weight="bold" /> CSV upload
            <input type="file" accept=".csv" onChange={onCsv} className="hidden" data-testid="tb-csv" />
          </label>
          <span className="text-[10px] text-gray-500">Columns: company, cost_center, intercompany, account, sub_account, debit, credit</span>
        </div>
        <div className="overflow-x-auto border border-gray-200">
          <table className="w-full text-[12px]">
            <thead className="bg-gray-50">
              <tr>{["Company", "CC", "IC", "Account", "Sub", "Debit", "Credit", ""].map((h) => <th key={h} className="px-2 py-1.5 text-left text-[10px] uppercase font-bold text-gray-500">{h}</th>)}</tr>
            </thead>
            <tbody>
              {draft.lines.map((l, i) => (
                <tr key={i} className="border-t border-gray-100">
                  {["company", "cost_center", "intercompany", "account", "sub_account"].map((k) => (
                    <td key={k}><input value={l[k]} onChange={(e) => upd(i, k, e.target.value)} className="w-full px-1.5 py-1 border-0" /></td>
                  ))}
                  <td><input type="number" value={l.debit} onChange={(e) => upd(i, "debit", +e.target.value)} className="w-full px-1.5 py-1 border-0 text-right" /></td>
                  <td><input type="number" value={l.credit} onChange={(e) => upd(i, "credit", +e.target.value)} className="w-full px-1.5 py-1 border-0 text-right" /></td>
                  <td><button onClick={() => setDraft({ ...draft, lines: draft.lines.filter((_, j) => j !== i) })} className="text-gray-400 hover:text-[#DC2626]"><Trash size={12} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex items-center gap-2 mt-3">
          <button onClick={() => setDraft({ ...draft, lines: [...draft.lines, { company: "", cost_center: "", intercompany: "", account: "", sub_account: "", debit: 0, credit: 0 }] })}
            className="text-[11px] font-bold uppercase tracking-wider text-[#0020C2] inline-flex items-center gap-1"><Plus size={12} /> Row</button>
          <button onClick={save} data-testid="tb-save" className="ml-auto bg-[#0020C2] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider">Save trial balance</button>
        </div>
      </div>
      <List title="Trial balances" items={items} render={(t) => (
        <div className="flex items-center justify-between text-sm">
          <div>
            {t.ledger_name} <span className="text-[10px] font-mono text-gray-500">{t.period} · {t.currency} · {t.source} · {t.line_count} lines</span>
            {t.balanced ? <CheckCircle size={12} weight="fill" className="inline ml-2 text-emerald-600" /> : <span className="ml-2 text-[10px] text-[#DC2626]">UNBALANCED</span>}
          </div>
          <button onClick={async () => { await api.delete(`/epm/trial-balances/${t.id}`); load(); }} className="text-gray-400 hover:text-[#DC2626]"><Trash size={14} /></button>
        </div>
      )} />
    </div>
  );
};

// ---------------------------------------------------- Consolidation Setup + Elims --
const ConsTab = () => {
  const [cons, setCons] = useState([]);
  const [elims, setElims] = useState([]);
  const [ledgers, setLedgers] = useState([]);
  const [draft, setDraft] = useState({ name: "", target_currency: "USD", fx_source: "manual", child_ledger_ids: [] });
  const [elim, setElim] = useState({ name: "", company_a: "", account_a: "", company_b: "", account_b: "" });
  const load = () => Promise.all([api.get("/epm/consolidation"), api.get("/epm/eliminations"), api.get("/epm/ledgers")])
    .then(([a, b, c]) => { setCons(a.data); setElims(b.data); setLedgers(c.data); });
  useEffect(() => { load(); }, []);
  const toggleLedger = (id) => setDraft({ ...draft, child_ledger_ids: draft.child_ledger_ids.includes(id)
    ? draft.child_ledger_ids.filter((x) => x !== id) : [...draft.child_ledger_ids, id] });
  return (
    <div className="grid lg:grid-cols-2 gap-6">
      <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5">
        <h3 className="font-bold tracking-tight mb-3">Consolidation ledger</h3>
        <div className="space-y-2">
          <input placeholder="name" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} data-testid="cons-name" className="w-full border border-gray-300 px-2 py-1.5 text-sm" />
          <div className="grid grid-cols-2 gap-2">
            <input placeholder="target currency" value={draft.target_currency} onChange={(e) => setDraft({ ...draft, target_currency: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm uppercase" maxLength={3} />
            <select value={draft.fx_source} onChange={(e) => setDraft({ ...draft, fx_source: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm bg-white">
              <option value="manual">manual fx</option><option value="oracle">oracle fx</option><option value="api">api fx</option>
            </select>
          </div>
          <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mt-3">Child ledgers</div>
          <div className="border border-gray-200 max-h-40 overflow-y-auto">
            {ledgers.map((l) => (
              <label key={l.id} className="flex items-center gap-2 px-3 py-1.5 border-b border-gray-100 text-sm hover:bg-gray-50 cursor-pointer">
                <input type="checkbox" checked={draft.child_ledger_ids.includes(l.id)} onChange={() => toggleLedger(l.id)} />
                {l.name} <span className="text-[10px] text-gray-500 font-mono ml-1">{l.currency}</span>
              </label>
            ))}
          </div>
          <button onClick={async () => { await api.post("/epm/consolidation", draft); setDraft({ name: "", target_currency: "USD", fx_source: "manual", child_ledger_ids: [] }); load(); }}
            data-testid="cons-save" disabled={!draft.name}
            className="w-full bg-[#0020C2] text-white px-3 py-2 text-[11px] font-bold uppercase tracking-wider disabled:opacity-60">Save consolidation</button>
        </div>
        <div className="mt-5 border-t border-gray-200 pt-4">
          <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-2">Existing</div>
          {cons.map((c) => (
            <div key={c.id} className="flex items-center justify-between text-sm py-1.5 border-b border-gray-100">
              <div>{c.name} <span className="text-[10px] font-mono text-gray-500">→ {c.target_currency} · {c.child_ledger_ids.length} ledgers</span></div>
              <button onClick={async () => { await api.delete(`/epm/consolidation/${c.id}`); load(); }} className="text-gray-400 hover:text-[#DC2626]"><Trash size={14} /></button>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5">
        <h3 className="font-bold tracking-tight mb-3">Elimination rules</h3>
        <div className="space-y-2">
          <input placeholder="rule name" value={elim.name} onChange={(e) => setElim({ ...elim, name: e.target.value })} className="w-full border border-gray-300 px-2 py-1.5 text-sm" />
          <div className="grid grid-cols-2 gap-2">
            <input placeholder="company A" value={elim.company_a} onChange={(e) => setElim({ ...elim, company_a: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm" />
            <input placeholder="account A" value={elim.account_a} onChange={(e) => setElim({ ...elim, account_a: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm" />
            <input placeholder="company B" value={elim.company_b} onChange={(e) => setElim({ ...elim, company_b: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm" />
            <input placeholder="account B" value={elim.account_b} onChange={(e) => setElim({ ...elim, account_b: e.target.value })} className="border border-gray-300 px-2 py-1.5 text-sm" />
          </div>
          <button onClick={async () => { await api.post("/epm/eliminations", elim); setElim({ name: "", company_a: "", account_a: "", company_b: "", account_b: "" }); load(); }}
            data-testid="elim-save" disabled={!elim.name}
            className="w-full bg-[#0020C2] text-white px-3 py-2 text-[11px] font-bold uppercase tracking-wider disabled:opacity-60">Add elimination</button>
        </div>
        <div className="mt-5 border-t border-gray-200 pt-4">
          <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-2">Active rules</div>
          {elims.map((r) => (
            <div key={r.id} className="flex items-center justify-between text-sm py-1.5 border-b border-gray-100">
              <div>{r.name} <span className="text-[10px] font-mono text-gray-500">{r.company_a}.{r.account_a} ↔ {r.company_b}.{r.account_b}</span></div>
              <button onClick={async () => { await api.delete(`/epm/eliminations/${r.id}`); load(); }} className="text-gray-400 hover:text-[#DC2626]"><Trash size={14} /></button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

// ---------------------------------------------------------------- Run / Output --
const RunTab = () => {
  const [cons, setCons] = useState([]);
  const [selected, setSelected] = useState("");
  const [period, setPeriod] = useState("2026-04");
  const [fxJson, setFxJson] = useState('{"EUR": 1.08, "GBP": 1.27, "USD": 1.0}');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.get("/epm/consolidation").then((r) => { setCons(r.data); if (r.data[0]) setSelected(r.data[0].id); }); }, []);
  const run = async () => {
    setBusy(true); setErr(""); setResult(null);
    try {
      const fx_rates = JSON.parse(fxJson);
      const { data } = await api.post(`/epm/consolidation/${selected}/run`, { period, fx_rates });
      setResult(data);
    } catch (e) { setErr(e?.response?.data?.detail || e.message || "Run failed"); }
    finally { setBusy(false); }
  };
  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5">
        <h3 className="font-bold tracking-tight mb-3">Run consolidation</h3>
        <div className="grid grid-cols-[1fr_120px_2fr_120px] gap-2">
          <select value={selected} onChange={(e) => setSelected(e.target.value)} data-testid="run-cons" className="border border-gray-300 px-2 py-1.5 text-sm bg-white">
            {cons.map((c) => <option key={c.id} value={c.id}>{c.name} → {c.target_currency}</option>)}
          </select>
          <input value={period} onChange={(e) => setPeriod(e.target.value)} placeholder="period" data-testid="run-period" className="border border-gray-300 px-2 py-1.5 text-sm" />
          <input value={fxJson} onChange={(e) => setFxJson(e.target.value)} placeholder='FX rates JSON e.g. {"EUR": 1.08}' className="border border-gray-300 px-2 py-1.5 text-[12px] font-mono" />
          <button onClick={run} disabled={!selected || busy} data-testid="run-go"
            className="bg-[#0020C2] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider inline-flex items-center gap-1 disabled:opacity-60">
            <Play size={12} weight="fill" /> {busy ? "Running…" : "Run"}
          </button>
        </div>
        {err && <div className="mt-3 text-[12px] text-[#DC2626]">{err}</div>}
      </div>
      {result && (
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5" data-testid="run-result">
          <h3 className="font-bold tracking-tight mb-2">Consolidated output</h3>
          <div className="text-[12px] mb-3">
            <span className="font-bold">{result.target_currency}</span> · Period {result.period} ·
            DR <span className="font-mono">{result.total_debit.toLocaleString()}</span> ·
            CR <span className="font-mono">{result.total_credit.toLocaleString()}</span> ·
            {result.balanced ? <span className="text-emerald-600 font-bold ml-1">BALANCED</span> : <span className="text-[#DC2626] font-bold ml-1">UNBALANCED</span>}
          </div>
          {result.elimination_journal?.length > 0 && (
            <div className="mb-3 text-[11px] bg-blue-50 border border-blue-200 p-2">
              <div className="font-bold uppercase tracking-wider mb-1">Eliminations applied</div>
              {result.elimination_journal.map((e, i) => <div key={i}>{e.rule} — {e.amount.toLocaleString()}</div>)}
            </div>
          )}
          <table className="w-full text-[12px] border border-gray-200">
            <thead className="bg-gray-50">
              <tr>{["Company", "Account", "Cost Center", "IC", "Debit", "Credit"].map((h) => <th key={h} className="px-2 py-1.5 text-left text-[10px] uppercase font-bold text-gray-500">{h}</th>)}</tr>
            </thead>
            <tbody>
              {result.lines.map((l, i) => (
                <tr key={i} className="border-t border-gray-100">
                  <td className="px-2 py-1">{l.company}</td><td className="px-2 py-1 font-mono">{l.account}</td>
                  <td className="px-2 py-1">{l.cost_center}</td><td className="px-2 py-1">{l.intercompany}</td>
                  <td className="px-2 py-1 text-right font-mono">{l.debit.toLocaleString()}</td>
                  <td className="px-2 py-1 text-right font-mono">{l.credit.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

// ---------------------------------------------------------------- Small helpers --
const Field = ({ label, children }) => (
  <div><div className="text-[10px] tracking-[0.18em] uppercase font-bold text-gray-500 mb-1">{label}</div>{children}</div>
);
const List = ({ title, items, render }) => (
  <div className="border border-gray-200 bg-white">
    <div className="bg-gray-50 px-4 py-2 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 border-b border-gray-200">{title} ({items.length})</div>
    <div className="divide-y divide-gray-100">
      {items.length === 0 ? <div className="p-4 text-sm text-gray-500">None yet.</div> :
        items.map((it) => <div key={it.id} className="px-4 py-2 hover:bg-gray-50">{render(it)}</div>)}
    </div>
  </div>
);
