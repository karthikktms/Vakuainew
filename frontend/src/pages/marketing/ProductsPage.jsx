import React from "react";
import { Link } from "react-router-dom";
import { useMarketing } from "@/components/marketing/MarketingLayout";
import {
  ArrowRight, ArrowsClockwise, FileText, ShieldCheck, ChartLineUp, Robot, Check,
} from "@phosphor-icons/react";

const CAPS = [
  { icon: ArrowsClockwise, t: "Reconciliation AI", d: "Automatically match transactions across systems, flag exceptions, and resolve discrepancies without manual intervention — across bank statements, ledgers and intercompany accounts.",
    f: ["Multi-system transaction matching", "Exception detection & prioritization", "Auto-resolution rule engine", "Continuous reconciliation monitoring"] },
  { icon: FileText, t: "Document AI", d: "Extract, classify and process financial documents with AI precision — invoices, remittances, contracts and receipts — then push structured data directly to your ERP.",
    f: ["Automated invoice extraction", "Smart remittance capture & matching", "Contract key-term extraction", "Multi-format document recognition"] },
  { icon: ShieldCheck, t: "Compliance AI", d: "Monitor regulatory compliance automatically with real-time policy enforcement and exception flagging — SOX controls, expense policies, vendor limits and approval thresholds.",
    f: ["Automated regulatory monitoring", "Policy enforcement & validation", "Risk assessment & exception flagging", "Compliance reporting automation"] },
  { icon: ChartLineUp, t: "Analytics AI", d: "Transform raw financial data into actionable insight — variance narratives, trends and anomalies surfaced before they become problems, without a single manual query.",
    f: ["Variance analysis with AI narrative", "Trend & anomaly detection", "Predictive forecasting from live ERP data", "Custom KPI monitoring & alerting"] },
  { icon: Robot, t: "Automation AI", d: "Orchestrate end-to-end finance workflows — from routine AP processing to multi-entity close coordination — with human-in-the-loop controls.",
    f: ["End-to-end workflow orchestration", "Multi-system integration & handoffs", "Human-in-the-loop approval gates", "Exception routing & escalation"] },
];

const SUITE = [
  ["FP&A Agent", "Rolling forecasts, variance analysis and planning automation for CFO teams.", "10x faster reporting"],
  ["Close Automation", "Accelerate month-end close with task orchestration and automated journal entries.", "75% close time cut"],
  ["Reconciliation Agent", "AI matching and exception handling at scale — bank, intercompany and ledger.", "99%+ accuracy"],
  ["Document Processing", "Extract and process invoices, contracts and receipts with PO matching.", "1.2s per document"],
  ["AP Automation", "Payables from invoice receipt to payment, with 3-way match and approval routing.", "8x faster processing"],
  ["AR Automation", "Accelerate collections, automate cash application and improve DSO.", "35% DSO reduction"],
];

