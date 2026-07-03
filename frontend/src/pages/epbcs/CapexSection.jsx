/**
 * EPBCS Phase 3 — CapEx & Depreciation section.
 * Tabs: WBS Projects, Capital Planning, Non-Project, Valid Combinations, Review.
 */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { Plus, Trash, CaretDown } from "@phosphor-icons/react";
import { Field, Input, Select, Btn } from "./common";
import { PovBar, useDims, dimOptions, fmtMonth, fmtNum } from "./povUtils";
import { PlanningTab, AssetsTab, CombosTab, ReviewTab } from "./CapexAnalysis";

const CAPEX_POV_KEYS = ["entity", "division", "scenario", "version"];

export function useCapexPov(dims) {
  const [pov, setPov] = useState(null);
  useEffect(() => {
    if (dims && !pov) {
      const first = (t) => dims[t]?.[0]?.code || "";
      setPov({ entity: first("entity"), division: first("division"),
        scenario: first("scenario"), version: first("version") });
    }
  }, [dims]); // eslint-disable-line
  return [pov, setPov];
}

export const capexPovFields = (dims) => CAPEX_POV_KEYS.map((k) => ({
  k, label: k.charAt(0).toUpperCase() + k.slice(1), options: dimOptions(dims, k),
}));

export default function CapexSection() {
  const [tab, setTab] = useState("wbs");
  return (
    <div className="space-y-5" data-testid="epbcs-capex-section">
      <div className="flex flex-wrap gap-2" data-testid="capex-tabs">
        {[["wbs", "WBS Projects"], ["planning", "Capital Planning"], ["assets", "Non-Project"],
          ["combos", "Valid Combinations"], ["review", "Review"]].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} data-testid={`capex-tabs-${k}`}
            className={`px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded-full border transition-colors ${
              tab === k ? "border-[#0020C2] bg-[#0020C2] text-white" : "border-gray-300 text-gray-600 hover:border-gray-500"
            }`}>{l}</button>
        ))}
      </div>
      {tab === "wbs" && <WbsTab />}
      {tab === "planning" && <PlanningTab />}
      {tab === "assets" && <AssetsTab />}
      {tab === "combos" && <CombosTab />}
      {tab === "review" && <ReviewTab />}
    </div>
  );
}

// ------------------------------------------------------------ WBS tab ------
const EMPTY_TASK = {
  task_name: "", description: "", supplier: "", start_date: "", end_date: "",
  asset_category: "", currency: "", spread_method: "even", total_budget: "",
};

const WbsTab = () => {
  const dims = useDims();
  const [pov, setPov] = useCapexPov(dims);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [draft, setDraft] = useState(null);

  const load = () => {
    if (!pov) return;
    setError(null);
    api.post("/epbcs/projects/list", { pov })
      .then((r) => setData(r.data))
      .catch((e) => { setData(null); setError(e?.response?.data?.detail || e.message); });
  };
  useEffect(load, [pov]); // eslint-disable-line

  if (!dims || !pov) return <p className="text-sm text-gray-400">Loading masters…</p>;
  if (error) return <p className="text-sm text-red-600" data-testid="wbs-error">{error}</p>;
  const canEdit = data && (data.perm === "input" || data.perm === "full");

  const createProject = async () => {
    await api.post("/epbcs/projects", { pov, ...draft });
    setDraft(null);
    load();
  };

  return (
    <div className="space-y-4" data-testid="capex-wbs-tab">
      <PovBar testid="pov-capex_wbs" pov={pov} setPov={setPov} fields={capexPovFields(dims)} />
      {canEdit && !draft && (
        <button onClick={() => setDraft({ project_name: "", cost_centre: dims.cost_centre?.[0]?.code || "", description: "" })}
          data-testid="new-project-btn"
          className="inline-flex items-center gap-1.5 bg-[#0020C2] text-white px-3 py-2 text-[11px] font-bold uppercase tracking-wider rounded">
          <Plus size={13} weight="bold" /> New project
        </button>
      )}
      {draft && (
        <div className="rounded-xl border border-[#0020C2]/30 bg-blue-50/40 p-4" data-testid="project-draft">
          <h4 className="font-bold text-sm mb-3">New project <span className="text-[11px] font-normal text-gray-500">(code auto-generated: CostCentre_Year_Seq)</span></h4>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <Field label="Project Name"><Input data-testid="project-name" value={draft.project_name}
              onChange={(e) => setDraft({ ...draft, project_name: e.target.value })} /></Field>
            <Field label="Cost Centre (Dept)">
              <Select value={draft.cost_centre} data-testid="project-cc"
                onChange={(e) => setDraft({ ...draft, cost_centre: e.target.value })}>
                {(dims.cost_centre || []).map((c) => <option key={c.code} value={c.code}>{c.code} — {c.name}</option>)}
              </Select>
            </Field>
            <Field label="Description"><Input value={draft.description}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })} /></Field>
          </div>
          <div className="mt-3 flex gap-2 justify-end">
            <button onClick={() => setDraft(null)} className="border border-gray-300 text-gray-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded">Cancel</button>
            <Btn onClick={createProject} disabled={!draft.project_name || !draft.cost_centre} data-testid="project-create">Create project</Btn>
          </div>
        </div>
      )}
      {!data ? <p className="text-sm text-gray-400">Loading…</p> : data.projects.length === 0 ? (
        <p className="text-sm text-gray-400 rounded-xl border border-gray-200 bg-white p-6 text-center">
          No projects for this POV yet.{canEdit ? " Create one above." : ""}
        </p>
      ) : data.projects.map((p) => (
        <ProjectCard key={p.id} project={p} months={data.months} dims={dims} canEdit={canEdit} onChanged={load} />
      ))}
    </div>
  );
};

