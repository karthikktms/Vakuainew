import React, { createContext, useContext, useState, useCallback, useEffect } from "react";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

export const AGENTS = [
  // Core ERP agents
  { key: "invoice-create", category: "core", label: "Invoice Creation", hint: 'e.g. "Create AP invoice for supplier ABC Ltd, $5000, NET30"' },
  { key: "supplier-create", category: "core", label: "Supplier Creation", hint: 'e.g. "Create supplier Acme Inc, USA, payment terms NET45"' },
  { key: "invoice-ageing", category: "core", label: "Invoice Ageing", hint: 'e.g. "Show invoices overdue more than 30 days"' },
  { key: "supplier-ageing", category: "core", label: "Supplier Ageing", hint: 'e.g. "List top 10 suppliers by outstanding balance"' },
  { key: "journal-create", category: "core", label: "Journal Creation", hint: 'e.g. "Post journal: Debit Cash $1000, Credit Sales $1000"' },
  { key: "receipt-create", category: "core", label: "Receipt Creation", hint: 'e.g. "Apply $500 receipt to customer XYZ invoice INV-001"' },
  { key: "customer-create", category: "core", label: "Customer Creation", hint: 'e.g. "Create customer Globex Corp, billing USD, NET30"' },
  { key: "get-hr", category: "core", label: "Get (Employees / Jobs / Apps)", hint: 'e.g. "List active employees in Finance department"' },
  { key: "create-hr", category: "core", label: "Create (Employees / Jobs / Apps)", hint: 'e.g. "Create employee John Doe, Accountant, joining 2026-07-01"' },
  { key: "purchase-req-create", category: "core", label: "Purchase Requisition", hint: 'e.g. "Raise a requisition for 10 laptops, $1200 each, deliver to HQ by next month"' },
  { key: "purchase-order-create", category: "core", label: "Purchase Order", hint: 'e.g. "Create a PO to supplier Acme for 100 units of item A at $25, ship to Dubai warehouse"' },
  { key: "rfp-create", category: "core", label: "RFP Creation & Publish", hint: 'e.g. "Create an RFP for office furniture, invite suppliers Acme and Globex, close in 14 days"' },
  { key: "bank-transfer", category: "core", label: "Bank Transfers", hint: 'e.g. "Transfer $50,000 from Corporate USD account to Operations USD account today"' },
  { key: "bank-balance", category: "core", label: "Bank Balance (Real-time)", hint: 'e.g. "Show the latest balance of the Corporate USD bank account"' },
  { key: "asset-addition", category: "core", label: "Fixed Asset Addition", hint: 'e.g. "Add a new laptop asset, cost $1500, in service today, category Computer-PC, location San Jose"' },
  { key: "asset-transfer", category: "core", label: "Asset Location Transfer", hint: 'e.g. "Transfer asset FA-1001 from San Jose to Dubai office"' },
  { key: "asset-reconcile", category: "core", label: "Asset Reconciliation (Count)", hint: 'e.g. "Reconcile asset FA-1001 after physical count: 2 units found at Dubai office"' },

  // Finance Efficiency agents — read Oracle Fusion GL Trial Balance + drill to subledgers
  { key: "finance-account-overview", category: "finance_efficiency", label: "Financial Account Overview", hint: 'e.g. "Show Apr-26 trial balance for Vision Operations ledger — opening, activity, closing per account"' },
  { key: "finance-anomaly", category: "finance_efficiency", label: "Anomaly Intelligence", hint: 'e.g. "Find unusual journals in Apr-26 over $100K and drill to AP / AR root causes"' },
  { key: "finance-variance", category: "finance_efficiency", label: "Variance Review", hint: 'e.g. "Compare Apr-26 actuals vs budget for Vision Operations and flag variances over 10%"' },
  { key: "finance-future-insight", category: "finance_efficiency", label: "Future Insight", hint: 'e.g. "Forecast Q3-26 revenue accounts (4xxx) based on the last 6 months of activity"' },
  { key: "finance-narrative", category: "finance_efficiency", label: "Management Narrative", hint: 'e.g. "Generate Apr-26 MIS commentary for Vision Operations and email it to cfo@example.com"' },
  { key: "finance-monthend", category: "finance_efficiency", label: "Month End Closure", hint: 'e.g. "Check Apr-26 close readiness for Vision Operations across GL, AP, AR, FA"' },
];

const ErpContext = createContext(null);

export function ErpProvider({ children }) {
  const { user } = useAuth();
  const [profile, setProfile] = useState(null);     // null = unknown, object = loaded
  const [openAgent, setOpenAgent] = useState(null);  // agent key for the run modal
  const [setupOpen, setSetupOpen] = useState(false); // profile setup modal
  const [pendingAgent, setPendingAgent] = useState(null); // agent to resume after setup

  const fetchProfile = useCallback(async () => {
    try {
      const { data } = await api.get("/erp-agents/my-profile");
      setProfile(data);
      return data;
    } catch {
      setProfile({ configured: false });
      return { configured: false };
    }
  }, []);

  useEffect(() => {
    if (user) fetchProfile();
    else setProfile(null);
  }, [user, fetchProfile]);

  // Click an agent: if profile not configured, open setup first and resume after.
  const launchAgent = useCallback((key) => {
    if (profile && profile.configured) {
      setOpenAgent(key);
    } else {
      setPendingAgent(key);
      setSetupOpen(true);
    }
  }, [profile]);

  const onProfileSaved = useCallback(async () => {
    setSetupOpen(false);
    const fresh = await fetchProfile();
    if (pendingAgent && fresh.configured) {
      setOpenAgent(pendingAgent);
      setPendingAgent(null);
    }
  }, [pendingAgent, fetchProfile]);

  const value = {
    profile, fetchProfile,
    openAgent, setOpenAgent,
    setupOpen, setSetupOpen,
    pendingAgent, setPendingAgent,
    launchAgent, onProfileSaved,
  };
  return <ErpContext.Provider value={value}>{children}</ErpContext.Provider>;
}

export const useErp = () => useContext(ErpContext);
