import React from "react";
import { DemoForm } from "@/components/marketing/DemoModal";
import { Plugs, ArrowsClockwise, Handshake, Check, Cube, Buildings } from "@phosphor-icons/react";

const ERPS = [
  { n: "Oracle Fusion", d: "Native REST integration across Financials, Procurement, Projects and HCM. Reads and writes live transactions with full audit trails." },
  { n: "Oracle EBS", d: "Connect E-Business Suite GL, AP, AR and Assets. Execute journals, invoices and reconciliations directly inside EBS." },
  { n: "Microsoft Dynamics 365", d: "Finance & Operations connectors for ledger, vendors, customers and reporting — automate close and P2P end-to-end." },
  { n: "IFS", d: "Integrate IFS Cloud finance, procurement and projects to run reconciliations, approvals and analytics autonomously." },
];

const TIERS = [
  { icon: Plugs, t: "Technology Partners", d: "Build and certify native connectors to your ERP, EPM or data platform on Vaku's open integration framework." },
  { icon: Handshake, t: "Implementation Partners", d: "Deliver Vaku to enterprise finance teams — co-sell, implement and support deployments across your client base." },
  { icon: Buildings, t: "Advisory & Alliances", d: "Embed Vaku into your finance transformation and managed-services practice with joint go-to-market." },
];

const Section = ({ children, className = "" }) => (
  <section className={`py-24 sm:py-32 ${className}`}><div className="max-w-7xl mx-auto px-6 lg:px-8">{children}</div></section>
);
const Eyebrow = ({ children }) => (<div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#0020C2] font-semibold">{children}</div>);

export default function PartnersPage() {
  return (
    <>
      <section className="border-b border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-20 lg:py-28">
          <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-[#555] font-semibold mb-6">Partners &amp; integrations</div>
          <h1 className="text-5xl sm:text-6xl font-bold tracking-tighter leading-[1.03] max-w-4xl">One AI, connected to <span className="text-[#0020C2]">every system you run</span></h1>
          <p className="mt-6 text-lg text-[#555] max-w-2xl">Vaku integrates natively with leading ERP and EPM platforms and partners with the firms that implement them. Read and write directly — no CSV exports, no sync delays.</p>
        </div>
      </section>

      {/* Integration partners */}
      <Section>
        <Eyebrow>Integration partners</Eyebrow>
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">Native connectors for the platforms you already use</h2>
        <div className="grid md:grid-cols-2 gap-6 mt-12">
          {ERPS.map((e) => (
            <div key={e.n} className="border border-[#e5e5e5] p-8 transition-transform hover:-translate-y-1 hover:shadow-[4px_4px_0px_#111]" data-testid={`partner-erp-${e.n.replace(/\s+/g,'-').toLowerCase()}`}>
              <div className="flex items-center gap-3">
                <Cube size={24} weight="bold" className="text-[#0020C2]" />
                <h3 className="text-xl font-bold font-mono">{e.n}</h3>
              </div>
              <p className="text-sm text-[#555] mt-3 leading-relaxed">{e.d}</p>
              <div className="mt-4 inline-flex items-center gap-2 text-xs font-mono uppercase tracking-[0.18em] text-[#0020C2]"><ArrowsClockwise size={14} weight="bold" /> Read &amp; write</div>
            </div>
          ))}
        </div>
      </Section>

      {/* Alliance program */}
      <div className="border-y border-[#e5e5e5] bg-[#f8f9fa]">
        <div className="max-w-7xl mx-auto px-6 lg:px-8 py-24">
          <Eyebrow>Alliance program</Eyebrow>
          <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">Partner with Vaku</h2>
          <div className="grid md:grid-cols-3 gap-6 mt-12">
            {TIERS.map(({ icon: Icon, t, d }) => (
              <div key={t} className="bg-white border border-[#e5e5e5] p-8" data-testid={`partner-tier-${t.replace(/\s+/g,'-').toLowerCase()}`}>
                <Icon size={28} weight="bold" className="text-[#0020C2]" />
                <h3 className="text-xl font-semibold mt-4">{t}</h3>
                <p className="text-sm text-[#555] mt-2 leading-relaxed">{d}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Partner application form */}
      <Section>
        <div className="grid lg:grid-cols-2 gap-12 items-start">
          <div>
            <Eyebrow>Become a partner</Eyebrow>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight mt-3">Apply to the Vaku partner network</h2>
            <p className="text-[#555] mt-4 leading-relaxed">Tell us about your firm and the platforms you work with. Our partnerships team will reach out within 24 hours.</p>
            <ul className="mt-8 space-y-4">
              {["Co-sell and co-market with the Vaku partnerships team","Early access to new ERP & EPM connectors","Dedicated enablement and certification"].map((t) => (
                <li key={t} className="flex gap-3 text-[#555]"><Check size={20} weight="bold" className="text-[#0020C2] shrink-0" />{t}</li>
              ))}
            </ul>
          </div>
          <div className="border border-[#111] p-8 bg-white">
            <DemoForm source="partner-application" testidPrefix="partner-demo" />
          </div>
        </div>
      </Section>
    </>
  );
}
