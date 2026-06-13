import React, { useEffect, useState } from "react";
import api, { fmt, fmtDate } from "@/lib/api";
import { PageHeader } from "@/components/layout/PageHeader";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, LineChart, Line } from "recharts";
import { ArrowUpRight, ArrowDownRight, Sparkle } from "@phosphor-icons/react";
import { useErp } from "@/context/ErpContext";

const OracleProfileBanner = () => {
  const { profile, setSetupOpen } = useErp();
  if (!profile || profile.configured) return null;
  return (
    <div data-testid="oracle-profile-banner"
      className="flex items-start justify-between gap-4 border border-[#EAB308] bg-yellow-50 px-4 py-3">
      <div className="flex items-start gap-2.5">
        <Sparkle size={18} weight="fill" className="text-[#EAB308] mt-0.5 shrink-0" />
        <div>
          <div className="text-sm font-bold text-gray-900">Connect your Oracle Fusion profile</div>
          <div className="text-xs text-gray-600 mt-0.5">Set up your Oracle credentials and defaults (BU, Ledger, Legal Employer) to run ERP AI Agents under your own identity.</div>
        </div>
      </div>
      <button onClick={() => setSetupOpen(true)} data-testid="oracle-profile-banner-cta"
        className="shrink-0 bg-[#0020C2] text-white px-3 py-2 text-[11px] font-bold uppercase tracking-wider hover:bg-[#001AA3]">
        Set up now
      </button>
    </div>
  );
};

const KPI = ({ label, value, sub, testid, negative }) => (
  <div className="border border-gray-200 p-6 bg-white hover:-translate-y-0.5 hover:shadow-sm transition-all">
    <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">{label}</div>
    <div className={`mt-3 text-3xl font-black font-mono tracking-tight ${negative ? "text-[#DC2626]" : "text-gray-900"}`} data-testid={testid}>
      {value}
    </div>
    {sub && <div className="text-xs text-gray-500 mt-1">{sub}</div>}
  </div>
);

