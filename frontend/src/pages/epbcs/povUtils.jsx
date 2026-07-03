/**
 * Shared POV bar + dimension loading for EPBCS budgeting forms.
 */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";

export function useDims() {
  const [dims, setDims] = useState(null);
  useEffect(() => {
    api.get("/epbcs/dimensions").then((r) => {
      const g = {};
      r.data.forEach((d) => { (g[d.dim_type] = g[d.dim_type] || []).push(d); });
      setDims(g);
    });
  }, []);
  return dims;
}

export function defaultPov(dims, keys) {
  const first = (t) => dims[t]?.[0]?.code || "";
  const map = { entity: "entity", division: "division", cost_centre: "cost_centre",
    currency: "currency", scenario: "scenario", version: "version" };
  const pov = {};
  keys.forEach((k) => { pov[k] = first(map[k]); });
  return pov;
}

export function PovBar({ fields, pov, setPov, testid }) {
  return (
    <div className="flex flex-wrap gap-3 rounded-xl border border-gray-200 bg-white shadow-sm p-4" data-testid={testid}>
      <div className="self-center text-[10px] tracking-[0.2em] uppercase font-bold text-gray-400 pr-1">POV</div>
      {fields.map((f) => (
        <label key={f.k} className="min-w-[150px]">
          <div className="text-[9px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-1">{f.label}</div>
          <select value={pov[f.k] || ""} onChange={(e) => setPov({ ...pov, [f.k]: e.target.value })}
            data-testid={`${testid}-${f.k}`}
            className="w-full border border-gray-300 px-2 py-1 text-[12px] bg-white rounded">
            {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        </label>
      ))}
    </div>
  );
}

export const dimOptions = (dims, type) =>
  (dims?.[type] || []).map((d) => ({ value: d.code, label: `${d.code} — ${d.name}` }));

export const fmtMonth = (m) => {
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${names[+m.slice(5, 7) - 1]}-${m.slice(2, 4)}`;
};

export const fmtNum = (v) =>
  (v === null || v === undefined || v === "") ? "—" :
    Number(v).toLocaleString(undefined, { maximumFractionDigits: 0 });

export function ExportButton({ report, pov }) {
  const [busy, setBusy] = useState(false);
  const download = async () => {
    setBusy(true);
    try {
      const res = await api.post("/epbcs/export", { report, pov }, { responseType: "blob" });
      const url = URL.createObjectURL(res.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${report}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } finally { setBusy(false); }
  };
  return (
    <button onClick={download} disabled={busy} data-testid={`export-${report}`}
      className="inline-flex items-center gap-1.5 border border-[#1F6B4A] text-[#1F6B4A] px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded hover:bg-green-50 disabled:opacity-50">
      <svg width="12" height="12" viewBox="0 0 256 256" fill="currentColor"><path d="M224,152v56a16,16,0,0,1-16,16H48a16,16,0,0,1-16-16V152a8,8,0,0,1,16,0v56H208V152a8,8,0,0,1,16,0Zm-101.66,5.66a8,8,0,0,0,11.32,0l40-40a8,8,0,0,0-11.32-11.32L136,132.69V40a8,8,0,0,0-16,0v92.69L93.66,106.34a8,8,0,0,0-11.32,11.32Z"/></svg>
      {busy ? "Exporting…" : "Export to Excel"}
    </button>
  );
}
