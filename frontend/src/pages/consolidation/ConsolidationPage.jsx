/**
 * Consolidation — Financial Consolidation Application.
 * Executive layout: compact header + full-width dense content.
 * Navigation lives in the left sidebar: /consolidation/:section/:sub
 */
import React from "react";
import { useParams } from "react-router-dom";
import SetupSection from "./SetupSection";
import JournalsSection from "./JournalsSection";
import WorkflowSection from "./WorkflowSection";
import CurrencySection from "./CurrencySection";
import StatementsSection from "./StatementsSection";
import ProcessingSection from "./ProcessingSection";

const SECTIONS = ["setup", "journals", "workflow", "currency", "statements", "processing"];

const TITLES = {
  setup: "Setup & Masters", journals: "Journal Management", workflow: "Approval Workflow",
  currency: "Currency Translation", statements: "Financial Statements", processing: "Consolidation Processing",
};
const SUB_TITLES = {
  setup: { config: "Fiscal Configuration", masters: "Dimension Masters", ownership: "Ownership & NCI" },
  journals: {},
  workflow: { assignments: "Workflow Setup", sla: "SLA & Notifications", tracking: "Approval Status Tracking" },
  currency: {},
  statements: { mapping: "Account Mapping", balances: "GL Balances", "balance-sheet": "Balance Sheet",
    "income-statement": "Income Statement", notes: "Notes to Accounts", download: "Download" },
  processing: { run: "Run Consolidation", reconciliation: "Intercompany Reconciliation", adjustments: "Adjustments" },
};
const SUBTITLES = {
  setup: "Fiscal calendar, dimension masters and the ownership structure that drives NCI and consolidation %.",
  journals: "Create, review and post journals with entity-wise balancing and auto-reversing support.",
  workflow: "Assign preparers & reviewers, configure SLAs, and track every Entity's approval status.",
  currency: "Monthly Average and Ending exchange rates used to translate each entity into the reporting currency.",
  statements: "Account mapping, Balance Sheet, Income Statement and the full Notes to Accounts library.",
  processing: "Run the consolidation engine, resolve intercompany mismatches and post consolidation-level adjustments.",
};

export default function ConsolidationPage() {
  const { section, sub } = useParams();
  const active = SECTIONS.includes(section) ? section : "setup";
  const subLabel = SUB_TITLES[active]?.[sub] || Object.values(SUB_TITLES[active] || {})[0];

  return (
    <div className="flex flex-col min-h-full bg-[#F8F9FA]">
      <div className="flex-none bg-white border-b border-slate-200">
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-4">
          <div>
            <div className="flex items-center gap-2 text-[10px] uppercase tracking-[0.2em] font-bold">
              <span className="text-[#C8A24B]">Financial Consolidation</span>
              {subLabel && <><span className="text-slate-300">/</span><span className="text-slate-500">{subLabel}</span></>}
            </div>
            <h1 className="mt-0.5 text-2xl font-semibold tracking-tight text-[#0F172A]" data-testid="consolidation-title">
              {TITLES[active]}
            </h1>
          </div>
          <p className="hidden xl:block max-w-md text-right text-xs leading-relaxed text-slate-500">
            {SUBTITLES[active]}
          </p>
        </div>
      </div>
      <div className="flex-1 p-4 md:p-6 w-full">
        {active === "setup" && <SetupSection sub={sub} />}
        {active === "journals" && <JournalsSection />}
        {active === "workflow" && <WorkflowSection sub={sub} />}
        {active === "currency" && <CurrencySection />}
        {active === "statements" && <StatementsSection sub={sub} />}
        {active === "processing" && <ProcessingSection sub={sub} />}
      </div>
    </div>
  );
}
