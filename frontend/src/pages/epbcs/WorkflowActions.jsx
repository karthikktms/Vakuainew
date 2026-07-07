/** EPBCS approval workflow — Action button + dialog, reusable on every budgeting form. */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Lightning, X, Paperclip } from "@phosphor-icons/react";
import { Field, Input, Select, Btn } from "./common";

const STATUS_STYLE = {
  first_pass: "bg-slate-100 text-slate-600", under_review: "bg-amber-100 text-amber-800",
  approved: "bg-green-100 text-green-800", rejected: "bg-red-100 text-red-700",
};
const STATUS_LABEL = {
  first_pass: "First Pass", under_review: "Under Review",
  approved: "Approved", rejected: "Rejected",
};
const ACTIONS = [
  ["take_ownership", "Take Ownership"], ["assign", "Assign"], ["reassign", "Reassign"],
  ["promote", "Promote"], ["approve", "Approve"], ["reject", "Reject"], ["comment", "Comment"],
];

export const ActionButton = ({ section, pov, onChanged }) => {
  const [open, setOpen] = useState(false);
  const [info, setInfo] = useState(null);
  const [action, setAction] = useState("comment");
  const [comment, setComment] = useState("");
  const [tag, setTag] = useState("");
  const [assignee, setAssignee] = useState("");
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open || !pov) return;
    api.post("/epbcs/approvals/list", { pov }).then((r) => {
      setInfo(r.data.approvals.find((a) => a.section === section));
    }).catch(() => {});
  }, [open, pov, section]);

  const submit = async () => {
    setBusy(true);
    try {
      const attachments = [];
      for (const f of files) {
        const fd = new FormData();
        fd.append("file", f);
        const r = await api.post("/epbcs/approvals/upload", fd,
          { headers: { "Content-Type": "multipart/form-data" } });
        attachments.push(r.data);
      }
      const { data } = await api.post("/epbcs/approvals/action",
        { pov, section, action, comment, tag, assignee, attachments });
      toast.success(data.notified?.length
        ? `Done — notified ${data.notified.join(", ")}`
        : "Action recorded");
      setOpen(false); setComment(""); setTag(""); setAssignee(""); setFiles([]);
      onChanged?.();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Action failed");
    } finally { setBusy(false); }
  };

  return (
    <>
      <button onClick={() => setOpen(true)} data-testid={`wf-action-btn-${section}`}
        className="inline-flex items-center gap-1.5 border border-[#C8A24B] text-[#0B1E3F] px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider rounded hover:bg-[#C8A24B]/10 transition-colors whitespace-nowrap">
        <Lightning size={12} weight="fill" className="text-[#C8A24B]" /> Action
      </button>
      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0B1E3F]/40 p-4"
          data-testid="wf-action-dialog" onClick={() => setOpen(false)}>
          <div className="bg-white w-full max-w-md shadow-xl border border-slate-200"
            onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between px-5 py-3 bg-[#0B1E3F] text-white">
              <span className="text-[12px] font-bold uppercase tracking-wider">
                Workflow Action — {section}
              </span>
              <button onClick={() => setOpen(false)} data-testid="wf-dialog-close"
                className="text-gray-300 hover:text-white"><X size={16} /></button>
            </div>
            <div className="p-5 space-y-3">
              {info && (
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span className={`px-2 py-0.5 rounded-sm font-bold uppercase tracking-wider text-[10px] ${STATUS_STYLE[info.status]}`}
                    data-testid="wf-dialog-status">{STATUS_LABEL[info.status]}</span>
                  {info.owner && <span className="text-slate-500">Owner: <b>{info.owner}</b></span>}
                  {info.assignment && (
                    <span className="text-slate-400 w-full">
                      Assigned — owner: {info.assignment.owner}
                      {info.assignment.alt_owner ? ` / ${info.assignment.alt_owner}` : ""} ·
                      reviewer: {info.assignment.reviewer}
                    </span>
                  )}
                </div>
              )}
              <Field label="Action">
                <Select value={action} data-testid="wf-action-select"
                  onChange={(e) => setAction(e.target.value)}>
                  {ACTIONS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                </Select>
              </Field>
              {["assign", "reassign"].includes(action) && (
                <Field label="Assignee (email)">
                  <Input data-testid="wf-assignee-input" placeholder="user@company.com"
                    value={assignee} onChange={(e) => setAssignee(e.target.value)} />
                </Field>
              )}
              <Field label="Comment">
                <textarea data-testid="wf-comment-input" rows={3}
                  className="w-full border border-slate-300 px-2 py-1.5 text-[12px] rounded-sm focus:border-[#0B1E3F] outline-none"
                  placeholder="Add a comment…"
                  value={comment} onChange={(e) => setComment(e.target.value)} />
              </Field>
              <Field label="Tag (project / task / asset reference)">
                <Input data-testid="wf-tag-input" placeholder="e.g. CC100_27_001 · Task T1"
                  value={tag} onChange={(e) => setTag(e.target.value)} />
              </Field>
              <Field label="Attachments (max 5 MB each)">
                <label className="flex items-center gap-2 border border-dashed border-slate-300 px-3 py-2 text-[11px] text-slate-500 cursor-pointer hover:border-[#C8A24B]">
                  <Paperclip size={14} />
                  {files.length ? files.map((f) => f.name).join(", ") : "Attach supporting documents…"}
                  <input type="file" multiple className="hidden" data-testid="wf-file-input"
                    onChange={(e) => setFiles(Array.from(e.target.files || []))} />
                </label>
              </Field>
              <div className="flex justify-end gap-2 pt-1">
                <button onClick={() => setOpen(false)}
                  className="border border-slate-300 text-slate-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded">
                  Cancel
                </button>
                <Btn onClick={submit} data-testid="wf-action-submit"
                  disabled={busy || (action === "comment" && !comment && files.length === 0) ||
                    (["assign", "reassign"].includes(action) && !assignee)}>
                  {busy ? "Working…" : "Execute"}
                </Btn>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
};

export const sectionForForm = (form) =>
  form.startsWith("revenue") ? "revenue"
    : form.startsWith("opex") ? "opex"
    : form.startsWith("fin") ? "financials" : "financials";
