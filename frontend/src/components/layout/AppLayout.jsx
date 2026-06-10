import React from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import {
  ChartLine, Vault, HandCoins, ListBullets, CurrencyCircleDollar,
  Bank, ArrowsClockwise, SignOut, Buildings, ShieldCheck,
  Certificate, Scroll,
} from "@phosphor-icons/react";
import ErpAgentsBar from "@/components/layout/ErpAgentsBar";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: ChartLine, testid: "nav-dashboard" },
  { to: "/fixed-deposits", label: "Fixed Deposits", icon: Vault, testid: "nav-fds" },
  { to: "/loans", label: "Loans", icon: HandCoins, testid: "nav-loans" },
  { to: "/bank-guarantees", label: "Bank Guarantees", icon: Certificate, testid: "nav-bg" },
  { to: "/letters-of-credit", label: "Letters of Credit", icon: Scroll, testid: "nav-lc" },
  { to: "/transactions", label: "Transactions", icon: ListBullets, testid: "nav-txns" },
  { to: "/fx", label: "FX & MTM", icon: CurrencyCircleDollar, testid: "nav-fx" },
  { to: "/bank-accounts", label: "Bank Accounts", icon: Bank, testid: "nav-banks" },
  { to: "/reconciliation", label: "Reconciliation", icon: ArrowsClockwise, testid: "nav-reco" },
  { to: "/approvals", label: "Approvals", icon: ShieldCheck, testid: "nav-approvals" },
];

export default function AppLayout({ children }) {
  const { user, logout } = useAuth();
  const nav = useNavigate();

  return (
    <div className="min-h-screen flex bg-white">
      {/* Sidebar */}
      <aside className="w-60 shrink-0 border-r border-gray-200 bg-white flex flex-col">
        <div className="px-6 py-6 border-b border-gray-200">
          <Link to="/dashboard" className="flex items-center gap-2" data-testid="brand-link">
            <Buildings size={22} weight="bold" className="text-[#0020C2]" />
            <div>
              <div className="font-black text-base tracking-tight">DHANADA</div>
              <div className="text-[10px] tracking-[0.2em] uppercase text-gray-500">the Only App</div>
            </div>
          </Link>
        </div>
        <nav className="flex-1 px-3 py-4 space-y-0.5">
          {NAV.map(({ to, label, icon: Icon, testid }) => (
            <NavLink
              key={to}
              to={to}
              data-testid={testid}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-gray-900 text-white"
                    : "text-gray-700 hover:bg-gray-100"
                }`
              }
            >
              <Icon size={18} weight="bold" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-gray-200 p-4">
          <div className="text-[10px] tracking-[0.2em] uppercase text-gray-500 mb-1">User</div>
          <div className="text-sm font-semibold truncate" data-testid="user-email">{user?.email}</div>
          <div className="mt-1 inline-block text-[9px] tracking-[0.2em] uppercase font-bold border border-gray-300 px-1.5 py-0.5" data-testid="user-role">{user?.role || "user"}</div>
          <button
            data-testid="logout-btn"
            onClick={async () => { await logout(); nav("/login"); }}
            className="mt-3 w-full flex items-center justify-center gap-2 border border-gray-300 px-3 py-2 text-xs font-semibold uppercase tracking-wider hover:bg-gray-50"
          >
            <SignOut size={14} weight="bold" /> Sign out
          </button>
        </div>
      </aside>

      {/* Content */}
      <main className="flex-1 overflow-auto">
        <ErpAgentsBar />
        {children}
      </main>
    </div>
  );
}
