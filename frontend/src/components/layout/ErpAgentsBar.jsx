import React from "react";
import api from "@/lib/api";
import {
  FileText, UserPlus, Clock, Users, BookOpen, Receipt,
  UserCircle, MagnifyingGlass, PlusCircle, Sparkle, X,
} from "@phosphor-icons/react";

const AGENTS = [
  { key: "invoice-create", label: "Invoice Creation", icon: FileText, hint: 'e.g. "Create AP invoice for supplier ABC Ltd, $5000, NET30"' },
  { key: "supplier-create", label: "Supplier Creation", icon: UserPlus, hint: 'e.g. "Create supplier Acme Inc, USA, payment terms NET45"' },
  { key: "invoice-ageing", label: "Invoice Ageing", icon: Clock, hint: 'e.g. "Show invoices overdue more than 30 days"' },
  { key: "supplier-ageing", label: "Supplier Ageing", icon: Users, hint: 'e.g. "List top 10 suppliers by outstanding balance"' },
  { key: "journal-create", label: "Journal Creation", icon: BookOpen, hint: 'e.g. "Post journal: Debit Cash $1000, Credit Sales $1000"' },
  { key: "receipt-create", label: "Receipt Creation", icon: Receipt, hint: 'e.g. "Apply $500 receipt to customer XYZ invoice INV-001"' },
  { key: "customer-create", label: "Customer Creation", icon: UserCircle, hint: 'e.g. "Create customer Globex Corp, billing USD, NET30"' },
  { key: "get-hr", label: "Get (Employees / Jobs / Apps)", icon: MagnifyingGlass, hint: 'e.g. "List active employees in Finance department"' },
  { key: "create-hr", label: "Create (Employees / Jobs / Apps)", icon: PlusCircle, hint: 'e.g. "Create employee John Doe, Accountant, joining 2026-07-01"' },
];

export default function ErpAgentsBar() {
  const [open, setOpen] = React.useState(null);
  const [prompt, setPrompt] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState(null);

  const agent = AGENTS.find((a) => a.key === open);

  const run = async () => {
    if (!prompt.trim()) return;
    setBusy(true); setResult(null);
    try {
      const { data } = await api.post(`/erp-agents/${open}/run`, { prompt });
      setResult(data);
    } catch (e) {
      setResult({ status: "error", message: e?.response?.data?.detail || e.message });
    } finally { setBusy(false); }
  };

  const close = () => { setOpen(null); setPrompt(""); setResult(null); };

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
          <button key={key} data-testid={`agent-${key}`} onClick={() => setOpen(key)}
            className="flex flex-col items-center gap-1 px-2 py-1 hover:bg-gray-800 transition-colors min-w-[88px] shrink-0" title={label}>
            <Icon size={20} weight="bold" />
            <div className="text-[10px] font-semibold text-gray-300 leading-tight text-center max-w-[88px] truncate">{label}</div>
          </button>
        ))}
      </div>

      {open && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-6" onClick={close}>
          <div onClick={(e) => e.stopPropagation()} className="bg-white text-gray-900 max-w-2xl w-full max-h-[90vh] overflow-y-auto border border-gray-300" data-testid={`agent-modal-${open}`}>
            <div className="p-6 border-b border-gray-200 flex items-start justify-between">
              <div>
                <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Oracle Fusion ERP · Claude Sonnet 4.5</div>
                <h3 className="text-2xl font-black tracking-tight mt-1">{agent?.label}</h3>
                <p className="text-xs text-gray-500 mt-1">{agent?.hint}</p>
              </div>
              <button onClick={close} data-testid="agent-modal-close"><X size={18} /></button>
            </div>
            <div className="p-6 space-y-4">
              <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block">Natural-language command</label>
              <textarea data-testid="agent-prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3}
                className="w-full border border-gray-300 px-3 py-2.5 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-[#0020C2]" placeholder={agent?.hint} />
              <button onClick={run} disabled={busy} data-testid="agent-run"
                className="bg-[#0020C2] text-white px-4 py-2.5 text-xs font-bold uppercase tracking-wider hover:bg-[#001AA3] disabled:opacity-50">
                {busy ? "Running…" : "Send to Oracle Fusion"}
              </button>
              {result && (
                <div className="border border-gray-200 bg-gray-50 p-4" data-testid="agent-result">
                  <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Status: {result.status}{result.http_status ? ` · HTTP ${result.http_status}` : ""}</div>
                  {result.message && <div className="text-sm mt-2 text-gray-700">{result.message}</div>}
                  {result.parsed_payload && (
                    <>
                      <div className="mt-3 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">LLM-parsed payload</div>
                      <pre className="text-[11px] font-mono bg-white border border-gray-200 p-2 mt-1 overflow-x-auto max-h-40">{JSON.stringify(result.parsed_payload, null, 2)}</pre>
                    </>
                  )}
                  {result.oracle_response && (
                    <>
                      <div className="mt-3 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Oracle Fusion response</div>
                      <pre className="text-[11px] font-mono bg-white border border-gray-200 p-2 mt-1 overflow-x-auto max-h-60">{JSON.stringify(result.oracle_response, null, 2).slice(0, 2000)}</pre>
                    </>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
