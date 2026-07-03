/**
 * EPBCS Phase 5 — Planning Dashboards (recharts).
 */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import {
  ResponsiveContainer, ComposedChart, Bar, Line, XAxis, YAxis,
  Tooltip, Legend, CartesianGrid, AreaChart, Area,
} from "recharts";
import { PovBar, useDims, fmtMonth, fmtNum } from "./povUtils";
import { useCapexPov, capexPovFields } from "./CapexSection";

const KPIS = [
  ["revenue", "Total Revenue", "#0020C2"],
  ["opex", "Operating Expenses", "#b45309"],
  ["workforce", "Workforce Costs", "#b45309"],
  ["depreciation", "Depreciation", "#b45309"],
  ["capex", "CapEx Investment", "#374151"],
  ["net_income", "Net Income", "#15803d"],
];

export default function DashboardsSection() {
  const dims = useDims();
  const [pov, setPov] = useCapexPov(dims);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!pov) return;
    setError(null);
    api.post("/epbcs/dashboard", { pov })
      .then((r) => setData(r.data))
      .catch((e) => { setData(null); setError(e?.response?.data?.detail || e.message); });
  }, [pov]); // eslint-disable-line

  if (!dims || !pov) return <p className="text-sm text-gray-400">Loading masters…</p>;
  if (error) return <p className="text-sm text-red-600" data-testid="dashboard-error">{error}</p>;
  if (!data) return <p className="text-sm text-gray-400">Loading dashboard…</p>;

  const chart = data.series.map((s) => ({ ...s, label: fmtMonth(s.month) }));

  return (
    <div className="space-y-5" data-testid="epbcs-dashboards-section">
      <PovBar testid="pov-dashboard" pov={pov} setPov={setPov} fields={capexPovFields(dims)} />

      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-3">
        {KPIS.map(([k, label, color]) => (
          <div key={k} className="rounded-xl border border-gray-200 bg-white shadow-sm p-4" data-testid={`kpi-${k}`}>
            <div className="text-[9px] tracking-[0.2em] uppercase font-bold text-gray-500">{label}</div>
            <div className="mt-1 text-lg font-bold" style={{ color }}>{fmtNum(data.kpis[k])}</div>
            <div className="text-[10px] text-gray-400">budget window</div>
          </div>
        ))}
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-4" data-testid="kpi-headcount">
          <div className="text-[9px] tracking-[0.2em] uppercase font-bold text-gray-500">Headcount</div>
          <div className="mt-1 text-lg font-bold text-[#0020C2]">
            {fmtNum(data.kpis.headcount)}<span className="text-[11px] font-semibold text-green-700"> +{fmtNum(data.kpis.new_headcount)} new</span>
          </div>
          <div className="text-[10px] text-gray-400">existing + hires</div>
        </div>
      </div>

      <div className="grid lg:grid-cols-2 gap-5">
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5" data-testid="chart-rev-vs-exp">
          <h3 className="font-bold tracking-tight mb-3">Revenue vs Expenses vs Net Income</h3>
          <ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="label" tick={{ fontSize: 10 }} interval={2} />
              <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`} />
              <Tooltip formatter={(v) => fmtNum(v)} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="revenue" name="Revenue" fill="#0020C2" radius={[2, 2, 0, 0]} />
              <Bar dataKey="opex" name="OpEx" stackId="exp" fill="#f59e0b" radius={[0, 0, 0, 0]} />
              <Bar dataKey="workforce" name="Workforce" stackId="exp" fill="#fbbf24" />
              <Bar dataKey="depreciation" name="Depreciation" stackId="exp" fill="#fde68a" radius={[2, 2, 0, 0]} />
              <Line dataKey="net_income" name="Net Income" stroke="#15803d" strokeWidth={2} dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5" data-testid="chart-capex">
          <h3 className="font-bold tracking-tight mb-3">CapEx Investment Pipeline</h3>
          <ResponsiveContainer width="100%" height={280}>
            <AreaChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="label" tick={{ fontSize: 10 }} interval={2} />
              <YAxis tick={{ fontSize: 10 }} tickFormatter={(v) => `${(v / 1000).toFixed(0)}k`} />
              <Tooltip formatter={(v) => fmtNum(v)} />
              <Area dataKey="capex" name="CapEx" stroke="#0020C2" fill="#0020C2" fillOpacity={0.12} strokeWidth={2} />
              <Area dataKey="depreciation" name="Depreciation" stroke="#b45309" fill="#b45309" fillOpacity={0.08} strokeWidth={1.5} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
