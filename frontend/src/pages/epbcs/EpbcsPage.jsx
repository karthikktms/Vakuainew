/**
 * EPBCS — Planning & Budgeting Cloud Services.
 * Navigation lives in the left sidebar (Planning & Budgeting group):
 *   /planning/:section/:sub  e.g. /planning/workforce/hires
 */
import React from "react";
import { useParams } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import SetupSection from "./SetupSection";
import { RevenueSection, OpexSection } from "./Phase2Sections";
import CapexSection from "./CapexSection";
import WorkforceSection from "./WorkforceSection";
import FinancialsSection from "./FinancialsSection";
import DashboardsSection from "./DashboardsSection";

const SECTIONS = ["setup", "revenue", "opex", "capex", "workforce", "financials", "dashboards"];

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
  const { section, sub } = useParams();
  const active = SECTIONS.includes(section) ? section : "setup";

  return (
    <div>
      <PageHeader eyebrow="Planning & Budgeting" title="EPBCS Suite"
        subtitle={SUBTITLES[active]} testid="epbcs-title" />
      <div className="p-8">
        {active === "setup" && <SetupSection sub={sub} />}
        {active === "revenue" && <RevenueSection sub={sub} />}
        {active === "opex" && <OpexSection sub={sub} />}
        {active === "capex" && <CapexSection sub={sub} />}
        {active === "workforce" && <WorkforceSection sub={sub} />}
        {active === "financials" && <FinancialsSection sub={sub} />}
        {active === "dashboards" && <DashboardsSection />}
      </div>
    </div>
  );
}
