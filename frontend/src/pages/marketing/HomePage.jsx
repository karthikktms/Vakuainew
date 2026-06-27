import React from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import Marquee from "react-fast-marquee";
import { useMarketing } from "@/components/marketing/MarketingLayout";
import {
  ArrowRight, ArrowsClockwise, FileText, ShieldCheck, ChartLineUp, Robot,
  Plugs, UsersThree, LockKey, Coin, Rocket, ShieldStar, Lightning,
  Sparkle, CheckCircle, Calculator, Receipt, CurrencyDollar, MagnifyingGlass,
} from "@phosphor-icons/react";

// ── Strict three-colour palette ─────────────────────────────────────────────
// Navy ink + gold accent + green status, on white surfaces only.
const NAVY  = "#0B1E3F";
const GOLD  = "#C8A24B";
const GREEN = "#1F6B4A";

const INTEGRATIONS = ["Oracle Fusion", "Oracle EBS", "Microsoft Dynamics 365", "IFS", "NetSuite", "Workday"];
const STATS = [
  { n: "3", suffix: "days", l: "Month-end close", s: "down from 10 days" },
  { n: "75", suffix: "%",  l: "Manual touchpoints removed", s: "across AP, AR & close" },
  { n: "24/7", suffix: "", l: "Autonomous execution", s: "inside your ERP & EPM" },
];
const CAPS = [
  { icon: ArrowsClockwise, t: "Reconciliation AI", d: "Match transactions across bank, ledger and intercompany accounts, flag exceptions, and auto-resolve — directly inside your ERP.", span: "lg:col-span-7", h: "lg:h-[420px]" },
  { icon: FileText,       t: "Document AI",        d: "Extract and classify invoices, remittances and contracts, then push structured data straight to Oracle Fusion, EBS, Dynamics 365 or IFS.", span: "lg:col-span-5", h: "lg:h-[420px]" },
  { icon: ShieldCheck,    t: "Compliance AI",      d: "Continuously monitor SOX controls, spend limits and approval thresholds with real-time policy enforcement and audit-ready logs.", span: "lg:col-span-4", h: "lg:h-[360px]" },
  { icon: ChartLineUp,    t: "Analytics AI",       d: "Turn live ERP & EPM data into variance narratives, forecasts and anomaly alerts — no manual queries.", span: "lg:col-span-4", h: "lg:h-[360px]" },
  { icon: Robot,          t: "Automation AI",      d: "Orchestrate end-to-end finance workflows with human-in-the-loop approval gates and full exception routing.", span: "lg:col-span-4", h: "lg:h-[360px]" },
];
const USE_CASES = [
  { c: "Close & Controllership", w: "Month-end close, reconciliations, accruals, variance analysis" },
  { c: "Procure to Pay",         w: "Invoice capture, 3-way matching, validation, payment controls" },
  { c: "Order to Cash",          w: "Cash application, collections, disputes, revenue validation" },
  { c: "Treasury & FP&A",        w: "Cash positioning, forecasting, scenario planning, working capital" },
  { c: "Tax & Compliance",       w: "Tax code validation, regulatory reporting, continuous monitoring" },
  { c: "Reporting & Analytics",  w: "Financial reports, KPI dashboards, ad-hoc finance queries" },
];

// "Companies are using Vaku AI for…" — user-requested addition.
const VAKU_USES = [
  { icon: ArrowsClockwise, t: "Reconciliation" },
  { icon: CheckCircle,     t: "Month-End Close" },
  { icon: ChartLineUp,     t: "FP&A Forecasting" },
  { icon: Receipt,         t: "AP Automation" },
  { icon: CurrencyDollar,  t: "AR Collections" },
  { icon: Calculator,      t: "Variance Analysis" },
  { icon: FileText,        t: "Document Intelligence" },
  { icon: ShieldCheck,     t: "Compliance Monitoring" },
];

const fadeUp = {
  hidden: { opacity: 0, y: 40 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.8, ease: [0.22, 1, 0.36, 1] } },
};
const stagger = { hidden: {}, visible: { transition: { staggerChildren: 0.1, delayChildren: 0.1 } } };

