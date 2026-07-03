/**
 * EPBCS — Planning & Budgeting Cloud Services.
 * Top-level module with sub-navigation. Section comes from the route:
 *   /planning/setup | revenue | opex | capex | workforce | financials | dashboards
 */
import React from "react";
import { useParams, useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import SetupSection from "./SetupSection";
import { RevenueSection, OpexSection } from "./Phase2Sections";
import CapexSection from "./CapexSection";
import WorkforceSection from "./WorkforceSection";
import FinancialsSection from "./FinancialsSection";
import DashboardsSection from "./DashboardsSection";

const SECTIONS = [
  { key: "setup",      label: "Setup" },
  { key: "revenue",    label: "Revenue" },
  { key: "opex",       label: "OpEx" },
  { key: "capex",      label: "CapEx" },
  { key: "workforce",  label: "Workforce" },
  { key: "financials", label: "Financials" },
  { key: "dashboards", label: "Dashboards" },
];

const SUBTITLES = {
  setup:      "Define your planning dimensions, budget cycle, role matrix and user access — the foundation for every budgeting form.",
  revenue:    "Budget revenue five ways: manual input, increment %, driver-based, contract-based and trend-based.",
  opex:       "Plan operating expenses via contracts, drivers, increments and trends.",
  capex:      "Project (WBS) and non-project capital expenditure with automated depreciation forecasting.",
  workforce:  "Existing employee costs, new hire requests and grade/position pay scales.",
  financials: "Budgeted Income Statement and Balance Sheet, consolidated from every planning module.",
  dashboards: "Interactive dashboards for real-time monitoring of budgets and forecasts.",
};

export default function EpbcsPage() {
  const { section } = useParams();
  const nav = useNavigate();
  const active = SECTIONS.some((s) => s.key === section) ? section : "setup";

  return (
    <div>
      <PageHeader eyebrow="Planning & Budgeting" title="EPBCS Suite"
        subtitle={SUBTITLES[active]} testid="epbcs-title" />
      <div className="px-8 pt-4 flex flex-wrap gap-1 bg-gradient-to-b from-white to-gray-50 border-b border-gray-200" data-testid="epbcs-section-tabs">
        {SECTIONS.map(({ key, label, phase }) => (
          <button key={key} onClick={() => nav(`/planning/${key}`)} data-testid={`epbcs-section-${key}`}
            className={`px-4 py-2.5 text-[12px] font-bold uppercase tracking-wider rounded-t-lg border-b-2 transition-colors ${
              active === key
                ? "border-[#0020C2] text-[#0020C2] bg-white shadow-sm"
                : "border-transparent text-gray-500 hover:text-gray-800 hover:bg-white/60"
            }`}>
            {label}
            {phase && <span className="ml-1.5 text-[9px] font-bold text-amber-600">P{phase}</span>}
          </button>
        ))}
      </div>
      <div className="p-8">
        {active === "setup" && <SetupSection />}
        {active === "revenue" && <RevenueSection />}
        {active === "opex" && <OpexSection />}
        {active === "capex" && <CapexSection />}
        {active === "workforce" && <WorkforceSection />}
        {active === "financials" && <FinancialsSection />}
        {active === "dashboards" && <DashboardsSection />}
      </div>
    </div>
  );
}
