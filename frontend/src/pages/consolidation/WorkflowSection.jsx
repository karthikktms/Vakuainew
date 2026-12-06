/** Consolidation — Approval Workflow Management: assignments, SLA & tracking. */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Plus, Trash, PencilSimple, Bell, Lightning, X, Paperclip } from "@phosphor-icons/react";
import { Field, Input, Select, Card, Btn, ConsPovBar, usePeriodOptions, useYearOptions, uploadAttachment } from "./common";

const STATUS_LABEL = {
  not_started: "Not Started", working: "Working", submitted: "Submitted", under_review: "Under Review",
  rejected: "Rejected", request_clarification: "Request Clarification", approved: "Approved",
};
const STATUS_STYLE = {
  not_started: "bg-slate-100 text-slate-500", working: "bg-slate-100 text-slate-600",
  submitted: "bg-amber-100 text-amber-800", under_review: "bg-blue-100 text-blue-700",
  rejected: "bg-red-100 text-red-700", request_clarification: "bg-purple-100 text-purple-700",
  approved: "bg-green-100 text-green-800",
};
const ACTION_LABEL = { take_ownership: "Take Ownership", submit: "Submit", approve: "Approve", reject: "Reject",
  request_clarification: "Request Clarification", reassign: "Reassign", promote: "Promote" };
const EMPTY_ASSIGN = { entity: "", scenario: "", preparer: "", alt_preparer: "", reviewers: [""] };

export default function WorkflowSection({ sub }) {
  const view = ["assignments", "sla", "tracking"].includes(sub) ? sub : "assignments";
  return (
    <div className="space-y-6">
      {view === "assignments" && <AssignmentsTab />}
      {view === "sla" && <SlaTab />}
      {view === "tracking" && <TrackingTab />}
    </div>
  );
}

