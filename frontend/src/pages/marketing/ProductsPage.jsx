import React from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { useMarketing } from "@/components/marketing/MarketingLayout";
import {
  ArrowRight, ArrowsClockwise, FileText, ShieldCheck, ChartLineUp, Robot, Check,
} from "@phosphor-icons/react";
import {
  fadeUp, stagger, Reveal, Overline, EditorialHero, SectionHeader, GlassCard,
} from "@/components/marketing/editorial";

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
  ["FP&A Agent", "Rolling forecasts, variance analysis and planning automation for CFO teams.", "10× faster reporting"],
  ["Close Automation", "Accelerate month-end close with task orchestration and automated journal entries.", "75% close time cut"],
  ["Reconciliation Agent", "AI matching and exception handling at scale — bank, intercompany and ledger.", "99%+ accuracy"],
  ["Document Processing", "Extract and process invoices, contracts and receipts with PO matching.", "1.2s per document"],
  ["AP Automation", "Payables from invoice receipt to payment, with 3-way match and approval routing.", "8× faster processing"],
  ["AR Automation", "Accelerate collections, automate cash application and improve DSO.", "35% DSO reduction"],
];

const STEPS = [
  ["01", "Connect your systems", "Authenticate through native connectors — Oracle Fusion, Oracle EBS, Dynamics 365, IFS. No middleware, ~30 min setup."],
  ["02", "AI processes & executes", "Agents analyze data, enforce your rules, and execute workflows directly inside the ERP with approval gates."],
  ["03", "Monitor & improve", "Track agent performance, review exceptions, and expand automation. Accuracy improves every cycle."],
];

