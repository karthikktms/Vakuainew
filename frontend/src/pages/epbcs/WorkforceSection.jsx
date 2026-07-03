/**
 * EPBCS Phase 4 — Workforce Budgeting.
 * Tabs: Existing Employees, New Hires, Pay Scales, Review.
 */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { Plus, Trash, FloppyDisk } from "@phosphor-icons/react";
import { Field, Input, Select, Btn } from "./common";
import { PovBar, useDims, fmtMonth, fmtNum } from "./povUtils";
import { useCapexPov, capexPovFields } from "./CapexSection";

const CATEGORIES = ["Permanent", "Temporary", "Contract"];

export default function WorkforceSection() {
  const [tab, setTab] = useState("existing");
  return (
    <div className="space-y-5" data-testid="epbcs-workforce-section">
      <div className="flex flex-wrap gap-2" data-testid="workforce-tabs">
        {[["existing", "Existing Employees"], ["hires", "New Hires"],
          ["scales", "Pay Scales"], ["review", "Review"]].map(([k, l]) => (
          <button key={k} onClick={() => setTab(k)} data-testid={`workforce-tabs-${k}`}
            className={`px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded-full border transition-colors ${
              tab === k ? "border-[#0020C2] bg-[#0020C2] text-white" : "border-gray-300 text-gray-600 hover:border-gray-500"
            }`}>{l}</button>
        ))}
      </div>
      {tab === "existing" && <ExistingTab />}
      {tab === "hires" && <HiresTab />}
      {tab === "scales" && <ScalesTab />}
      {tab === "review" && <WfReviewTab />}
    </div>
  );
}

const useWfData = (endpoint) => {
  const dims = useDims();
  const [pov, setPov] = useCapexPov(dims);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [isAdmin, setIsAdmin] = useState(false);
  useEffect(() => { api.get("/epbcs/my-access").then((r) => setIsAdmin(r.data.role === "admin")); }, []);
  const load = () => {
    if (!pov) return;
    setError(null);
    api.post(endpoint, { pov })
      .then((r) => setData(r.data))
      .catch((e) => { setData(null); setError(e?.response?.data?.detail || e.message); });
  };
  useEffect(load, [pov]); // eslint-disable-line
  return { dims, pov, setPov, data, error, load, isAdmin };
};

