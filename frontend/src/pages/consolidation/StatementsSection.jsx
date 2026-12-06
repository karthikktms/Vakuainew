/** Consolidation — Account Mapping, GL Balances, Balance Sheet, Income Statement,
 * Notes to Accounts and the complete financial-statements download. */
import React, { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Plus, Trash, DownloadSimple, UploadSimple, FileArrowDown } from "@phosphor-icons/react";
import { Field, Input, Select, Card, Btn, ConsPovBar, fmtNum, usePeriodOptions, useYearOptions } from "./common";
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
  const [entities, setEntities] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [entity, setEntity] = useState("");
  const [rows, setRows] = useState([]);
  const [hierarchy, setHierarchy] = useState([]);
  const [itemLabels, setItemLabels] = useState({});
  const empty = { account_code: "", account_name: "", fs_line_item: "", sub_category: "" };
  const [draft, setDraft] = useState(empty);
  const load = (e) => { if (e) api.get("/consolidation/account-mapping", { params: { entity: e } }).then((r) => setRows(r.data)); };
  useEffect(() => {
    api.get("/consolidation/dimensions/entity").then((r) => { setEntities(r.data); if (r.data[0]) setEntity(r.data[0].code); });
    api.get("/consolidation/dimensions/account").then((r) => setAccounts(r.data));
    api.get("/consolidation/fs-line-items").then((r) => {
      setHierarchy(r.data.hierarchy);
      setItemLabels(Object.fromEntries(r.data.items.map((it) => [it.code, it.label])));
    });
  }, []);
  useEffect(() => { load(entity); }, [entity]); // eslint-disable-line

  const pickAccount = (code) => {
    const acct = accounts.find((a) => a.code === code);
    setDraft({ ...draft, account_code: code, account_name: acct?.name || "" });
  };
  const save = async () => {
    try {
      await api.post("/consolidation/account-mapping", { entity, ...draft, fs_line_item: +draft.fs_line_item });
      toast.success("Mapping saved");
      setDraft(empty);
      load(entity);
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
  };
  const del = async (id) => { await api.delete(`/consolidation/account-mapping/${id}`); load(entity); };

  return (
    <div className="space-y-5" data-testid="cons-mapping-section">
      <div className="bg-white border border-slate-200 rounded-sm shadow-sm px-4 py-2.5 flex items-center" data-testid="cons-mapping-pov">
        <span className="text-[10px] uppercase font-bold tracking-[0.2em] text-slate-400 mr-4">POV</span>
        <Select data-testid="cons-mapping-entity" value={entity} onChange={(e) => setEntity(e.target.value)} className="w-56">
          {entities.map((e) => <option key={e.code} value={e.code}>{e.code} — {e.name}</option>)}
        </Select>
      </div>
      <Card title="Add Account Mapping" testid="cons-mapping-editor">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <Field label="Account Code *">
            <Select data-testid="cons-mapping-code" value={draft.account_code} onChange={(e) => pickAccount(e.target.value)}>
              <option value="">— select —</option>
              {accounts.map((a) => <option key={a.code} value={a.code}>{a.code} — {a.name}</option>)}
            </Select>
          </Field>
          <Field label="Account Name"><Input data-testid="cons-mapping-name" value={draft.account_name} disabled className="bg-slate-50 text-slate-500" /></Field>
          <Field label="FS Line Item *">
            <Select data-testid="cons-mapping-line-item" value={draft.fs_line_item} onChange={(e) => setDraft({ ...draft, fs_line_item: e.target.value })}>
              <option value="">— select —</option>
              {hierarchy.map((sec) => (
                <optgroup key={sec.section} label={sec.section}>
                  {sec.subgroups.map((sg) => sg.items.map((code) => (
                    <option key={code} value={code}>{sg.label} — {itemLabels[code] || code}</option>
                  )))}
                </optgroup>
              ))}
            </Select>
          </Field>
          <Field label="Sub Category"><Input data-testid="cons-mapping-subcat" value={draft.sub_category} onChange={(e) => setDraft({ ...draft, sub_category: e.target.value })} /></Field>
        </div>
        <div className="mt-3 flex justify-end">
          <Btn onClick={save} data-testid="cons-mapping-save" disabled={!entity || !draft.account_code || !draft.fs_line_item}>
            <Plus size={12} className="inline mr-1" />Save mapping
          </Btn>
        </div>
      </Card>
      <Card title={`Mappings (${rows.length})`} testid="cons-mapping-list">
        {rows.length === 0 ? <p className="text-sm text-slate-400">No mappings for this entity yet.</p> : (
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
  const { periods } = usePeriodOptions();
  const years = useYearOptions();
  const [mappings, setMappings] = useState([]);
  const [balances, setBalances] = useState({});
  const [intercompanies, setIntercompanies] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const fileRef = useRef(null);
  useEffect(() => { api.get("/consolidation/dimensions/intercompany").then((r) => setIntercompanies(r.data)); }, []);
  const load = () => {
    if (!(pov.entity && pov.year && pov.period)) return;
    Promise.all([api.get("/consolidation/account-mapping", { params: { entity: pov.entity } }), api.get("/consolidation/gl-balances", { params: pov })])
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

  const downloadTemplate = async () => {
    try {
      const { data } = await api.get("/consolidation/gl-balances/template", { params: { entity: pov.entity } });
      const bin = atob(data.excel_base64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const blob = new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = data.filename;
      document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    } catch (e) { toast.error("Could not fetch template"); }
  };

  const bulkUpload = async (file) => {
    if (!file || !(pov.entity && pov.year && pov.period)) return;
    setUploading(true);
    setUploadResult(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const { data } = await api.post(
        `/consolidation/gl-balances/bulk-upload?entity=${encodeURIComponent(pov.entity)}&year=${encodeURIComponent(pov.year)}&period=${encodeURIComponent(pov.period)}`,
        fd, { headers: { "Content-Type": "multipart/form-data" } });
      setUploadResult(data);
      toast.success(`Uploaded — ${data.rows_saved} row(s) saved${data.rows_skipped ? `, ${data.rows_skipped} skipped` : ""}`);
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Bulk upload failed"); }
    finally { setUploading(false); if (fileRef.current) fileRef.current.value = ""; }
  };

  return (
    <div className="space-y-5" data-testid="cons-balances-section">
      <ConsPovBar entities={entities} pov={pov} setPov={setPov} periods={periods} years={years} testid="cons-balances-pov" />

      <Card title="Bulk Load Trial Balance" testid="cons-balances-bulk-card"
        subtitle="Upload the complete Trial Balance (Account Code, Balance, optional Intercompany tag) for this Entity/Year/Period in one go — needed to validate Notes to Accounts and Intercompany Eliminations against the full TB.">
        <div className="flex flex-wrap items-center gap-3">
          <Btn onClick={downloadTemplate} data-testid="cons-balances-template-btn" disabled={!pov.entity}>
            <FileArrowDown size={12} className="inline mr-1" />Download template
          </Btn>
          <label className={`inline-flex items-center gap-1.5 border border-[#C8A24B] text-[#0B1E3F] px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded cursor-pointer hover:bg-[#C8A24B]/10 ${!(pov.entity && pov.year && pov.period) ? "opacity-50 pointer-events-none" : ""}`}>
            <UploadSimple size={13} />{uploading ? "Uploading…" : "Bulk upload Excel/CSV"}
            <input ref={fileRef} type="file" accept=".xlsx,.xls,.csv" data-testid="cons-balances-bulk-upload" className="hidden"
              onChange={(e) => bulkUpload(e.target.files?.[0])} />
          </label>
          {!(pov.entity && pov.year && pov.period) && <span className="text-[11px] text-slate-400">Select Entity, Year and Period above first.</span>}
        </div>
        {uploadResult && (
          <div className="mt-3 text-[12px]" data-testid="cons-balances-upload-result">
            <p>Saved <b>{uploadResult.rows_saved}</b> row(s){uploadResult.rows_skipped ? `, skipped ${uploadResult.rows_skipped}` : ""}.</p>
            {uploadResult.warning && <p className="text-amber-700 mt-1" data-testid="cons-balances-upload-warning">{uploadResult.warning} ({uploadResult.unmapped_accounts.join(", ")})</p>}
          </div>
        )}
      </Card>

      <Card title="Manual GL Balance Entry" testid="cons-balances-card"
        subtitle="Monthly balance per mapped account. Falls back to manual entry until this entity's Oracle Profile is connected and verified — then it switches to a live Fusion pull automatically.">
        {mappings.length === 0 ? <p className="text-sm text-slate-400">Map accounts for this Entity first.</p> : (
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
  const { periods } = usePeriodOptions();
  const years = useYearOptions();
  const [comparativeYear, setComparativeYear] = useState("");
  const [data, setData] = useState(null);
  const run = () => {
    if (!(pov.entity && pov.year && pov.period)) return;
    api.post(`/consolidation/${kind}`, { ...pov, comparative_year: comparativeYear }).then((r) => setData(r.data));
  };
  useEffect(run, [pov, comparativeYear]); // eslint-disable-line
  return (
    <div className="space-y-5" data-testid={`cons-${kind}-section`}>
      <div className="flex flex-wrap gap-3 items-center">
        <ConsPovBar entities={entities} pov={pov} setPov={setPov} periods={periods} years={years} testid={`cons-${kind}-pov`} />
        <Select value={comparativeYear} data-testid={`cons-${kind}-comparative`} onChange={(e) => setComparativeYear(e.target.value)} className="w-56">
          <option value="">— no comparative year —</option>{years.filter((y) => y !== pov.year).map((y) => <option key={y}>{y}</option>)}
        </Select>
      </div>
      {data && (
        <Card title={`${title} — ${data.heading}`} testid={`cons-${kind}-card`}>
          {kind === "balance-sheet" ? data.sections.map((sec) => (
            <div key={sec.section} className="mb-4">
              <div className="text-[12px] font-bold uppercase tracking-wider text-[#0B1E3F] mb-1.5">{sec.section}</div>
              {sec.subgroups.length === 0 ? <p className="text-[12px] text-slate-300 pl-2">No data</p> : sec.subgroups.map((sg) => (
                <div key={sg.label} className="mb-2">
                  <div className="text-[11px] font-semibold text-slate-500 mb-1 pl-1">{sg.label}</div>
                  <table className="w-full text-sm">
                    <tbody>
                      {sg.rows.map((r) => (
                        <tr key={r.code} className="border-b border-slate-50" data-testid={`cons-${kind}-row-${r.code}`}>
                          <td className="py-1 pl-3 pr-3">{r.label}</td>
                          <td className="py-1 pr-3 text-right font-mono w-32">{fmtNum(r.amount)}</td>
                          {comparativeYear && <td className="py-1 text-right font-mono text-slate-400 w-32">{fmtNum(r.comparative)}</td>}
                        </tr>
                      ))}
                      <tr className="font-semibold"><td className="py-1 pl-3">Sub-total</td><td className="py-1 pr-3 text-right font-mono">{fmtNum(sg.subtotal)}</td><td /></tr>
                    </tbody>
                  </table>
                </div>
              ))}
              <div className="flex justify-between text-[13px] font-bold border-t border-slate-200 pt-1 pr-3"><span>Total {sec.section}</span><span>{fmtNum(sec.total)}</span></div>
            </div>
          )) : (
            <table className="w-full text-sm">
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.key} className={`border-b border-slate-50 ${r.is_subtotal ? "font-bold" : ""}`} data-testid={`cons-${kind}-row-${r.key}`}>
                    <td className="py-1.5 pr-3">{r.label}</td>
                    <td className="py-1.5 pr-3 text-right font-mono">{fmtNum(r.amount)}</td>
                    {comparativeYear && <td className="py-1.5 text-right font-mono text-slate-400">{fmtNum(r.comparative)}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {kind === "balance-sheet" && (
            <div className="mt-2 rounded-sm border border-slate-200 p-3 text-[13px] space-y-1" data-testid="cons-bs-footer">
              <div className="flex justify-between"><span>Total Assets</span><b>{fmtNum(data.total_assets)}</b></div>
              <div className="flex justify-between"><span>Equity attributable to Owners</span><b>{fmtNum(data.owners_equity)}</b></div>
              <div className="flex justify-between"><span>Non-controlling Interests</span><b>{fmtNum(data.nci_total)}</b></div>
              <div className="flex justify-between"><span>Total Liabilities</span><b>{fmtNum(data.total_liabilities)}</b></div>
              <div className="flex justify-between"><span>Total Equity + Liabilities</span><b>{fmtNum(data.total_equity_and_liabilities)}</b></div>
              <div className={`flex justify-between font-bold ${Math.abs(data.difference) < 0.01 ? "text-green-700" : "text-red-600"}`} data-testid="cons-bs-difference">
                <span>Difference</span><span>{fmtNum(data.difference)} {Math.abs(data.difference) < 0.01 ? "(Balanced)" : ""}</span>
              </div>
            </div>
          )}
          {kind === "income-statement" && (
            <div className="mt-2 rounded-sm border border-slate-200 p-3 text-[13px] space-y-1" data-testid="cons-is-footer">
              <div className="flex justify-between"><span>Profit for the year attributable to Owners of the Company</span><b>{fmtNum(data.owners_profit)}</b></div>
              <div className="flex justify-between"><span>Profit for the year attributable to Non-controlling Interests</span><b>{fmtNum(data.nci_profit)}</b></div>
              <div className="flex justify-between"><span>Total Comprehensive Income attributable to Owners of the Company</span><b>{fmtNum(data.owners_tci)}</b></div>
              <div className="flex justify-between"><span>Total Comprehensive Income attributable to Non-controlling Interests</span><b>{fmtNum(data.nci_tci)}</b></div>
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
