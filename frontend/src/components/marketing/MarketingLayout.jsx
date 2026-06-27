import React, { createContext, useContext, useState } from "react";
import { Link, NavLink } from "react-router-dom";
import { List, X } from "@phosphor-icons/react";
import DemoModal from "@/components/marketing/DemoModal";

const MarketingCtx = createContext(null);
export const useMarketing = () => useContext(MarketingCtx);

const NAV = [
  { to: "/", label: "Home", testid: "nav-home" },
  { to: "/products", label: "Products", testid: "nav-products" },
  { to: "/use-cases", label: "Use Cases", testid: "nav-use-cases" },
  { to: "/partners", label: "Partners", testid: "nav-partners" },
];

export default function MarketingLayout({ children }) {
  const [demoOpen, setDemoOpen] = useState(false);
  const [demoSource, setDemoSource] = useState("book-a-demo");
  const [mobileOpen, setMobileOpen] = useState(false);
  // Pricing CTAs pass ``source="tailored-quote"`` so the sales-inbox email
  // subject reflects the intent ("Tailored-Quote request" vs "Book-a-Demo").
  // We guard against ``source`` accidentally being a React SyntheticEvent
  // (when handlers do ``onClick={openDemo}`` without wrapping in an arrow fn).
  const openDemo = (source) => {
    setDemoSource(typeof source === "string" && source ? source : "book-a-demo");
    setDemoOpen(true);
  };

  return (
    <MarketingCtx.Provider value={{ openDemo, demoSource }}>
      <div className="min-h-screen bg-white text-[#111111] font-body">
        {/* Top announcement strip — cloud host pickers */}
        <div className="bg-[#C9A84C] text-[#0B1733] text-[12px] font-semibold" data-testid="cloud-host-strip">
          <div className="max-w-7xl mx-auto px-6 lg:px-8 py-2 flex flex-wrap items-center justify-center md:justify-between gap-2">
            <span className="tracking-wider uppercase text-[10px] font-bold">
              Deploy Vakuai on your cloud of choice ·
            </span>
            <div className="flex items-center gap-2">
              {[
                { key: "oci",   label: "Oracle Cloud (OCI)",     short: "OCI" },
                { key: "aws",   label: "Amazon Web Services",    short: "AWS" },
                { key: "azure", label: "Microsoft Azure",        short: "Azure" },
              ].map((c) => (
                <button
                  key={c.key}
                  onClick={() => openDemo(`host-${c.key}`)}
                  data-testid={`cloud-host-${c.key}`}
                  title={`Talk to us about ${c.label} hosting`}
                  className="inline-flex items-center gap-1 bg-[#0B1733] text-[#C9A84C] hover:bg-[#1B2C58] px-3 py-1 rounded-sm transition-colors"
                >
                  <span className="text-[11px] font-bold tracking-wider uppercase">{c.short}</span>
                </button>
              ))}
              <span className="hidden sm:inline text-[11px] opacity-80 ml-1">— click to request</span>
            </div>
          </div>
        </div>

        {/* Nav — cream-glass treatment so it composes with the pastel hero */}
        <header className="sticky top-0 z-50 bg-[#FFFDF7]/85 backdrop-blur-md border-b border-[#0B1733]/10 shadow-[0_1px_0_rgba(11,23,51,0.04)]">
          <div className="max-w-7xl mx-auto px-6 lg:px-8 h-16 flex items-center justify-between">
            <Link to="/" className="flex items-center gap-2.5" data-testid="brand-home-link">
              <img src="/vaku-logo.png" alt="Vaku" className="h-12 w-12 rounded-lg object-cover" />
              <div className="leading-none">
                <div className="font-black text-lg tracking-tight text-[#0B1733]">Vaku</div>
                <div className="text-[9px] font-mono tracking-[0.18em] uppercase text-[#9B7B2E]">The Only AI for your organization</div>
              </div>
            </Link>

            <nav className="hidden md:flex items-center gap-8">
              {NAV.map((n) => (
                <NavLink key={n.to} to={n.to} end={n.to === "/"} data-testid={n.testid}
                  className={({ isActive }) =>
                    `text-sm font-medium transition-colors ${isActive ? "text-[#9B7B2E]" : "text-[#0B1733]/75 hover:text-[#9B7B2E]"}`}>
                  {n.label}
                </NavLink>
              ))}
            </nav>

            <div className="hidden md:flex items-center gap-3">
              <Link to="/login" data-testid="nav-login" className="text-sm font-semibold text-[#0B1733]/80 hover:text-[#9B7B2E] transition-colors">Login</Link>
              <button onClick={openDemo} data-testid="nav-book-demo-button"
                className="bg-[#0B1733] text-white rounded-full px-5 py-2.5 text-sm font-semibold hover:bg-[#0020C2] transition-colors shadow-[0_4px_14px_rgba(11,23,51,0.18)]">
                Book a Demo
              </button>
            </div>

            <button className="md:hidden text-[#0B1733]" onClick={() => setMobileOpen((o) => !o)} data-testid="nav-mobile-toggle">
              {mobileOpen ? <X size={22} /> : <List size={22} />}
            </button>
          </div>
          {mobileOpen && (
            <div className="md:hidden border-t border-[#0B1733]/10 bg-[#FFFDF7] px-6 py-4 space-y-3">
              {NAV.map((n) => (
                <NavLink key={n.to} to={n.to} end={n.to === "/"} onClick={() => setMobileOpen(false)}
                  className="block text-sm font-medium text-[#0B1733]/85 hover:text-[#9B7B2E]" data-testid={`m-${n.testid}`}>{n.label}</NavLink>
              ))}
              <Link to="/login" className="block text-sm font-semibold text-[#0B1733]/85" data-testid="m-nav-login">Login</Link>
              <button onClick={() => { setMobileOpen(false); openDemo(); }} className="w-full bg-[#0B1733] text-white rounded-full px-5 py-2.5 text-sm font-semibold" data-testid="m-nav-book-demo">Book a Demo</button>
            </div>
          )}
        </header>

        <main>{children}</main>

        {/* Footer */}
        <footer className="bg-[#111111] text-white">
          <div className="max-w-7xl mx-auto px-6 lg:px-8 py-20">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-10">
              <div>
                <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-white/50 mb-4">Product</div>
                <ul className="space-y-2 text-sm text-white/80">
                  <li><Link to="/products" className="hover:text-white">Products</Link></li>
                  <li><Link to="/use-cases" className="hover:text-white">Use Cases</Link></li>
                  <li><Link to="/partners" className="hover:text-white">Partners</Link></li>
                  <li><Link to="/login" className="hover:text-white">Login</Link></li>
                </ul>
              </div>
              <div>
                <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-white/50 mb-4">Connects to</div>
                <ul className="space-y-2 text-sm text-white/80 font-mono">
                  <li>Oracle Fusion</li><li>Oracle EBS</li><li>Microsoft Dynamics 365</li><li>IFS</li>
                </ul>
              </div>
              <div>
                <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-white/50 mb-4">Company</div>
                <ul className="space-y-2 text-sm text-white/80">
                  <li><button onClick={openDemo} className="hover:text-white" data-testid="footer-book-demo">Book a Demo</button></li>
                  <li><a href="mailto:hello@vakuai.com" className="hover:text-white">hello@vakuai.com</a></li>
                </ul>
              </div>
              <div>
                <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-white/50 mb-4">Security</div>
                <ul className="space-y-2 text-sm text-white/80">
                  <li>AES-256 encryption</li><li>Human-in-the-loop</li><li>Full audit trails</li>
                </ul>
              </div>
            </div>
            <div className="mt-16 pt-8 border-t border-white/10 flex flex-col md:flex-row items-start md:items-end justify-between gap-6">
              <div className="text-[clamp(3rem,12vw,9rem)] font-black leading-none tracking-tighter">VĀKU</div>
              <div className="text-xs text-white/40 font-mono">© {new Date().getFullYear()} Vaku · The Only AI for your organization · across applications, departments, integrations, reporting and analytics</div>
            </div>
          </div>
        </footer>

        <DemoModal open={demoOpen} onClose={() => setDemoOpen(false)} source={demoSource} />
      </div>
    </MarketingCtx.Provider>
  );
}
