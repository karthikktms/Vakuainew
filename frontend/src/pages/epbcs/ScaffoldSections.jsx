/**
 * EPBCS Phases 2-5 — scaffolded form previews.
 * Each section renders the exact forms from the functional spec (POV bar,
 * column layout, calculation rules) in a locked "activates in Phase N" state.
 */
import React from "react";
import { LockSimple } from "@phosphor-icons/react";
import { Card, PhaseBadge } from "./common";

const MONTHS = ["Jan-27", "Feb-27", "Mar-27", "…", "Dec-28"];

const SCAFFOLDS = {
  revenue: {
    phase: 2,
    forms: [
      {
        title: "Other Revenue Budgeting",
        desc: "Manual input, increment % and trend-based methods for non-contract, non-driver revenue accounts.",
        pov: ["Entity", "Division", "Cost Centre", "Currency", "Scenario", "Version"],
        cols: ["Account", "Method (Manual / Calculated)", "Baseline Value", "Increment %", ...MONTHS],
        rules: ["Budget Value = Baseline × (1 + Increment %)", "Baselines: Prior Month · CY Budget · CY Actual · Avg of CY Actual", "Jan26–Jul26 pre-filled from actuals"],
      },
      {
        title: "Driver Based Revenue Budgeting",
        desc: "Revenue derived from business drivers; recalculates instantly when a driver changes.",
        pov: ["Entity", "Division", "Cost Centre", "Currency", "Scenario", "Version"],
        cols: ["Driver / Account", "Method", "Baseline Value", "Increment %", ...MONTHS],
        rules: ["Revenue = Units Sold × Selling Price", "Revenue = Customers × Avg Revenue per Customer"],
      },
      {
        title: "Contract Based Revenue Budgeting",
        desc: "Spread contract value across planning periods — evenly or manually.",
        pov: ["Entity", "Division", "Account", "Scenario", "Version"],
        cols: ["Contract #", "Description", "Supplier", "Start Date", "End Date", "Currency", "Contract Value", "Spread Method", ...MONTHS],
        rules: ["Even Spread: system distributes contract value across the duration", "Manual Spread: user allocates each period"],
      },
    ],
  },
  opex: {
    phase: 2,
    forms: [
      {
        title: "Contract Based Expenses",
        desc: "Contract-driven operating expenses with even or manual spreads.",
        pov: ["Entity", "Division", "Account", "Scenario", "Version"],
        cols: ["Contract #", "Description", "Supplier", "Start Date", "End Date", "Expense Account", "Currency", "Contract Value", "Spread Method", ...MONTHS],
        rules: ["Even Spread or Manual Spread across the contract duration"],
      },
      {
        title: "Driver Based Expense Budgeting",
        desc: "Expenses calculated from operational drivers.",
        pov: ["Entity", "Division", "Cost Centre", "Currency", "Scenario", "Version"],
        cols: ["Driver / Account", "Method", "Baseline Value", "Increment %", ...MONTHS],
        rules: ["Training = Employees × Training Cost per Employee", "ATM Maintenance = ATMs × Maintenance Cost per ATM"],
      },
      {
        title: "Other Expenses Budgeting",
        desc: "Manual input and trend-based methods for remaining expense accounts.",
        pov: ["Entity", "Division", "Cost Centre", "Currency", "Scenario", "Version"],
        cols: ["Account", "Method", "Baseline Value", "Increment %", ...MONTHS],
        rules: ["Budget Value = Baseline × (1 + Increment %)"],
      },
    ],
  },
  capex: {
    phase: 3,
    forms: [
      {
        title: "Project CapEx — WBS Budget",
        desc: "Projects & tasks with auto-generated codes; spread total budget over the task timeline.",
        pov: ["Entity", "Division", "Version", "Scenario"],
        cols: ["Project Code (auto: DEN_26_001)", "Task # (auto)", "Project Name", "Task Name", "Description", "Supplier", "Start Date", "End Date", "Asset Category", "Useful Life (Mths)", "Currency", "Spread Method", "Total Budget", ...MONTHS],
        rules: ["Project Code = DeptCode_Year_Seq", "Even or Manual spread of Total Budget"],
      },
      {
        title: "Capital Planning & Depreciation Forecasting",
        desc: "Auto-derived capitalisation dates and monthly depreciation per project.",
        pov: ["Entity", "Division", "Version", "Scenario"],
        cols: ["Project Code", "Task #", "Project Name", "Useful Life", "Currency", "Capitalisation Date (auto)", "Asset Cost (auto)", ...MONTHS],
        rules: ["Capitalisation Date = latest Task End Date in project", "Depreciation = (Asset Cost − Salvage) ÷ Useful Life"],
      },
      {
        title: "Non-Project CapEx (Direct Procurement)",
        desc: "Direct asset purchases with automatic depreciation.",
        pov: ["Entity", "Division", "Version", "Scenario"],
        cols: ["Asset Code (auto: DEN_001)", "Description", "Purchase Date", "Supplier", "Useful Life", "Capitalization Start", "Units", "Rate", "Currency", "Salvage Value", "Asset Cost", ...MONTHS],
        rules: ["Depreciation = (Asset Cost − Salvage) ÷ Useful Life"],
      },
      {
        title: "Valid Combinations & Review",
        desc: "Cost Centre × Asset Category validity plus a consolidated CapEx & depreciation review.",
        pov: ["Entity", "Division", "Cost Centre"],
        cols: ["Cost Centre", "Asset Category", "Budgeted CapEx", "Depreciation Impact (existing + new)", ...MONTHS],
        rules: ["Asset Category masters (useful life & accounts) are already live under Setup → Dimension Masters"],
      },
    ],
  },
  workforce: {
    phase: 4,
    forms: [
      {
        title: "Existing Employees Details",
        desc: "Employee-level salary structure sourced from the HR system.",
        pov: ["Entity", "Division", "Version", "Scenario"],
        cols: ["Cost Centre", "Employee Code", "Position", "Grade", "Salary Accounts", "Monthly cost (pre-budget-cycle)"],
        rules: ["Pulled from HR system through the budget cutoff month"],
      },
      {
        title: "New Hires Request",
        desc: "Plan headcount additions; compensation auto-priced from pay scales.",
        pov: ["Entity", "Division", "Version", "Scenario", "Year"],
        cols: ["Cost Centre", "Position", "Grade", "Start Date", "Nationality Type", "Employee Category", "Headcounts"],
        rules: ["Projected compensation = Grade Pay Scale × Position Pay Scale reference"],
      },
      {
        title: "Grade & Position Pay Scales",
        desc: "Master compensation rates per grade / position and employee category.",
        pov: ["Entity", "Division", "Version", "Scenario", "Year", "Employee Category"],
        cols: ["Grade / Position", "Basic Salary", "Housing Allowance", "Transport Allowance", "Other salary accounts"],
        rules: ["Employee Category: Permanent · Temporary · Contract"],
      },
      {
        title: "Workforce Review (Account-wise)",
        desc: "Existing + new hire costs consolidated by salary account.",
        pov: ["Entity", "Division", "Cost Centre", "Version", "Scenario"],
        cols: ["Salary Account", "Existing Employee Cost", "New Hire Cost", "Total Employee Cost", ...MONTHS],
        rules: ["Total Employee Cost = Existing + New Hire (derived)"],
      },
    ],
  },
  financials: {
    phase: 5,
    forms: [
      {
        title: "Budgeted Income Statement",
        desc: "P&L consolidated live from Revenue, OpEx, CapEx depreciation and Workforce modules.",
        pov: ["Entity", "Division", "Cost Centre", "Currency", "Scenario", "Version"],
        cols: ["Account (income & expense)", "Jan-26", "…", "Dec-27"],
        rules: ["Fully derived — no direct input"],
      },
      {
        title: "Budgeted Balance Sheet",
        desc: "Balance sheet items budgeted via manual, driver, trend or assumption-based methods.",
        pov: ["Entity", "Division", "Cost Centre", "Currency", "Scenario", "Version"],
        cols: ["Account (assets / liabilities / equity)", "Method", "Baseline Value", "Increment %", ...MONTHS],
        rules: ["Budget Value = Baseline × (1 + Increment %)", "Assets = Liabilities + Equity check"],
      },
      {
        title: "Approval Workflow",
        desc: "First Pass → Assigned for Comments → Under Review → Approved / Rejected, per form.",
        pov: ["Entity", "Division", "Form"],
        cols: ["Owner", "Status", "Actions (Take Ownership · Save · Assign · Promote · Approve · Reject · Reassign · Comment)"],
        rules: ["Approved data is locked for edits", "Full audit trail of status changes & annotations"],
      },
    ],
  },
  dashboards: {
    phase: 5,
    forms: [
      {
        title: "Planning Dashboards",
        desc: "Interactive dashboards for real-time monitoring of budgets vs actuals vs forecast.",
        pov: ["Entity", "Division", "Scenario", "Version"],
        cols: ["Revenue trend", "OpEx by cost centre", "CapEx pipeline", "Headcount plan", "Budget vs Actual variance"],
        rules: ["Customisable per business requirement"],
      },
    ],
  },
};

