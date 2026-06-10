import React, { createContext, useContext, useState, useCallback, useEffect } from "react";
import api from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

export const AGENTS = [
  { key: "invoice-create", label: "Invoice Creation", hint: 'e.g. "Create AP invoice for supplier ABC Ltd, $5000, NET30"' },
  { key: "supplier-create", label: "Supplier Creation", hint: 'e.g. "Create supplier Acme Inc, USA, payment terms NET45"' },
  { key: "invoice-ageing", label: "Invoice Ageing", hint: 'e.g. "Show invoices overdue more than 30 days"' },
  { key: "supplier-ageing", label: "Supplier Ageing", hint: 'e.g. "List top 10 suppliers by outstanding balance"' },
  { key: "journal-create", label: "Journal Creation", hint: 'e.g. "Post journal: Debit Cash $1000, Credit Sales $1000"' },
  { key: "receipt-create", label: "Receipt Creation", hint: 'e.g. "Apply $500 receipt to customer XYZ invoice INV-001"' },
  { key: "customer-create", label: "Customer Creation", hint: 'e.g. "Create customer Globex Corp, billing USD, NET30"' },
  { key: "get-hr", label: "Get (Employees / Jobs / Apps)", hint: 'e.g. "List active employees in Finance department"' },
  { key: "create-hr", label: "Create (Employees / Jobs / Apps)", hint: 'e.g. "Create employee John Doe, Accountant, joining 2026-07-01"' },
  { key: "purchase-req-create", label: "Purchase Requisition", hint: 'e.g. "Raise a requisition for 10 laptops, $1200 each, deliver to HQ by next month"' },
  { key: "purchase-order-create", label: "Purchase Order", hint: 'e.g. "Create a PO to supplier Acme for 100 units of item A at $25, ship to Dubai warehouse"' },
  { key: "rfp-create", label: "RFP Creation & Publish", hint: 'e.g. "Create an RFP for office furniture, invite suppliers Acme and Globex, close in 14 days"' },
  { key: "bank-transfer", label: "Bank Transfers", hint: 'e.g. "Transfer $50,000 from Corporate USD account to Operations USD account today"' },
  { key: "bank-balance", label: "Bank Balance (Real-time)", hint: 'e.g. "Show the latest balance of the Corporate USD bank account"' },
  { key: "asset-addition", label: "Fixed Asset Addition", hint: 'e.g. "Add a new laptop asset, cost $1500, in service today, category Computer-PC, location San Jose"' },
  { key: "asset-transfer", label: "Asset Location Transfer", hint: 'e.g. "Transfer asset FA-1001 from San Jose to Dubai office"' },
  { key: "asset-reconcile", label: "Asset Reconciliation (Count)", hint: 'e.g. "Reconcile asset FA-1001 after physical count: 2 units found at Dubai office"' },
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
