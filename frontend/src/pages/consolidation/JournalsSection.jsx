/** Consolidation — Journal Management: create, review and action journals. */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Plus, Trash, ClockCounterClockwise, X, Paperclip } from "@phosphor-icons/react";
import { Field, Input, Select, Card, Btn, usePeriodOptions, useYearOptions, uploadAttachment } from "./common";

const STATUS_STYLE = {
  saved: "bg-slate-100 text-slate-600", submitted: "bg-amber-100 text-amber-800",
  approved: "bg-blue-100 text-blue-700", posted: "bg-green-100 text-green-800",
  rejected: "bg-red-100 text-red-700", unposted: "bg-slate-200 text-slate-700",
};
const ACTION_LABEL = { submit: "Submit", approve: "Approve", reject: "Reject", post: "Post",
  unpost: "Unpost", delete: "Delete", edit: "Edit", history: "History", print: "Print" };
const EMPTY_LINE = { entity: "", account: "", currency: "", debit_amount: "", credit_amount: "", description: "" };
const EMPTY_JV = { journal_name: "", journal_type: "Regular", reversal_period: "", description: "",
  supporting_document: null, scenario: "", year: "", period: "", lines: [{ ...EMPTY_LINE }] };

function jvAllowed(status) {
  const map = {
    saved: ["submit", "delete", "history", "print"],
    submitted: ["approve", "reject", "history", "print"], approved: ["post", "reject", "history", "print"],
    posted: ["unpost", "history", "print"], rejected: ["edit", "submit", "delete", "history", "print"],
    unposted: ["edit", "submit", "delete", "history", "print"],
  };
  return map[status] || ["print"];
}