export default function ScaffoldSection({ section }) {
  const cfg = SCAFFOLDS[section];
  if (!cfg) return null;
  return (
    <div className="space-y-5" data-testid={`epbcs-scaffold-${section}`}>
      <div className="flex items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
        <LockSimple size={18} weight="fill" className="text-amber-600 shrink-0" />
        <p className="text-[13px] text-amber-800">
          These forms are <b>scaffolded from your functional specification</b> and activate in{" "}
          <b>Phase {cfg.phase}</b>. The Phase 1 foundation (Setup Masters, Budget Cycle, Role Matrix) is live now.
        </p>
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        {cfg.forms.map((f) => (
          <Card key={f.title} testid={`epbcs-scaffold-card-${f.title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`}>
            <div className="flex items-start justify-between gap-2 mb-1">
              <h3 className="font-bold tracking-tight">{f.title}</h3>
              <PhaseBadge phase={cfg.phase} />
            </div>
            <p className="text-[12px] text-gray-500 mb-3">{f.desc}</p>
            <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-1">POV</div>
            <div className="flex flex-wrap gap-1 mb-3">
              {f.pov.map((p) => (
                <span key={p} className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-[#0020C2]/10 text-[#0020C2]">{p}</span>
              ))}
            </div>
            <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-1">Columns</div>
            <div className="overflow-x-auto mb-3 rounded border border-gray-200">
              <div className="flex divide-x divide-gray-200 min-w-max">
                {f.cols.map((c, i) => (
                  <div key={i} className="px-2 py-1.5 text-[10px] font-semibold text-gray-600 bg-gray-50 whitespace-nowrap">{c}</div>
                ))}
              </div>
              <div className="h-8 bg-white flex items-center justify-center text-[10px] text-gray-300 uppercase tracking-widest">
                input rows unlock in phase {cfg.phase}
              </div>
            </div>
            <ul className="space-y-1">
              {f.rules.map((r, i) => (
                <li key={i} className="text-[11px] text-gray-600 flex gap-1.5">
                  <span className="text-[#0020C2] font-bold">·</span>{r}
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
    </div>
  );
}
