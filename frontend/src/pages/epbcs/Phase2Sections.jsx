/**
 * EPBCS Phase 2 — Revenue & OpEx sections with live budgeting forms.
 */
import React, { useState } from "react";
import BudgetGrid from "./BudgetGrid";
import ContractForm from "./ContractForm";

const TabBar = ({ tabs, tab, setTab, testid }) => (
  <div className="flex flex-wrap gap-2" data-testid={testid}>
    {tabs.map(([k, l]) => (
      <button key={k} onClick={() => setTab(k)} data-testid={`${testid}-${k}`}
        className={`px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded-full border transition-colors ${
          tab === k ? "border-[#0020C2] bg-[#0020C2] text-white" : "border-gray-300 text-gray-600 hover:border-gray-500"
        }`}>{l}</button>
    ))}
  </div>
);

export function RevenueSection() {
  const [tab, setTab] = useState("other");
  return (
    <div className="space-y-5" data-testid="epbcs-revenue-section">
      <TabBar testid="revenue-tabs" tab={tab} setTab={setTab} tabs={[
        ["other", "Other Revenue"], ["driver", "Driver Based"], ["contract", "Contract Based"],
      ]} />
      {tab === "other" && <BudgetGrid form="revenue_other" />}
      {tab === "driver" && <BudgetGrid form="revenue_driver" />}
      {tab === "contract" && <ContractForm form="revenue_contract" />}
    </div>
  );
}

export function OpexSection() {
  const [tab, setTab] = useState("contract");
  return (
    <div className="space-y-5" data-testid="epbcs-opex-section">
      <TabBar testid="opex-tabs" tab={tab} setTab={setTab} tabs={[
        ["contract", "Contract Based"], ["driver", "Driver Based"], ["other", "Other Expenses"],
      ]} />
      {tab === "contract" && <ContractForm form="opex_contract" />}
      {tab === "driver" && <BudgetGrid form="opex_driver" />}
      {tab === "other" && <BudgetGrid form="opex_other" />}
    </div>
  );
}
