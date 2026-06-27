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
            className="group bg-[#C9A84C] text-[#0B1733] rounded-full px-7 py-3.5 font-semibold hover:bg-[#D8B65A] transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_32px_rgba(201,168,76,0.35)] inline-flex items-center gap-2">
            Book a Demo <ArrowRight size={18} weight="bold" className="group-hover:translate-x-1 transition-transform" />
          </button>
          <Link to="/use-cases" data-testid="products-use-cases"
            className="bg-white/5 backdrop-blur-md text-white border border-white/20 rounded-full px-7 py-3.5 font-semibold hover:bg-white/10 hover:border-white/40 transition-all inline-flex items-center gap-2">
            View use cases
          </Link>
        </div>
      </EditorialHero>

      {/* Five core capabilities — stacked editorial */}
      <section className="bg-[#0B1733] py-24 sm:py-32 border-t border-white/10">
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <SectionHeader eyebrow="Five core capabilities · full finance coverage"
            title="Built for the modern" italic="finance back office." />
          <motion.div className="space-y-px bg-white/[0.04] rounded-2xl overflow-hidden border border-white/10"
            initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }}
            variants={stagger}>
            {CAPS.map(({ icon: Icon, t, d, f }) => (
              <motion.div key={t} variants={fadeUp}
                className="bg-[#0B1733] p-8 md:p-12 grid md:grid-cols-[1fr_1fr] gap-10 hover:bg-[#0B1733]/70 transition-colors"
                data-testid={`product-${t.replace(/\s+/g, '-').toLowerCase()}`}>
                <div>
                  <div className="inline-flex items-center justify-center w-14 h-14 rounded-xl bg-[#C9A84C]/10 border border-[#C9A84C]/30 text-[#C9A84C]">
                    <Icon size={22} weight="duotone" />
                  </div>
                  <h3 className="font-serif text-3xl sm:text-4xl font-medium tracking-tight text-white mt-5">{t}</h3>
                  <p className="text-white/65 font-light mt-4 leading-relaxed">{d}</p>
                </div>
                <ul className="grid sm:grid-cols-2 gap-3 self-center">
                  {f.map((x) => (
                    <li key={x} className="flex gap-2.5 text-sm text-white/75">
                      <Check size={16} weight="bold" className="text-[#C9A84C] shrink-0 mt-0.5" /> {x}
                    </li>
                  ))}
                </ul>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* Product suite grid */}
      <section className="bg-[#0B1733] py-24 sm:py-32 border-t border-white/10">
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <SectionHeader eyebrow="Product suite"
            title="Purpose-built for every" italic="finance function." />
          <motion.div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5"
            initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }} variants={stagger}>
            {SUITE.map(([t, d, stat]) => (
              <motion.div key={t} variants={fadeUp}>
                <GlassCard testid={`suite-${t.replace(/\s+/g, '-').toLowerCase()}`}>
                  <h3 className="font-serif text-2xl font-medium text-white">{t}</h3>
                  <p className="text-sm text-white/60 font-light mt-3 leading-relaxed">{d}</p>
                  <div className="mt-6 font-mono text-[#C9A84C] font-bold text-sm tracking-wider">{stat}</div>
                </GlassCard>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* How it works — 3 steps */}
      <section className="bg-[#0B1733] py-24 sm:py-32 border-t border-white/10">
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <SectionHeader eyebrow="How Vaku works"
            title="From data to decision in" italic="three steps." />
          <div className="grid md:grid-cols-3 gap-5">
            {STEPS.map(([n, t, d], i) => (
              <Reveal key={n} delay={i * 0.1}>
                <GlassCard className="h-full">
                  <div className="font-serif text-5xl font-light text-[#C9A84C]/80">{n}</div>
                  <h3 className="font-serif text-2xl font-medium text-white mt-4">{t}</h3>
                  <p className="text-sm text-white/60 font-light mt-3 leading-relaxed">{d}</p>
                </GlassCard>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* Cream CTA */}
      <section className="bg-[#FFFEFB] py-24 sm:py-28 border-t border-[#0B1733]/10">
        <div className="max-w-5xl mx-auto px-6 lg:px-8 text-center">
          <Reveal>
            <div className="text-[11px] font-mono uppercase tracking-[0.25em] font-semibold text-[#0020C2]">Ready when you are</div>
            <h3 className="mt-6 font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tighter text-[#0B1733] leading-[1.02]">
              See it run on <span className="italic text-[#C9A84C]">your data</span>.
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