export default function DashboardPage() {
  const [data, setData] = useState(null);
  const [base, setBase] = useState("USD");

  useEffect(() => {
    api.get(`/dashboard?base_currency=${base}`).then(({ data }) => setData(data));
  }, [base]);

  const kpis = data?.kpis || {};
  const cashRows = data?.cash_by_currency || [];
  const recent = data?.recent_transactions || [];

  // Build a simple accrual trend mocked from recent accruals
  const accrualTrend = recent
    .filter((t) => t.txn_type === "interest_accrual")
    .slice(0, 12)
    .reverse()
    .map((t, i) => ({ idx: i + 1, amount: t.amount }));

  return (
    <div>
      <PageHeader
        eyebrow="Treasury Overview"
        title="Dashboard"
        subtitle="Consolidated position across deposits, loans, cash and FX."
        testid="dashboard-title"
        actions={
          <select
            data-testid="base-currency-select"
            translate="no"
            value={base}
            onChange={(e) => setBase(e.target.value)}
            className="border border-gray-300 px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-[#0020C2] notranslate"
          >
            {["USD", "EUR", "GBP", "AED", "INR"].map((c) => <option key={c} value={c} translate="no">{`Base: ${c}`}</option>)}
          </select>
        }
      />

      <div className="p-8 space-y-6">
        <OracleProfileBanner />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
          <KPI testid="kpi-total-fd" label="Total Fixed Deposits" value={fmt(kpis.total_fd, base)} sub="Principal across active FDs" />
          <KPI testid="kpi-total-loan" label="Total Loans" value={fmt(kpis.total_loan, base)} sub="Outstanding principal" />
          <KPI testid="kpi-total-cash" label="Net Cash Balance" value={fmt(kpis.total_cash, base)} sub="Across all bank accounts" />
          <KPI testid="kpi-collateral-locked" label="Collateral Locked" value={fmt(kpis.collateral_locked, base)} sub="Cash backing BGs & LCs" />
          <KPI testid="kpi-mtm-pnl" label="MTM PnL (recent)" value={fmt(kpis.mtm_pnl, base)} sub="Last revaluation cycle" negative={(kpis.mtm_pnl ?? 0) < 0} />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
          <div className="lg:col-span-3 border border-gray-200 bg-white p-6">
            <div className="flex items-center justify-between mb-4">
              <div>
                <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Cash Position</div>
                <h3 className="text-xl font-black tracking-tight mt-1">By Currency</h3>
              </div>
              <div className="text-xs font-mono text-gray-500">Native amounts</div>
            </div>
            {cashRows.length === 0 ? (
              <div className="text-sm text-gray-500 py-12 text-center border border-dashed border-gray-300">
                No bank accounts yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={cashRows} margin={{ top: 10, right: 10, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#F3F4F6" vertical={false} />
                  <XAxis dataKey="currency" stroke="#9CA3AF" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
                  <YAxis stroke="#9CA3AF" tick={{ fontSize: 11, fontFamily: "JetBrains Mono" }} />
                  <Tooltip contentStyle={{ borderRadius: 0, border: "1px solid #D1D5DB", fontSize: 12 }} />
                  <Bar dataKey="amount" fill="#0020C2" />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
          <div className="lg:col-span-2 border border-gray-200 bg-white p-6">
            <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Accrual Trend</div>
            <h3 className="text-xl font-black tracking-tight mt-1 mb-4">Recent Interest Accruals</h3>
            {accrualTrend.length === 0 ? (
              <div className="text-sm text-gray-500 py-12 text-center border border-dashed border-gray-300">
                Post an accrual to see trend.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height={220}>
                <LineChart data={accrualTrend}>
                  <CartesianGrid stroke="#F3F4F6" vertical={false} />
                  <XAxis dataKey="idx" stroke="#9CA3AF" tick={{ fontSize: 11 }} />
                  <YAxis stroke="#9CA3AF" tick={{ fontSize: 11 }} />
                  <Tooltip contentStyle={{ borderRadius: 0, border: "1px solid #D1D5DB", fontSize: 12 }} />
                  <Line type="monotone" dataKey="amount" stroke="#111827" strokeWidth={2} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            )}
            <div className="border-t border-gray-200 mt-4 pt-4">
              <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Total Accrued</div>
              <div className="text-2xl font-black font-mono mt-1" data-testid="kpi-accrued">{fmt(kpis.accrued_interest, base)}</div>
            </div>
          </div>
        </div>

        <div className="border border-gray-200 bg-white">
          <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
            <div>
              <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Ledger</div>
              <h3 className="text-xl font-black tracking-tight mt-0.5">Recent Transactions</h3>
            </div>
          </div>
          <table className="w-full text-sm" data-testid="recent-txn-table">
            <thead className="bg-gray-50">
              <tr className="text-left">
                {["Date", "Type", "Reference", "Description", "Amount", "Ccy"].map((h, i) => (
                  <th key={h} className={`px-4 py-3 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 border-b border-gray-300 ${i === 4 ? "text-right" : ""}`}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {recent.map((t) => (
                <tr key={t.id} className="border-b border-gray-100 hover:bg-gray-50">
                  <td className="px-4 py-3 font-mono text-xs">{fmtDate(t.value_date)}</td>
                  <td className="px-4 py-3"><span className="text-[10px] tracking-[0.15em] uppercase font-bold">{t.txn_type.replace(/_/g, " ")}</span></td>
                  <td className="px-4 py-3 font-mono text-xs">{t.reference || "—"}</td>
                  <td className="px-4 py-3 text-gray-700 truncate max-w-xs">{t.description}</td>
                  <td className={`px-4 py-3 text-right font-mono font-semibold ${t.amount < 0 ? "text-[#DC2626]" : ""}`}>
                    {(t.direction_sign < 0) ? <ArrowDownRight size={12} className="inline mr-1" /> : <ArrowUpRight size={12} className="inline mr-1" />}
                    {fmt(t.amount)}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">{t.currency}</td>
                </tr>
              ))}
              {recent.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-10 text-center text-sm text-gray-500">No transactions yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
