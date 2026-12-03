/**
 * Schedule & Financial Analyzer — standalone page (separate from Schedule III
 * Reports): upload monthly data maintained outside Oracle Fusion, run
 * variance / movement / ratio analysis with an AI narrative, and reconcile
 * / drill into Oracle Fusion journal entries for the mapped accounts.
 */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { PageHeader } from "@/components/layout/PageHeader";
import {
  Calculator, UploadSimple, Sparkle, ArrowsClockwise, CheckCircle, XCircle,
  TrendUp, TrendDown, Gear, MagnifyingGlass, X,
} from "@phosphor-icons/react";
import { toast } from "sonner";

const fmt = (n) => (n == null ? "—" : Number(n).toLocaleString("en-IN", { maximumFractionDigits: 0 }));
const fmtPct = (n) => (n == null ? "—" : `${(n * 100).toFixed(1)}%`);

function Card({ children, className = "", testid }) {
  return <div data-testid={testid} className={`rounded-sm border border-slate-200 bg-white shadow-sm p-5 ${className}`}>{children}</div>;
}

function SectionTitle({ children }) {
  return <h3 className="text-[11px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-3">{children}</h3>;
}

// ------------------------------------------- Upload monthly data
function UploadPanel({ onUploaded }) {
  const [ledgers, setLedgers] = useState([]);
  const [ledgerId, setLedgerId] = useState("");
  const [period, setPeriod] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [tbType, setTbType] = useState("period");
  const [busy, setBusy] = useState(false);

  useEffect(() => { api.get("/epm/ledgers").then((r) => setLedgers(r.data || [])); }, []);

  const upload = async (file, inputEl) => {
    if (!ledgerId || !period) { toast.error("Pick a ledger and a period (YYYY-MM) first"); return; }
    const fd = new FormData();
    fd.append("file", file);
    fd.append("ledger_id", ledgerId);
    fd.append("period", period);
    fd.append("currency", currency);
    fd.append("tb_type", tbType);
    setBusy(true);
    try {
      await api.post("/epbcs/fin-reports/tb-quick-upload", fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success(`Uploaded Trial Balance for ${period}`);
      onUploaded();
    } catch (e) { toast.error(e?.response?.data?.detail || e.message); }
    finally { setBusy(false); if (inputEl) inputEl.value = ""; }
  };

  return (
    <Card testid="fa-upload-panel">
      <SectionTitle>Upload monthly data maintained outside Oracle Fusion</SectionTitle>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col">
          <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Ledger</span>
          <select value={ledgerId} onChange={(e) => setLedgerId(e.target.value)} data-testid="fa-upload-ledger-select"
            className="text-[13px] font-semibold text-[#0B1E3F] bg-white border border-slate-200 rounded-sm px-2 py-1.5 min-w-[220px]">
            <option value="">Select ledger…</option>
            {ledgers.map((l) => <option key={l.id} value={l.id}>{l.name} ({l.currency})</option>)}
          </select>
        </label>
        <label className="flex flex-col">
          <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Period</span>
          <input value={period} onChange={(e) => setPeriod(e.target.value)} placeholder="2026-09" data-testid="fa-upload-period-input"
            className="text-[13px] font-semibold text-[#0B1E3F] bg-white border border-slate-200 rounded-sm px-2 py-1.5 w-28" />
        </label>
        <label className="flex flex-col">
          <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Currency</span>
          <input value={currency} onChange={(e) => setCurrency(e.target.value.toUpperCase())} data-testid="fa-upload-currency-input"
            className="text-[13px] font-semibold text-[#0B1E3F] bg-white border border-slate-200 rounded-sm px-2 py-1.5 w-20" />
        </label>
        <label className="flex flex-col">
          <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">TB Type</span>
          <select value={tbType} onChange={(e) => setTbType(e.target.value)} data-testid="fa-upload-tbtype-select"
            className="text-[13px] font-semibold text-[#0B1E3F] bg-white border border-slate-200 rounded-sm px-2 py-1.5">
            <option value="period">Monthly</option>
            <option value="opening_balance">Opening Balance (one-time)</option>
          </select>
        </label>
        <label className="inline-flex items-center gap-2 bg-[#0B1E3F] text-white px-4 py-2 text-[12px] font-bold uppercase tracking-wider rounded-sm cursor-pointer hover:bg-[#13296b] transition-colors">
          <UploadSimple size={14} weight="bold" /> {busy ? "Uploading…" : "Upload CSV/XLSX"}
          <input type="file" accept=".csv,.xlsx" className="hidden" data-testid="fa-upload-file-input"
            onChange={(e) => e.target.files[0] && upload(e.target.files[0], e.target)} />
        </label>
      </div>
      <p className="text-[11px] text-slate-500 mt-2">Columns: account, account_name, debit, credit. This feeds the same Trial Balance used by Schedule III Reports.</p>
    </Card>
  );
}

// ------------------------------------------- Ratio / Variance / Movement / AI
function fmtRatio(r) {
  if (r.value == null) return "—";
  if (r.key.includes("margin") || r.key.includes("roa") || r.key.includes("roe") || r.key === "equity_ratio") return fmtPct(r.value);
  if (r.key === "working_capital") return fmt(r.value);
  return Number(r.value).toFixed(2);
}

function RatioCard({ r }) {
  if (r.unavailable) {
    return (
      <div className="rounded-sm border border-dashed border-slate-300 bg-slate-50 p-3" data-testid={`fa-ratio-${r.key}`}>
        <div className="text-[11px] font-bold text-slate-500">{r.label}</div>
        <div className="text-[11px] text-slate-400 mt-1">{r.reason}</div>
      </div>
    );
  }
  return (
    <div className="rounded-sm border border-slate-200 bg-white shadow-sm p-3" data-testid={`fa-ratio-${r.key}`}>
      <div className="text-[11px] font-bold text-slate-500">{r.label}</div>
      <div className="text-xl font-black text-[#0B1E3F] mt-1 font-tabular-nums">{fmtRatio(r)}</div>
      <div className="text-[10px] text-slate-400 mt-0.5">{r.formula}</div>
    </div>
  );
}

function MoversTable({ rows, kind, testid }) {
  if (!rows?.length) return <p className="text-[12px] text-slate-400" data-testid={`${testid}-empty`}>No {kind} data available for this period.</p>;
  return (
    <table className="text-[12px] w-full border-collapse" data-testid={testid}>
      <thead>
        <tr className="text-left text-[10px] tracking-[0.1em] uppercase text-slate-600 bg-[#F1F5F9]">
          <th className="py-2 px-3">Line</th>
          <th className="py-2 px-3 text-right">Current</th>
          <th className="py-2 px-3 text-right">{kind === "variance" ? "Prior Year" : "Prior Month"}</th>
          <th className="py-2 px-3 text-right">Δ</th>
          {kind === "variance" && <th className="py-2 px-3 text-right">%</th>}
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const delta = kind === "variance" ? r.delta : r.movement;
          const base = kind === "variance" ? r.comparative : r.current - r.movement;
          return (
            <tr key={r.key} className="border-b border-slate-100" data-testid={`${testid}-row-${r.key}`}>
              <td className="py-1.5 px-3">{r.label} <span className="text-slate-400">· {r.section}</span></td>
              <td className="py-1.5 px-3 text-right font-tabular-nums">{fmt(r.current)}</td>
              <td className="py-1.5 px-3 text-right font-tabular-nums text-slate-500">{fmt(base)}</td>
              <td className={`py-1.5 px-3 text-right font-tabular-nums font-semibold ${delta >= 0 ? "text-emerald-700" : "text-red-600"}`}>
                <span className="inline-flex items-center gap-1">{delta >= 0 ? <TrendUp size={11} weight="bold" /> : <TrendDown size={11} weight="bold" />}{fmt(delta)}</span>
              </td>
              {kind === "variance" && <td className="py-1.5 px-3 text-right font-tabular-nums text-slate-500">{r.pct == null ? "—" : `${r.pct}%`}</td>}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function AnalysisPanel({ ledgers, tbs, refreshKey }) {
  const [formatType, setFormatType] = useState("ind_as");
  const [formats, setFormats] = useState([]);
  const [tbId, setTbId] = useState("");
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const [narrative, setNarrative] = useState("");
  const [aiBusy, setAiBusy] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => { api.get("/epbcs/fin-reports/formats").then((r) => setFormats(r.data || [])); }, []);

  const run = async () => {
    if (!tbId) { setError("Pick a Trial Balance first"); return; }
    setError(null); setData(null); setNarrative("");
    setBusy(true);
    try {
      const { data } = await api.post("/fin-analyzer/analysis", { tb_id: tbId, format_type: formatType });
      setData(data);
    } catch (e) { setError(e?.response?.data?.detail || e.message); }
    finally { setBusy(false); }
  };

  const genInsights = async () => {
    setAiBusy(true);
    try {
      const { data: r } = await api.post("/fin-analyzer/ai-insights", { analysis: data });
      setNarrative(r.narrative);
    } catch (e) { toast.error(e?.response?.data?.detail || e.message); }
    finally { setAiBusy(false); }
  };

  return (
    <Card testid="fa-analysis-panel">
      <SectionTitle>Variance · Movement · Ratio Analysis</SectionTitle>
      <div className="flex flex-wrap items-end gap-3 mb-4">
        <label className="flex flex-col">
          <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Format</span>
          <select value={formatType} onChange={(e) => setFormatType(e.target.value)} data-testid="fa-analysis-format-select"
            className="text-[13px] font-semibold text-[#0B1E3F] bg-white border border-slate-200 rounded-sm px-2 py-1.5 min-w-[220px]">
            {formats.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}
          </select>
        </label>
        <label className="flex flex-col">
          <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Trial Balance</span>
          <select value={tbId} onChange={(e) => setTbId(e.target.value)} data-testid="fa-analysis-tb-select"
            className="text-[13px] font-semibold text-[#0B1E3F] bg-white border border-slate-200 rounded-sm px-2 py-1.5 min-w-[280px]">
            <option value="">Select Trial Balance…</option>
            {tbs.map((t) => {
              const ledger = ledgers.find((l) => l.id === t.ledger_id);
              return <option key={t.id} value={t.id}>{ledger?.name || t.ledger_id} · {t.period}</option>;
            })}
          </select>
        </label>
        <button onClick={run} disabled={busy} data-testid="fa-analysis-run-button"
          className="bg-[#C8A24B] text-[#0B1E3F] px-4 py-2 text-[12px] font-bold uppercase tracking-wider rounded-sm disabled:opacity-50">
          {busy ? "Analyzing…" : "Run Analysis"}
        </button>
      </div>
      {error && <p className="text-[12px] text-red-600 font-semibold" data-testid="fa-analysis-error">{error}</p>}

      {data && (
        <div className="space-y-6" data-testid="fa-analysis-results">
          <div className="grid sm:grid-cols-4 gap-3">
            {data.balance_sheet.grand_totals.map((g) => (
              <div key={g.label} className="rounded-sm border border-slate-200 p-3" data-testid={`fa-grandtotal-${g.label.replace(/\s+/g, "-")}`}>
                <div className="text-[10px] uppercase font-bold text-slate-500">{g.label}</div>
                <div className="text-lg font-black text-[#0B1E3F] font-tabular-nums">{fmt(g.amount)}</div>
              </div>
            ))}
            {data.profit_loss.grand_totals.map((g) => (
              <div key={g.label} className="rounded-sm border border-slate-200 p-3" data-testid={`fa-grandtotal-pl-${g.label.replace(/\s+/g, "-")}`}>
                <div className="text-[10px] uppercase font-bold text-slate-500">{g.label}</div>
                <div className="text-lg font-black text-[#0B1E3F] font-tabular-nums">{fmt(g.amount)}</div>
              </div>
            ))}
          </div>

          <div>
            <SectionTitle>Ratio Analysis</SectionTitle>
            <div className="grid sm:grid-cols-4 gap-3">
              {data.ratios.map((r) => <RatioCard key={r.key} r={r} />)}
            </div>
          </div>

          <div>
            <SectionTitle>Variance — vs same period last year{!data.comparative_tb && " (no prior-year Trial Balance found)"}</SectionTitle>
            <div className="rounded-sm border border-slate-200 overflow-auto"><MoversTable rows={data.variance.balance_sheet} kind="variance" testid="fa-variance-bs" /></div>
            <div className="rounded-sm border border-slate-200 overflow-auto mt-2"><MoversTable rows={data.variance.profit_loss} kind="variance" testid="fa-variance-pl" /></div>
          </div>

          <div>
            <SectionTitle>Movement — vs prior month{!data.movement_tb && " (no prior-month Trial Balance found)"}</SectionTitle>
            <div className="rounded-sm border border-slate-200 overflow-auto"><MoversTable rows={data.movement.balance_sheet} kind="movement" testid="fa-movement-bs" /></div>
            <div className="rounded-sm border border-slate-200 overflow-auto mt-2"><MoversTable rows={data.movement.profit_loss} kind="movement" testid="fa-movement-pl" /></div>
          </div>

          <div>
            <div className="flex items-center justify-between mb-2">
              <SectionTitle>AI-Driven Insights</SectionTitle>
              <button onClick={genInsights} disabled={aiBusy} data-testid="fa-ai-insights-button"
                className="inline-flex items-center gap-1.5 bg-[#0B1E3F] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded-sm disabled:opacity-50">
                <Sparkle size={12} weight="fill" /> {aiBusy ? "Thinking…" : "Generate AI Insights"}
              </button>
            </div>
            {narrative && <p className="text-[13px] text-slate-700 leading-relaxed bg-slate-50 border border-slate-200 rounded-sm p-4" data-testid="fa-ai-narrative">{narrative}</p>}
          </div>
        </div>
      )}
    </Card>
  );
}

// ------------------------------------------- Oracle reconciliation + journal drill-down
function JournalModal({ accountCode, period, onClose }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    api.post("/fin-analyzer/journal-drilldown", { account_code: accountCode, period })
      .then((r) => setData(r.data))
      .catch((e) => setError(e?.response?.data?.detail || e.message))
      .finally(() => setBusy(false));
  }, [accountCode, period]);

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4" data-testid="fa-journal-modal">
      <div className="bg-white rounded-sm shadow-xl max-w-2xl w-full max-h-[80vh] overflow-auto">
        <div className="flex items-center justify-between p-4 border-b border-slate-200 sticky top-0 bg-white">
          <h3 className="text-sm font-bold text-[#0B1E3F]">Journal Entries — {accountCode} · {period}</h3>
          <button onClick={onClose} data-testid="fa-journal-modal-close"><X size={18} /></button>
        </div>
        <div className="p-4">
          {busy && <p className="text-[12px] text-slate-500">Querying Oracle Fusion…</p>}
          {error && <p className="text-[12px] text-red-600 font-semibold" data-testid="fa-journal-modal-error">{error}</p>}
          {data && !data.lines.length && <p className="text-[12px] text-slate-400">No journal lines found for this account/period.</p>}
          {data && data.lines.length > 0 && (
            <table className="text-[11px] w-full border-collapse" data-testid="fa-journal-lines-table">
              <thead>
                <tr className="text-left text-[9px] uppercase tracking-wider text-slate-500 bg-slate-50">
                  <th className="py-1.5 px-2">Batch</th><th className="py-1.5 px-2">Journal</th>
                  <th className="py-1.5 px-2">Description</th>
                  <th className="py-1.5 px-2 text-right">Debit</th><th className="py-1.5 px-2 text-right">Credit</th>
                </tr>
              </thead>
              <tbody>
                {data.lines.map((l, i) => (
                  <tr key={i} className="border-b border-slate-100">
                    <td className="py-1 px-2">{l.batch_name}</td><td className="py-1 px-2">{l.journal_name}</td>
                    <td className="py-1 px-2">{l.description}</td>
                    <td className="py-1 px-2 text-right">{fmt(l.debit)}</td><td className="py-1 px-2 text-right">{fmt(l.credit)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}

function ReconcilePanel({ ledgers, tbs }) {
  const [settings, setSettings] = useState({ ledger_name: "", currency: "USD", coa_segments: 5, account_segment_position: 3 });
  const [showSettings, setShowSettings] = useState(false);
  const [formatType, setFormatType] = useState("ind_as");
  const [tbId, setTbId] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [drill, setDrill] = useState(null);

  useEffect(() => { api.get("/fin-analyzer/settings").then((r) => setSettings(r.data)); }, []);

  const saveSettings = async () => {
    try {
      const { data } = await api.post("/fin-analyzer/settings", settings);
      setSettings(data);
      toast.success("Oracle settings saved");
      setShowSettings(false);
    } catch (e) { toast.error(e?.response?.data?.detail || e.message); }
  };

  const reconcile = async () => {
    if (!tbId) { setError("Pick a Trial Balance first"); return; }
    setError(null); setResult(null); setBusy(true);
    try {
      const { data } = await api.post("/fin-analyzer/reconcile", { tb_id: tbId, format_type: formatType });
      setResult(data);
    } catch (e) { setError(e?.response?.data?.detail || e.message); }
    finally { setBusy(false); }
  };

  return (
    <Card testid="fa-reconcile-panel">
      <div className="flex items-center justify-between mb-3">
        <SectionTitle>Reconcile Supporting Schedules with Oracle Fusion</SectionTitle>
        <button onClick={() => setShowSettings((v) => !v)} data-testid="fa-reconcile-settings-toggle"
          className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-500 hover:text-[#0B1E3F]">
          <Gear size={13} weight="bold" /> Oracle Settings
        </button>
      </div>
      {showSettings && (
        <div className="flex flex-wrap items-end gap-3 bg-slate-50 border border-slate-200 rounded-sm p-3 mb-4" data-testid="fa-reconcile-settings">
          <label className="flex flex-col">
            <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Oracle Ledger Name</span>
            <input value={settings.ledger_name} onChange={(e) => setSettings((s) => ({ ...s, ledger_name: e.target.value }))}
              data-testid="fa-settings-ledger-name" className="text-[12px] bg-white border border-slate-200 rounded-sm px-2 py-1 min-w-[220px]" />
          </label>
          <label className="flex flex-col">
            <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Currency</span>
            <input value={settings.currency} onChange={(e) => setSettings((s) => ({ ...s, currency: e.target.value.toUpperCase() }))}
              data-testid="fa-settings-currency" className="text-[12px] bg-white border border-slate-200 rounded-sm px-2 py-1 w-20" />
          </label>
          <label className="flex flex-col">
            <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5"># CoA Segments</span>
            <input type="number" value={settings.coa_segments} onChange={(e) => setSettings((s) => ({ ...s, coa_segments: Number(e.target.value) }))}
              data-testid="fa-settings-coa-segments" className="text-[12px] bg-white border border-slate-200 rounded-sm px-2 py-1 w-20" />
          </label>
          <label className="flex flex-col">
            <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Natural Account Position</span>
            <input type="number" value={settings.account_segment_position} onChange={(e) => setSettings((s) => ({ ...s, account_segment_position: Number(e.target.value) }))}
              data-testid="fa-settings-account-position" className="text-[12px] bg-white border border-slate-200 rounded-sm px-2 py-1 w-20" />
          </label>
          <button onClick={saveSettings} data-testid="fa-settings-save-button"
            className="bg-[#0B1E3F] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded-sm">Save</button>
        </div>
      )}
      <div className="flex flex-wrap items-end gap-3 mb-4">
        <label className="flex flex-col">
          <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Format</span>
          <select value={formatType} onChange={(e) => setFormatType(e.target.value)} data-testid="fa-reconcile-format-select"
            className="text-[13px] font-semibold text-[#0B1E3F] bg-white border border-slate-200 rounded-sm px-2 py-1.5">
            <option value="ind_as">Ind AS Schedule III</option>
            <option value="standard">Standard</option>
            <option value="banking">Banking / NBFC</option>
          </select>
        </label>
        <label className="flex flex-col">
          <span className="text-[9px] uppercase font-bold tracking-[0.15em] text-slate-500 mb-0.5">Trial Balance</span>
          <select value={tbId} onChange={(e) => setTbId(e.target.value)} data-testid="fa-reconcile-tb-select"
            className="text-[13px] font-semibold text-[#0B1E3F] bg-white border border-slate-200 rounded-sm px-2 py-1.5 min-w-[280px]">
            <option value="">Select Trial Balance…</option>
            {tbs.map((t) => {
              const ledger = ledgers.find((l) => l.id === t.ledger_id);
              return <option key={t.id} value={t.id}>{ledger?.name || t.ledger_id} · {t.period}</option>;
            })}
          </select>
        </label>
        <button onClick={reconcile} disabled={busy} data-testid="fa-reconcile-run-button"
          className="inline-flex items-center gap-1.5 bg-[#C8A24B] text-[#0B1E3F] px-4 py-2 text-[12px] font-bold uppercase tracking-wider rounded-sm disabled:opacity-50">
          <ArrowsClockwise size={13} weight="bold" /> {busy ? "Reconciling…" : "Reconcile with Oracle Fusion"}
        </button>
      </div>
      {error && <p className="text-[12px] text-red-600 font-semibold" data-testid="fa-reconcile-error">{error}</p>}
      {result && (
        <div data-testid="fa-reconcile-results">
          <div className="flex items-center gap-4 mb-3 text-[12px] font-semibold">
            <span className="text-emerald-700 inline-flex items-center gap-1" data-testid="fa-reconcile-matched"><CheckCircle size={14} weight="fill" /> {result.matched_count} matched</span>
            <span className="text-red-600 inline-flex items-center gap-1" data-testid="fa-reconcile-mismatched"><XCircle size={14} weight="fill" /> {result.mismatched_count} mismatched</span>
            <span className="text-slate-400">of {result.checked_count} checked</span>
          </div>
          <div className="rounded-sm border border-slate-200 overflow-auto max-h-[500px]">
            <table className="text-[12px] w-full border-collapse">
              <thead>
                <tr className="text-left text-[10px] tracking-[0.1em] uppercase text-slate-600 bg-[#F1F5F9] sticky top-0">
                  <th className="py-2 px-3">Account</th><th className="py-2 px-3 text-right">Our Balance</th>
                  <th className="py-2 px-3 text-right">Oracle Balance</th><th className="py-2 px-3 text-right">Δ</th>
                  <th className="py-2 px-3"></th><th className="py-2 px-3"></th>
                </tr>
              </thead>
              <tbody>
                {result.results.map((r) => (
                  <tr key={r.account_code} className="border-b border-slate-100" data-testid={`fa-reconcile-row-${r.account_code}`}>
                    <td className="py-1.5 px-3">{r.account_code} <span className="text-slate-400">{r.account_name}</span></td>
                    <td className="py-1.5 px-3 text-right font-tabular-nums">{fmt(r.our_balance)}</td>
                    <td className="py-1.5 px-3 text-right font-tabular-nums">{fmt(r.oracle_balance)}</td>
                    <td className="py-1.5 px-3 text-right font-tabular-nums">{r.delta == null ? "—" : fmt(r.delta)}</td>
                    <td className="py-1.5 px-3">{r.matched ? <CheckCircle size={14} weight="fill" className="text-emerald-600" /> : <XCircle size={14} weight="fill" className="text-red-500" />}</td>
                    <td className="py-1.5 px-3">
                      <button onClick={() => setDrill({ account_code: r.account_code, period: result.tb.period })}
                        data-testid={`fa-drill-${r.account_code}`} className="text-[10px] font-bold uppercase text-[#0B1E3F] hover:underline inline-flex items-center gap-1">
                        <MagnifyingGlass size={11} weight="bold" /> Journal
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {drill && <JournalModal accountCode={drill.account_code} period={drill.period} onClose={() => setDrill(null)} />}
    </Card>
  );
}

// ------------------------------------------- Page
export default function FinancialAnalyzerPage() {
  const [ledgers, setLedgers] = useState([]);
  const [tbs, setTbs] = useState([]);
  const [refreshKey, setRefreshKey] = useState(0);

  const load = () => {
    api.get("/epm/ledgers").then((r) => setLedgers(r.data || []));
    api.get("/epm/trial-balances").then((r) => setTbs(r.data || []));
  };
  useEffect(load, [refreshKey]);

  return (
    <div data-testid="financial-analyzer-page">
      <PageHeader eyebrow="Schedule & Financial Analyzer" title="Financial Analyzer"
        subtitle="Upload external monthly data, run variance/movement/ratio analysis with AI insights, and reconcile against live Oracle Fusion data."
        testid="fin-analyzer-title" />
      <div className="p-8 space-y-6 max-w-6xl">
        <UploadPanel onUploaded={() => setRefreshKey((k) => k + 1)} />
        <AnalysisPanel ledgers={ledgers} tbs={tbs} refreshKey={refreshKey} />
        <ReconcilePanel ledgers={ledgers} tbs={tbs} />
      </div>
    </div>
  );
}