// -------------------------------------------------- Existing employees -----
const ExistingTab = () => {
  const { dims, pov, setPov, data, error, load, isAdmin } = useWfData("/epbcs/employees/list");
  const [draft, setDraft] = useState(null);
  if (!dims || !pov) return <p className="text-sm text-gray-400">Loading masters…</p>;
  if (error) return <p className="text-sm text-red-600" data-testid="existing-error">{error}</p>;
  const canEdit = data && (data.perm === "input" || data.perm === "full");

  const save = async (e) => {
    await api.post("/epbcs/employees", { pov, ...e });
    setDraft(null);
    load();
  };
  const seed = async () => { await api.post("/epbcs/workforce/seed-demo", { pov }); load(); };

  return (
    <div className="space-y-4" data-testid="wf-existing-tab">
      <PovBar testid="pov-wf_existing" pov={pov} setPov={setPov} fields={capexPovFields(dims)} />
      <div className="flex gap-2">
        {canEdit && !draft && (
          <button onClick={() => setDraft({ cost_centre: dims.cost_centre?.[0]?.code || "",
            employee_code: "", employee_name: "", position: dims.position?.[0]?.code || "",
            grade: dims.grade?.[0]?.code || "", employee_category: "Permanent", monthly: {} })}
            data-testid="new-employee-btn"
            className="inline-flex items-center gap-1.5 bg-[#0020C2] text-white px-3 py-2 text-[11px] font-bold uppercase tracking-wider rounded">
            <Plus size={13} weight="bold" /> Add employee
          </button>
        )}
        {isAdmin && data && data.employees.length === 0 && (
          <button onClick={seed} data-testid="seed-workforce-btn"
            className="px-3 py-2 text-[11px] font-bold uppercase tracking-wider rounded border border-amber-300 text-amber-700 bg-amber-50 hover:bg-amber-100">
            Seed demo workforce (pay scales + 5 employees)
          </button>
        )}
      </div>
      {draft && data && (
        <div className="rounded-xl border border-[#0020C2]/30 bg-blue-50/40 p-4" data-testid="employee-draft">
          <h4 className="font-bold text-sm mb-3">Add employee</h4>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Field label="Employee Code"><Input data-testid="emp-code" value={draft.employee_code}
              onChange={(e) => setDraft({ ...draft, employee_code: e.target.value })} /></Field>
            <Field label="Name"><Input data-testid="emp-name" value={draft.employee_name}
              onChange={(e) => setDraft({ ...draft, employee_name: e.target.value })} /></Field>
            <Field label="Cost Centre">
              <Select value={draft.cost_centre} onChange={(e) => setDraft({ ...draft, cost_centre: e.target.value })}>
                {(dims.cost_centre || []).map((c) => <option key={c.code} value={c.code}>{c.code} — {c.name}</option>)}
              </Select>
            </Field>
            <Field label="Position">
              <Select value={draft.position} onChange={(e) => setDraft({ ...draft, position: e.target.value })}>
                {(dims.position || []).map((p) => <option key={p.code} value={p.code}>{p.code} — {p.name}</option>)}
              </Select>
            </Field>
            <Field label="Grade">
              <Select value={draft.grade} onChange={(e) => setDraft({ ...draft, grade: e.target.value })}>
                {(dims.grade || []).map((g) => <option key={g.code} value={g.code}>{g.code} — {g.name}</option>)}
              </Select>
            </Field>
            <Field label="Category">
              <Select value={draft.employee_category} onChange={(e) => setDraft({ ...draft, employee_category: e.target.value })}>
                {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
              </Select>
            </Field>
            {data.salary_accounts.map((a) => (
              <Field key={a.code} label={`${a.name} / mo`}>
                <Input type="number" data-testid={`emp-monthly-${a.code}`} value={draft.monthly[a.code] ?? ""}
                  onChange={(e) => setDraft({ ...draft, monthly: { ...draft.monthly, [a.code]: +e.target.value || 0 } })} />
              </Field>
            ))}
          </div>
          <div className="mt-3 flex gap-2 justify-end">
            <button onClick={() => setDraft(null)} className="border border-gray-300 text-gray-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded">Cancel</button>
            <Btn onClick={() => save(draft)} disabled={!draft.employee_code} data-testid="emp-save">Save employee</Btn>
          </div>
        </div>
      )}
      {!data ? <p className="text-sm text-gray-400">Loading…</p> : (
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm overflow-x-auto">
          <table className="text-[12px] w-full">
            <thead>
              <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-gray-500 border-b border-gray-200 bg-gray-50">
                <th className="py-2 px-3">Code</th><th className="py-2 px-2 min-w-[130px]">Name</th>
                <th className="py-2 px-2">Cost Centre</th><th className="py-2 px-2">Position</th>
                <th className="py-2 px-2">Grade</th><th className="py-2 px-2">Category</th>
                {data.salary_accounts.map((a) => <th key={a.code} className="py-2 px-2 text-right min-w-[90px]">{a.name}</th>)}
                <th className="py-2 px-2 text-right">Monthly Total</th>
                {canEdit && <th className="w-8" />}
              </tr>
            </thead>
            <tbody>
              {data.employees.map((e) => (
                <tr key={e.id} className="border-b border-gray-100" data-testid={`emp-row-${e.employee_code}`}>
                  <td className="py-1.5 px-3 font-mono font-semibold">{e.employee_code}</td>
                  <td className="py-1.5 px-2 whitespace-nowrap">{e.employee_name}</td>
                  <td className="py-1.5 px-2">{e.cost_centre}</td>
                  <td className="py-1.5 px-2">{e.position}</td>
                  <td className="py-1.5 px-2">{e.grade}</td>
                  <td className="py-1.5 px-2">{e.employee_category}</td>
                  {data.salary_accounts.map((a) => (
                    <td key={a.code} className="py-1.5 px-2 text-right">{fmtNum(e.monthly?.[a.code] || 0)}</td>
                  ))}
                  <td className="py-1.5 px-2 text-right font-bold" data-testid={`emp-total-${e.employee_code}`}>{fmtNum(e.monthly_total)}</td>
                  {canEdit && (
                    <td className="py-1.5 px-2">
                      <button onClick={async () => { await api.delete(`/epbcs/employees/${e.id}`); load(); }}
                        data-testid={`emp-delete-${e.employee_code}`}
                        className="text-gray-400 hover:text-red-600"><Trash size={13} /></button>
                    </td>
                  )}
                </tr>
              ))}
              {data.employees.length === 0 && (
                <tr><td colSpan={8 + data.salary_accounts.length} className="py-6 text-center text-gray-400">
                  No employees for this POV yet.
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

// ----------------------------------------------------------- New hires -----
const HiresTab = () => {
  const { dims, pov, setPov, data, error, load } = useWfData("/epbcs/new-hires/list");
  const [draft, setDraft] = useState(null);
  if (!dims || !pov) return <p className="text-sm text-gray-400">Loading masters…</p>;
  if (error) return <p className="text-sm text-red-600" data-testid="hires-error">{error}</p>;
  const canEdit = data && (data.perm === "input" || data.perm === "full");

  const save = async () => {
    await api.post("/epbcs/new-hires", { pov, ...draft, headcounts: +draft.headcounts || 1 });
    setDraft(null);
    load();
  };

  return (
    <div className="space-y-4" data-testid="wf-hires-tab">
      <PovBar testid="pov-wf_hires" pov={pov} setPov={setPov} fields={capexPovFields(dims)} />
      <p className="text-[11px] text-gray-500">
        Compensation is auto-priced from the Grade pay scale, overridden by the Position pay scale where defined, × headcount from the start month.
      </p>
      {canEdit && !draft && (
        <button onClick={() => setDraft({ cost_centre: dims.cost_centre?.[0]?.code || "",
          position: dims.position?.[0]?.code || "", grade: dims.grade?.[0]?.code || "",
          start_date: "", nationality_type: "National", employee_category: "Permanent", headcounts: 1 })}
          data-testid="new-hire-btn"
          className="inline-flex items-center gap-1.5 bg-[#0020C2] text-white px-3 py-2 text-[11px] font-bold uppercase tracking-wider rounded">
          <Plus size={13} weight="bold" /> New hire request
        </button>
      )}
      {draft && (
        <div className="rounded-xl border border-[#0020C2]/30 bg-blue-50/40 p-4" data-testid="hire-draft">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Field label="Cost Centre">
              <Select value={draft.cost_centre} data-testid="hire-cc" onChange={(e) => setDraft({ ...draft, cost_centre: e.target.value })}>
                {(dims.cost_centre || []).map((c) => <option key={c.code} value={c.code}>{c.code} — {c.name}</option>)}
              </Select>
            </Field>
            <Field label="Position">
              <Select value={draft.position} data-testid="hire-position" onChange={(e) => setDraft({ ...draft, position: e.target.value })}>
                {(dims.position || []).map((p) => <option key={p.code} value={p.code}>{p.code} — {p.name}</option>)}
              </Select>
            </Field>
            <Field label="Grade">
              <Select value={draft.grade} data-testid="hire-grade" onChange={(e) => setDraft({ ...draft, grade: e.target.value })}>
                {(dims.grade || []).map((g) => <option key={g.code} value={g.code}>{g.code} — {g.name}</option>)}
              </Select>
            </Field>
            <Field label="Start Date"><Input type="date" data-testid="hire-start" value={draft.start_date}
              onChange={(e) => setDraft({ ...draft, start_date: e.target.value })} /></Field>
            <Field label="Nationality Type">
              <Select value={draft.nationality_type} onChange={(e) => setDraft({ ...draft, nationality_type: e.target.value })}>
                <option>National</option><option>Expat</option>
              </Select>
            </Field>
            <Field label="Employee Category">
              <Select value={draft.employee_category} data-testid="hire-category" onChange={(e) => setDraft({ ...draft, employee_category: e.target.value })}>
                {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
              </Select>
            </Field>
            <Field label="Headcounts"><Input type="number" data-testid="hire-headcounts" value={draft.headcounts}
              onChange={(e) => setDraft({ ...draft, headcounts: e.target.value })} /></Field>
          </div>
          <div className="mt-3 flex gap-2 justify-end">
            <button onClick={() => setDraft(null)} className="border border-gray-300 text-gray-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded">Cancel</button>
            <Btn onClick={save} disabled={!draft.start_date} data-testid="hire-save">Save request</Btn>
          </div>
        </div>
      )}
      {!data ? <p className="text-sm text-gray-400">Loading…</p> : (
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm overflow-x-auto">
          <table className="text-[12px] w-full">
            <thead>
              <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-gray-500 border-b border-gray-200 bg-gray-50">
                <th className="py-2 px-3">Cost Centre</th><th className="py-2 px-2">Position</th>
                <th className="py-2 px-2">Grade</th><th className="py-2 px-2">Start</th>
                <th className="py-2 px-2">Nationality</th><th className="py-2 px-2">Category</th>
                <th className="py-2 px-2 text-right">Headcounts</th>
                {data.salary_accounts.map((a) => <th key={a.code} className="py-2 px-2 text-right min-w-[90px]">{a.name}</th>)}
                <th className="py-2 px-2 text-right">Monthly Total</th>
                <th className="py-2 px-2 text-right">Active Months</th>
                {canEdit && <th className="w-8" />}
              </tr>
            </thead>
            <tbody>
              {data.hires.map((h) => (
                <tr key={h.id} className="border-b border-gray-100" data-testid={`hire-row-${h.id}`}>
                  <td className="py-1.5 px-3">{h.cost_centre}</td>
                  <td className="py-1.5 px-2">{h.position}</td>
                  <td className="py-1.5 px-2">{h.grade}</td>
                  <td className="py-1.5 px-2 whitespace-nowrap">{h.start_date}</td>
                  <td className="py-1.5 px-2">{h.nationality_type}</td>
                  <td className="py-1.5 px-2">{h.employee_category}</td>
                  <td className="py-1.5 px-2 text-right font-semibold">{fmtNum(h.headcounts)}</td>
                  {data.salary_accounts.map((a) => (
                    <td key={a.code} className="py-1.5 px-2 text-right text-[#0020C2]">{fmtNum(h.compensation?.[a.code] || 0)}</td>
                  ))}
                  <td className="py-1.5 px-2 text-right font-bold" data-testid={`hire-total-${h.id}`}>{fmtNum(h.monthly_total)}</td>
                  <td className="py-1.5 px-2 text-right">{h.active_months}</td>
                  {canEdit && (
                    <td className="py-1.5 px-2">
                      <button onClick={async () => { await api.delete(`/epbcs/new-hires/${h.id}`); load(); }}
                        data-testid={`hire-delete-${h.id}`}
                        className="text-gray-400 hover:text-red-600"><Trash size={13} /></button>
                    </td>
                  )}
                </tr>
              ))}
              {data.hires.length === 0 && (
                <tr><td colSpan={10 + data.salary_accounts.length} className="py-6 text-center text-gray-400">
                  No hire requests for this POV yet.
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};

// ----------------------------------------------------------- Pay scales ----
const ScalesTab = () => {
  const dims = useDims();
  const [scaleType, setScaleType] = useState("grade");
  const [scales, setScales] = useState(null);
  const [accounts, setAccounts] = useState([]);
  const [error, setError] = useState(null);
  const [edited, setEdited] = useState({});

  useEffect(() => {
    api.get("/epbcs/dimensions?dim_type=account").then((r) =>
      setAccounts(r.data.filter((a) => a.attrs?.budget_method === "workforce")));
  }, []);
  const load = () => {
    setError(null);
    api.get(`/epbcs/pay-scales?scale_type=${scaleType}`)
      .then((r) => { setScales(r.data); setEdited({}); })
      .catch((e) => setError(e?.response?.data?.detail || e.message));
  };
  useEffect(load, [scaleType]); // eslint-disable-line

  if (error) return <p className="text-sm text-red-600" data-testid="scales-error">{error}</p>;
  if (!dims || !scales) return <p className="text-sm text-gray-400">Loading…</p>;

  const codes = (dims[scaleType] || []).map((d) => d.code);
  const key = (c, cat) => `${c}|${cat}`;
  const getRates = (c, cat) => edited[key(c, cat)] ||
    scales.find((s) => s.code === c && s.employee_category === cat)?.rates || {};

  const saveCell = async (c, cat) => {
    await api.post("/epbcs/pay-scales", { scale_type: scaleType, code: c,
      employee_category: cat, rates: getRates(c, cat) });
    load();
  };

  return (
    <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5 space-y-4" data-testid="wf-scales-tab">
      <div className="flex gap-2">
        {[["grade", "Grade Pay Scale"], ["position", "Position Pay Scale"]].map(([k, l]) => (
          <button key={k} onClick={() => setScaleType(k)} data-testid={`scale-type-${k}`}
            className={`px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded border transition-colors ${
              scaleType === k ? "border-[#0020C2] text-[#0020C2] bg-blue-50" : "border-gray-300 text-gray-600"
            }`}>{l}</button>
        ))}
      </div>
      <table className="text-[12px] w-full">
        <thead>
          <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-gray-500 border-b border-gray-200">
            <th className="py-2 pr-3">{scaleType === "grade" ? "Grade" : "Position"}</th>
            <th className="py-2 pr-3">Category</th>
            {accounts.map((a) => <th key={a.code} className="py-2 px-2 text-right min-w-[110px]">{a.name} / mo</th>)}
            <th className="w-16" />
          </tr>
        </thead>
        <tbody>
          {codes.flatMap((c) => CATEGORIES.map((cat) => {
            const rates = getRates(c, cat);
            const dirty = !!edited[key(c, cat)];
            return (
              <tr key={key(c, cat)} className="border-b border-gray-100" data-testid={`scale-row-${c}-${cat}`}>
                <td className="py-1.5 pr-3 font-mono font-semibold">{c}</td>
                <td className="py-1.5 pr-3">{cat}</td>
                {accounts.map((a) => (
                  <td key={a.code} className="py-1 px-1 text-right">
                    <input type="number" value={rates[a.code] ?? ""} data-testid={`scale-${c}-${cat}-${a.code}`}
                      onChange={(e) => setEdited({ ...edited, [key(c, cat)]: { ...rates, [a.code]: +e.target.value || 0 } })}
                      className="w-24 border border-gray-200 px-1 py-0.5 text-[11px] text-right rounded" />
                  </td>
                ))}
                <td className="py-1.5 px-2">
                  <button onClick={() => saveCell(c, cat)} disabled={!dirty} data-testid={`scale-save-${c}-${cat}`}
                    className={dirty ? "text-[#0020C2]" : "text-gray-300"}><FloppyDisk size={15} weight="bold" /></button>
                </td>
              </tr>
            );
          }))}
        </tbody>
      </table>
    </div>
  );
};

// -------------------------------------------------------------- Review -----
const WfReviewTab = () => {
  const { dims, pov, setPov, data, error } = useWfData("/epbcs/workforce-review");
  if (!dims || !pov) return <p className="text-sm text-gray-400">Loading masters…</p>;
  if (error) return <p className="text-sm text-red-600" data-testid="wf-review-error">{error}</p>;
  return (
    <div className="space-y-4" data-testid="wf-review-tab">
      <PovBar testid="pov-wf_review" pov={pov} setPov={setPov} fields={capexPovFields(dims)} />
      {!data ? <p className="text-sm text-gray-400">Loading…</p> : (
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm overflow-x-auto">
          <table className="text-[12px] w-full">
            <thead>
              <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-gray-500 border-b border-gray-200 bg-gray-50">
                <th className="py-2 px-3 min-w-[150px]">Salary Account</th><th className="py-2 px-2">Measure</th>
                <th className="py-2 px-2 text-right">Total</th>
                {data.months.map((m) => <th key={m} className="py-2 px-2 text-right min-w-[70px] whitespace-nowrap">{fmtMonth(m)}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.rows.flatMap((r) => [["existing", "Existing"], ["new_hires", "New Hires"], ["total", "Total"]].map(([k, l]) => (
                <tr key={`${r.account}-${k}`} className={`border-b border-gray-100 ${k === "total" ? "bg-gray-50 font-bold" : ""}`}
                  data-testid={`wf-review-${r.account}-${k}`}>
                  <td className="py-1.5 px-3">{k === "existing" ? `${r.account} — ${r.name}` : ""}</td>
                  <td className={`py-1.5 px-2 text-[10px] font-bold uppercase ${k === "new_hires" ? "text-[#0020C2]" : k === "total" ? "" : "text-gray-500"}`}>{l}</td>
                  <td className="py-1.5 px-2 text-right font-semibold">
                    {fmtNum(Object.values(r[k] || {}).reduce((s, v) => s + v, 0))}
                  </td>
                  {data.months.map((m) => (
                    <td key={m} className={`py-1.5 px-2 text-right whitespace-nowrap ${r[k]?.[m] ? "" : "text-gray-300"}`}>
                      {fmtNum(r[k]?.[m] || 0)}
                    </td>
                  ))}
                </tr>
              )))}
              {data.rows.length === 0 && (
                <tr><td colSpan={3 + data.months.length} className="py-6 text-center text-gray-400">
                  No workforce salary accounts configured (Budget Method = workforce).
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
