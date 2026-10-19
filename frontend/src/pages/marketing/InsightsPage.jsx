import React from "react";
import { CaretDown } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { useMarketing } from "@/components/marketing/MarketingLayout";
import {
  fadeUp, stagger, EditorialHero,
} from "@/components/marketing/editorial";

const ARTICLES = [
  { id: "close-week", n: "01", title: "Why month-end close still takes a week", read: "5 min read",
    body: [
      "Most finance teams can tell you exactly how long close takes — and it's almost never as fast as they'd like. The usual culprits aren't exotic: checklists live in spreadsheets, reconciliations are done by hand, accrual estimates are built from last quarter's memory, and variance commentary gets written the night before the board deck is due.",
      "None of that is a tooling problem in the traditional sense — most teams already have an ERP, a BI tool, maybe a close-management product. The gap is execution: something has to actually run the checklist, chase the open items, flag the one reconciliation that's off by $4,200, and write the first draft of why revenue missed plan.",
      "That's the shift AI agents make possible. Not a dashboard that shows you close is late — an agent that runs recs overnight, drafts the accrual journal entries from historical patterns, and tells you at 8am which three items need a human decision today. The median close time we see teams move to is 3 days, down from 7–10 — not because the close process changed, but because the busywork inside it got automated.",
    ] },
  { id: "ap-matching", n: "02", title: "The hidden cost of manual 3-way matching", read: "4 min read",
    body: [
      "Three-way matching — invoice, purchase order, goods receipt — sounds like a solved problem. For the 80–85% of invoices that match cleanly, it is. The real cost sits in the remaining 15%: price variances, partial receipts, duplicate submissions, and vendor master mismatches that land in someone's exception queue.",
      "That queue is expensive in a way most AP teams underestimate, because the cost isn't the invoice — it's the context-switching. An AP clerk resolving an exception has to open the PO, check the receiving record, maybe call the requester, and decide whether a $340 variance is a rounding issue or a real problem. Multiply that by hundreds of exceptions a month and the 15% quietly consumes most of the team's time.",
      "What changes with an AI agent isn't the matching logic — it's that the agent reads the same context a human would (PO history, vendor patterns, tolerance rules) and resolves the exception or routes it with a recommendation attached, in under two minutes instead of the better part of a day. Teams running this well see 78% of invoices auto-posted and exception resolution measured in minutes, not hours.",
    ] },
  { id: "living-forecast", n: "03", title: "From static spreadsheets to living forecasts", read: "6 min read",
    body: [
      "A rolling forecast built in Excel has a shelf life. By the time it's assembled — pulling actuals, updating assumptions, reconciling versions across five business units — it's already describing last week, not this one. That's not a modeling problem, it's a production problem: someone has to rebuild the thing on a schedule, and schedules are slower than the business.",
      "The fix isn't a better spreadsheet, or even a better planning tool bolted on top of one. It's separating the model logic (which still deserves a human FP&A lead's judgment) from the mechanical rebuild (which doesn't). An agent that pulls actuals nightly, re-runs the forecast against them, and flags which assumptions now look wrong turns a weekly ritual into a standing, always-current view.",
      "This matters most in the moments forecasts are supposed to help with: a demand shock, a late customer payment, a cost overrun. Teams with a nightly-refreshed forecast catch these the next morning. Teams on a monthly cycle catch them at month-end — often too late to change the outcome, only the narrative.",
    ] },
  { id: "human-in-the-loop", n: "04", title: "Why full autonomy is the wrong goal for finance AI", read: "5 min read",
    body: [
      "There's a version of \"AI in finance\" that sounds like a controller's nightmare: a black box that posts journal entries, approves payments and files tax positions with no human in the loop until something goes wrong. That's not what good finance automation looks like, and it's not what we build.",
      "Finance has rules for a reason — SOX controls, segregation of duties, audit trails — and those rules exist precisely because mistakes here are expensive and public. An agent that bypasses them to move faster isn't actually faster; it's just moving the risk to a worse place to discover it, usually during an audit.",
      "The right design point is an agent that does the execution — the matching, the drafting, the reconciling — and leaves the judgment calls, approvals and anything outside its confidence threshold to a human, with full evidence attached. That's slower than \"fully autonomous\" on paper. In practice it's the only version finance teams actually trust enough to turn on for real transactions.",
    ] },
  { id: "buyers-guide", n: "05", title: "What to ask any AI finance vendor before you sign", read: "4 min read",
    body: [
      "Most finance AI pitches sound similar: faster close, fewer errors, happier auditors. The differences that matter show up in the follow-up questions, not the demo.",
      "Ask where the audit trail lives — not whether one exists, but whether every automated action is individually traceable to a source document and a rule, the way a human-entered transaction would be. Ask what happens when the agent isn't confident — a vague \"it handles edge cases\" is a red flag; a specific escalation path with a named approver is not.",
      "Ask how it connects to your actual ERP (Oracle Fusion, Oracle EBS, Dynamics 365, IFS — not a generic \"API available\"), and ask to see a real exception get resolved end-to-end, not a cherry-picked clean match. The vendors worth your time will have good, specific answers to all three.",
    ] },
];

