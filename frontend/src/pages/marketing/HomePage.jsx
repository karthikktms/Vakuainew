import React, { useState } from "react";
import { Link } from "react-router-dom";
import { useMarketing } from "@/components/marketing/MarketingLayout";
import { DemoForm } from "@/components/marketing/DemoModal";
import DeckDownloadModal from "@/components/marketing/DeckDownloadModal";
import {
  ArrowRight, ArrowsClockwise, FileText, ShieldCheck, ChartLineUp, Robot,
  Plugs, UsersThree, LockKey, X, Check, Coin, Rocket, ShieldStar, Lightning,
} from "@phosphor-icons/react";

const HERO_IMG = "https://images.unsplash.com/photo-1479293581560-aee98bb24f7f?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NTY2NjZ8MHwxfHNlYXJjaHwzfHxtb2Rlcm4lMjBnbGFzcyUyMG9mZmljZSUyMGFyY2hpdGVjdHVyZSUyMGxpZ2h0fGVufDB8fHx8MTc4MTE2ODY0OHww&ixlib=rb-4.1.0&q=85";

const INTEGRATIONS = ["Oracle Fusion", "Oracle EBS", "Microsoft Dynamics 365", "IFS"];

const STATS = [
  { n: "3 days", l: "Month-end close", s: "down from 10 days" },
  { n: "75%", l: "Manual touchpoints removed", s: "across AP, AR & close" },
  { n: "24/7", l: "Autonomous execution", s: "inside your ERP & EPM" },
];

const CAPS = [
  { icon: ArrowsClockwise, t: "Reconciliation AI", d: "Match transactions across bank, ledger and intercompany accounts, flag exceptions, and auto-resolve — directly inside your ERP." },
  { icon: FileText, t: "Document AI", d: "Extract and classify invoices, remittances and contracts, then push structured data straight to Oracle Fusion, EBS, Dynamics 365 or IFS." },
  { icon: ShieldCheck, t: "Compliance AI", d: "Continuously monitor SOX controls, spend limits and approval thresholds with real-time policy enforcement and audit-ready logs." },
  { icon: ChartLineUp, t: "Analytics AI", d: "Turn live ERP & EPM data into variance narratives, forecasts and anomaly alerts — no manual queries." },
  { icon: Robot, t: "Automation AI", d: "Orchestrate end-to-end finance workflows with human-in-the-loop approval gates and full exception routing." },
];

const USE_CASES = [
  { c: "Close & Controllership", w: "Month-end close, reconciliations, accruals, variance analysis" },
  { c: "Procure to Pay", w: "Invoice capture, 3-way matching, validation, payment controls" },
  { c: "Order to Cash", w: "Cash application, collections, disputes, revenue validation" },
  { c: "Treasury & FP&A", w: "Cash positioning, forecasting, scenario planning, working capital" },
  { c: "Tax & Compliance", w: "Tax code validation, regulatory reporting, continuous monitoring" },
  { c: "Reporting & Analytics", w: "Financial reports, KPI dashboards, ad-hoc finance queries" },
];

const Section = ({ children, className = "" }) => (
  <section className={`py-24 sm:py-32 ${className}`}><div className="max-w-7xl mx-auto px-6 lg:px-8">{children}</div></section>
);
const Eyebrow = ({ children }) => (
  <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#0020C2] font-semibold">{children}</div>
);

