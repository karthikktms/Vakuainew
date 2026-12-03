/** Consolidation — Account Mapping, GL Balances, Balance Sheet, Income Statement,
 * Notes to Accounts and the complete financial-statements download. */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Plus, Trash, DownloadSimple } from "@phosphor-icons/react";
import { Field, Input, Select, Card, Btn, ConsPovBar, fmtNum } from "./common";
import NoteDataform from "./NoteDataform";

export default function StatementsSection({ sub }) {
  const view = ["mapping", "balances", "balance-sheet", "income-statement", "notes", "download"].includes(sub) ? sub : "mapping";
  return (
    <div className="space-y-6">
      {view === "mapping" && <AccountMappingTab />}
      {view === "balances" && <GlBalancesTab />}
      {view === "balance-sheet" && <StatementTab kind="balance-sheet" title="Balance Sheet" />}
      {view === "income-statement" && <StatementTab kind="income-statement" title="Income Statement" />}
      {view === "notes" && <NotesTab />}
      {view === "download" && <DownloadTab />}
    </div>
  );
}

function usePovBasics() {
  const [entities, setEntities] = useState([]);
  const [pov, setPov] = useState({ entity: "", year: "", period: "" });
  useEffect(() => {
    api.get("/consolidation/dimensions/entity").then((r) => { setEntities(r.data); if (r.data[0]) setPov((p) => ({ ...p, entity: r.data[0].code })); });
  }, []);
  return { entities, pov, setPov };
}

