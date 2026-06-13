import React from "react";
import api from "@/lib/api";
import { X, Gear } from "@phosphor-icons/react";
import { useErp, AGENTS } from "@/context/ErpContext";

export default function AgentRunModal() {
  const { openAgent, setOpenAgent, setSetupOpen, profile } = useErp();
  const [prompt, setPrompt] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState(null);

  const agent = AGENTS.find((a) => a.key === openAgent);

  React.useEffect(() => { setPrompt(""); setResult(null); }, [openAgent]);

  if (!openAgent) return null;

  const close = () => { setOpenAgent(null); setPrompt(""); setResult(null); };

  const run = async () => {
    if (!prompt.trim()) return;
    setBusy(true); setResult(null);
    try {
      const { data } = await api.post(`/erp-agents/${openAgent}/run`, { prompt });
      setResult(data);
    } catch (e) {
      setResult({ status: "error", message: e?.response?.data?.detail || e.message });
    } finally { setBusy(false); }
  };

  return (
    <div className="fixed inset-0 bg-black/60 z-50 flex items-center justify-center p-6" onClick={close}>
      <div onClick={(e) => e.stopPropagation()} className="bg-white text-gray-900 max-w-2xl w-full max-h-[90vh] overflow-y-auto border border-gray-300" data-testid={`agent-modal-${openAgent}`}>
        <div className="p-6 border-b border-gray-200 flex items-start justify-between">
          <div>
            <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Oracle Fusion ERP · Claude Sonnet 4.5</div>
            <h3 className="text-2xl font-black tracking-tight mt-1">{agent?.label}</h3>
            <p className="text-xs text-gray-500 mt-1">{agent?.hint}</p>
          </div>
          <button onClick={close} data-testid="agent-modal-close"><X size={18} /></button>
        </div>
        <div className="p-6 space-y-4">
          <div className="flex items-center justify-between">
            <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block">Natural-language command</label>
            <button onClick={() => { close(); setSetupOpen(true); }} data-testid="agent-open-profile"
              className="text-[11px] font-semibold text-gray-500 hover:text-[#0020C2] flex items-center gap-1">
              <Gear size={13} weight="bold" /> {profile?.oracle_username || "Set up profile"}
            </button>
          </div>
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
              {result.insights && result.insights.headline && (
                <div className="mt-3 border-l-4 border-[#0020C2] bg-white p-3" data-testid="agent-insights">
                  <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-[#0020C2] mb-1">AI Insights</div>
                  <div className="text-sm font-semibold text-gray-900 mb-2">{result.insights.headline}</div>
                  {result.insights.bullets?.length > 0 && (
                    <ul className="text-xs text-gray-700 space-y-1 list-disc pl-5 mb-2">
                      {result.insights.bullets.map((b, i) => <li key={i}>{b}</li>)}
                    </ul>
                  )}
                  {result.insights.top_items?.length > 0 && (
                    <div className="mt-2 border-t border-gray-100 pt-2">
                      <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-1">Top items</div>
                      <ul className="text-xs space-y-1">
                        {result.insights.top_items.map((it, i) => (
                          <li key={i} className="flex justify-between gap-3 font-mono">
                            <span className="truncate text-gray-800">{it.label}</span>
                            <span className="text-gray-600 shrink-0">{it.value}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
              {result.insights && result.insights.skipped && (
                <div className="mt-3 text-[11px] text-gray-500" data-testid="agent-insights-skipped">
                  AI insights skipped: {result.insights.skipped}
                </div>
              )}
              {result.email_result && (
                <div
                  data-testid="agent-email-result"
                  className={`mt-3 text-xs px-3 py-2 border ${
                    result.email_result.sent
                      ? "border-green-200 bg-green-50 text-green-800"
                      : "border-yellow-200 bg-yellow-50 text-yellow-800"
                  }`}
                >
                  <span className="font-bold uppercase tracking-wider text-[10px] mr-2">
                    Email {result.email_result.sent ? "Sent" : result.email_result.status}
                  </span>
                  {result.email_result.recipient ? <span className="font-mono">{result.email_result.recipient}</span> : null}
                  {result.email_result.message ? <span> · {result.email_result.message}</span> : null}
                </div>
              )}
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
  );
}
