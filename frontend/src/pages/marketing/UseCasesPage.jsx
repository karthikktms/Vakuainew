import React from "react";
import { useMarketing } from "@/components/marketing/MarketingLayout";
import { CaretDown, Check } from "@phosphor-icons/react";

const DOMAINS = [
  { id: "close", n: "01", c: "Close & Controllership", sub: "Month-end close, reconciliations, accruals, variance analysis",
    problem: "Close slips every month because checklists, recs, accruals and variance commentary are manual and scattered across spreadsheets and chat.",
    how: "Agent orchestrates your checklist, runs recs overnight, calculates accruals from history, drafts flux commentary and predicts close date daily.",
    output: "Live close dashboard, completed recs with exceptions, staged accrual JEs, variance memos and an audit trail on every task.",
    workflows: ["Close orchestration","Task management & checklists","Journal entry creation & validation","Accruals & provisions","Balance sheet reconciliation","Bank reconciliation","Intercompany reconciliation","Variance / flux analysis"],
    stats: [["3 days","Median close, down from 7–10"],["−40%","Controller time chasing status"],["95%","Bank txns auto-matched"],["100%","Tasks with audit evidence"]] },
  { id: "p2p", n: "02", c: "Procure to Pay", sub: "Invoice capture, matching, validation, payment controls",
    problem: "At scale, AP spends most time on the 15% of invoices that don't match. Duplicates slip through and GL coding is inconsistent.",
    how: "OCR extracts invoice data. Agent matches PO + GR, checks tolerances, auto-posts clean matches, blocks duplicates and fraud-screens payments.",
    output: "Auto-posted invoices with audit trail, an exception queue with AI resolutions, blocked duplicates and validated payment proposals.",
    workflows: ["Invoice capture & extraction","Invoice validation (PO / non-PO)","3-way matching","Duplicate detection","Vendor master validation","GL coding & classification","Payment proposal validation","Vendor spend analytics"],
    stats: [["78%","Invoices auto-posted"],["2 min","Exception resolution"],["~0","Duplicate payments"],["$180K","Recovered in Q1"]] },
  { id: "o2c", n: "03", c: "Order to Cash", sub: "Cash application, collections, disputes, revenue validation",
    problem: "Payments arrive without remittance, dunning is one-size-fits-all, disputes sit unclassified and credit exposure lives in a stale spreadsheet.",
    how: "Agent matches payments to invoices using AI-read remittance, prioritizes collections by risk, sends smart dunning and validates revenue against contracts.",
    output: "Applied cash with match evidence, prioritized collections worklist, dispute dashboard and credit scorecards with early warnings.",
    workflows: ["Cash application","Collections prioritization","Customer aging analysis","Dispute & deduction tracking","Revenue validation","Contract-based billing checks","Credit risk monitoring","AR anomaly detection"],
    stats: [["11 days","DSO reduction"],["85%","Payments auto-matched"],["3x","Faster dispute resolution"],["−60%","Manual cash-app effort"]] },
  { id: "treasury", n: "04", c: "Treasury & FP&A", sub: "Cash management, forecasting, scenario planning, working capital",
    problem: "Rolling forecast takes a week and is stale by the time the board sees it. Cash positioning is manual and next-day at best.",
    how: "Agent rebuilds the forecast nightly against actuals, auto-detects variance drivers, consolidates cash positions in real time and models scenarios.",
    output: "Daily refreshed forecast, auto-written variance commentary, a scenario library with cash impact and a real-time cash dashboard.",
    workflows: ["Cash position tracking","Cash flow forecasting","Bank reconciliation","Liquidity monitoring","Budget vs actual analysis","Forecast variance analysis","Scenario planning","Working capital analysis"],
    stats: [["5→1","Analyst-days per cycle"],["Daily","Forecast freshness"],["12pts","MAPE improvement"],["Real-time","Cash visibility"]] },
  { id: "tax", n: "05", c: "Tax & Compliance", sub: "Tax code validation, regulatory reporting, compliance monitoring",
    problem: "Tax codes are assigned inconsistently, compliance checks are periodic not continuous, and regulatory changes surface after filing.",
    how: "Agent validates tax codes at the point of transaction, monitors compliance rules continuously and tracks regulatory changes to affected processes.",
    output: "Tax code validation report, VAT exception log, a continuous compliance dashboard and an audit-readiness scorecard.",
    workflows: ["Tax code validation","Sales tax / VAT checks","Compliance rule validation","Regulatory reporting support","Audit readiness checks","Transaction compliance monitoring","Exception identification"],
    stats: [["99.2%","Tax code accuracy"],["Continuous","Compliance, from quarterly"],["−65%","Audit prep time"],["0","Filing corrections"]] },
  { id: "reporting", n: "06", c: "Reporting & Analytics", sub: "Financial reports, KPI dashboards, ad-hoc queries",
    problem: "Reports are built manually in Excel, dashboards break when one person is out, and ad-hoc CFO questions take hours.",
    how: "Agent auto-generates period reports, maintains live KPI dashboards, answers ad-hoc questions in natural language and reconciles data across systems.",
    output: "Auto-generated financials with period comparisons, live KPI dashboards, a natural-language query interface and cross-system rec reports.",
    workflows: ["Financial report generation","KPI dashboards","Ad-hoc query (ask finance data)","Variance reporting","Trend analysis","Exception dashboards","Drill-down reporting","Cross-system reconciliation"],
    stats: [["−75%","Report prep time"],["<30s","Ad-hoc query response"],["Live","KPI dashboards"],["100%","Cross-system checks"]] },
];