const AccountMappingTab = () => {
  const { entities, pov, setPov } = usePovBasics();
  const [rows, setRows] = useState([]);
  const [lineItems, setLineItems] = useState([]);
  const empty = { account_code: "", account_name: "", fs_line_item: "", sub_category: "" };
  const [draft, setDraft] = useState(empty);
  const load = () => { if (pov.entity && pov.year && pov.period) api.get("/consolidation/account-mapping", { params: pov }).then((r) => setRows(r.data)); };
  useEffect(() => { api.get("/consolidation/fs-line-items").then((r) => setLineItems(r.data)); }, []);
  useEffect(() => { load(); }, [pov]); // eslint-disable-line

  const save = async () => {
    try {
      await api.post("/consolidation/account-mapping", { ...pov, ...draft, fs_line_item: +draft.fs_line_item });
      toast.success("Mapping saved");
      setDraft(empty);
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
  };
  const del = async (id) => { await api.delete(`/consolidation/account-mapping/${id}`); load(); };

  return (
    <div className="space-y-5" data-testid="cons-mapping-section">
      <ConsPovBar entities={entities} pov={pov} setPov={setPov} testid="cons-mapping-pov" />
      <Card title="Add Account Mapping" testid="cons-mapping-editor">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Field label="Account Code *"><Input data-testid="cons-mapping-code" value={draft.account_code} onChange={(e) => setDraft({ ...draft, account_code: e.target.value })} /></Field>
          <Field label="Account Name"><Input data-testid="cons-mapping-name" value={draft.account_name} onChange={(e) => setDraft({ ...draft, account_name: e.target.value })} /></Field>
          <Field label="FS Line Item *">
            <Select data-testid="cons-mapping-line-item" value={draft.fs_line_item} onChange={(e) => setDraft({ ...draft, fs_line_item: e.target.value })}>
              <option value="">— select —</option>
              {lineItems.map((l) => <option key={l.code} value={l.code}>{l.code}. {l.label}</option>)}
            </Select>
          </Field>
          <Field label="Sub Category"><Input data-testid="cons-mapping-subcat" value={draft.sub_category} onChange={(e) => setDraft({ ...draft, sub_category: e.target.value })} /></Field>
        </div>
        <div className="mt-3 flex justify-end">
          <Btn onClick={save} data-testid="cons-mapping-save" disabled={!pov.entity || !pov.year || !pov.period || !draft.account_code || !draft.fs_line_item}>
            <Plus size={12} className="inline mr-1" />Save mapping
          </Btn>
        </div>
      </Card>
      <Card title={`Mappings (${rows.length})`} testid="cons-mapping-list">
        {rows.length === 0 ? <p className="text-sm text-slate-400">No mappings for this POV yet.</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
              <th className="py-2 pr-3">Account</th><th className="py-2 pr-3">Name</th><th className="py-2 pr-3">FS Line Item</th><th className="py-2 w-8" /></tr></thead>
            <tbody>{rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100" data-testid={`cons-mapping-row-${r.account_code}`}>
                <td className="py-2 pr-3 font-mono">{r.account_code}</td><td className="py-2 pr-3">{r.account_name}</td>
                <td className="py-2 pr-3">{r.fs_line_item}. {r.fs_line_item_label}</td>
                <td className="py-2"><button onClick={() => del(r.id)} data-testid={`cons-mapping-delete-${r.account_code}`} className="text-slate-400 hover:text-red-600"><Trash size={14} /></button></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
};

const GlBalancesTab = () => {
  const { entities, pov, setPov } = usePovBasics();
  const [mappings, setMappings] = useState([]);
  const [balances, setBalances] = useState({});
  const [intercompanies, setIntercompanies] = useState([]);
  useEffect(() => { api.get("/consolidation/dimensions/intercompany").then((r) => setIntercompanies(r.data)); }, []);
  const load = () => {
    if (!(pov.entity && pov.year && pov.period)) return;
    Promise.all([api.get("/consolidation/account-mapping", { params: pov }), api.get("/consolidation/gl-balances", { params: pov })])
      .then(([m, b]) => {
        setMappings(m.data);
        const map = {};
        b.data.forEach((x) => { map[x.account_code] = x; });
        setBalances(map);
      });
  };
  useEffect(() => { load(); }, [pov]); // eslint-disable-line
  const setBal = (account_code, field, v) => setBalances((b) => ({ ...b, [account_code]: { ...(b[account_code] || { account_code }), [field]: v } }));
  const save = async (account_code) => {
    const b = balances[account_code] || {};
    try {
      await api.post("/consolidation/gl-balances", { ...pov, account_code, balance: +b.balance || 0, intercompany: b.intercompany || "" });
      toast.success(`Saved ${account_code}`);
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
  };
  return (
    <div className="space-y-5" data-testid="cons-balances-section">
      <ConsPovBar entities={entities} pov={pov} setPov={setPov} testid="cons-balances-pov" />
      <Card title="Manual GL Balance Entry" testid="cons-balances-card"
        subtitle="Monthly balance per mapped account. Falls back to manual entry until this entity's Oracle Profile is connected and verified — then it switches to a live Fusion pull automatically.">
        {mappings.length === 0 ? <p className="text-sm text-slate-400">Map accounts for this Entity/Year/Period first.</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
              <th className="py-2 pr-3">Account</th><th className="py-2 pr-3">FS Line Item</th><th className="py-2 pr-3">Balance</th>
              <th className="py-2 pr-3">Intercompany (if any)</th><th className="py-2 w-16" /></tr></thead>
            <tbody>{mappings.map((m) => (
              <tr key={m.account_code} className="border-b border-slate-100" data-testid={`cons-balance-row-${m.account_code}`}>
                <td className="py-2 pr-3 font-mono">{m.account_code}<div className="text-[11px] text-slate-400">{m.account_name}</div></td>
                <td className="py-2 pr-3 text-slate-500 text-[12px]">{m.fs_line_item_label}</td>
                <td className="py-2 pr-3"><Input type="number" data-testid={`cons-balance-input-${m.account_code}`} value={balances[m.account_code]?.balance ?? ""} onChange={(e) => setBal(m.account_code, "balance", e.target.value)} className="w-32" /></td>
                <td className="py-2 pr-3">
                  <Select data-testid={`cons-balance-ic-${m.account_code}`} value={balances[m.account_code]?.intercompany || ""} onChange={(e) => setBal(m.account_code, "intercompany", e.target.value)} className="w-40">
                    <option value="">—</option>{intercompanies.map((ic) => <option key={ic.code} value={ic.code}>{ic.code}</option>)}
                  </Select>
                </td>
                <td className="py-2"><button onClick={() => save(m.account_code)} data-testid={`cons-balance-save-${m.account_code}`} className="text-[11px] font-bold uppercase text-[#0B1E3F] hover:text-[#C8A24B]">Save</button></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Card>
    </div>
  );
};

const StatementTab = ({ kind, title }) => {
  const { entities, pov, setPov } = usePovBasics();
  const [comparativeYear, setComparativeYear] = useState("");
  const [data, setData] = useState(null);
  const run = () => {
    if (!(pov.entity && pov.year && pov.period)) return;
    api.post(`/consolidation/${kind === "balance-sheet" ? "balance-sheet" : "income-statement"}`, { ...pov, comparative_year: comparativeYear }).then((r) => setData(r.data));
  };
  useEffect(run, [pov, comparativeYear]); // eslint-disable-line
  return (
    <div className="space-y-5" data-testid={`cons-${kind}-section`}>
      <div className="flex flex-wrap gap-3 items-center">
        <ConsPovBar entities={entities} pov={pov} setPov={setPov} testid={`cons-${kind}-pov`} />
        <Input placeholder="Comparative year (optional)" value={comparativeYear} data-testid={`cons-${kind}-comparative`}
          onChange={(e) => setComparativeYear(e.target.value)} className="w-56" />
      </div>
      {data && (
        <Card title={title} testid={`cons-${kind}-card`}>
          {data.sections.map((sec) => (
            <div key={sec.key} className="mb-4">
              <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1.5">{sec.label}</div>
              <table className="w-full text-sm">
                <tbody>
                  {sec.rows.map((r) => (
                    <tr key={r.code} className="border-b border-slate-50" data-testid={`cons-${kind}-row-${r.code}`}>
                      <td className="py-1 pr-3">{r.label}</td>
                      <td className="py-1 pr-3 text-right font-mono">{fmtNum(r.amount)}</td>
                      {r.comparative !== null && <td className="py-1 text-right font-mono text-slate-400">{fmtNum(r.comparative)}</td>}
                    </tr>
                  ))}
                  <tr className="font-semibold"><td className="py-1.5">Section Total</td><td className="py-1.5 text-right font-mono">{fmtNum(sec.total)}</td><td /></tr>
                </tbody>
              </table>
            </div>
          ))}
          {kind === "balance-sheet" && (
            <div className="mt-2 rounded-sm border border-slate-200 p-3 text-[13px] space-y-1" data-testid="cons-bs-footer">
              <div className="flex justify-between"><span>Total Assets</span><b>{fmtNum(data.total_assets)}</b></div>
              <div className="flex justify-between"><span>Total Equity + Liabilities</span><b>{fmtNum(data.total_equity_and_liabilities)}</b></div>
              <div className={`flex justify-between font-bold ${Math.abs(data.difference) < 0.01 ? "text-green-700" : "text-red-600"}`} data-testid="cons-bs-difference">
                <span>Difference</span><span>{fmtNum(data.difference)} {Math.abs(data.difference) < 0.01 ? "(Balanced)" : ""}</span>
              </div>
            </div>
          )}
          {kind === "income-statement" && (
            <div className="mt-2 rounded-sm border border-slate-200 p-3 text-[13px] space-y-1" data-testid="cons-is-footer">
              <div className="flex justify-between"><span>Gross Profit</span><b>{fmtNum(data.gross_profit)}</b></div>
              <div className="flex justify-between"><span>Profit Before Tax</span><b>{fmtNum(data.profit_before_tax)}</b></div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
};

const NotesTab = () => {
  const { entities, pov, setPov } = usePovBasics();
  const [scenarios, setScenarios] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [code, setCode] = useState("");
  useEffect(() => {
    api.get("/consolidation/dataform-templates").then((r) => { setTemplates(r.data); if (r.data[0]) setCode(r.data[0].code); });
    api.get("/consolidation/dimensions/scenario").then((r) => { setScenarios(r.data); if (r.data[0]) setPov((p) => ({ ...p, scenario: r.data[0].code })); });
  }, []); // eslint-disable-line
  return (
    <div className="space-y-5" data-testid="cons-notes-section">
      <ConsPovBar entities={entities} scenarios={scenarios} pov={pov} setPov={setPov} testid="cons-notes-pov" />
      <div className="flex gap-4">
        <div className="w-56 shrink-0 space-y-1 max-h-[70vh] overflow-y-auto" data-testid="cons-notes-list">
          {templates.map((t) => (
            <button key={t.code} onClick={() => setCode(t.code)} data-testid={`cons-notes-chip-${t.code}`}
              className={`block w-full text-left px-2.5 py-1.5 text-[11px] rounded border ${code === t.code ? "border-[#0B1E3F] bg-[#0B1E3F]/5 text-[#0B1E3F] font-semibold" : "border-transparent text-slate-600 hover:bg-slate-50"}`}>
              Note {t.note_no} — {t.title}
            </button>
          ))}
        </div>
        <div className="flex-1 min-w-0"><Card testid="cons-notes-viewer"><NoteDataform code={code} pov={pov} /></Card></div>
      </div>
    </div>
  );
};

const DownloadTab = () => {
  const { entities, pov, setPov } = usePovBasics();
  const [busy, setBusy] = useState(false);
  const download = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/consolidation/download", pov);
      if (data.excel_base64) {
        const bin = atob(data.excel_base64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        const blob = new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url; a.download = `Financial_Statements_${pov.entity}_${pov.year}_${pov.period}.xlsx`;
        document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
        toast.success("Downloaded");
      } else { toast.success(`Fetched — ${data.notes?.length || 0} notes`); }
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not download"); }
    finally { setBusy(false); }
  };
  return (
    <Card title="Download Complete Financial Statements" testid="cons-download-card"
      subtitle="Exports the Balance Sheet and Income Statement for the selected POV to Excel.">
      <ConsPovBar entities={entities} pov={pov} setPov={setPov} testid="cons-download-pov" />
      <div className="mt-4">
        <Btn onClick={download} disabled={busy || !pov.entity || !pov.year || !pov.period} data-testid="cons-download-btn">
          <DownloadSimple size={12} className="inline mr-1" />{busy ? "Preparing…" : "Download Excel"}
        </Btn>
      </div>
    </Card>
  );
};
