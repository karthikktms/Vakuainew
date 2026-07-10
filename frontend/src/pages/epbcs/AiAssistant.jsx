/** Floating AI chat with confirm-to-apply proposals. Reused by EPBCS (defaults) and other modules via props. */
import React, { useEffect, useRef, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { Sparkle, X, PaperPlaneRight, CircleNotch, CheckCircle,
         XCircle, ArrowsClockwise, WarningCircle } from "@phosphor-icons/react";

const KIND_LABELS = {
  budget_update: "Budget update", master_create: "New master member",
  master_update: "Master update", project_create: "New CapEx project",
  asset_create: "New asset purchase", cycle_update: "Cycle update",
  deal_create: "New trade deal", deal_update: "Deal update", movement_update: "Movement update",
};

const ProposalCard = ({ p, base, onDecide }) => {
  const [busy, setBusy] = useState("");
  const act = async (kind) => {
    setBusy(kind);
    try {
      await api.post(`${base}/${kind}`, { proposal_id: p.id });
      onDecide(p.id, kind === "confirm" ? "applied" : "dismissed");
      toast[kind === "confirm" ? "success" : "info"](
        kind === "confirm" ? "Proposal applied" : "Proposal dismissed");
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Action failed");
    } finally { setBusy(""); }
  };
  const kindLabel = KIND_LABELS[p.kind] || String(p.kind || "").replace(/_/g, " ");
  return (
    <div className="mt-2 border border-[#C8A24B]/50 bg-amber-50/40 rounded-sm p-3"
      data-testid={`ai-proposal-${p.id}`}>
      <div className="flex items-center gap-1.5 text-[9px] font-bold uppercase tracking-[0.15em] text-[#8a6d2b]">
        <WarningCircle size={12} weight="fill" /> Proposed change — {kindLabel}
      </div>
      <p className="mt-1.5 text-[12px] leading-relaxed text-slate-700">{p.summary}</p>
      {p.reason && <p className="mt-1 text-[11px] italic text-slate-500">Why: {p.reason}</p>}
      {p.status === "pending" ? (
        <div className="mt-2.5 flex gap-2">
          <button onClick={() => act("confirm")} disabled={!!busy}
            data-testid={`ai-confirm-${p.id}`}
            className="inline-flex items-center gap-1.5 bg-[#0B1E3F] text-white px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider rounded hover:bg-[#132a52] disabled:opacity-50">
            {busy === "confirm" ? <CircleNotch size={12} className="animate-spin" /> : <CheckCircle size={12} weight="bold" />}
            Confirm &amp; apply
          </button>
          <button onClick={() => act("dismiss")} disabled={!!busy}
            data-testid={`ai-dismiss-${p.id}`}
            className="inline-flex items-center gap-1.5 border border-slate-300 text-slate-600 px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider rounded hover:bg-slate-50 disabled:opacity-50">
            <XCircle size={12} weight="bold" /> Dismiss
          </button>
        </div>
      ) : (
        <div className={`mt-2 inline-flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider ${p.status === "applied" ? "text-[#1F6B4A]" : "text-slate-400"}`}
          data-testid={`ai-proposal-status-${p.id}`}>
          {p.status === "applied" ? <CheckCircle size={12} weight="fill" /> : <XCircle size={12} weight="fill" />}
          {p.status}
        </div>
      )}
    </div>
  );
};

const renderText = (text) => {
  const parts = String(text || "").split(/(\*\*[^*]+\*\*)/g);
  return parts.map((p, i) =>
    p.startsWith("**") && p.endsWith("**") ? <b key={i}>{p.slice(2, -2)}</b> : p);
};

const Message = ({ m, base, onDecide }) => (
  <div className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
    <div className={`max-w-[85%] px-3 py-2 text-[12.5px] leading-relaxed whitespace-pre-wrap rounded-sm ${
      m.role === "user" ? "bg-[#0B1E3F] text-white" : "bg-white border border-slate-200 text-slate-700"}`}>
      {renderText(m.text)}
      {(m.proposals || []).map((p) => <ProposalCard key={p.id} p={p} base={base} onDecide={onDecide} />)}
    </div>
  </div>
);

export default function AiAssistant({ base = "/epbcs/ai", title = "Planning AI Assistant",
  fabLabel = "Planning AI", storageKey = "epbcs_ai_session",
  placeholder = "Ask about masters, budgets, CapEx, workforce…",
  hint = "“What is total budgeted revenue?” · “List all cost centres” · “Set account 40100 to 50,000 in Jan 2027” — updates always wait for your confirmation." }) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const newSess = () => {
    const id = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()));
    localStorage.setItem(storageKey, id);
    return id;
  };
  const [sessionId, setSessionId] = useState(() => localStorage.getItem(storageKey) || newSess());
  const bottomRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    api.get(`${base}/history?session_id=${sessionId}`)
      .then((r) => setMessages(r.data.messages || []))
      .catch(() => {});
  }, [open, sessionId, base]);

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, busy]);

  const onDecide = (pid, status) =>
    setMessages((ms) => ms.map((m) => ({
      ...m, proposals: (m.proposals || []).map((p) => p.id === pid ? { ...p, status } : p) })));

  const send = async () => {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    setMessages((ms) => [...ms, { role: "user", text }]);
    setBusy(true);
    try {
      const r = await api.post(`${base}/chat`, { session_id: sessionId, message: text });
      setMessages((ms) => [...ms, { role: "assistant", text: r.data.reply, proposals: r.data.proposals || [] }]);
    } catch (e) {
      setMessages((ms) => [...ms, { role: "assistant",
        text: e?.response?.data?.detail || "Sorry — something went wrong. Please try again." }]);
    } finally { setBusy(false); }
  };

  const reset = () => { setSessionId(newSess()); setMessages([]); };

  return (
    <>
      {!open && (
        <button onClick={() => setOpen(true)} data-testid="ai-assistant-fab"
          className="fixed bottom-6 right-6 z-40 flex items-center gap-2 bg-[#0B1E3F] text-white pl-4 pr-5 py-3 rounded-full shadow-xl border border-[#C8A24B]/60 hover:bg-[#132a52] transition-colors">
          <Sparkle size={18} weight="fill" className="text-[#C8A24B]" />
          <span className="text-[12px] font-bold uppercase tracking-wider">{fabLabel}</span>
        </button>
      )}
      {open && (
        <div className="fixed bottom-6 right-6 z-40 w-[420px] max-w-[calc(100vw-2rem)] h-[600px] max-h-[calc(100vh-6rem)] flex flex-col bg-[#F8F9FA] border border-slate-300 shadow-2xl rounded-sm overflow-hidden"
          data-testid="ai-assistant-panel">
          <div className="flex-none flex items-center justify-between bg-[#0B1E3F] px-4 py-3">
            <div className="flex items-center gap-2">
              <Sparkle size={16} weight="fill" className="text-[#C8A24B]" />
              <span className="text-[12px] font-bold uppercase tracking-[0.15em] text-white">{title}</span>
            </div>
            <div className="flex items-center gap-1">
              <button onClick={reset} title="New chat" data-testid="ai-new-chat-btn"
                className="p-1.5 text-gray-400 hover:text-white"><ArrowsClockwise size={15} weight="bold" /></button>
              <button onClick={() => setOpen(false)} data-testid="ai-close-btn"
                className="p-1.5 text-gray-400 hover:text-white"><X size={15} weight="bold" /></button>
            </div>
          </div>
          <div className="flex-1 overflow-y-auto px-3 py-4 space-y-3" data-testid="ai-message-list">
            {messages.length === 0 && !busy && (
              <div className="text-center mt-10 px-6">
                <Sparkle size={26} weight="fill" className="text-[#C8A24B] mx-auto" />
                <p className="mt-3 text-[13px] font-semibold text-[#0B1E3F]">Ask me anything about your data</p>
                <p className="mt-1.5 text-[11.5px] leading-relaxed text-slate-500">{hint}</p>
              </div>
            )}
            {messages.map((m, i) => <Message key={i} m={m} base={base} onDecide={onDecide} />)}
            {busy && (
              <div className="flex items-center gap-2 text-[11px] text-slate-500 px-1" data-testid="ai-thinking">
                <CircleNotch size={13} className="animate-spin text-[#C8A24B]" /> Working — reading your data…
              </div>
            )}
            <div ref={bottomRef} />
          </div>
          <div className="flex-none border-t border-slate-200 bg-white p-2.5 flex items-center gap-2">
            <input value={input} onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && send()}
              placeholder={placeholder}
              data-testid="ai-chat-input"
              className="flex-1 px-3 py-2 text-[12.5px] border border-slate-200 rounded-sm focus:outline-none focus:border-[#C8A24B]" />
            <button onClick={send} disabled={!input.trim() || busy} data-testid="ai-send-btn"
              className="p-2.5 bg-[#0B1E3F] text-white rounded-sm hover:bg-[#132a52] disabled:opacity-40">
              <PaperPlaneRight size={15} weight="fill" />
            </button>
          </div>
        </div>
      )}
    </>
  );
}
