/**
 * EPBCS Phase 2 — Revenue & OpEx sections (sub-view driven by sidebar route).
 */
import React from "react";
import BudgetGrid from "./BudgetGrid";
import ContractForm from "./ContractForm";
import HospitalityGrid from "./HospitalityGrid";

export function RevenueSection({ sub }) {
  const tab = ["other", "driver", "contract", "product", "hosp1", "hosp2"].includes(sub) ? sub : "other";
  return (
    <div data-testid="epbcs-revenue-section">
      {tab === "other" && <BudgetGrid form="revenue_other" />}
      {tab === "driver" && <BudgetGrid form="revenue_driver" />}
      {tab === "contract" && <ContractForm form="revenue_contract" />}
      {tab === "product" && <BudgetGrid form="revenue_product" />}
      {tab === "hosp1" && <HospitalityGrid form="revenue_hosp_form1" />}
      {tab === "hosp2" && <HospitalityGrid form="revenue_hosp_form2" />}
    </div>
  );
}

export function OpexSection({ sub }) {
  const tab = ["contract", "driver", "other", "hosp1", "hosp2"].includes(sub) ? sub : "contract";
  return (
    <div data-testid="epbcs-opex-section">
      {tab === "contract" && <ContractForm form="opex_contract" />}
      {tab === "driver" && <BudgetGrid form="opex_driver" />}
      {tab === "other" && <BudgetGrid form="opex_other" />}
      {tab === "hosp1" && <HospitalityGrid form="opex_hosp_form1" />}
      {tab === "hosp2" && <HospitalityGrid form="opex_hosp_form2" />}
    </div>
  );
}
