import React from "react";
import api from "@/lib/api";
import {
  FileText, UserPlus, Clock, Users, BookOpen, Receipt,
  UserCircle, MagnifyingGlass, PlusCircle, Sparkle, X, Gear,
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
  const [settingsOpen, setSettingsOpen] = React.useState(false);
  const [defs, setDefs] = React.useState({ procurement_bu: "", business_unit: "", legal_employer: "", ledger_name: "", default_currency: "USD", default_country: "US" });

  React.useEffect(() => { api.get("/erp-agents/defaults").then(({ data }) => setDefs((d) => ({ ...d, ...data }))); }, []);
  const saveDefaults = async () => { await api.post("/erp-agents/defaults", defs); setSettingsOpen(false); };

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
        <button onClick={() => setSettingsOpen(true)} data-testid="erp-settings-btn" className="flex flex-col items-center gap-1 px-2 py-1 hover:bg-gray-800 ml-auto shrink-0 border-l border-gray-700 pl-4" title="Oracle Fusion Defaults">
          <Gear size={20} weight="bold" />
          <div className="text-[10px] font-semibold text-gray-300">Setup</div>
        </button>
      </div>

      {settingsOpen && (
        <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-6" onClick={() => setSettingsOpen(false)}>
          <div onClick={(e) => e.stopPropagation()} className="bg-white text-gray-900 max-w-xl w-full p-6 border border-gray-300" data-testid="erp-settings-modal">
            <div className="flex items-start justify-between">
              <div>
                <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Oracle Fusion · Tenant Defaults</div>
                <h3 className="text-2xl font-black tracking-tight mt-1">ERP Reference Setup</h3>
                <p className="text-xs text-gray-500 mt-1">These names from your Fusion pod are injected into every agent prompt as defaults.</p>
              </div>
              <button onClick={() => setSettingsOpen(false)} data-testid="erp-settings-close"><X size={18} /></button>
            </div>
            <div className="mt-6 grid grid-cols-2 gap-3">
              {[
                ["procurement_bu", "Procurement BU"],
                ["business_unit", "Business Unit"],
                ["legal_employer", "Legal Employer"],
                ["ledger_name", "Ledger Name"],
                ["default_currency", "Default Currency"],
                ["default_country", "Default Country"],
              ].map(([k, label]) => (
                <div key={k} className={k === "ledger_name" ? "col-span-2" : ""}>
                  <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block mb-1.5">{label}</label>
                  <input value={defs[k] || ""} onChange={(e) => setDefs({ ...defs, [k]: e.target.value })} data-testid={`erp-def-${k}`}
                    placeholder={k === "procurement_bu" ? "e.g. Vision Operations" : k === "ledger_name" ? "e.g. Vision Operations (USA)" : ""}
                    className="w-full border border-gray-300 px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-[#0020C2]" />
                </div>
              ))}
            </div>
            <button onClick={saveDefaults} data-testid="erp-def-save" className="mt-6 bg-[#0020C2] text-white px-4 py-2.5 text-xs font-bold uppercase tracking-wider hover:bg-[#001AA3]">Save defaults</button>
          </div>
        </div>
      )}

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
              {!defs.procurement_bu && !defs.ledger_name && (
                <div className="text-xs text-[#EAB308] border border-[#EAB308] bg-yellow-50 px-3 py-2" data-testid="agent-defaults-warning">
                  ⚠️ Oracle Fusion defaults not configured. <button onClick={() => { close(); setSettingsOpen(true); }} className="underline font-bold">Open Setup</button> to set your ProcurementBU, Ledger and LegalEmployer for better results.
                </div>
              )}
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
