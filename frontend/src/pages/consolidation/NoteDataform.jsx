/** Consolidation — generic Notes/Dataform viewer: renders ANY DF-xx/Note template
 * returned by the backend's metadata-driven engine (opening/movement/closing rows,
 * category or current-vs-comparative columns, auto Total column). */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { FloppyDisk, PaperPlaneTilt } from "@phosphor-icons/react";
import { fmtNum } from "./common";

export default function NoteDataform({ code, pov }) {
  const [data, setData] = useState(null);
  const [edits, setEdits] = useState({});
  const [saving, setSaving] = useState(false);

  const load = () => {
    if (!code || !pov.entity || !pov.scenario || !pov.year || !pov.period) return;
    api.get(`/consolidation/dataforms/${code}`, { params: pov }).then((r) => { setData(r.data); setEdits({}); });
  };
  useEffect(() => { load(); }, [code, pov.entity, pov.scenario, pov.year, pov.period]); // eslint-disable-line

  if (!data) return <p className="text-sm text-slate-400 p-4">Select a Period to load this note…</p>;

  const valueFor = (colKey, rowKey) => {
    const edited = edits[colKey]?.[rowKey];
    if (edited !== undefined) return edited;
    return data.values[colKey]?.[rowKey] ?? "";
  };
  const setVal = (colKey, rowKey, v) => setEdits((e) => ({ ...e, [colKey]: { ...(e[colKey] || {}), [rowKey]: v } }));

  const persist = async (submit) => {
    setSaving(true);
    try {
      const rowType = Object.fromEntries(data.rows.map((r) => [r.key, r.type]));
      const values = {};
      Object.entries(edits).forEach(([col, rows]) => {
        values[col] = {};
        Object.entries(rows).forEach(([k, v]) => { values[col][k] = rowType[k] === "ST" ? v : (+v || 0); });
      });
      // merge with existing stored values so unedited cells aren't lost
      const merged = {};
      data.columns.filter((c) => !c.readonly).forEach((c) => {
        merged[c.key] = { ...(data.values[c.key] || {}), ...(values[c.key] || {}) };
      });
      await api.post(`/consolidation/dataforms/${code}`, { ...pov, values: merged, submit });
      toast.success(submit ? "Note submitted" : "Note saved as draft");
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
    finally { setSaving(false); }
  };

  const locked = ["Approved", "Locked"].includes(data.status);

  return (
    <div className="space-y-3" data-testid={`cons-note-${code}`}>
      <div className="flex items-center justify-between flex-wrap gap-2">
        <div>
          <span className="text-[10px] uppercase font-bold tracking-[0.15em] text-slate-400">Note {data.note_no} · {code}</span>
          <h3 className="text-[15px] font-semibold text-[#0F172A]">{data.title}</h3>
        </div>
        <span className={`px-2 py-0.5 rounded-sm font-bold uppercase tracking-wider text-[10px] ${
          data.status === "Draft" ? "bg-slate-100 text-slate-500" : data.status === "Submitted" ? "bg-amber-100 text-amber-800" : "bg-green-100 text-green-800"}`}
          data-testid={`cons-note-status-${code}`}>{data.status}</span>
      </div>
      <div className="overflow-x-auto border border-slate-200 rounded-sm">
        <table className="text-[12px] w-full">
          <thead>
            <tr className="text-left text-[9px] tracking-[0.1em] uppercase text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="py-2 px-2 min-w-[220px]">Line Item</th>
              {data.columns.map((c) => <th key={c.key} className="py-2 px-2 text-right whitespace-nowrap">{c.label}</th>)}
              {data.add_total && <th className="py-2 px-2 text-right">Total</th>}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row) => row.type === "HEADING" ? (
              <tr key={row.key} className="bg-slate-50"><td colSpan={data.columns.length + 1 + (data.add_total ? 1 : 0)} className="py-1.5 px-2 font-bold text-[11px] uppercase text-slate-500">{row.label}</td></tr>
            ) : (
              <tr key={row.key} className="border-b border-slate-100" data-testid={`cons-note-row-${code}-${row.key}`}>
                <td className="py-1.5 px-2">{row.label}{row.type === "ST" && <span className="ml-1 text-[9px] text-slate-400">(text)</span>}</td>
                {data.columns.map((col) => (
                  <td key={col.key} className="py-1.5 px-2 text-right">
                    {row.editable && !col.readonly && !locked ? (
                      row.type === "ST" ? (
                        <input data-testid={`cons-note-input-${code}-${row.key}-${col.key}`} value={valueFor(col.key, row.key)}
                          onChange={(e) => setVal(col.key, row.key, e.target.value)}
                          className="w-40 border border-slate-200 px-1.5 py-0.5 text-[12px] rounded-sm text-left" />
                      ) : (
                        <input type="number" data-testid={`cons-note-input-${code}-${row.key}-${col.key}`} value={valueFor(col.key, row.key)}
                          onChange={(e) => setVal(col.key, row.key, e.target.value)}
                          className="w-24 border border-slate-200 px-1.5 py-0.5 text-[12px] rounded-sm text-right" />
                      )
                    ) : (
                      <span className={row.type === "SC" ? "font-semibold" : ""}>{row.type === "ST" ? (valueFor(col.key, row.key) || "—") : fmtNum(valueFor(col.key, row.key))}</span>
                    )}
                  </td>
                ))}
                {data.add_total && <td className="py-1.5 px-2 text-right font-semibold">{fmtNum(data.total_column?.[row.key])}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!locked && (
        <div className="flex justify-end gap-2">
          <button onClick={() => persist(false)} disabled={saving} data-testid={`cons-note-save-${code}`}
            className="inline-flex items-center gap-1.5 border border-slate-300 text-slate-600 px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded hover:border-[#0B1E3F] disabled:opacity-50">
            <FloppyDisk size={12} /> Save draft
          </button>
          <button onClick={() => persist(true)} disabled={saving} data-testid={`cons-note-submit-${code}`}
            className="inline-flex items-center gap-1.5 bg-[#0B1E3F] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded hover:bg-[#172E5D] disabled:opacity-50">
            <PaperPlaneTilt size={12} /> Submit
          </button>
        </div>
      )}
    </div>
  );
}
