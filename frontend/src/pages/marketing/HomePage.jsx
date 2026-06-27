import React, { useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import Marquee from "react-fast-marquee";
import { useMarketing } from "@/components/marketing/MarketingLayout";
import DeckDownloadModal from "@/components/marketing/DeckDownloadModal";
import {
  ArrowRight, ArrowsClockwise, FileText, ShieldCheck, ChartLineUp, Robot,
  Plugs, UsersThree, LockKey, Coin, Rocket, ShieldStar, Lightning,
} from "@phosphor-icons/react";

// Cinematic Unsplash imagery surfaced by the design subagent
const HERO_BG = "https://images.unsplash.com/photo-1515703944563-dbcfbf121b3d?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjAzMjV8MHwxfHNlYXJjaHwyfHxjaW5lbWF0aWMlMjBjb3Jwb3JhdGUlMjBhcmNoaXRlY3R1cmUlMjBkYXJrfGVufDB8fHx8MTc4MjU5MTgzN3ww&ixlib=rb-4.1.0&q=85";
const USECASE_BG = "https://images.unsplash.com/photo-1714974528737-3e6c7e4d11af?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjY2NzF8MHwxfHNlYXJjaHwxfHxwcm9mZXNzaW9uYWwlMjBmaW5hbmNlJTIwbWVldGluZyUyMGVsZWdhbnR8ZW58MHx8fHwxNzgyNTkxODM3fDA&ixlib=rb-4.1.0&q=85";

const INTEGRATIONS = ["Oracle Fusion", "Oracle EBS", "Microsoft Dynamics 365", "IFS", "SAP S/4HANA", "NetSuite", "Workday"];
const STATS = [
  { n: "3", suffix: "days", l: "Month-end close", s: "down from 10 days" },
  { n: "75", suffix: "%", l: "Manual touchpoints removed", s: "across AP, AR & close" },
  { n: "24/7", suffix: "", l: "Autonomous execution", s: "inside your ERP & EPM" },
];
const CAPS = [
  { icon: ArrowsClockwise, t: "Reconciliation AI", d: "Match transactions across bank, ledger and intercompany accounts, flag exceptions, and auto-resolve — directly inside your ERP.", span: "lg:col-span-7", h: "lg:h-[420px]" },
  { icon: FileText, t: "Document AI", d: "Extract and classify invoices, remittances and contracts, then push structured data straight to Oracle Fusion, EBS, Dynamics 365 or IFS.", span: "lg:col-span-5", h: "lg:h-[420px]" },
  { icon: ShieldCheck, t: "Compliance AI", d: "Continuously monitor SOX controls, spend limits and approval thresholds with real-time policy enforcement and audit-ready logs.", span: "lg:col-span-4", h: "lg:h-[360px]" },
  { icon: ChartLineUp, t: "Analytics AI", d: "Turn live ERP & EPM data into variance narratives, forecasts and anomaly alerts — no manual queries.", span: "lg:col-span-4", h: "lg:h-[360px]" },
  { icon: Robot, t: "Automation AI", d: "Orchestrate end-to-end finance workflows with human-in-the-loop approval gates and full exception routing.", span: "lg:col-span-4", h: "lg:h-[360px]" },
];
const USE_CASES = [
  { c: "Close & Controllership", w: "Month-end close, reconciliations, accruals, variance analysis" },
  { c: "Procure to Pay", w: "Invoice capture, 3-way matching, validation, payment controls" },
  { c: "Order to Cash", w: "Cash application, collections, disputes, revenue validation" },
  { c: "Treasury & FP&A", w: "Cash positioning, forecasting, scenario planning, working capital" },
  { c: "Tax & Compliance", w: "Tax code validation, regulatory reporting, continuous monitoring" },
  { c: "Reporting & Analytics", w: "Financial reports, KPI dashboards, ad-hoc finance queries" },
];

const fadeUp = {
  hidden: { opacity: 0, y: 40 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.8, ease: [0.22, 1, 0.36, 1] } },
};
const stagger = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.1, delayChildren: 0.1 } },
};

const Reveal = ({ children, className = "", delay = 0 }) => (
  <motion.div className={className}
    initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }}
    variants={{ hidden: { opacity: 0, y: 40 }, visible: { opacity: 1, y: 0, transition: { duration: 0.8, delay, ease: [0.22, 1, 0.36, 1] } } }}>
    {children}
  </motion.div>
);