const Reveal = ({ children, className = "", delay = 0, ...rest }) => (
  <motion.div className={className}
    initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }}
    variants={{ hidden: { opacity: 0, y: 40 },
                visible: { opacity: 1, y: 0, transition: { duration: 0.8, delay, ease: [0.22, 1, 0.36, 1] } } }}
    {...rest}>
    {children}
  </motion.div>
);

const Overline = ({ children, tone = GOLD }) => (
  <div className="text-[11px] font-mono uppercase tracking-[0.25em] font-semibold"
       style={{ color: tone }}>{children}</div>
);

// ── Hero visualisation: integration chips orbit a central VAKU hub.
const HeroNetwork = () => {
  const nodes = [
    { name: "Oracle Fusion",   x: 18, y: 16 },
    { name: "Oracle EBS",      x: 82, y: 16 },
    { name: "Dynamics 365",    x: 8,  y: 50 },
    { name: "NetSuite",        x: 92, y: 50 },
    { name: "IFS",             x: 18, y: 84 },
    { name: "Workday",         x: 82, y: 84 },
  ];
  return (
    <motion.div
      className="relative w-full aspect-square max-w-[520px] mx-auto"
      initial={{ opacity: 0, scale: 0.92 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 1.2, ease: [0.22, 1, 0.36, 1] }}
      data-testid="hero-network">
      {/* soft gold halo */}
      <div className="absolute inset-[12%] rounded-full"
           style={{ background: `radial-gradient(circle, ${GOLD}22 0%, transparent 70%)` }} />
      <svg viewBox="0 0 100 100" className="absolute inset-0 w-full h-full overflow-visible">
        <defs>
          <linearGradient id="line-grad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor={NAVY} stopOpacity="0.55" />
            <stop offset="100%" stopColor={GOLD} stopOpacity="0.55" />
          </linearGradient>
        </defs>
        {nodes.map((n, i) => (
          <g key={n.name}>
            <line x1={n.x} y1={n.y} x2={50} y2={50}
                  stroke="url(#line-grad)" strokeWidth="0.35"
                  strokeDasharray="0.6 1.2" opacity="0.85" />
            <circle r="0.9" fill={GOLD}>
              <animateMotion dur={`${3 + i * 0.4}s`} repeatCount="indefinite"
                             path={`M ${n.x} ${n.y} L 50 50`} />
              <animate attributeName="opacity"
                       values="0;1;1;0" dur={`${3 + i * 0.4}s`} repeatCount="indefinite" />
            </circle>
          </g>
        ))}
      </svg>

      {/* Integration chips */}
      {nodes.map((n, i) => (
        <motion.div key={n.name}
          className="absolute -translate-x-1/2 -translate-y-1/2 px-3 py-1.5 rounded-full backdrop-blur-md bg-white border shadow-[0_8px_24px_rgba(11,30,63,0.08)] text-[11px] font-semibold whitespace-nowrap"
          style={{ left: `${n.x}%`, top: `${n.y}%`, color: NAVY, borderColor: `${NAVY}22` }}
          initial={{ opacity: 0, scale: 0.7 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.4 + i * 0.08, duration: 0.5, ease: "easeOut" }}>
          {n.name}
        </motion.div>
      ))}

      {/* Central VAKU hub — navy with gold accents */}
      <motion.div
        className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 w-28 h-28 sm:w-32 sm:h-32 rounded-full flex flex-col items-center justify-center text-white shadow-[0_22px_60px_rgba(11,30,63,0.35)]"
        style={{ background: `linear-gradient(140deg, ${NAVY} 0%, #142b5a 100%)` }}
        initial={{ scale: 0.6, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ delay: 0.2, duration: 0.7, ease: [0.22, 1, 0.36, 1] }}>
        <Sparkle size={20} weight="fill" style={{ color: GOLD }} />
        <div className="font-serif text-2xl font-light mt-1 tracking-wider">VĀKU</div>
        <div className="text-[8px] font-mono tracking-[0.2em] uppercase mt-0.5"
             style={{ color: GOLD }}>AI Hub</div>
      </motion.div>

      {/* Pulse ring */}
      <motion.div
        className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rounded-full border"
        style={{ borderColor: `${GOLD}88`, width: "8rem", height: "8rem" }}
        animate={{ scale: [1, 1.8], opacity: [0.5, 0] }}
        transition={{ duration: 2.6, repeat: Infinity, ease: "easeOut" }} />
    </motion.div>
  );
};

