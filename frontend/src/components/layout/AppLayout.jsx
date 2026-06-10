import React from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { useErp, AGENTS } from "@/context/ErpContext";
import {
  ChartLine, Vault, HandCoins, ListBullets, CurrencyCircleDollar,
  Bank, ArrowsClockwise, SignOut, ShieldCheck,
  Certificate, Scroll, Sparkle, CaretDown,
  FileText, UserPlus, Clock, Users, BookOpen, Receipt,
  UserCircle, MagnifyingGlass, PlusCircle,
  ClipboardText, ShoppingCart, Megaphone, ArrowsLeftRight,
  Wallet, Package, MapPin, ListChecks,
} from "@phosphor-icons/react";
import ProfileSetupModal from "@/components/erp/ProfileSetupModal";
import AgentRunModal from "@/components/erp/AgentRunModal";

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

const AGENT_ICONS = {
  "invoice-create": FileText,
  "supplier-create": UserPlus,
  "invoice-ageing": Clock,
  "supplier-ageing": Users,
  "journal-create": BookOpen,
  "receipt-create": Receipt,
  "customer-create": UserCircle,
  "get-hr": MagnifyingGlass,
  "create-hr": PlusCircle,
  "purchase-req-create": ClipboardText,
  "purchase-order-create": ShoppingCart,
  "rfp-create": Megaphone,
  "bank-transfer": ArrowsLeftRight,
  "bank-balance": Wallet,
  "asset-addition": Package,
  "asset-transfer": MapPin,
  "asset-reconcile": ListChecks,
};

export default function AppLayout({ children }) {
  const { user, logout } = useAuth();
  const { launchAgent } = useErp();
  const nav = useNavigate();
  const [erpOpen, setErpOpen] = React.useState(true);

  const navItemClass = ({ isActive }) =>
    `flex items-center gap-3 px-3 py-2.5 text-sm font-medium transition-colors ${
      isActive ? "bg-gray-900 text-white" : "text-gray-700 hover:bg-gray-100"
    }`;

  return (
    <div className="min-h-screen flex bg-white">
      {/* Sidebar */}
      <aside className="w-60 shrink-0 border-r border-gray-200 bg-white flex flex-col">
        <div className="px-6 py-6 border-b border-gray-200">
          <Link to="/dashboard" className="flex items-center gap-2.5" data-testid="brand-link">
            <img src="/vaku-logo.png" alt="Vaku" className="h-10 w-10 rounded-lg object-cover" />
            <div>
              <div className="text-[10px] tracking-[0.2em] uppercase text-gray-500">the Only AI</div>
            </div>
          </Link>
        </div>
        <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
          {NAV.map(({ to, label, icon: Icon, testid }) => (
            <NavLink key={to} to={to} data-testid={testid} className={navItemClass}>
              <Icon size={18} weight="bold" />
              <span>{label}</span>
            </NavLink>
          ))}

          {/* ERP AI Agents group */}
          <div className="pt-4 mt-2 border-t border-gray-200">
            <button
              onClick={() => setErpOpen((o) => !o)}
              data-testid="erp-agents-group-toggle"
              className="w-full flex items-center justify-between px-3 py-2 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 hover:text-gray-900"
            >
              <span className="flex items-center gap-2">
                <Sparkle size={14} weight="fill" className="text-[#0020C2]" /> ERP AI Agents
              </span>
              <CaretDown size={12} weight="bold" className={`transition-transform ${erpOpen ? "" : "-rotate-90"}`} />
            </button>
            {erpOpen && (
              <div className="mt-1 space-y-0.5" data-testid="erp-agents-group">
                {AGENTS.map(({ key, label }) => {
                  const Icon = AGENT_ICONS[key] || Sparkle;
                  return (
                    <button
                      key={key}
                      data-testid={`agent-${key}`}
                      onClick={() => launchAgent(key)}
                      className="w-full flex items-center gap-3 px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-100 transition-colors text-left"
                      title={label}
                    >
                      <Icon size={16} weight="bold" className="shrink-0 text-gray-500" />
                      <span className="truncate">{label}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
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
        {children}
      </main>

      {/* ERP modals (global) */}
      <ProfileSetupModal />
      <AgentRunModal />
    </div>
  );
}