export default function InsightsPage() {
  const [open, setOpen] = React.useState(ARTICLES[0].id);

  React.useEffect(() => {
    const id = window.location.hash.replace("#", "");
    if (id && ARTICLES.some((a) => a.id === id)) setOpen(id);
  }, []);

  return (
    <>
      <EditorialHero
        eyebrow="Insights"
        title="Field notes on"
        italic="AI in finance."
        sub="Short, practical reads on what actually works when you put AI agents to work inside close, AP, AR, treasury and FP&A — written by the Vaku team."
      />

      <section className="py-20 sm:py-28 border-t bg-white" style={{ borderColor: "rgba(11,30,63,0.10)" }}>
        <div className="max-w-7xl mx-auto px-6 lg:px-8 grid lg:grid-cols-[260px_1fr] gap-12">
          <aside className="hidden lg:block">
            <div className="sticky top-24 space-y-1">
              {ARTICLES.map((a) => (
                <button key={a.id} onClick={() => setOpen(a.id)} data-testid={`insights-nav-${a.id}`}
                  className={`w-full text-left px-4 py-3 text-sm border-l-2 transition-all rounded-r-md ${
                    open === a.id
                      ? "border-[#C8A24B] text-[#C8A24B] bg-white font-semibold"
                      : "border-[#0B1E3F]/15 text-[#0B1E3F]/60 hover:text-[#0B1E3F] hover:border-[#0B1E3F]/35"
                  }`}>
                  <span className="font-mono text-xs mr-2 text-[#C8A24B]/80">{a.n}</span>{a.title}
                </button>
              ))}
            </div>
          </aside>

          <motion.div className="border-t" style={{ borderColor: "rgba(11,30,63,0.15)" }}
            initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }} variants={stagger}>
            {ARTICLES.map((a) => {
              const isOpen = open === a.id;
              return (
                <motion.div key={a.id} variants={fadeUp} className="border-b" style={{ borderColor: "rgba(11,30,63,0.15)" }}>
                  <button onClick={() => setOpen(isOpen ? "" : a.id)} data-testid={`insights-toggle-${a.id}`}
                    className="w-full flex items-center justify-between gap-4 py-8 text-left group">
                    <div className="flex items-baseline gap-5">
                      <span className="font-serif text-2xl font-light" style={{ color: "rgba(200,162,75,0.85)" }}>{a.n}</span>
                      <span>
                        <span className="block font-serif text-2xl sm:text-3xl font-light tracking-tight group-hover:text-[#C8A24B] transition-colors"
                              style={{ color: "#0B1E3F" }}>{a.title}</span>
                        <span className="block text-sm mt-1 font-light font-mono uppercase tracking-wider" style={{ color: "rgba(11,30,63,0.45)" }}>{a.read}</span>
                      </span>
                    </div>
                    <CaretDown size={20} weight="bold" className={`shrink-0 transition-transform ${isOpen ? "rotate-180" : ""}`} style={{ color: "#C8A24B" }} />
                  </button>
                  {isOpen && (
                    <div className="pb-12 max-w-3xl space-y-5" data-testid={`insights-panel-${a.id}`}>
                      {a.body.map((p, i) => (
                        <p key={i} className="text-base font-light leading-relaxed" style={{ color: "rgba(11,30,63,0.75)" }}>{p}</p>
                      ))}
                    </div>
                  )}
                </motion.div>
              );
            })}
          </motion.div>
        </div>
      </section>
    </>
  );
}