const Overline = ({ children }) => (
  <div className="text-[11px] font-mono uppercase tracking-[0.25em] font-semibold text-[#C9A84C]">{children}</div>
);

export default function HomePage() {
  const { openDemo } = useMarketing();
  const [showDeck, setShowDeck] = useState(false);

  return (
    <>
      {/* ===================== HERO — full-bleed cinematic ===================== */}
      <section className="relative h-[92vh] min-h-[640px] flex items-end overflow-hidden bg-[#0B1733]">
        {/* Background image with subtle parallax-style scale */}
        <motion.div className="absolute inset-0 will-change-transform"
          initial={{ scale: 1.12 }} animate={{ scale: 1.0 }}
          transition={{ duration: 2.4, ease: [0.22, 1, 0.36, 1] }}>
          <img src={HERO_BG} alt="" className="w-full h-full object-cover opacity-60" />
        </motion.div>
        {/* Multi-stop overlay */}
        <div className="absolute inset-0 bg-gradient-to-b from-[#0B1733]/70 via-[#0B1733]/40 to-[#0B1733]" />
        <div className="absolute inset-0 bg-gradient-to-r from-[#0B1733]/85 via-transparent to-transparent" />
        {/* Soft gold ambient glow */}
        <div className="absolute -top-40 -right-32 w-[600px] h-[600px] rounded-full bg-[#C9A84C]/10 blur-[120px]" />

        <div className="relative max-w-7xl mx-auto px-6 lg:px-8 pb-24 lg:pb-32 w-full">
          <motion.div className="max-w-3xl"
            initial="hidden" animate="visible" variants={stagger}>
            <motion.div variants={fadeUp} data-testid="hero-eyebrow"
              className="inline-flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.25em] font-semibold mb-8 px-4 py-2 rounded-full bg-[#C9A84C]/10 text-[#C9A84C] border border-[#C9A84C]/30 backdrop-blur-sm">
              <span className="inline-block w-1.5 h-1.5 rounded-full bg-[#C9A84C] animate-pulse" />
              The Only AI for your organization
            </motion.div>
            <motion.h1 variants={fadeUp}
              className="font-serif text-[clamp(2.6rem,7vw,5.5rem)] font-light tracking-tighter leading-[1.02] text-white">
              Stop clicking.<br />
              <span className="text-[#C9A84C] italic">Start speaking.</span><br />
              <span className="text-white/90">That&apos;s VĀKU.</span>
            </motion.h1>
            <motion.p variants={fadeUp}
              className="mt-8 text-lg sm:text-xl text-white/75 leading-relaxed font-light max-w-2xl">
              The Only AI for your organization, across <span className="text-[#C9A84C]">applications</span>, <span className="text-[#C9A84C]">departments</span>, <span className="text-[#C9A84C]">integrations</span>, <span className="text-[#C9A84C]">reporting</span> and <span className="text-[#C9A84C]">analytics</span>.
            </motion.p>
            <motion.div variants={fadeUp} className="mt-10 flex flex-wrap gap-3">
              <button onClick={openDemo} data-testid="hero-book-demo"
                className="group bg-[#C9A84C] text-[#0B1733] rounded-full px-7 py-3.5 font-semibold hover:bg-[#D8B65A] transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_32px_rgba(201,168,76,0.35)] inline-flex items-center gap-2">
                Book a Demo <ArrowRight size={18} weight="bold" className="group-hover:translate-x-1 transition-transform" />
              </button>
              <Link to="/tour" data-testid="hero-watch-tour"
                className="bg-white/5 backdrop-blur-md text-white border border-white/20 rounded-full px-7 py-3.5 font-semibold hover:bg-white/10 hover:border-white/40 transition-all inline-flex items-center gap-2">
                Watch 90s Tour
              </Link>
              <button onClick={() => setShowDeck(true)} data-testid="hero-download-deck"
                className="text-[#C9A84C] hover:text-white px-3 py-3.5 font-semibold inline-flex items-center gap-2 group">
                Get the deck <ArrowRight size={16} weight="bold" className="group-hover:translate-x-1 transition-transform" />
              </button>
            </motion.div>
          </motion.div>
        </div>
      </section>

      {/* ===================== INTEGRATIONS — marquee strip ===================== */}
      <div className="bg-[#0B1733] border-y border-white/10 py-10">
        <div className="text-center mb-6">
          <Overline>Works with the ERP &amp; EPM you already run</Overline>
        </div>
        <Marquee gradient gradientColor="#0B1733" gradientWidth={120} speed={45} pauseOnHover>
          {INTEGRATIONS.concat(INTEGRATIONS).map((i, idx) => (
            <div key={idx} className="mx-12 text-2xl sm:text-3xl font-serif font-light text-white/40 hover:text-[#C9A84C] transition-colors cursor-default">
              {i}
            </div>
          ))}
        </Marquee>
      </div>

      {/* ===================== STATS — massive serif numbers ===================== */}
      <section className="bg-[#0B1733] py-24 sm:py-32 relative overflow-hidden">
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[900px] h-[400px] bg-[#0020C2]/10 blur-[120px] rounded-full" />
        <div className="relative max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-2xl mb-16">
            <Overline>By the numbers</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight text-white mt-4 leading-[1.05]">
              Outcomes finance leaders <span className="italic text-[#C9A84C]">measure</span>.
            </h2>
          </Reveal>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-12 lg:gap-20">
            {STATS.map((s, i) => (
              <Reveal key={s.l} delay={i * 0.1} className="border-t border-white/10 pt-8">
                <div className="font-serif font-light text-[#C9A84C] leading-none tracking-tighter">
                  <span className="text-[clamp(4rem,9vw,8rem)]">{s.n}</span>
                  {s.suffix && <span className="text-3xl sm:text-4xl ml-1 text-[#C9A84C]/80">{s.suffix}</span>}
                </div>
                <div className="mt-6 text-xl text-white font-light">{s.l}</div>
                <div className="mt-2 text-sm text-white/50 font-mono">{s.s}</div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ===================== CAPABILITIES — Bento Grid ===================== */}
      <section className="bg-[#0B1733] py-24 sm:py-32 border-t border-white/10">
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-3xl mb-16">
            <Overline>Five AI capabilities · one platform</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight text-white mt-4 leading-[1.05]">
              Built for the modern <span className="italic text-[#C9A84C]">finance back office</span>.
            </h2>
          </Reveal>
          <motion.div className="grid grid-cols-1 lg:grid-cols-12 gap-5"
            initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }}
            variants={stagger}>
            {CAPS.map((c) => (
              <motion.div key={c.t} variants={fadeUp}
                className={`group relative overflow-hidden rounded-2xl border border-white/10 bg-[#0B1733]/60 backdrop-blur-xl p-8 sm:p-10 ${c.span} ${c.h} flex flex-col justify-between transition-all hover:border-[#C9A84C]/40 hover:-translate-y-1 hover:shadow-[0_24px_60px_rgba(0,32,194,0.25)]`}>
                <div className="absolute -top-24 -right-24 w-72 h-72 rounded-full bg-[#0020C2]/20 blur-[80px] opacity-0 group-hover:opacity-100 transition-opacity" />
                <div className="relative">
                  <div className="inline-flex items-center justify-center w-14 h-14 rounded-xl bg-[#C9A84C]/10 border border-[#C9A84C]/30 text-[#C9A84C]">
                    <c.icon size={22} weight="duotone" />
                  </div>
                </div>
                <div className="relative">
                  <h3 className="font-serif text-2xl sm:text-3xl font-medium tracking-tight text-white">{c.t}</h3>
                  <p className="mt-3 text-base text-white/65 leading-relaxed font-light">{c.d}</p>
                </div>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* ===================== USE CASES — sticky scrollytelling ===================== */}
      <section className="bg-[#0B1733] py-24 sm:py-32 border-t border-white/10">
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-3xl mb-20">
            <Overline>Where Vaku works today</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight text-white mt-4 leading-[1.05]">
              Six scenarios. <span className="italic text-[#C9A84C]">One agent.</span>
            </h2>
          </Reveal>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-12 lg:gap-20 items-start">
            <div className="lg:sticky lg:top-24 self-start">
              <div className="relative aspect-[4/5] rounded-2xl overflow-hidden border border-white/10">
                <img src={USECASE_BG} alt="Finance team" className="w-full h-full object-cover" />
                <div className="absolute inset-0 bg-gradient-to-t from-[#0B1733] via-[#0B1733]/20 to-transparent" />
                <div className="absolute bottom-6 left-6 right-6">
                  <Overline>Built for CFOs &amp; their controllers</Overline>
                  <div className="mt-2 font-serif text-2xl font-light text-white">From close to forecast — without a finger on the mouse.</div>
                </div>
              </div>
            </div>
            <div className="space-y-12">
              {USE_CASES.map((u, i) => (
                <Reveal key={u.c} delay={i * 0.05} className="border-l-2 border-[#C9A84C]/40 pl-6 lg:pl-8 hover:border-[#C9A84C] transition-colors">
                  <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#C9A84C] font-semibold">0{i + 1} · Scenario</div>
                  <h3 className="font-serif text-3xl sm:text-4xl font-light tracking-tight text-white mt-2">{u.c}</h3>
                  <p className="mt-3 text-base text-white/65 font-light leading-relaxed">{u.w}</p>
                </Reveal>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ===================== TRUST + SECURITY ===================== */}
      <section className="bg-[#0B1733] py-24 sm:py-28 border-t border-white/10">
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-3xl mb-12">
            <Overline>Enterprise-grade by default</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl font-light tracking-tight text-white mt-4 leading-[1.05]">
              Secure. Auditable. <span className="italic text-[#C9A84C]">Human-in-the-loop</span>.
            </h2>
          </Reveal>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {[
              { icon: LockKey, t: "AES-256 encryption", d: "End-to-end at rest and in transit. Per-tenant keys." },
              { icon: ShieldStar, t: "Full audit trails", d: "Every read, write, decision. Exportable to SOX evidence." },
              { icon: UsersThree, t: "Human-in-the-loop", d: "Approval gates and exception routing on every workflow." },
            ].map((b) => (
              <Reveal key={b.t}
                className="group rounded-2xl border border-white/10 bg-white/[0.02] p-8 hover:border-[#C9A84C]/30 transition-all">
                <b.icon size={28} weight="duotone" className="text-[#C9A84C]" />
                <h3 className="mt-4 font-serif text-2xl font-medium text-white">{b.t}</h3>
                <p className="mt-2 text-sm text-white/60 font-light leading-relaxed">{b.d}</p>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ===================== PRICING TEASER — high contrast cream ===================== */}
      <section className="bg-[#FFFEFB] py-28 sm:py-36 border-t border-[#0B1733]/10">
        <div className="max-w-5xl mx-auto px-6 lg:px-8 text-center">
          <Reveal>
            <div className="text-[11px] font-mono uppercase tracking-[0.25em] font-semibold text-[#0020C2]">A platform, not a project</div>
            <h2 className="mt-6 font-serif text-5xl sm:text-6xl lg:text-7xl font-light tracking-tighter text-[#0B1733] leading-[1.02]">
              Start in <span className="italic text-[#C9A84C]">weeks</span>.<br />
              See payback in <span className="italic text-[#C9A84C]">months</span>.
            </h2>
            <p className="mt-8 text-lg sm:text-xl text-[#0B1733]/70 font-light max-w-2xl mx-auto leading-relaxed">
              Pricing scales with usage — not with seats. We&apos;ll build a TCO model for your finance team during the first 30-minute demo.
            </p>
            <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
              <button onClick={openDemo} data-testid="pricing-book-demo"
                className="group bg-[#0B1733] text-white rounded-full px-8 py-4 font-semibold hover:bg-[#0020C2] transition-all hover:-translate-y-0.5 hover:shadow-[0_12px_32px_rgba(11,23,51,0.25)] inline-flex items-center gap-2">
                Book a Demo <ArrowRight size={18} weight="bold" className="group-hover:translate-x-1 transition-transform" />
              </button>
              <Link to="/products"
                className="text-[#0B1733] hover:text-[#0020C2] font-semibold inline-flex items-center gap-2 group">
                Explore products <ArrowRight size={16} weight="bold" className="group-hover:translate-x-1 transition-transform" />
              </Link>
            </div>
            <div className="mt-16 flex flex-wrap items-center justify-center gap-x-10 gap-y-4 text-[#0B1733]/50">
              <div className="flex items-center gap-2"><Coin size={16} weight="duotone" /><span className="text-sm font-mono">Usage-based</span></div>
              <div className="flex items-center gap-2"><Rocket size={16} weight="duotone" /><span className="text-sm font-mono">Live in 6 weeks</span></div>
              <div className="flex items-center gap-2"><Plugs size={16} weight="duotone" /><span className="text-sm font-mono">No rip-and-replace</span></div>
              <div className="flex items-center gap-2"><Lightning size={16} weight="duotone" /><span className="text-sm font-mono">SOC 2 in flight</span></div>
            </div>
          </Reveal>
        </div>
      </section>

      {showDeck && <DeckDownloadModal onClose={() => setShowDeck(false)} />}
    </>
  );
}
