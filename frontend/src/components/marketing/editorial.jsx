// Shared visual primitives for the editorial marketing pages
// (HomePage, ProductsPage, UseCasesPage, PartnersPage).
//
// Pastel-light edition: the editorial primitives now render dark text on warm
// cream/pastel backgrounds, matching the new HomePage palette. Page-level
// sections pass their own pastel `bg-…` so each page reads as a band of
// chapters rather than one wash.
import React from "react";
import { motion } from "framer-motion";

// Brand tokens reused across the marketing site.
const INK    = "#0B1733"; // primary text
const GOLD   = "#9B7B2E"; // deepened gold — legible on cream
const INDIGO = "#0020C2"; // brand accent

export const fadeUp = {
  hidden: { opacity: 0, y: 40 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.8, ease: [0.22, 1, 0.36, 1] } },
};

export const stagger = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.1, delayChildren: 0.1 } },
};

export const Reveal = ({ children, className = "", delay = 0, ...rest }) => (
  <motion.div className={className}
    initial="hidden" whileInView="visible" viewport={{ once: true, margin: "-80px" }}
    variants={{
      hidden: { opacity: 0, y: 40 },
      visible: { opacity: 1, y: 0, transition: { duration: 0.8, delay, ease: [0.22, 1, 0.36, 1] } },
    }}
    {...rest}>
    {children}
  </motion.div>
);

export const Overline = ({ children, gold = true }) => (
  <div className="text-[11px] font-mono uppercase tracking-[0.25em] font-semibold"
       style={{ color: gold ? GOLD : INDIGO }}>
    {children}
  </div>
);

// Cream hero used by Products / Use Cases / Partners — same warm palette as
// the new HomePage hero, with soft gold + indigo orbs for depth.
export const EditorialHero = ({ eyebrow, title, italic, sub, children }) => (
  <section className="relative overflow-hidden py-24 sm:py-32 border-b"
           style={{ background: "linear-gradient(180deg, #F9F3EA 0%, #FFFBF3 100%)",
                     borderColor: `${INK}10` }}>
    <div className="absolute -top-32 -left-24 w-[480px] h-[480px] rounded-full"
         style={{ background: `radial-gradient(circle, ${GOLD}22, transparent 60%)`, filter: "blur(60px)" }} />
    <div className="absolute -bottom-32 -right-24 w-[560px] h-[560px] rounded-full"
         style={{ background: `radial-gradient(circle, ${INDIGO}18, transparent 70%)`, filter: "blur(80px)" }} />
    <div className="relative max-w-7xl mx-auto px-6 lg:px-8">
      <motion.div initial="hidden" animate="visible" variants={stagger} className="max-w-4xl">
        <motion.div variants={fadeUp}><Overline>{eyebrow}</Overline></motion.div>
        <motion.h1 variants={fadeUp}
          className="font-serif text-[clamp(2.4rem,6vw,4.8rem)] font-light tracking-tighter leading-[1.04] mt-6"
          style={{ color: INK }}>
          {title}{" "}
          <span className="italic" style={{ color: GOLD }}>{italic}</span>
        </motion.h1>
        {sub && (
          <motion.p variants={fadeUp} className="mt-8 text-lg sm:text-xl font-light leading-relaxed max-w-2xl"
                    style={{ color: `${INK}B3` }}>
            {sub}
          </motion.p>
        )}
        {children && <motion.div variants={fadeUp} className="mt-10">{children}</motion.div>}
      </motion.div>
    </div>
  </section>
);

export const SectionHeader = ({ eyebrow, title, italic, className = "max-w-3xl mb-16" }) => (
  <Reveal className={className}>
    <Overline>{eyebrow}</Overline>
    <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight mt-4 leading-[1.05]"
        style={{ color: INK }}>
      {title}{italic && " "}
      {italic && <span className="italic" style={{ color: GOLD }}>{italic}</span>}
    </h2>
  </Reveal>
);

// Light "paper" card: cream background, hair-line navy border, soft shadow.
// Replaces the previous dark-glass surface so it reads cleanly on every
// pastel section background.
export const GlassCard = ({ children, className = "", hover = true, testid }) => (
  <div data-testid={testid}
    className={`rounded-2xl p-8 ${hover ? "transition-all hover:-translate-y-1" : ""} ${className}`}
    style={{ background: "#FFFBF3", border: `1px solid ${INK}15`,
              boxShadow: "0 6px 18px rgba(11,23,51,0.04)" }}>
    {children}
  </div>
);