const Section = ({ children, className = "" }) => (
  <section className={`py-24 sm:py-32 ${className}`}><div className="max-w-7xl mx-auto px-6 lg:px-8">{children}</div></section>
);
const Eyebrow = ({ children }) => (<div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#0020C2] font-semibold">{children}</div>);

export default function ProductsPage() {
  const { openDemo } = useMarketing();
  return (
    <>
      <section className="border-b border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-20 lg:py-28">
          <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#555] font-semibold mb-6">End-to-end finance automation</div>
          <h1 className="text-5xl sm:text-6xl font-bold tracking-tighter leading-[1.03] max-w-4xl">AI that runs <span className="text-[#0020C2]">finance workflows</span></h1>
          <p className="mt-6 text-lg text-[#555] max-w-2xl">Intelligent agents that understand, automate and optimize your entire financial operations stack — connected directly to Oracle Fusion, Oracle EBS, Microsoft Dynamics 365 and IFS.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <button onClick={openDemo} data-testid="products-book-demo" className="bg-[#0020C2] text-white px-6 py-3 font-semibold hover:bg-[#001ab3] transition-colors inline-flex items-center gap-2">Book a Demo <ArrowRight size={18} weight="bold" /></button>
            <Link to="/use-cases" data-testid="products-use-cases" className="px-6 py-3 font-semibold border border-[#111] hover:bg-white transition-colors">View use cases</Link>
          </div>
          <div className="mt-12 grid grid-cols-2 md:grid-cols-4 border border-[#e5e5e5] divide-x divide-[#e5e5e5] bg-white">
            {[["Data Input","📥"],["AI Processing","🤖"],["ERP Execution","⚙️"],["Automated Action","✓"]].map(([t]) => (
              <div key={t} className="py-6 px-4 text-center text-sm font-mono font-semibold">{t}</div>
            ))}
          </div>
        </div>
      </section>

      <Section>
        <Eyebrow>AI agents for every use case</Eyebrow>
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">Five core capabilities, full finance coverage</h2>
        <div className="mt-12 space-y-px bg-[#e5e5e5] border border-[#e5e5e5]">
          {CAPS.map(({ icon: Icon, t, d, f }) => (
            <div key={t} className="bg-white p-8 md:p-12 grid md:grid-cols-[1fr_1fr] gap-8" data-testid={`product-${t.replace(/\s+/g,'-').toLowerCase()}`}>
              <div>
                <Icon size={32} weight="bold" className="text-[#0020C2]" />
                <h3 className="text-2xl font-semibold mt-4">{t}</h3>
                <p className="text-[#555] mt-3 leading-relaxed">{d}</p>
              </div>
              <ul className="grid sm:grid-cols-2 gap-3 self-center">
                {f.map((x) => (<li key={x} className="flex gap-2 text-sm"><Check size={18} weight="bold" className="text-[#0020C2] shrink-0 mt-0.5" />{x}</li>))}
              </ul>
            </div>
          ))}
        </div>
      </Section>

      <div className="border-y border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-24">
          <Eyebrow>Product suite</Eyebrow>
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">Purpose-built for every finance function</h2>
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6 mt-12">
            {SUITE.map(([t, d, stat]) => (
              <div key={t} className="bg-white border border-[#e5e5e5] p-8 transition-transform hover:-translate-y-1 hover:shadow-[4px_4px_0px_#111]" data-testid={`suite-${t.replace(/\s+/g,'-').toLowerCase()}`}>
                <h3 className="text-xl font-semibold">{t}</h3>
                <p className="text-sm text-[#555] mt-2 leading-relaxed">{d}</p>
                <div className="mt-4 font-mono text-[#0020C2] font-bold text-sm">{stat}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <Section>
        <Eyebrow>How Vaku works</Eyebrow>
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">From data to decision in three steps</h2>
        <div className="grid md:grid-cols-3 border border-[#e5e5e5] mt-12 divide-y md:divide-y-0 md:divide-x divide-[#e5e5e5]">
          {[["01","Connect your systems","Authenticate through native connectors — Oracle Fusion, Oracle EBS, Dynamics 365, IFS. No middleware, ~30 min setup."],
            ["02","AI processes & executes","Agents analyze data, enforce your rules, and execute workflows directly inside the ERP with approval gates."],
            ["03","Monitor & improve","Track agent performance, review exceptions, and expand automation. Accuracy improves every cycle."]].map(([n,t,d]) => (
            <div key={n} className="p-8"><div className="font-mono text-[#0020C2] font-bold text-lg">{n}</div><h3 className="text-xl font-semibold mt-3">{t}</h3><p className="text-sm text-[#555] mt-2 leading-relaxed">{d}</p></div>
          ))}
        </div>
        <div className="mt-12 bg-[#0020C2] text-white p-10 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
          <div><h3 className="text-2xl font-bold">Ready to transform your finance operations?</h3><p className="text-white/80 mt-1">See how Vaku automates your workflows on your actual ERP data.</p></div>
          <button onClick={openDemo} data-testid="products-cta-demo" className="bg-white text-[#0020C2] px-6 py-3 font-semibold whitespace-nowrap">Schedule a Demo</button>
        </div>
      </Section>
    </>
  );
}