const AssignmentsTab = () => {
  const [rows, setRows] = useState([]);
  const [entities, setEntities] = useState([]);
  const [scenarios, setScenarios] = useState([]);
  const [draft, setDraft] = useState(EMPTY_ASSIGN);
  const load = () => api.get("/consolidation/workflow-assignments").then((r) => setRows(r.data));
  useEffect(() => {
    load();
    api.get("/consolidation/dimensions/entity").then((r) => setEntities(r.data));
    api.get("/consolidation/dimensions/scenario").then((r) => setScenarios(r.data));
  }, []);
  const save = async () => {
    try {
      await api.post("/consolidation/workflow-assignments", { ...draft, reviewers: draft.reviewers.filter((r) => r.trim()) });
      toast.success(draft.id ? "Assignment updated" : "Assignment created");
      setDraft(EMPTY_ASSIGN);
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save assignment"); }
  };
  const del = async (id) => { await api.delete(`/consolidation/workflow-assignments/${id}`); load(); };
  const setReviewer = (i, v) => setDraft((d) => { const r = [...d.reviewers]; r[i] = v; return { ...d, reviewers: r }; });

  const povSelect = (k, label, options) => (
    <Field label={`${label} (blank = all)`}>
      <Select data-testid={`cons-wfs-${k}`} value={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}>
        <option value="">— All —</option>
        {options && options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </Select>
    </Field>
  );

  return (
    <div className="space-y-4" data-testid="cons-workflow-setup-tab">
      <Card title={draft.id ? "Edit assignment" : "Assign Preparer &amp; Reviewers"} testid="cons-wfs-editor"
        subtitle="Each Entity/Scenario can have a Preparer, Alternate Preparer and an ordered sequence of Reviewers.">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {povSelect("entity", "Entity", entities.map((e) => ({ value: e.code, label: `${e.code} — ${e.name}` })))}
          {povSelect("scenario", "Scenario", scenarios.map((s) => ({ value: s.code, label: s.code })))}
          <Field label="Preparer (email) *"><Input data-testid="cons-wfs-preparer" value={draft.preparer} onChange={(e) => setDraft({ ...draft, preparer: e.target.value })} placeholder="preparer@company.com" /></Field>
          <Field label="Alternate Preparer (email)"><Input data-testid="cons-wfs-alt-preparer" value={draft.alt_preparer} onChange={(e) => setDraft({ ...draft, alt_preparer: e.target.value })} /></Field>
        </div>
        <div className="mt-3">
          <div className="text-[10px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-1">Reviewers (in order) *</div>
          {draft.reviewers.map((r, i) => (
            <div key={i} className="flex items-center gap-2 mb-1.5">
              <Input data-testid={`cons-wfs-reviewer-${i}`} value={r} onChange={(e) => setReviewer(i, e.target.value)} placeholder={`Reviewer ${i + 1} email`} />
              {draft.reviewers.length > 1 && (
                <button onClick={() => setDraft((d) => ({ ...d, reviewers: d.reviewers.filter((_, idx) => idx !== i) }))} className="text-slate-400 hover:text-red-600"><Trash size={13} /></button>
              )}
            </div>
          ))}
          <button onClick={() => setDraft((d) => ({ ...d, reviewers: [...d.reviewers, ""] }))} data-testid="cons-wfs-add-reviewer"
            className="text-[11px] font-bold uppercase text-[#0B1E3F] hover:text-[#C8A24B]">+ Add reviewer</button>
        </div>
        <div className="mt-3 flex justify-end gap-2">
          {draft.id && <button onClick={() => setDraft(EMPTY_ASSIGN)} className="border border-slate-300 text-slate-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded">Cancel</button>}
          <Btn onClick={save} data-testid="cons-wfs-save" disabled={!draft.preparer || !draft.reviewers.some((r) => r.trim())}>
            <Plus size={12} className="inline mr-1" />{draft.id ? "Update" : "Save assignment"}
          </Btn>
        </div>
      </Card>

      <Card title={`Assignments (${rows.length})`} testid="cons-wfs-list">
        <table className="text-[12px] w-full">
          <thead>
            <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-slate-500 border-b border-slate-200">
              <th className="py-2">Entity</th><th className="py-2">Scenario</th>
              <th className="py-2">Preparer</th><th className="py-2">Alt Preparer</th><th className="py-2">Reviewers</th><th className="py-2 w-14" />
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && <tr><td colSpan={6} className="py-5 text-center text-slate-400">No assignments yet.</td></tr>}
            {rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100" data-testid={`cons-wfs-row-${r.id}`}>
                {["entity", "scenario"].map((k) => <td key={k} className="py-1.5">{r[k] || <span className="text-slate-300">All</span>}</td>)}
                <td className="py-1.5">{r.preparer}</td>
                <td className="py-1.5">{r.alt_preparer || "—"}</td>
                <td className="py-1.5">{r.reviewers.join(" → ")}</td>
                <td className="py-1.5">
                  <div className="flex items-center gap-2">
                    <button onClick={() => setDraft({ ...EMPTY_ASSIGN, ...r })} data-testid={`cons-wfs-edit-${r.id}`} className="text-slate-400 hover:text-[#0B1E3F]"><PencilSimple size={13} /></button>
                    <button onClick={() => del(r.id)} data-testid={`cons-wfs-delete-${r.id}`} className="text-slate-400 hover:text-red-600"><Trash size={13} /></button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
};

const SlaTab = () => {
  const [sla, setSla] = useState(null);
  const [saving, setSaving] = useState(false);
  const load = () => api.get("/consolidation/sla-settings").then((r) => setSla(r.data));
  useEffect(() => { load(); }, []);
  const save = async () => {
    setSaving(true);
    try { const { data } = await api.post("/consolidation/sla-settings", sla); setSla(data); toast.success("SLA & notification settings saved"); }
    catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
    finally { setSaving(false); }
  };
  const setRule = (status, key, value) => setSla((s) => ({ ...s, rules: { ...s.rules, [status]: { ...s.rules[status], [key]: key === "escalation_to" ? value : Math.max(0, +value || 0) } } }));
  if (!sla) return <p className="text-sm text-slate-400">Loading…</p>;
  return (
    <Card title="SLA &amp; Notification Setup" testid="cons-sla-card"
      subtitle="Days allotted per status, when to send a reminder before the due date, and who to escalate to once overdue."
      actions={<label className="flex items-center gap-2 text-[11px] font-semibold text-slate-600">
        <input type="checkbox" checked={sla.weekdays_only} data-testid="cons-sla-weekdays-only" onChange={(e) => setSla({ ...sla, weekdays_only: e.target.checked })} />
        Count weekdays only
      </label>}>
      <table className="text-[12px] w-full">
        <thead>
          <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-slate-500 border-b border-slate-200">
            <th className="py-2">Status</th><th className="py-2">SLA Days</th><th className="py-2">Remind Before (days)</th><th className="py-2">Escalate To</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(STATUS_LABEL).map(([status, label]) => (
            <tr key={status} className="border-b border-slate-100" data-testid={`cons-sla-row-${status}`}>
              <td className="py-2 font-semibold">{label}</td>
              <td className="py-2"><Input type="number" min="1" value={sla.rules[status]?.sla_days ?? 3} data-testid={`cons-sla-days-${status}`} onChange={(e) => setRule(status, "sla_days", e.target.value)} className="w-20" /></td>
              <td className="py-2"><Input type="number" min="0" value={sla.rules[status]?.remind_before_days ?? 1} data-testid={`cons-sla-remind-${status}`} onChange={(e) => setRule(status, "remind_before_days", e.target.value)} className="w-20" /></td>
              <td className="py-2"><Input value={sla.rules[status]?.escalation_to ?? ""} data-testid={`cons-sla-escalate-${status}`} onChange={(e) => setRule(status, "escalation_to", e.target.value)} placeholder="manager@company.com" className="w-48" /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-3 flex justify-end">
        <Btn onClick={save} disabled={saving} data-testid="cons-sla-save"><Bell size={12} className="inline mr-1" />{saving ? "Saving…" : "Save SLA settings"}</Btn>
      </div>
    </Card>
  );
};

const TrackingTab = () => {
  const [entities, setEntities] = useState([]);
  const [scenarios, setScenarios] = useState([]);
  const [pov, setPov] = useState({ entity: "", scenario: "", year: "", period: "" });
  const [approval, setApproval] = useState(null);
  const [open, setOpen] = useState(false);
  const [action, setAction] = useState("submit");
  const [comment, setComment] = useState("");
  const [assignee, setAssignee] = useState("");
  const [attachment, setAttachment] = useState(null);
  const [uploading, setUploading] = useState(false);
  const { periods } = usePeriodOptions();
  const years = useYearOptions();

  useEffect(() => {
    api.get("/consolidation/dimensions/entity").then((r) => { setEntities(r.data); if (r.data[0]) setPov((p) => ({ ...p, entity: r.data[0].code })); });
    api.get("/consolidation/dimensions/scenario").then((r) => { setScenarios(r.data); if (r.data[0]) setPov((p) => ({ ...p, scenario: r.data[0].code })); });
  }, []);
  const load = () => { if (pov.entity && pov.scenario && pov.year && pov.period) api.post("/consolidation/approvals/list", { pov }).then((r) => setApproval(r.data)); };
  useEffect(() => { load(); }, [pov]); // eslint-disable-line

  const allowed = approval ? (({
    not_started: ["take_ownership", "submit"], working: ["submit", "take_ownership"],
    submitted: ["approve", "reject", "request_clarification", "reassign"],
    under_review: ["approve", "reject", "request_clarification", "reassign"],
    rejected: ["submit", "reassign", "take_ownership"], request_clarification: ["submit", "reassign"], approved: ["promote"],
  })[approval.status] || []) : [];

  const attachFile = async (file) => {
    if (!file) return;
    setUploading(true);
    try { setAttachment(await uploadAttachment(file)); toast.success("Attachment uploaded"); }
    catch { toast.error("Upload failed"); }
    setUploading(false);
  };

  const submit = async () => {
    try {
      const { data } = await api.post("/consolidation/approvals/action", {
        pov, action, comment, assignee, attachments: attachment ? [attachment] : [],
      });
      toast.success(data.notified?.length ? `Done — notified ${data.notified.join(", ")}` : "Action recorded");
      setOpen(false); setComment(""); setAssignee(""); setAttachment(null);
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Action failed"); }
  };

  return (
    <div className="space-y-4" data-testid="cons-tracking-tab">
      <ConsPovBar entities={entities} scenarios={scenarios} pov={pov} setPov={setPov} periods={periods} years={years} testid="cons-tracking-pov" />
      {approval && (
        <Card title="Approval Status" testid="cons-tracking-card">
          <div className="flex flex-wrap items-center gap-3">
            <span className={`px-2.5 py-1 rounded-sm font-bold uppercase tracking-wider text-[11px] ${STATUS_STYLE[approval.status]}`} data-testid="cons-tracking-status">
              {STATUS_LABEL[approval.status]}
            </span>
            {approval.preparer && <span className="text-[12px] text-slate-600">Preparer: <b>{approval.preparer}</b></span>}
            {approval.assignment && <span className="text-[12px] text-slate-400">Reviewers: {approval.assignment.reviewers.join(" → ")}</span>}
            {approval.due_date && <span className={`text-[12px] ${approval.overdue ? "text-red-600 font-semibold" : "text-slate-500"}`}>Due: {approval.due_date}{approval.overdue ? " (overdue)" : ""}</span>}
            <button onClick={() => { setOpen(true); setAction(allowed[0] || "submit"); }} data-testid="cons-tracking-action-btn"
              className="ml-auto inline-flex items-center gap-1.5 border border-[#C8A24B] text-[#0B1E3F] px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider rounded hover:bg-[#C8A24B]/10">
              <Lightning size={12} weight="fill" className="text-[#C8A24B]" /> Action
            </button>
          </div>
          <div className="mt-3 grid grid-cols-2 md:grid-cols-4 gap-2 text-[12px]" data-testid="cons-tracking-fields">
            <div><span className="text-slate-400 block text-[10px] uppercase tracking-wider">Current Owner</span><span data-testid="cons-tracking-current-owner">{approval.current_owner || "—"}</span></div>
            <div><span className="text-slate-400 block text-[10px] uppercase tracking-wider">Submission Date</span><span data-testid="cons-tracking-submission-date">{approval.submission_date ? new Date(approval.submission_date).toLocaleString() : "—"}</span></div>
            <div><span className="text-slate-400 block text-[10px] uppercase tracking-wider">Approval Date</span><span data-testid="cons-tracking-approval-date">{approval.approval_date ? new Date(approval.approval_date).toLocaleString() : "—"}</span></div>
            <div>
              <span className="text-slate-400 block text-[10px] uppercase tracking-wider">Attachments</span>
              {(approval.attachments || []).length === 0 ? "—" : (approval.attachments || []).map((a, i) => (
                <a key={i} href={a.url} target="_blank" rel="noreferrer" className="text-[#0B1E3F] underline block" data-testid={`cons-tracking-attachment-${i}`}>{a.name}</a>
              ))}
            </div>
          </div>
          <div className="mt-4 space-y-1.5">
            {(approval.history || []).slice().reverse().map((h, i) => (
              <div key={i} className="text-[12px] border-b border-slate-100 pb-1" data-testid={`cons-tracking-history-${i}`}>
                <b className="uppercase">{h.action}</b> by {h.user} — {new Date(h.at).toLocaleString()} {h.comment && <span className="text-slate-500">— {h.comment}</span>}
              </div>
            ))}
          </div>
        </Card>
      )}
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B1E3F]/40 p-4" data-testid="cons-tracking-dialog" onClick={() => setOpen(false)}>
          <div className="bg-white w-full max-w-md shadow-xl border border-slate-200" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-5 py-3 bg-[#0B1E3F] text-white">
              <span className="text-[12px] font-bold uppercase tracking-wider">Workflow Action</span>
              <button onClick={() => setOpen(false)} data-testid="cons-tracking-dialog-close"><X size={16} /></button>
            </div>
            <div className="p-5 space-y-3">
              <Field label="Action">
                <Select value={action} data-testid="cons-tracking-action-select" onChange={(e) => setAction(e.target.value)}>
                  {allowed.map((k) => <option key={k} value={k}>{ACTION_LABEL[k]}</option>)}
                </Select>
              </Field>
              {["reassign", "request_clarification"].includes(action) && (
                <Field label="Assignee (email)"><Input data-testid="cons-tracking-assignee" value={assignee} onChange={(e) => setAssignee(e.target.value)} placeholder="user@company.com" /></Field>
              )}
              <Field label="Comment"><textarea data-testid="cons-tracking-comment" rows={3} className="w-full border border-slate-300 px-2 py-1.5 text-[12px] rounded-sm outline-none" value={comment} onChange={(e) => setComment(e.target.value)} /></Field>
              <Field label="Attachment (optional)">
                <label className="flex items-center gap-1.5 text-[12px] text-[#0B1E3F] border border-slate-300 rounded px-2 py-1.5 cursor-pointer hover:border-[#0B1E3F] w-fit">
                  <Paperclip size={13} />{uploading ? "Uploading…" : attachment?.name || "Attach file"}
                  <input type="file" data-testid="cons-tracking-attach" className="hidden" onChange={(e) => attachFile(e.target.files?.[0])} />
                </label>
              </Field>
              <div className="flex justify-end gap-2 pt-1">
                <button onClick={() => setOpen(false)} className="border border-slate-300 text-slate-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded">Cancel</button>
                <Btn onClick={submit} data-testid="cons-tracking-submit">Execute</Btn>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