const ProjectCard = ({ project, months, dims, canEdit, onChanged }) => {
  const [open, setOpen] = useState(true);
  const [taskDraft, setTaskDraft] = useState(null);
  const total = project.tasks.reduce((s, t) => s + (t.total_budget || 0), 0);

  const saveTask = async (t) => {
    await api.post(`/epbcs/projects/${project.id}/tasks`, { ...t, total_budget: +t.total_budget || 0 });
    setTaskDraft(null);
    onChanged();
  };

  return (
    <div className="rounded-xl border border-gray-200 bg-white shadow-sm" data-testid={`project-card-${project.project_code}`}>
      <div className="flex items-center gap-3 px-4 py-3 border-b border-gray-100 cursor-pointer" onClick={() => setOpen(!open)}>
        <CaretDown size={14} weight="bold" className={`transition-transform ${open ? "" : "-rotate-90"}`} />
        <span className="font-mono font-bold text-[#0020C2]" data-testid={`project-code-${project.project_code}`}>{project.project_code}</span>
        <span className="font-semibold">{project.project_name}</span>
        <span className="text-[11px] text-gray-500">CC: {project.cost_centre} · {project.tasks.length} task(s)</span>
        <span className="ml-auto font-bold text-sm">{fmtNum(total)}</span>
        {canEdit && (
          <button onClick={async (e) => { e.stopPropagation(); await api.delete(`/epbcs/projects/${project.id}`); onChanged(); }}
            data-testid={`project-delete-${project.project_code}`}
            className="text-gray-400 hover:text-red-600"><Trash size={15} /></button>
        )}
      </div>
      {open && (
        <div className="p-4 space-y-3">
          {project.tasks.length > 0 && (
            <div className="overflow-x-auto rounded border border-gray-100">
              <table className="text-[12px] w-full">
                <thead>
                  <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-gray-500 border-b border-gray-200 bg-gray-50">
                    <th className="py-2 px-2">Task #</th><th className="py-2 px-2 min-w-[130px]">Task</th>
                    <th className="py-2 px-2">Supplier</th><th className="py-2 px-2">Start</th><th className="py-2 px-2">End</th>
                    <th className="py-2 px-2">Category</th><th className="py-2 px-2">Life</th><th className="py-2 px-2">Ccy</th>
                    <th className="py-2 px-2">Spread</th><th className="py-2 px-2 text-right">Budget</th>
                    {months.map((m) => <th key={m} className="py-2 px-2 text-right min-w-[70px] whitespace-nowrap">{fmtMonth(m)}</th>)}
                    {canEdit && <th className="w-8" />}
                  </tr>
                </thead>
                <tbody>
                  {project.tasks.map((t) => (
                    <tr key={t.task_no} className="border-b border-gray-100" data-testid={`task-row-${project.project_code}-${t.task_no}`}>
                      <td className="py-1.5 px-2 font-mono">{t.task_no}</td>
                      <td className="py-1.5 px-2 font-medium whitespace-nowrap">{t.task_name}</td>
                      <td className="py-1.5 px-2">{t.supplier}</td>
                      <td className="py-1.5 px-2 whitespace-nowrap">{t.start_date}</td>
                      <td className="py-1.5 px-2 whitespace-nowrap">{t.end_date}</td>
                      <td className="py-1.5 px-2">{t.asset_category}</td>
                      <td className="py-1.5 px-2">{t.useful_life_months}m</td>
                      <td className="py-1.5 px-2">{t.currency}</td>
                      <td className="py-1.5 px-2">{t.spread_method}</td>
                      <td className="py-1.5 px-2 text-right font-semibold">{fmtNum(t.total_budget)}</td>
                      {months.map((m) => (
                        <td key={m} className={`py-1.5 px-2 text-right whitespace-nowrap ${t.allocations?.[m] ? "text-[#0020C2] font-medium" : "text-gray-300"}`}>
                          {fmtNum(t.allocations?.[m] || 0)}
                        </td>
                      ))}
                      {canEdit && (
                        <td className="py-1.5 px-2">
                          <button onClick={async () => { await api.delete(`/epbcs/projects/${project.id}/tasks/${t.task_no}`); onChanged(); }}
                            data-testid={`task-delete-${project.project_code}-${t.task_no}`}
                            className="text-gray-400 hover:text-red-600"><Trash size={13} /></button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {canEdit && !taskDraft && (
            <button onClick={() => setTaskDraft({ ...EMPTY_TASK, currency: dims.currency?.[0]?.code || "", asset_category: dims.asset_category?.[0]?.code || "" })}
              data-testid={`add-task-btn-${project.project_code}`}
              className="inline-flex items-center gap-1 border border-[#0020C2] text-[#0020C2] px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider rounded hover:bg-blue-50">
              <Plus size={11} weight="bold" /> Add task
            </button>
          )}
          {taskDraft && (
            <div className="rounded-lg border border-gray-200 bg-gray-50 p-3" data-testid={`task-draft-${project.project_code}`}>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
                <Field label="Task Name"><Input data-testid="task-name" value={taskDraft.task_name}
                  onChange={(e) => setTaskDraft({ ...taskDraft, task_name: e.target.value })} /></Field>
                <Field label="Supplier"><Input value={taskDraft.supplier}
                  onChange={(e) => setTaskDraft({ ...taskDraft, supplier: e.target.value })} /></Field>
                <Field label="Start Date"><Input type="date" data-testid="task-start" value={taskDraft.start_date}
                  onChange={(e) => setTaskDraft({ ...taskDraft, start_date: e.target.value })} /></Field>
                <Field label="End Date"><Input type="date" data-testid="task-end" value={taskDraft.end_date}
                  onChange={(e) => setTaskDraft({ ...taskDraft, end_date: e.target.value })} /></Field>
                <Field label="Asset Category">
                  <Select value={taskDraft.asset_category} data-testid="task-category"
                    onChange={(e) => setTaskDraft({ ...taskDraft, asset_category: e.target.value })}>
                    {(dims.asset_category || []).map((c) => <option key={c.code} value={c.code}>{c.code} — {c.name}</option>)}
                  </Select>
                </Field>
                <Field label="Currency">
                  <Select value={taskDraft.currency} onChange={(e) => setTaskDraft({ ...taskDraft, currency: e.target.value })}>
                    {(dims.currency || []).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}
                  </Select>
                </Field>
                <Field label="Spread Method">
                  <Select value={taskDraft.spread_method} onChange={(e) => setTaskDraft({ ...taskDraft, spread_method: e.target.value })}>
                    <option value="even">Even Spread</option><option value="manual">Manual Spread</option>
                  </Select>
                </Field>
                <Field label="Total Budget"><Input type="number" data-testid="task-budget" value={taskDraft.total_budget}
                  onChange={(e) => setTaskDraft({ ...taskDraft, total_budget: e.target.value })} /></Field>
                <Field label="Description"><Input value={taskDraft.description}
                  onChange={(e) => setTaskDraft({ ...taskDraft, description: e.target.value })} /></Field>
              </div>
              <div className="mt-3 flex gap-2 justify-end">
                <button onClick={() => setTaskDraft(null)} className="border border-gray-300 text-gray-600 px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider rounded">Cancel</button>
                <Btn onClick={() => saveTask(taskDraft)} data-testid="task-save"
                  disabled={!taskDraft.task_name || !taskDraft.total_budget || !taskDraft.start_date || !taskDraft.end_date}>
                  Save task
                </Btn>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
