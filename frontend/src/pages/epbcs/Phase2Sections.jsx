/**
 * EPBCS Phase 2 — Revenue & OpEx sections (sub-view driven by sidebar route).
 */
import React from "react";
import BudgetGrid from "./BudgetGrid";
import ContractForm from "./ContractForm";

export function RevenueSection({ sub }) {
  const tab = ["other", "driver", "contract"].includes(sub) ? sub : "other";
  return (
    <div data-testid="epbcs-revenue-section">
      {tab === "other" && <BudgetGrid form="revenue_other" />}
      {tab === "driver" && <BudgetGrid form="revenue_driver" />}
      {tab === "contract" && <ContractForm form="revenue_contract" />}
    </div>
  );
}

export function OpexSection({ sub }) {
  const tab = ["contract", "driver", "other"].includes(sub) ? sub : "contract";
  return (
    <div data-testid="epbcs-opex-section">
      {tab === "contract" && <ContractForm form="opex_contract" />}
      {tab === "driver" && <BudgetGrid form="opex_driver" />}
      {tab === "other" && <BudgetGrid form="opex_other" />}
    </div>
  );
}