export default function HomePage() {
  const { openDemo } = useMarketing();

  return (
    <>
      {/* ===================== HERO — white surface, agent network ============= */}
      <section className="relative overflow-hidden bg-white">
        {/* Sparse gold/green orbs for depth */}
        <div className="absolute -top-32 -left-24 w-[480px] h-[480px] rounded-full pointer-events-none"
             style={{ background: `radial-gradient(circle, ${GOLD}22, transparent 60%)`, filter: "blur(60px)" }} />
        <div className="absolute -bottom-40 -right-32 w-[600px] h-[600px] rounded-full pointer-events-none"
             style={{ background: `radial-gradient(circle, ${GREEN}14, transparent 70%)`, filter: "blur(80px)" }} />

        <div className="relative max-w-7xl mx-auto px-6 lg:px-8 pt-20 pb-24 lg:pt-28 lg:pb-32 grid lg:grid-cols-12 gap-12 lg:gap-16 items-center">
          <motion.div className="lg:col-span-7"
            initial="hidden" animate="visible" variants={stagger}>
            <motion.div variants={fadeUp} data-testid="hero-eyebrow"
              className="inline-flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.25em] font-semibold mb-8 px-4 py-2 rounded-full border bg-white"
              style={{ color: GOLD, borderColor: `${GOLD}55` }}>
              <span className="inline-block w-1.5 h-1.5 rounded-full animate-pulse"
                    style={{ background: GREEN }} />
              AI for finance · live on Oracle, Dynamics 365 & IFS
            </motion.div>
            <motion.h1 variants={fadeUp}
              className="font-serif text-[clamp(2.6rem,7vw,5.5rem)] font-light tracking-tighter leading-[1.02]"
              style={{ color: NAVY }}>
              Stop clicking.<br />
              <span className="italic" style={{ color: GOLD }}>Start speaking.</span><br />
              <span style={{ color: NAVY, opacity: 0.92 }}>That&apos;s VĀKU.</span>
            </motion.h1>
            <motion.p variants={fadeUp}
              className="mt-8 text-lg sm:text-xl leading-relaxed font-light max-w-2xl"
              style={{ color: `${NAVY}B3` }}>
              Agentic AI for the modern finance back office — across{" "}
              <span style={{ color: GOLD }}>applications</span>,{" "}
              <span style={{ color: GOLD }}>departments</span>,{" "}
              <span style={{ color: GOLD }}>integrations</span>,{" "}
              <span style={{ color: GOLD }}>reporting</span> and{" "}
              <span style={{ color: GOLD }}>analytics</span>.
            </motion.p>
            <motion.div variants={fadeUp} className="mt-10 flex flex-wrap gap-3">
              <button onClick={openDemo} data-testid="hero-book-demo"
                className="group rounded-full px-7 py-3.5 font-semibold transition-all hover:-translate-y-0.5 inline-flex items-center gap-2 text-white"
                style={{ background: NAVY,
                          boxShadow: "0 12px 32px rgba(11,30,63,0.20)" }}>
                Book a Demo <ArrowRight size={18} weight="bold" className="group-hover:translate-x-1 transition-transform" />
              </button>
              <Link to="/products" data-testid="hero-explore-products"
                className="rounded-full px-7 py-3.5 font-semibold border inline-flex items-center gap-2 transition-colors bg-white hover:bg-white"
                style={{ color: NAVY, borderColor: `${NAVY}25` }}>
                Explore products <ArrowRight size={16} weight="bold" />
              </Link>
            </motion.div>
          </motion.div>

          <div className="lg:col-span-5">
            <HeroNetwork />
          </div>
        </div>
      </section>

      {/* ===================== INTEGRATIONS — white marquee, navy ink ========== */}
      <div className="border-y bg-white" style={{ borderColor: `${NAVY}10` }}>
        <div className="text-center pt-10 pb-5">
          <Overline>Works with the ERP &amp; EPM you already run</Overline>
        </div>
        <Marquee gradient gradientColor="#FFFFFF" gradientWidth={120} speed={45} pauseOnHover>
          {INTEGRATIONS.concat(INTEGRATIONS).map((i, idx) => (
            <div key={idx} className="mx-12 text-2xl sm:text-3xl font-serif font-light cursor-default transition-colors"
                 style={{ color: `${NAVY}80` }}
                 onMouseEnter={(e) => (e.currentTarget.style.color = GOLD)}
                 onMouseLeave={(e) => (e.currentTarget.style.color = `${NAVY}80`)}>
              {i}
            </div>
          ))}
        </Marquee>
        <div className="pb-10" />
      </div>

      {/* ===================== "Companies are using Vaku AI for…" ============== */}
      <section className="py-20 sm:py-24 border-t" style={{ background: NAVY, borderColor: `${NAVY}10` }}>
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-3xl mb-12">
            <Overline tone={GOLD}>What teams run on Vaku</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight mt-4 leading-[1.05] text-white">
              Companies are using <span className="italic" style={{ color: GOLD }}>Vaku AI</span> for
            </h2>
          </Reveal>
          <motion.div className="grid grid-cols-2 md:grid-cols-4 gap-4"
            initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }}
            variants={stagger} data-testid="vaku-uses-grid">
            {VAKU_USES.map(({ icon: Icon, t }) => (
              <motion.div key={t} variants={fadeUp}
                data-testid={`vaku-use-${t.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`}
                className="rounded-2xl p-6 flex flex-col gap-4 transition-all hover:-translate-y-1"
                style={{ background: "rgba(255,255,255,0.04)", border: `1px solid ${GOLD}33` }}>
                <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl"
                     style={{ background: `${GOLD}1A`, border: `1px solid ${GOLD}55`, color: GOLD }}>
                  <Icon size={22} weight="duotone" />
                </div>
                <div className="font-serif text-lg font-medium text-white">{t}</div>
                <div className="mt-auto inline-flex items-center gap-2 text-[10px] font-mono uppercase tracking-[0.2em]"
                     style={{ color: GREEN }}>
                  <span className="inline-block w-1.5 h-1.5 rounded-full" style={{ background: GREEN }} />
                  Live
                </div>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* ===================== STATS — white surface, navy ink ================= */}
      <section className="py-24 sm:py-32 relative overflow-hidden bg-white">
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[900px] h-[400px] rounded-full pointer-events-none"
             style={{ background: `${GOLD}14`, filter: "blur(120px)" }} />
        <div className="relative max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-2xl mb-16">
            <Overline tone={GOLD}>By the numbers</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight mt-4 leading-[1.05]"
                style={{ color: NAVY }}>
              Outcomes finance leaders <span className="italic" style={{ color: GOLD }}>measure</span>.
            </h2>
          </Reveal>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-12 lg:gap-20">
            {STATS.map((s, i) => (
              <Reveal key={s.l} delay={i * 0.1} className="border-t pt-8" style={{ borderColor: `${NAVY}15` }}>
                <div className="font-serif font-light leading-none tracking-tighter" style={{ color: GOLD }}>
                  <span className="text-[clamp(4rem,9vw,8rem)]">{s.n}</span>
                  {s.suffix && <span className="text-3xl sm:text-4xl ml-1" style={{ color: `${GOLD}CC` }}>{s.suffix}</span>}
                </div>
                <div className="mt-6 text-xl font-light" style={{ color: NAVY }}>{s.l}</div>
                <div className="mt-2 text-sm font-mono inline-flex items-center gap-2" style={{ color: GREEN }}>
                  <span className="inline-block w-1.5 h-1.5 rounded-full" style={{ background: GREEN }} />
                  {s.s}
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ===================== CAPABILITIES — navy band ======================== */}
      <section className="py-24 sm:py-32 border-t" style={{ background: NAVY, borderColor: `${NAVY}10` }}>
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-3xl mb-16">
            <Overline tone={GOLD}>Five AI capabilities · one platform</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight mt-4 leading-[1.05] text-white">
              Built for the modern <span className="italic" style={{ color: GOLD }}>finance back office</span>.
            </h2>
          </Reveal>
          <motion.div className="grid grid-cols-1 lg:grid-cols-12 gap-5"
            initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }}
            variants={stagger}>
            {CAPS.map((c) => (
              <motion.div key={c.t} variants={fadeUp}
                className={`group relative overflow-hidden rounded-2xl p-8 sm:p-10 ${c.span} ${c.h} flex flex-col justify-between transition-all hover:-translate-y-1`}
                style={{ background: "rgba(255,255,255,0.04)", border: `1px solid ${GOLD}33`,
                          boxShadow: "0 6px 18px rgba(0,0,0,0.18)" }}>
                <div className="absolute -top-24 -right-24 w-72 h-72 rounded-full opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none"
                     style={{ background: `${GOLD}26`, filter: "blur(80px)" }} />
                <div className="relative">
                  <div className="inline-flex items-center justify-center w-14 h-14 rounded-xl"
                       style={{ background: `${GOLD}1A`, border: `1px solid ${GOLD}55`, color: GOLD }}>
                    <c.icon size={22} weight="duotone" />
                  </div>
                </div>
                <div className="relative">
                  <h3 className="font-serif text-2xl sm:text-3xl font-medium tracking-tight text-white">{c.t}</h3>
                  <p className="mt-3 text-base leading-relaxed font-light text-white/70">{c.d}</p>
                </div>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* ===================== USE CASES — white surface ======================= */}
      <section className="py-24 sm:py-32 border-t bg-white" style={{ borderColor: `${NAVY}10` }}>
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-3xl mb-20">
            <Overline tone={GOLD}>Where Vaku works today</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight mt-4 leading-[1.05]"
                style={{ color: NAVY }}>
              Six scenarios. <span className="italic" style={{ color: GOLD }}>One agent.</span>
            </h2>
          </Reveal>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-12 lg:gap-20 items-start">
            <div className="lg:sticky lg:top-24 self-start">
              <div className="relative aspect-[4/5] rounded-2xl overflow-hidden p-10 flex flex-col justify-between"
                   style={{ background: `linear-gradient(160deg, ${NAVY} 0%, #142b5a 100%)` }}>
                <svg className="absolute inset-0 w-full h-full opacity-[0.18]" aria-hidden>
                  <defs>
                    <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                      <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#fff" strokeWidth="0.5" />
                    </pattern>
                  </defs>
                  <rect width="100%" height="100%" fill="url(#grid)" />
                </svg>
                <div className="relative">
                  <Overline tone={GOLD}>Built for CFOs &amp; their controllers</Overline>
                  <div className="mt-4 font-serif text-3xl sm:text-4xl font-light text-white leading-tight">
                    From close to forecast — without a finger on the mouse.
                  </div>
                </div>
                <div className="relative grid grid-cols-3 gap-3">
                  {[ArrowsClockwise, FileText, ShieldCheck, ChartLineUp, Robot, Plugs].map((Icon, i) => (
                    <div key={i} className="aspect-square rounded-lg flex items-center justify-center"
                         style={{ background: "rgba(255,255,255,0.08)", border: "1px solid rgba(255,255,255,0.12)" }}>
                      <Icon size={22} weight="duotone" color={GOLD} />
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="space-y-12">
              {USE_CASES.map((u, i) => (
                <Reveal key={u.c} delay={i * 0.05}
                        className="border-l-2 pl-6 lg:pl-8 transition-colors hover:border-current"
                        style={{ borderColor: `${GOLD}66` }}>
                  <div className="text-[11px] font-mono uppercase tracking-[0.2em] font-semibold"
                       style={{ color: GOLD }}>0{i + 1} · Scenario</div>
                  <h3 className="font-serif text-3xl sm:text-4xl font-light tracking-tight mt-2" style={{ color: NAVY }}>{u.c}</h3>
                  <p className="mt-3 text-base font-light leading-relaxed" style={{ color: `${NAVY}A6` }}>{u.w}</p>
                </Reveal>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ===================== TRUST — white, gold accents, green status ======= */}
      <section className="py-24 sm:py-28 border-t bg-white" style={{ borderColor: `${NAVY}10` }}>
        <div className="max-w-7xl mx-auto px-6 lg:px-8">
          <Reveal className="max-w-3xl mb-12">
            <Overline tone={GOLD}>Enterprise-grade by default</Overline>
            <h2 className="font-serif text-4xl sm:text-5xl font-light tracking-tight mt-4 leading-[1.05]" style={{ color: NAVY }}>
              Secure. Auditable. <span className="italic" style={{ color: GOLD }}>Human-in-the-loop</span>.
            </h2>
          </Reveal>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {[
              { icon: LockKey,    t: "AES-256 encryption", d: "End-to-end at rest and in transit. Per-tenant keys." },
              { icon: ShieldStar, t: "Full audit trails",  d: "Every read, write, decision. Exportable to SOX evidence." },
              { icon: UsersThree, t: "Human-in-the-loop",  d: "Approval gates and exception routing on every workflow." },
            ].map((b) => (
              <Reveal key={b.t}
                className="group rounded-2xl p-8 transition-all hover:-translate-y-1 bg-white"
                style={{ border: `1px solid ${NAVY}15`,
                          boxShadow: "0 6px 18px rgba(11,30,63,0.05)" }}>
                <b.icon size={28} weight="duotone" style={{ color: GOLD }} />
                <h3 className="mt-4 font-serif text-2xl font-medium" style={{ color: NAVY }}>{b.t}</h3>
                <p className="mt-2 text-sm font-light leading-relaxed" style={{ color: `${NAVY}A6` }}>{b.d}</p>
                <div className="mt-5 inline-flex items-center gap-2 text-[10px] font-mono uppercase tracking-[0.2em]"
                     style={{ color: GREEN }}>
                  <span className="inline-block w-1.5 h-1.5 rounded-full" style={{ background: GREEN }} />
                  Active
                </div>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* ===================== PRICING TEASER — white ========================== */}
      <section className="py-28 sm:py-36 border-t bg-white" style={{ borderColor: `${NAVY}10` }}>
        <div className="max-w-5xl mx-auto px-6 lg:px-8 text-center">
          <Reveal>
            <div className="text-[11px] font-mono uppercase tracking-[0.25em] font-semibold" style={{ color: GOLD }}>
              A platform, not a project
            </div>
            <h2 className="mt-6 font-serif text-5xl sm:text-6xl lg:text-7xl font-light tracking-tighter leading-[1.02]" style={{ color: NAVY }}>
              Start in <span className="italic" style={{ color: GOLD }}>weeks</span>.<br />
              See payback in <span className="italic" style={{ color: GOLD }}>months</span>.
            </h2>
            <p className="mt-8 text-lg sm:text-xl font-light max-w-2xl mx-auto leading-relaxed" style={{ color: `${NAVY}B3` }}>
              Pricing scales with usage — not with seats. We&apos;ll build a TCO model for your finance team during the first 30-minute demo.
            </p>
            <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
              <button onClick={openDemo} data-testid="pricing-book-demo"
                className="group rounded-full px-8 py-4 font-semibold transition-all hover:-translate-y-0.5 inline-flex items-center gap-2 text-white"
                style={{ background: NAVY,
                          boxShadow: "0 12px 32px rgba(11,30,63,0.25)" }}>
                Book a Demo <ArrowRight size={18} weight="bold" className="group-hover:translate-x-1 transition-transform" />
              </button>
              <Link to="/products" className="font-semibold inline-flex items-center gap-2 group" style={{ color: NAVY }}>
                Explore products <ArrowRight size={16} weight="bold" className="group-hover:translate-x-1 transition-transform" />
              </Link>
            </div>
            <div className="mt-16 flex flex-wrap items-center justify-center gap-x-10 gap-y-4" style={{ color: `${NAVY}80` }}>
              <div className="flex items-center gap-2"><Coin size={16} weight="duotone" style={{ color: GOLD }} /><span className="text-sm font-mono">Usage-based</span></div>
              <div className="flex items-center gap-2"><Rocket size={16} weight="duotone" style={{ color: GOLD }} /><span className="text-sm font-mono">Live in 6 weeks</span></div>
              <div className="flex items-center gap-2"><Plugs size={16} weight="duotone" style={{ color: GOLD }} /><span className="text-sm font-mono">No rip-and-replace</span></div>
              <div className="flex items-center gap-2"><Lightning size={16} weight="duotone" style={{ color: GREEN }} /><span className="text-sm font-mono">SOC 2 in flight</span></div>
            </div>
          </Reveal>
        </div>
      </section>
    </>
  );
}