export default function ProductsPage() {
  const { openDemo } = useMarketing();
  return (
    <>
      <EditorialHero
        eyebrow="End-to-end finance automation"
        title="AI that runs"
        italic="finance workflows."
        sub="Intelligent agents that understand, automate and optimize your entire financial operations stack — connected directly to Oracle Fusion, Oracle EBS, Microsoft Dynamics 365 and IFS.">
        <div className="flex flex-wrap gap-3">
          <button onClick={openDemo} data-testid="products-book-demo"
            className="group bg-[#0B1733] text-white rounded-full px-7 py-3.5 font-semibold transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_32px_rgba(11,23,51,0.20)] inline-flex items-center gap-2">
            Book a Demo <ArrowRight size={18} weight="bold" className="group-hover:translate-x-1 transition-transform" />
          </button>
          <Link to="/use-cases" data-testid="products-use-cases"
            className="bg-white/60 backdrop-blur-md text-[#0B1733] border border-[#0B1733]/15 rounded-full px-7 py-3.5 font-semibold hover:bg-white hover:border-[#0B1733]/30 transition-all inline-flex items-center gap-2">
            View use cases
          </Link>
        </div>
      </EditorialHero>

      {/* Five core capabilities — sand parchment */}
      <section className="py-24 sm:py-32 border-t"
               style={{ background: "#F4EBE0", borderColor: "rgba(11,23,51,0.10)" }}>
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <SectionHeader eyebrow="Five core capabilities · full finance coverage"
            title="Built for the modern" italic="finance back office." />
          <motion.div className="space-y-px rounded-2xl overflow-hidden"
            style={{ background: "rgba(11,23,51,0.06)", border: "1px solid rgba(11,23,51,0.12)" }}
            initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }}
            variants={stagger}>
            {CAPS.map(({ icon: Icon, t, d, f }) => (
              <motion.div key={t} variants={fadeUp}
                className="p-8 md:p-12 grid md:grid-cols-[1fr_1fr] gap-10 transition-colors"
                style={{ background: "#FFFBF3" }}
                data-testid={`product-${t.replace(/\s+/g, '-').toLowerCase()}`}>
                <div>
                  <div className="inline-flex items-center justify-center w-14 h-14 rounded-xl"
                       style={{ background: "rgba(155,123,46,0.12)", border: "1px solid rgba(155,123,46,0.40)", color: "#9B7B2E" }}>
                    <Icon size={22} weight="duotone" />
                  </div>
                  <h3 className="font-serif text-3xl sm:text-4xl font-medium tracking-tight mt-5" style={{ color: "#0B1733" }}>{t}</h3>
                  <p className="font-light mt-4 leading-relaxed" style={{ color: "rgba(11,23,51,0.66)" }}>{d}</p>
                </div>
                <ul className="grid sm:grid-cols-2 gap-3 self-center">
                  {f.map((x) => (
                    <li key={x} className="flex gap-2.5 text-sm" style={{ color: "rgba(11,23,51,0.78)" }}>
                      <Check size={16} weight="bold" className="shrink-0 mt-0.5" style={{ color: "#9B7B2E" }} /> {x}
                    </li>
                  ))}
                </ul>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* Product suite — periwinkle */}
      <section className="py-24 sm:py-32 border-t"
               style={{ background: "#E6ECF6", borderColor: "rgba(11,23,51,0.10)" }}>
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <SectionHeader eyebrow="Product suite"
            title="Purpose-built for every" italic="finance function." />
          <motion.div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5"
            initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }} variants={stagger}>
            {SUITE.map(([t, d, stat]) => (
              <motion.div key={t} variants={fadeUp}>
                <GlassCard testid={`suite-${t.replace(/\s+/g, '-').toLowerCase()}`}>
                  <h3 className="font-serif text-2xl font-medium" style={{ color: "#0B1733" }}>{t}</h3>
                  <p className="text-sm font-light mt-3 leading-relaxed" style={{ color: "rgba(11,23,51,0.66)" }}>{d}</p>
                  <div className="mt-6 font-mono font-bold text-sm tracking-wider" style={{ color: "#9B7B2E" }}>{stat}</div>
                </GlassCard>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* How it works — mint */}
      <section className="py-24 sm:py-32 border-t"
               style={{ background: "#E4EFEB", borderColor: "rgba(11,23,51,0.10)" }}>
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <SectionHeader eyebrow="How Vaku works"
            title="From data to decision in" italic="three steps." />
          <div className="grid md:grid-cols-3 gap-5">
            {STEPS.map(([n, t, d], i) => (
              <Reveal key={n} delay={i * 0.1}>
                <GlassCard className="h-full">
                  <div className="font-serif text-5xl font-light" style={{ color: "rgba(155,123,46,0.78)" }}>{n}</div>
                  <h3 className="font-serif text-2xl font-medium mt-4" style={{ color: "#0B1733" }}>{t}</h3>
                  <p className="text-sm font-light mt-3 leading-relaxed" style={{ color: "rgba(11,23,51,0.66)" }}>{d}</p>
                </GlassCard>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* Cream CTA */}
      <section className="bg-[#FFFDF7] py-24 sm:py-28 border-t border-[#0B1733]/10">
        <div className="max-w-5xl mx-auto px-6 lg:px-8 text-center">
          <Reveal>
            <div className="text-[11px] font-mono uppercase tracking-[0.25em] font-semibold text-[#0020C2]">Ready when you are</div>
            <h3 className="mt-6 font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tighter text-[#0B1733] leading-[1.02]">
              See it run on <span className="italic text-[#9B7B2E]">your data</span>.
            </h3>
            <p className="mt-6 text-lg text-[#0B1733]/70 font-light max-w-xl mx-auto">
              We&apos;ll plug into a sandbox of your ERP and execute one workflow end-to-end during the first 30-minute demo.
            </p>
            <div className="mt-8">
              <button onClick={openDemo} data-testid="products-cta-demo"
                className="group bg-[#0B1733] text-white rounded-full px-8 py-4 font-semibold hover:bg-[#0020C2] transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_32px_rgba(11,23,51,0.25)] inline-flex items-center gap-2">
                Schedule a Demo <ArrowRight size={18} weight="bold" className="group-hover:translate-x-1 transition-transform" />
              </button>
            </div>
          </Reveal>
        </div>
      </section>
    </>
  );
}
