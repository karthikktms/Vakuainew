// Shared visual primitives for the editorial marketing pages
// (HomePage, ProductsPage, UseCasesPage, PartnersPage).
//
// Keeps Framer Motion + Tailwind class strings consistent across pages.
import React from "react";
import { motion } from "framer-motion";

export const fadeUp = {
  hidden: { opacity: 0, y: 40 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.8, ease: [0.22, 1, 0.36, 1] } },
};

export const stagger = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.1, delayChildren: 0.1 } },
};

export const Reveal = ({ children, className = "", delay = 0, asChild = false, ...rest }) => (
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
  <div className={`text-[11px] font-mono uppercase tracking-[0.25em] font-semibold ${gold ? "text-[#C9A84C]" : "text-[#0020C2]"}`}>
    {children}
  </div>
);

export const EditorialHero = ({ eyebrow, title, italic, sub, children }) => (
  <section className="relative bg-[#0B1733] overflow-hidden py-28 sm:py-36 border-b border-white/10">
    {/* ambient gold + blue glows */}
    <div className="absolute -top-24 -right-32 w-[500px] h-[500px] rounded-full bg-[#C9A84C]/8 blur-[120px]" />
    <div className="absolute -bottom-24 left-0 w-[600px] h-[400px] rounded-full bg-[#0020C2]/12 blur-[140px]" />
    <div className="relative max-w-7xl mx-auto px-6 lg:px-8">
      <motion.div initial="hidden" animate="visible" variants={stagger} className="max-w-4xl">
        <motion.div variants={fadeUp}><Overline>{eyebrow}</Overline></motion.div>
        <motion.h1 variants={fadeUp}
          className="font-serif text-[clamp(2.4rem,6vw,4.8rem)] font-light tracking-tighter leading-[1.04] text-white mt-6">
          {title}{" "}
          <span className="italic text-[#C9A84C]">{italic}</span>
        </motion.h1>
        {sub && (
          <motion.p variants={fadeUp} className="mt-8 text-lg sm:text-xl text-white/70 font-light leading-relaxed max-w-2xl">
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
    <h2 className="font-serif text-4xl sm:text-5xl lg:text-6xl font-light tracking-tight text-white mt-4 leading-[1.05]">
      {title}{italic && " "}
      {italic && <span className="italic text-[#C9A84C]">{italic}</span>}
    </h2>
  </Reveal>
);

// Themed glass card for dark sections
export const GlassCard = ({ children, className = "", hover = true, testid }) => (
  <div data-testid={testid}
    className={`rounded-2xl border border-white/10 bg-white/[0.02] backdrop-blur-xl p-8 ${
      hover ? "transition-all hover:border-[#C9A84C]/40 hover:-translate-y-1 hover:bg-white/[0.04]" : ""
    } ${className}`}>
    {children}
  </div>
);
