/** Consolidation module — shared UI kit (reuses EPBCS's small kit) + POV bar. */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";

export { Field, Input, Select, Card, Btn, ACCENT } from "../epbcs/common";

export const fmtNum = (v) =>
  (v === null || v === undefined || v === "") ? "—" :
    Number(v).toLocaleString(undefined, { maximumFractionDigits: 2 });

export function usePeriodOptions() {
  const [periods, setPeriods] = useState([]);
  const [reversalPeriods, setReversalPeriods] = useState([]);
  useEffect(() => { api.get("/consolidation/period-options").then((r) => { setPeriods(r.data.periods); setReversalPeriods(r.data.reversal_periods); }); }, []);
  return { periods, reversalPeriods };
}

export function useYearOptions() {
  const [years, setYears] = useState([]);
  useEffect(() => { api.get("/consolidation/year-options").then((r) => setYears(r.data.years)); }, []);
  return years;
}

export async function uploadAttachment(file) {
  const fd = new FormData();
  fd.append("file", file);
  const { data } = await api.post("/consolidation/attachments", fd, { headers: { "Content-Type": "multipart/form-data" } });
  return data; // { id, name, url }
}

export function ConsPovBar({ entities, scenarios, pov, setPov, periods, years, testid = "cons-pov-bar" }) {
  useEffect(() => {
    if (years && years.length && !pov.year) {
      const current = String(new Date().getFullYear());
      setPov((p) => ({ ...p, year: years.includes(current) ? current : years[0] }));
    }
  }, [years]); // eslint-disable-line
  useEffect(() => {
    if (periods && periods.length && !pov.period) {
      setPov((p) => ({ ...p, period: periods[0] }));
    }
  }, [periods]); // eslint-disable-line
  const field = (k, label, options) => (
    <label key={k} className="flex flex-col px-4 min-w-[130px] shrink-0">
      <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">{label}</span>
      {options ? (
        <select value={pov[k] || ""} onChange={(e) => setPov({ ...pov, [k]: e.target.value })}
          data-testid={`${testid}-${k}`}
          className="text-[13px] font-semibold text-[#0B1E3F] bg-transparent border-0 p-0 pr-5 focus:ring-0 outline-none cursor-pointer hover:text-[#C8A24B] transition-colors">
          {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      ) : (
        <input value={pov[k] || ""} onChange={(e) => setPov({ ...pov, [k]: e.target.value })}
          data-testid={`${testid}-${k}`} placeholder={label}
          className="text-[13px] font-semibold text-[#0B1E3F] bg-transparent border-0 p-0 w-20 focus:ring-0 outline-none" />
      )}
    </label>
  );
  return (
    <div className="bg-white border border-slate-200 rounded-sm shadow-sm px-4 py-2.5 flex items-center divide-x divide-slate-200 overflow-x-auto" data-testid={testid}>
      <div className="pr-4 text-[10px] uppercase font-bold tracking-[0.2em] text-slate-400 shrink-0 self-center">POV</div>
      {field("entity", "Entity", (entities || []).map((e) => ({ value: e.code, label: `${e.code} — ${e.name}` })))}
      {scenarios !== undefined && field("scenario", "Scenario", (scenarios || []).map((s) => ({ value: s.code, label: `${s.code} — ${s.name}` })))}
      {field("year", "Year", years ? years.map((y) => ({ value: y, label: y })) : undefined)}
      {field("period", "Period", periods ? periods.map((p) => ({ value: p, label: p })) : undefined)}
    </div>
  );
}