export default function JournalsSection() {
  const [rows, setRows] = useState([]);
  const [entities, setEntities] = useState([]);
  const [scenarios, setScenarios] = useState([]);
  const [accounts, setAccounts] = useState([]);
  const [currencies, setCurrencies] = useState([]);
  const [draft, setDraft] = useState(null);
  const [historyFor, setHistoryFor] = useState(null);
  const [uploading, setUploading] = useState(false);
  const { periods, reversalPeriods } = usePeriodOptions();
  const years = useYearOptions();

  const load = () => api.get("/consolidation/journals").then((r) => setRows(r.data));
  useEffect(() => {
    load();
    api.get("/consolidation/dimensions/entity").then((r) => setEntities(r.data));
    api.get("/consolidation/dimensions/scenario").then((r) => setScenarios(r.data));
    api.get("/consolidation/dimensions/account").then((r) => setAccounts(r.data));
    api.get("/consolidation/dimensions/currency").then((r) => setCurrencies(r.data));
  }, []);

  const openNew = () => setDraft({ ...EMPTY_JV, lines: [{ ...EMPTY_LINE }] });
  const openEdit = (jv) => setDraft({ ...jv });

  const setLine = (i, k, v) => setDraft((d) => {
    const lines = [...d.lines];
    lines[i] = { ...lines[i], [k]: v };
    return { ...d, lines };
  });
  const addLine = () => setDraft((d) => ({ ...d, lines: [...d.lines, { ...EMPTY_LINE }] }));
  const removeLine = (i) => setDraft((d) => ({ ...d, lines: d.lines.filter((_, idx) => idx !== i) }));

  const attachFile = async (file) => {
    if (!file) return;
    setUploading(true);
    try {
      const att = await uploadAttachment(file);
      setDraft((d) => ({ ...d, supporting_document: att }));
      toast.success("Supporting document attached");
    } catch { toast.error("Upload failed"); }
    setUploading(false);
  };

  const docUrl = (d) => (typeof d === "string" ? d : d?.url || "");
  const docName = (d) => (typeof d === "string" ? (d.split("/").pop() || d) : d?.name);

  const save = async () => {
    try {
      const lines = draft.lines.map((l) => ({ ...l, debit_amount: +l.debit_amount || 0, credit_amount: +l.credit_amount || 0 }));
      const { data } = await api.post("/consolidation/journals", {
        ...draft, lines, supporting_document: docUrl(draft.supporting_document),
      });
      toast.success("Journal saved");
      setDraft(null);
      load();
      return data;
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save journal"); }
  };

  const doAction = async (jid, action, comment = "") => {
    try {
      await api.post(`/consolidation/journals/${jid}/action`, { action, comment });
      toast.success(`${ACTION_LABEL[action]} complete`);
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Action failed"); }
  };

  const totalDr = draft ? draft.lines.reduce((s, l) => s + (+l.debit_amount || 0), 0) : 0;
  const totalCr = draft ? draft.lines.reduce((s, l) => s + (+l.credit_amount || 0), 0) : 0;
  const mandatoryOk = draft && draft.journal_name && draft.scenario && draft.year && draft.period &&
    (draft.journal_type !== "Auto Reversing" || draft.reversal_period);

  return (
    <div className="space-y-5" data-testid="cons-journals-section">
      {!draft ? (
        <>
          <div className="flex justify-end">
            <Btn onClick={openNew} data-testid="cons-jv-new-btn"><Plus size={12} className="inline mr-1" />New Journal</Btn>
          </div>
          <Card title={`Journals (${rows.length})`} testid="cons-jv-list">
            {rows.length === 0 ? <p className="text-sm text-slate-400">No journals yet.</p> : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
                    <th className="py-2 pr-3">Journal ID</th><th className="py-2 pr-3">Journal Name</th><th className="py-2 pr-3">Type</th>
                    <th className="py-2 pr-3">Scenario/Year/Period</th><th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Lines</th><th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((jv) => (
                    <tr key={jv.id} className="border-b border-slate-100" data-testid={`cons-jv-row-${jv.id}`}>
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-500">{jv.journal_code}</td>
                      <td className="py-2 pr-3 font-medium cursor-pointer hover:text-[#0B1E3F]" onClick={() => openEdit(jv)}>{jv.journal_name}</td>
                      <td className="py-2 pr-3 text-slate-500">{jv.journal_type}</td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-500">{jv.scenario}/{jv.year}/{jv.period}</td>
                      <td className="py-2 pr-3"><span className={`px-2 py-0.5 rounded-sm font-bold uppercase tracking-wider text-[10px] ${STATUS_STYLE[jv.status]}`}>{jv.status}</span></td>
                      <td className="py-2 pr-3">{jv.lines?.length || 0}</td>
                      <td className="py-2">
                        <div className="flex flex-wrap gap-1.5">
                          {Object.entries(ACTION_LABEL).filter(([k]) => jvAllowed(jv.status).includes(k)).map(([k, l]) => (
                            <button key={k} data-testid={`cons-jv-action-${k}-${jv.id}`}
                              onClick={() => k === "history" ? setHistoryFor(jv) : k === "print" ? window.print() : doAction(jv.id, k)}
                              className="text-[10px] font-bold uppercase border border-slate-300 rounded px-1.5 py-0.5 text-slate-600 hover:border-[#0B1E3F] hover:text-[#0B1E3F]">
                              {l}
                            </button>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </>
      ) : (
        <Card title={draft.id ? `Edit Journal — ${draft.journal_code || ""} ${draft.journal_name}` : "New Journal"} testid="cons-jv-editor"
          actions={<button onClick={() => setDraft(null)} data-testid="cons-jv-close" className="text-slate-400 hover:text-slate-700"><X size={16} /></button>}>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Field label="Journal Name *"><Input data-testid="cons-jv-name" value={draft.journal_name} onChange={(e) => setDraft({ ...draft, journal_name: e.target.value })} /></Field>
            <Field label="Journal Type">
              <Select data-testid="cons-jv-type" value={draft.journal_type} onChange={(e) => setDraft({ ...draft, journal_type: e.target.value })}>
                <option>Regular</option><option>Auto Reversing</option>
              </Select>
            </Field>
            {draft.journal_type === "Auto Reversing" && (
              <Field label="Reversal Period *">
                <Select data-testid="cons-jv-reversal-period" value={draft.reversal_period} onChange={(e) => setDraft({ ...draft, reversal_period: e.target.value })}>
                  <option value="">—</option>{reversalPeriods.map((p) => <option key={p}>{p}</option>)}
                </Select>
              </Field>
            )}
            <Field label="Scenario *">
              <Select data-testid="cons-jv-scenario" value={draft.scenario} onChange={(e) => setDraft({ ...draft, scenario: e.target.value })}>
                <option value="">—</option>{scenarios.map((s) => <option key={s.code} value={s.code}>{s.code}</option>)}
              </Select>
            </Field>
            <Field label="Year *">
              <Select data-testid="cons-jv-year" value={draft.year} onChange={(e) => setDraft({ ...draft, year: e.target.value })}>
                <option value="">—</option>{years.map((y) => <option key={y}>{y}</option>)}
              </Select>
            </Field>
            <Field label="Period *">
              <Select data-testid="cons-jv-period" value={draft.period} onChange={(e) => setDraft({ ...draft, period: e.target.value })}>
                <option value="">—</option>{periods.map((p) => <option key={p}>{p}</option>)}
              </Select>
            </Field>
            <Field label="Description"><Input data-testid="cons-jv-description" value={draft.description} onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></Field>
            <Field label="Supporting Document">
              <label className="flex items-center gap-1.5 text-[12px] text-[#0B1E3F] border border-slate-300 rounded px-2 py-1.5 cursor-pointer hover:border-[#0B1E3F] w-fit">
                <Paperclip size={13} />
                {uploading ? "Uploading…" : docName(draft.supporting_document) || "Attach file"}
                <input type="file" data-testid="cons-jv-attach" className="hidden" onChange={(e) => attachFile(e.target.files?.[0])} />
              </label>
              {docUrl(draft.supporting_document) && (
                <a href={docUrl(draft.supporting_document)} target="_blank" rel="noreferrer" data-testid="cons-jv-attach-view"
                  className="block mt-1 text-[11px] text-[#0B1E3F] underline">View attachment</a>
              )}
            </Field>
          </div>
          {!mandatoryOk && (
            <p className="mt-2 text-[11px] text-amber-700" data-testid="cons-jv-mandatory-hint">
              Journal Name, Scenario, Year and Period are mandatory before this journal can be saved.
            </p>
          )}

          <div className="mt-4">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
                  <th className="py-2 pr-2">Entity</th><th className="py-2 pr-2">Account</th><th className="py-2 pr-2">Currency</th>
                  <th className="py-2 pr-2">Debit</th><th className="py-2 pr-2">Credit</th>
                  <th className="py-2 pr-2">Description</th><th className="py-2 w-8" />
                </tr>
              </thead>
              <tbody>
                {draft.lines.map((l, i) => (
                  <tr key={i} data-testid={`cons-jv-line-${i}`}>
                    <td className="py-1 pr-2">
                      <Select data-testid={`cons-jv-line-entity-${i}`} value={l.entity} onChange={(e) => setLine(i, "entity", e.target.value)}>
                        <option value="">—</option>{entities.map((e) => <option key={e.code} value={e.code}>{e.code}</option>)}
                      </Select>
                    </td>
                    <td className="py-1 pr-2">
                      <Select data-testid={`cons-jv-line-account-${i}`} value={l.account} onChange={(e) => setLine(i, "account", e.target.value)}>
                        <option value="">—</option>{accounts.map((a) => <option key={a.code} value={a.code}>{a.code} — {a.name}</option>)}
                      </Select>
                    </td>
                    <td className="py-1 pr-2">
                      <Select data-testid={`cons-jv-line-currency-${i}`} value={l.currency} onChange={(e) => setLine(i, "currency", e.target.value)}>
                        <option value="">—</option>{currencies.map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}
                      </Select>
                    </td>
                    <td className="py-1 pr-2"><Input type="number" data-testid={`cons-jv-line-debit-${i}`} value={l.debit_amount} onChange={(e) => setLine(i, "debit_amount", e.target.value)} className="w-24" /></td>
                    <td className="py-1 pr-2"><Input type="number" data-testid={`cons-jv-line-credit-${i}`} value={l.credit_amount} onChange={(e) => setLine(i, "credit_amount", e.target.value)} className="w-24" /></td>
                    <td className="py-1 pr-2"><Input data-testid={`cons-jv-line-desc-${i}`} value={l.description} onChange={(e) => setLine(i, "description", e.target.value)} /></td>
                    <td className="py-1"><button onClick={() => removeLine(i)} data-testid={`cons-jv-line-remove-${i}`} className="text-slate-400 hover:text-red-600"><Trash size={13} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <button onClick={addLine} data-testid="cons-jv-add-line" className="mt-2 text-[11px] font-bold uppercase text-[#0B1E3F] hover:text-[#C8A24B]">+ Add line</button>
            <div className="mt-2 text-[12px] font-semibold flex gap-4">
              <span>Total Debit: {totalDr.toLocaleString()}</span>
              <span>Total Credit: {totalCr.toLocaleString()}</span>
              <span className={Math.abs(totalDr - totalCr) < 0.01 ? "text-green-700" : "text-red-600"}>
                {Math.abs(totalDr - totalCr) < 0.01 ? "Balanced" : "Not balanced"}
              </span>
            </div>
            <p className="mt-1 text-[10px] text-slate-400">Data Source for every line is automatically set to "Journal Input". Balance is validated entity + currency-wise on Submit.</p>
          </div>

          <div className="mt-4 flex justify-end gap-2">
            <Btn onClick={save} data-testid="cons-jv-save" disabled={!mandatoryOk}>Save Journal</Btn>
            {draft.id && draft.status === "saved" && (
              <Btn onClick={async () => { await save(); await doAction(draft.id, "submit"); setDraft(null); }}
                disabled={!mandatoryOk} data-testid="cons-jv-save-submit">Save &amp; Submit</Btn>
            )}
          </div>
        </Card>
      )}

      {historyFor && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B1E3F]/40 p-4" data-testid="cons-jv-history-dialog" onClick={() => setHistoryFor(null)}>
          <div className="bg-white w-full max-w-lg shadow-xl border border-slate-200 p-5" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-[14px] font-bold flex items-center gap-1.5"><ClockCounterClockwise size={16} /> History — {historyFor.journal_name}</h3>
              <button onClick={() => setHistoryFor(null)} data-testid="cons-jv-history-close"><X size={16} /></button>
            </div>
            <div className="space-y-2 max-h-96 overflow-y-auto">
              {(historyFor.history || []).map((h, i) => (
                <div key={i} className="text-[12px] border-b border-slate-100 pb-1.5" data-testid={`cons-jv-history-row-${i}`}>
                  <b className="uppercase">{h.action}</b> by {h.user} — {new Date(h.at).toLocaleString()}
                  {h.comment && <div className="text-slate-500">{h.comment}</div>}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
