import React from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import "@/App.css";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { ErpProvider } from "@/context/ErpContext";
import AppLayout from "@/components/layout/AppLayout";
import LoginPage from "@/pages/LoginPage";
import RegisterPage from "@/pages/RegisterPage";
import DashboardPage from "@/pages/DashboardPage";
import FixedDepositsPage from "@/pages/FixedDepositsPage";
import LoansPage from "@/pages/LoansPage";
import TransactionsPage from "@/pages/TransactionsPage";
import FxPage from "@/pages/FxPage";
import BankAccountsPage from "@/pages/BankAccountsPage";
import ReconciliationPage from "@/pages/ReconciliationPage";
import ApprovalsPage from "@/pages/ApprovalsPage";
import BankGuaranteePage from "@/pages/BankGuaranteePage";
import LetterOfCreditPage from "@/pages/LetterOfCreditPage";

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return (
    <div className="min-h-screen flex items-center justify-center text-xs tracking-[0.2em] uppercase font-bold text-gray-500">Loading…</div>
  );
  if (!user) return <Navigate to="/login" replace />;
  return <AppLayout>{children}</AppLayout>;
}

function PublicOnly({ children }) {
  const { user, loading } = useAuth();
  if (loading) return null;
  if (user) return <Navigate to="/dashboard" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <ErpProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<PublicOnly><LoginPage /></PublicOnly>} />
            <Route path="/register" element={<PublicOnly><RegisterPage /></PublicOnly>} />
            <Route path="/dashboard" element={<Protected><DashboardPage /></Protected>} />
            <Route path="/fixed-deposits" element={<Protected><FixedDepositsPage /></Protected>} />
            <Route path="/loans" element={<Protected><LoansPage /></Protected>} />
            <Route path="/transactions" element={<Protected><TransactionsPage /></Protected>} />
            <Route path="/fx" element={<Protected><FxPage /></Protected>} />
            <Route path="/bank-accounts" element={<Protected><BankAccountsPage /></Protected>} />
            <Route path="/reconciliation" element={<Protected><ReconciliationPage /></Protected>} />
            <Route path="/approvals" element={<Protected><ApprovalsPage /></Protected>} />
            <Route path="/bank-guarantees" element={<Protected><BankGuaranteePage /></Protected>} />
            <Route path="/letters-of-credit" element={<Protected><LetterOfCreditPage /></Protected>} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </BrowserRouter>
      </ErpProvider>
    </AuthProvider>
  );
}
