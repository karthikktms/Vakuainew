import React from "react";
import {
  FileText, UserPlus, Clock, Users, BookOpen, Receipt,
  UserCircle, MagnifyingGlass, PlusCircle, Sparkle,
} from "@phosphor-icons/react";

const AGENTS = [
  { key: "invoice-create", label: "Invoice Creation", icon: FileText },
  { key: "supplier-create", label: "Supplier Creation", icon: UserPlus },
  { key: "invoice-ageing", label: "Invoice Ageing", icon: Clock },
  { key: "supplier-ageing", label: "Supplier Ageing", icon: Users },
  { key: "journal-create", label: "Journal Creation", icon: BookOpen },
  { key: "receipt-create", label: "Receipt Creation", icon: Receipt },
  { key: "customer-create", label: "Customer Creation", icon: UserCircle },
  { key: "get-hr", label: "Get (Employees / Jobs / Apps)", icon: MagnifyingGlass },
  { key: "create-hr", label: "Create (Employees / Jobs / Apps)", icon: PlusCircle },
];

export default function ErpAgentsBar() {
  const [open, setOpen] = React.useState(null);

  return (
    <div className="border-b border-gray-200 bg-gray-900 text-white" data-testid="erp-agents-bar">
      <div className="px-6 py-3 flex items-center gap-6 overflow-x-auto">
        <div className="flex items-center gap-2 shrink-0 pr-4 border-r border-gray-700">
          <Sparkle size={16} weight="fill" className="text-[#7B8EFF]" />
          <div>
            <div className="text-[10px] tracking-[0.25em] uppercase font-bold text-gray-400">ERP</div>
            <div className="text-xs font-black tracking-tight">AI Agents</div>
          </div>
        </div>
        {AGENTS.map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            data-testid={`agent-${key}`}
            onClick={() => setOpen(key)}
            className="flex flex-col items-center gap-1 px-2 py-1 hover:bg-gray-800 transition-colors min-w-[88px] shrink-0"
            title={label}
          >
            <Icon size={20} weight="bold" />
            <div className="text-[10px] font-semibold text-gray-300 leading-tight text-center max-w-[88px] truncate">{label}</div>
          </button>
        ))}
      </div>
      {open && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-6" onClick={() => setOpen(null)}>
          <div onClick={(e) => e.stopPropagation()} className="bg-white text-gray-900 max-w-md w-full p-6 border border-gray-300" data-testid={`agent-modal-${open}`}>
            <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">ERP Agent</div>
            <h3 className="text-2xl font-black tracking-tight mt-1">{AGENTS.find((a) => a.key === open)?.label}</h3>
            <p className="text-sm text-gray-600 mt-4">
              This AI agent will automate the corresponding ERP workflow. Connect your ERP (SAP, Oracle, NetSuite or Tally) credentials in Settings to activate it.
            </p>
            <button onClick={() => setOpen(null)} data-testid="agent-modal-close" className="mt-6 bg-[#0020C2] text-white px-4 py-2 text-xs font-bold uppercase tracking-wider hover:bg-[#001AA3]">Got it</button>
          </div>
        </div>
      )}
    </div>
  );
}