export default function HomePage() {
  const { openDemo } = useMarketing();
  const [showDeck, setShowDeck] = useState(false);
  return (
    <>
      {/* Hero */}
      <section className="border-b border-[#e5e5e5]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 grid lg:grid-cols-2 gap-12 items-center py-20 lg:py-28">
          <div>
            <div data-testid="hero-eyebrow"
              className="inline-flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.2em] font-semibold mb-6 px-3 py-1.5 rounded-full bg-[#0020C2]/10 text-[#0020C2] border border-[#0020C2]/20">
              <span className="inline-block w-1.5 h-1.5 rounded-full bg-[#0020C2] animate-pulse" />
              Vaku · powered by DigiTrans · the Only AI for your organization
            </div>
            <h1 className="text-5xl sm:text-6xl font-bold tracking-tighter leading-[1.02]">
              Stop clicking. <span className="text-[#0020C2]">Start speaking.</span><br/>
              That&apos;s VĀ<span className="text-[#C9A84C]">KU</span>.
            </h1>
            <p className="mt-6 text-lg text-[#555] leading-relaxed max-w-xl">
              The AI super-agent for finance teams — one platform that reads, writes and executes
              across Controllership, FP&amp;A, AP, AR, Tax and Treasury. Plugged directly into Oracle Fusion,
              Oracle EBS, Microsoft Dynamics 365 and IFS.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <button onClick={openDemo} data-testid="hero-book-demo"
                className="bg-[#0020C2] text-white rounded-none px-6 py-3 font-semibold hover:bg-[#001ab3] transition-colors inline-flex items-center gap-2">
                Book a Demo <ArrowRight size={18} weight="bold" />
              </button>
              <Link to="/tour" data-testid="hero-watch-tour"
                className="bg-[#C9A84C] text-[#0B1733] rounded-none px-6 py-3 font-semibold hover:bg-[#D8B65A] transition-colors inline-flex items-center gap-2">
                Watch 90s Tour
              </Link>
              <button onClick={() => setShowDeck(true)} data-testid="hero-download-deck"
                className="bg-transparent text-[#0020C2] rounded-none px-6 py-3 font-semibold border border-[#0020C2] hover:bg-[#0020C2] hover:text-white transition-colors inline-flex items-center gap-2">
                Get the deck
              </button>
            </div>
          </div>
          <div className="relative">
            <div className="overflow-hidden border border-[#e5e5e5]">
              <img src={HERO_IMG} alt="Enterprise finance" className="w-full h-[420px] object-cover" />
            </div>
            <div className="absolute -bottom-5 -left-5 bg-white border border-[#111] px-5 py-4 shadow-[6px_6px_0px_#111] hidden sm:block">
              <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-[#555]">ERP-native</div>
              <div className="font-mono font-bold text-lg">Reads & writes live data</div>
            </div>
          </div>
        </div>
      </section>

      {/* Integrations strip */}
      <div className="border-b border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-10">
          <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#555] font-semibold text-center mb-6">Works with the ERP &amp; EPM you already run</div>
          <div className="grid grid-cols-2 md:grid-cols-4 divide-x divide-[#e5e5e5] border border-[#e5e5e5] bg-white">
            {INTEGRATIONS.map((i) => (
              <div key={i} className="py-8 px-4 text-center font-mono font-semibold text-[#111] text-sm sm:text-base" data-testid={`integration-${i.replace(/\s+/g,'-').toLowerCase()}`}>{i}</div>
            ))}
          </div>
        </div>
      </div>

      {/* Stats band */}
      <div className="border-b border-[#e5e5e5]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-[#e5e5e5]">
          {STATS.map((s) => (
            <div key={s.l} className="py-12 px-6 text-center md:text-left">
              <div className="font-mono font-bold text-5xl text-[#0020C2] tracking-tight">{s.n}</div>
              <div className="mt-3 font-semibold">{s.l}</div>
              <div className="text-sm text-[#555]">{s.s}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Problem vs Solution */}
      <Section>
        <Eyebrow>The problem</Eyebrow>
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3 max-w-3xl">Replace fragmented tools with one AI system of action</h2>
        <div className="grid md:grid-cols-2 gap-6 mt-12">
          <div className="border border-[#e5e5e5] p-8">
            <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#DC2626] font-semibold">Finance teams today</div>
            <ul className="mt-6 space-y-5">
              {["Month-end close takes 10+ days of manual checklists and spreadsheets","6+ disconnected tools, each with its own login and contract","No audit trail across systems when auditors ask who approved what","Budget fragmented across point solutions that don't integrate"].map((t) => (
                <li key={t} className="flex gap-3 text-sm text-[#555]"><X size={18} weight="bold" className="text-[#DC2626] shrink-0 mt-0.5" />{t}</li>
              ))}
            </ul>
          </div>
          <div className="border border-[#111] p-8 bg-[#f8f9fa]">
            <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#0020C2] font-semibold">With Vaku</div>
            <ul className="mt-6 space-y-5">
              {["Close in 3 days — agents run the checklist, post entries and flag exceptions","One platform across every finance domain — one login, one audit trail","Every action logged automatically: who ran it, what changed, when approved","Replace the fragmented stack with a single AI connected to your ERP & EPM"].map((t) => (
                <li key={t} className="flex gap-3 text-sm text-[#111]"><Check size={18} weight="bold" className="text-[#0020C2] shrink-0 mt-0.5" />{t}</li>
              ))}
            </ul>
          </div>
        </div>
      </Section>

      {/* Why Vakuai — 4 economic + speed pillars */}
      <Section className="bg-[#0B1733] text-white">
        <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#C9A84C] font-semibold">Why VĀKU</div>
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3 max-w-3xl">
          Built around the economics of running a modern ERP — not adding to them.
        </h2>
        <p className="text-base text-white/70 mt-4 max-w-3xl leading-relaxed">
          Most AI bolt-ons quietly inflate your Oracle license tier, demand custom development,
          burn tokens on every keystroke, and take a year to deploy. Vakuai goes the other way.
        </p>

        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-px bg-white/10 mt-12 border border-white/10" data-testid="why-vakuai-grid">
          {[
            {
              Icon: Coin,
              tag: "License optimization",
              title: "Cut Oracle license spend, don't grow it",
              body: "Vakuai users run their existing Fusion footprint harder — fewer named-user seats per workflow, smarter role consolidation, and no need for premium add-ons just to automate.",
              metric: "Up to 35% lower license burn",
            },
            {
              Icon: ShieldStar,
              tag: "Zero customizations",
              title: "No bulky extensions or VBCS overhead",
              body: "Vakuai talks to Fusion through standard REST APIs. No custom SQL, no OIC flows, no PaaS extensions to upgrade-test every quarter. Your Fusion stays vanilla.",
              metric: "0 customizations · 0 upgrade-risk",
            },
            {
              Icon: Lightning,
              tag: "Economic LLM usage",
              title: "Tokens treated like cash",
              body: "Smart routing between cheap parse models and reasoning models, aggressive caching of Oracle catalog lookups, and per-tenant BYOK so you own the bill.",
              metric: "~70% lower $/transaction vs naive GPT loops",
            },
            {
              Icon: Rocket,
              tag: "2-week plug-and-play",
              title: "Live on any Fusion cloud in 2 weeks",
              body: "Plug-and-play with any Oracle Fusion Cloud customer in 14 days end-to-end. Reference customers across telco, finance and manufacturing available on request.",
              metric: "14 days · Fusion-certified pattern",
            },
          ].map((c) => (
            <div key={c.tag} className="bg-[#0B1733] p-7" data-testid={`why-card-${c.tag.toLowerCase().replace(/\s+/g, "-")}`}>
              <c.Icon size={26} weight="duotone" className="text-[#C9A84C]" />
              <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-[#C9A84C] mt-4">{c.tag}</div>
              <h3 className="text-xl font-bold tracking-tight mt-2 leading-snug">{c.title}</h3>
              <p className="text-sm text-white/75 mt-3 leading-relaxed">{c.body}</p>
              <div className="text-[11px] font-mono uppercase tracking-[0.15em] text-emerald-300 mt-5 pt-4 border-t border-white/10">
                {c.metric}
              </div>
            </div>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3 mt-10">
          <button onClick={() => openDemo("reference-customers")}
            data-testid="why-reference-cta"
            className="inline-flex items-center gap-2 bg-[#C9A84C] text-[#0B1733] px-5 py-3 text-sm font-semibold hover:bg-[#D8B65A]">
            Talk to a reference customer <ArrowRight size={16} weight="bold" />
          </button>
          <button onClick={() => setShowDeck(true)}
            data-testid="why-deck-cta"
            className="inline-flex items-center gap-2 border border-white/40 text-white px-5 py-3 text-sm font-semibold hover:bg-white/10">
            Get the deck
          </button>
        </div>
      </Section>

      {/* How it works */}
      <div className="border-y border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-24">
          <Eyebrow>How it works</Eyebrow>
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">From command to execution — inside your systems</h2>
          <div className="grid md:grid-cols-3 border border-[#e5e5e5] bg-white mt-12 divide-y md:divide-y-0 md:divide-x divide-[#e5e5e5]">
            {[["01","Connect your systems","Authenticate Vaku with Oracle Fusion, Oracle EBS, Dynamics 365 or IFS through native APIs — no middleware, live in under a week."],
              ["02","Speak in plain language","Tell Vaku to run a reconciliation, raise a requisition or post accruals. It parses intent and builds the exact payload."],
              ["03","Execute with control","Agents act inside your ERP & EPM with human-in-the-loop approval gates and a full audit trail on every action."]].map(([n,t,d]) => (
              <div key={n} className="p-8">
                <div className="font-mono text-[#0020C2] font-bold text-lg">{n}</div>
                <h3 className="text-xl font-semibold mt-3">{t}</h3>
                <p className="text-sm text-[#555] mt-2 leading-relaxed">{d}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Capabilities */}
      <Section>
        <Eyebrow>Capabilities</Eyebrow>
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">Purpose-built agents for every finance function</h2>
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6 mt-12">
          {CAPS.map(({ icon: Icon, t, d }) => (
            <div key={t} className="bg-white border border-[#e5e5e5] p-8 transition-transform hover:-translate-y-1 hover:shadow-[4px_4px_0px_#111] cursor-default" data-testid={`cap-${t.replace(/\s+/g,'-').toLowerCase()}`}>
              <Icon size={28} weight="bold" className="text-[#0020C2]" />
              <h3 className="text-xl font-semibold mt-4">{t}</h3>
              <p className="text-sm text-[#555] mt-2 leading-relaxed">{d}</p>
            </div>
          ))}
          <Link to="/products" className="bg-[#0020C2] text-white p-8 flex flex-col justify-between hover:bg-[#001ab3] transition-colors" data-testid="cap-explore-products">
            <Plugs size={28} weight="bold" />
            <div>
              <h3 className="text-xl font-semibold mt-4">Explore all products</h3>
              <p className="text-sm text-white/80 mt-2 inline-flex items-center gap-2">See the full suite <ArrowRight size={16} weight="bold" /></p>
            </div>
          </Link>
        </div>
      </Section>

      {/* Use cases preview */}
      <div className="border-y border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-24 grid lg:grid-cols-[1fr_2fr] gap-12">
          <div>
            <Eyebrow>Use cases</Eyebrow>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">AI agents that execute your finance workflows</h2>
            <p className="text-[#555] mt-4">End-to-end execution with accuracy, control and trust across every domain.</p>
            <Link to="/use-cases" className="inline-flex items-center gap-2 mt-6 font-semibold text-[#0020C2]" data-testid="usecases-explore">Explore use cases <ArrowRight size={16} weight="bold" /></Link>
          </div>
          <div className="bg-white border border-[#e5e5e5]">
            {USE_CASES.map((u, i) => (
              <div key={u.c} className={`flex items-center justify-between gap-4 px-6 py-5 ${i ? "border-t border-[#e5e5e5]" : ""}`}>
                <div>
                  <div className="font-semibold">{u.c}</div>
                  <div className="text-sm text-[#555]">{u.w}</div>
                </div>
                <span className="text-[10px] font-mono uppercase tracking-[0.18em] text-[#0020C2] shrink-0">{String(i + 1).padStart(2, "0")}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Security */}
      <Section>
        <div className="grid md:grid-cols-2 gap-12 items-start">
          <div>
            <Eyebrow>Security &amp; compliance</Eyebrow>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">Built for enterprise finance data</h2>
            <p className="text-[#555] mt-4 leading-relaxed">AES-256 encryption at rest, TLS in transit, encrypted ERP credentials, and human-in-the-loop approval for every transaction. Every action is logged for your auditors.</p>
          </div>
          <div className="grid sm:grid-cols-2 gap-px bg-[#e5e5e5] border border-[#e5e5e5]">
            {[[LockKey,"Encryption everywhere","AES-256 at rest, TLS in transit. ERP credentials encrypted, never in app code."],
              [ShieldCheck,"Human-in-the-loop","Agents draft, humans approve. No entry or payment without authorization."],
              [FileText,"Audit trails","Every action logged with timestamps and before/after state — export ready."],
              [UsersThree,"Tenant isolation","Per-user Oracle identities and isolated data. No cross-tenant access."]].map(([Icon,t,d]) => (
              <div key={t} className="bg-white p-6">
                <Icon size={22} weight="bold" className="text-[#0020C2]" />
                <h3 className="font-semibold mt-3">{t}</h3>
                <p className="text-sm text-[#555] mt-1">{d}</p>
              </div>
            ))}
          </div>
        </div>
      </Section>

      {/* Pricing */}
      <div id="pricing" className="border-t border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-24">
          <Eyebrow>Pricing</Eyebrow>
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">Complete pricing examples — what a customer pays</h2>
          <p className="text-[#555] mt-4 max-w-2xl">Transparent pricing: a one-time onboarding fee, a monthly subscription tier, and usage-based consumption. Here's what real customer profiles pay.</p>
          <div className="grid md:grid-cols-3 gap-6 mt-12 items-stretch">
            {[
              { tag: "Customer A", seg: "SME", stack: "Oracle Fusion Financials only", tier: "Starter",
                rows: [["One-time onboarding", "$2,500"], ["Monthly subscription (Starter)", "$499"], ["Consumption (800 queries)", "$45"]],
                formula: "$2,500 + ($544 × 12)", total: "$9,028", highlight: false },
              { tag: "Customer B", seg: "Mid-Market company", stack: "Oracle HCM + Financials", tier: "Growth",
                rows: [["One-time onboarding", "$7,500"], ["Monthly subscription (Growth)", "$1,499"], ["Consumption (4,000 queries/mo)", "$305"]],
                formula: "$7,500 + ($1,804 × 12)", total: "$29,148", highlight: true },
              { tag: "Customer C", seg: "Large conglomerate", stack: "Oracle + SAP", tier: "Enterprise",
                rows: [["One-time onboarding", "$20,000"], ["Monthly subscription (Enterprise)", "$7,500"], ["Consumption (20,000 queries/mo)", "$360"]],
                formula: "$20,000 + ($7,860 × 12)", total: "$114,320", highlight: false },
            ].map((p) => (
              <div key={p.tag}
                className={`flex flex-col border bg-white p-8 ${p.highlight ? "border-[#0020C2] border-2 shadow-[6px_6px_0px_#0020C2]" : "border-[#e5e5e5]"}`}
                data-testid={`pricing-${p.tag.replace(/\s+/g, "-").toLowerCase()}`}>
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#0020C2] font-semibold">{p.tag}</span>
                  <span className="text-[10px] font-mono uppercase tracking-[0.18em] border border-[#e5e5e5] px-2 py-0.5 text-[#555]">{p.tier}</span>
                </div>
                <h3 className="text-2xl font-bold tracking-tight mt-4">{p.seg}</h3>
                <p className="text-sm text-[#555] mt-1 font-mono">{p.stack}</p>
                <ul className="mt-6 space-y-3 border-t border-[#e5e5e5] pt-6">
                  {p.rows.map(([l, v]) => (
                    <li key={l} className="flex items-baseline justify-between gap-3 text-sm">
                      <span className="text-[#555]">{l}</span>
                      <span className="font-mono font-semibold whitespace-nowrap">{v}</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-auto pt-6">
                  <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-[#555]">Year 1 total</div>
                  <div className="font-mono text-xs text-[#999] mt-1">{p.formula} =</div>
                  <div className="font-mono font-bold text-4xl text-[#0020C2] tracking-tight mt-1">{p.total}</div>
                  <button onClick={() => openDemo("tailored-quote")} data-testid={`pricing-cta-${p.tag.replace(/\s+/g, "-").toLowerCase()}`}
                    className={`w-full mt-6 px-5 py-3 text-sm font-semibold transition-colors ${p.highlight ? "bg-[#0020C2] text-white hover:bg-[#001ab3]" : "border border-[#111] hover:bg-[#f8f9fa]"}`}>
                    Get a tailored quote
                  </button>
                </div>
              </div>
            ))}
          </div>
          <p className="text-xs text-[#999] font-mono mt-8">Consumption is billed per query beyond the included allowance. Figures are illustrative examples — actual pricing depends on modules, entities and volume.</p>
        </div>
      </div>

      {/* Demo CTA */}
      <div id="demo" className="border-t border-[#e5e5e5] bg-[#111111] text-white">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-24 grid lg:grid-cols-2 gap-12 items-center">
          <div>
            <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-white/50 font-semibold">Get started</div>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">See Vaku in action</h2>
            <ul className="mt-8 space-y-4">
              {["See AI agents working directly with your ERP & EPM data","Workflow automation for your specific finance operations","A custom deployment roadmap and timeline"].map((t) => (
                <li key={t} className="flex gap-3 text-white/80"><Check size={20} weight="bold" className="text-[#4d68ff] shrink-0" />{t}</li>
              ))}
            </ul>
          </div>
          <div className="bg-white text-[#111] p-8 border border-[#111]">
            <DemoForm testidPrefix="home-demo" />
          </div>
        </div>
      </div>
      {showDeck && <DeckDownloadModal onClose={() => setShowDeck(false)} />}
    </>
  );
}