export default function UseCasesPage() {
  const { openDemo } = useMarketing();
  const [open, setOpen] = React.useState("close");

  return (
    <>
      <section className="border-b border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-20 lg:py-28">
          <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#555] font-semibold mb-6">Use cases — deep dives</div>
          <h1 className="text-5xl sm:text-6xl font-bold tracking-tighter leading-[1.03] max-w-4xl">AI agents that execute <span className="text-[#0020C2]">your finance workflows</span></h1>
          <p className="mt-6 text-lg text-[#555] max-w-2xl">End-to-end execution with accuracy, control and trust — across every finance domain, on Oracle Fusion, Oracle EBS, Dynamics 365 and IFS.</p>
        </div>
      </section>

      <section className="py-16 sm:py-24">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 grid lg:grid-cols-[260px_1fr] gap-12">
          {/* side nav */}
          <aside className="hidden lg:block">
            <div className="sticky top-24 space-y-1">
              {DOMAINS.map((d) => (
                <button key={d.id} onClick={() => setOpen(d.id)} data-testid={`uc-nav-${d.id}`}
                  className={`w-full text-left px-4 py-3 text-sm border-l-2 transition-colors ${open === d.id ? "border-[#0020C2] text-[#0020C2] bg-[#f8f9fa] font-semibold" : "border-transparent text-[#555] hover:text-[#111]"}`}>
                  <span className="font-mono text-xs mr-2">{d.n}</span>{d.c}
                </button>
              ))}
            </div>
          </aside>

          {/* accordion */}
          <div className="border-t border-[#e5e5e5]">
            {DOMAINS.map((d) => {
              const isOpen = open === d.id;
              return (
                <div key={d.id} className="border-b border-[#e5e5e5]">
                  <button onClick={() => setOpen(isOpen ? "" : d.id)} data-testid={`uc-toggle-${d.id}`}
                    className="w-full flex items-center justify-between gap-4 py-6 text-left">
                    <div className="flex items-baseline gap-4">
                      <span className="font-mono text-sm text-[#0020C2]">{d.n}</span>
                      <span>
                        <span className="block text-2xl font-bold tracking-tight">{d.c}</span>
                        <span className="block text-sm text-[#555] mt-0.5">{d.sub}</span>
                      </span>
                    </div>
                    <CaretDown size={20} weight="bold" className={`shrink-0 transition-transform ${isOpen ? "rotate-180" : ""} text-[#555]`} />
                  </button>
                  {isOpen && (
                    <div className="pb-10 grid lg:grid-cols-2 gap-8" data-testid={`uc-panel-${d.id}`}>
                      <div className="space-y-5">
                        {[["Problem", d.problem],["How it works", d.how],["Output", d.output]].map(([h, t]) => (
                          <div key={h}>
                            <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-[#0020C2] font-semibold">{h}</div>
                            <p className="text-sm text-[#555] mt-1.5 leading-relaxed">{t}</p>
                          </div>
                        ))}
                        <div>
                          <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-[#0020C2] font-semibold">Workflows covered</div>
                          <div className="flex flex-wrap gap-2 mt-2">
                            {d.workflows.map((w) => (<span key={w} className="text-xs border border-[#e5e5e5] px-2.5 py-1 font-mono text-[#555]">{w}</span>))}
                          </div>
                        </div>
                      </div>
                      <div className="grid grid-cols-2 gap-px bg-[#e5e5e5] border border-[#e5e5e5] self-start">
                        {d.stats.map(([n, l]) => (
                          <div key={l} className="bg-white p-6"><div className="font-mono font-bold text-3xl text-[#0020C2]">{n}</div><div className="text-xs text-[#555] mt-1">{l}</div></div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </section>

      <div className="border-t border-[#e5e5e5] bg-[#111111] text-white">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-20 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
          <div>
            <h2 className="text-3xl font-bold tracking-tight">See how this works in your environment</h2>
            <p className="text-white/70 mt-2">We plug into a sandbox of your ERP, run one workflow end-to-end on your data, and send you the output.</p>
          </div>
          <button onClick={openDemo} data-testid="usecases-cta-demo" className="bg-white text-[#111] px-6 py-3 font-semibold whitespace-nowrap inline-flex items-center gap-2"><Check size={18} weight="bold" className="text-[#0020C2]" /> Book a working session</button>
        </div>
      </div>
    </>
  );
}
