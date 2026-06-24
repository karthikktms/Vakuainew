/**
 * Procure to Pay Compliance Agent — 39 fraud / anomaly use cases grouped by
 * domain. Click any use case to fetch a sample of the relevant Oracle Fusion
 * records (via the user's saved Oracle profile) and inspect them inline.
 */
import React, { useEffect, useMemo, useState } from "react";
import api from "@/lib/api";
import { useErp } from "@/context/ErpContext";
import { PageHeader } from "@/components/layout/PageHeader";
import {
  ShieldWarning, Play, CaretRight, Warning, CheckCircle, Gear,
} from "@phosphor-icons/react";

const RISK_COLOR = {
  Critical: "border-red-300 bg-red-50 text-[#DC2626]",
  High:     "border-amber-300 bg-amber-50 text-amber-700",
  Medium:   "border-blue-300 bg-blue-50 text-[#0020C2]",
  Low:      "border-gray-300 bg-gray-50 text-gray-700",
};
const FEAS_COLOR = {
  Yes:     "text-emerald-600",
  Partial: "text-amber-600",
  No:      "text-[#DC2626]",
};

export default function P2PCompliancePage() {
  const { setSetupOpen } = useErp();
  const [catalog, setCatalog] = useState({ domains: [], use_cases: [] });
  const [selected, setSelected] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const profileMissing = /oracle profile/i.test(err);

  useEffect(() => {
    api.get("/p2p-compliance/catalog").then((r) => setCatalog(r.data));
  }, []);

  const grouped = useMemo(() => {
    const g = {};
    (catalog.use_cases || []).forEach((u) => { (g[u.domain] = g[u.domain] || []).push(u); });
    return g;
  }, [catalog]);

  const run = async (uc) => {
    setSelected(uc); setResult(null); setBusy(true); setErr("");
    try {
      const { data } = await api.post(`/p2p-compliance/${uc.id}/run`);
      setResult(data);
    } catch (e) {
      setErr(e?.response?.data?.detail || "Couldn't run this use case.");
    } finally { setBusy(false); }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Compliance Agent"
        title="Procure to Pay Compliance"
        subtitle="39 AI-powered fraud and anomaly detection use cases across the P2P process, connected live to Oracle Fusion."
        testid="p2p-title"
      />
      <div className="p-8 grid lg:grid-cols-[420px_1fr] gap-6">
        {/* Left — use case catalog */}
        <aside data-testid="p2p-catalog">
          {(catalog.domains || []).map((d) => (
            <div key={d} className="mb-5">
              <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-[#0020C2] mb-1.5 flex items-center gap-1.5">
                <ShieldWarning size={11} weight="fill" /> {d}
                <span className="text-gray-400 font-mono">({(grouped[d] || []).length})</span>
              </div>
              <div className="border border-gray-200 divide-y divide-gray-100 bg-white">
                {(grouped[d] || []).map((u) => (
                  <button key={u.id} onClick={() => run(u)}
                    data-testid={`p2p-uc-${u.id}`}
                    className={`w-full text-left px-3 py-2 hover:bg-gray-50 ${selected?.id === u.id ? "bg-blue-50" : ""}`}>
                    <div className="flex items-center justify-between gap-2">
                      <div className="text-[12px] font-medium truncate">{u.name}</div>
                      <span className={`shrink-0 text-[9px] font-bold tracking-wider uppercase border px-1.5 py-0.5 ${RISK_COLOR[u.risk] || RISK_COLOR.Low}`}>
                        {u.risk}
                      </span>
                    </div>
                    <div className="text-[10px] font-mono text-gray-500 mt-0.5">{u.id} · {u.priority}</div>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </aside>

        {/* Right — selected use case + results */}
        <section className="min-w-0">
          {!selected ? (
            <div className="border border-dashed border-gray-300 p-12 text-center text-sm text-gray-500" data-testid="p2p-empty">
              <ShieldWarning size={32} weight="thin" className="mx-auto mb-3 text-gray-400" />
              Pick a use case from the left to fetch live Fusion data.
            </div>
          ) : (
            <>
              <div className="border border-gray-200 bg-white p-6" data-testid="p2p-detail">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-[#0020C2]">
                      {selected.domain} · {selected.id} · {selected.priority}
                    </div>
                    <h2 className="text-2xl font-black tracking-tight mt-1">{selected.name}</h2>
                    <p className="text-sm text-gray-700 mt-2 leading-relaxed">{selected.description}</p>
                  </div>
                  <span className={`shrink-0 text-[10px] font-bold tracking-wider uppercase border px-2 py-1 ${RISK_COLOR[selected.risk]}`}>
                    {selected.risk} risk
                  </span>
                </div>
                <div className="grid sm:grid-cols-2 gap-x-6 gap-y-3 mt-5">
                  <Row k="Trigger" v={selected.trigger} />
                  <Row k="Fusion module" v={selected.fusion_module} />
                  <Row k="Feasibility" v={<span className={`font-bold ${FEAS_COLOR[selected.feasibility]}`}>{selected.feasibility}</span>} />
                  <Row k="Fusion endpoint" v={<span className="font-mono text-[11px]">{selected.fusion_path}</span>} />
                </div>
                <div className="mt-5 flex items-center gap-3">
                  <button onClick={() => run(selected)} disabled={busy}
                    data-testid="p2p-run-btn"
                    className="inline-flex items-center gap-1.5 bg-[#0020C2] text-white px-4 py-2 text-[11px] font-bold uppercase tracking-wider disabled:opacity-60">
                    <Play size={12} weight="fill" /> {busy ? "Fetching from Fusion…" : "Run on Fusion"}
                  </button>
                  {result && (
                    <span className="text-[11px] font-mono text-emerald-700 flex items-center gap-1">
                      <CheckCircle size={12} weight="fill" /> {result.fetched} record{result.fetched === 1 ? "" : "s"} fetched (HTTP {result.oracle_status})
                    </span>
                  )}
                </div>
              </div>

              {err && (
                <div className="mt-4 border border-red-200 bg-red-50 p-4 text-[12px] text-[#DC2626] flex items-start gap-3" data-testid="p2p-error">
                  <Warning size={14} weight="fill" className="shrink-0 mt-0.5" />
                  <div className="flex-1">
                    <div>{err}</div>
                    {profileMissing && (
                      <button onClick={() => setSetupOpen(true)}
                        data-testid="p2p-configure-oracle"
                        className="mt-2 inline-flex items-center gap-1.5 bg-[#DC2626] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider hover:bg-[#B91C1C]">
                        <Gear size={12} weight="bold" /> Configure Oracle Profile
                      </button>
                    )}
                  </div>
                </div>
              )}

              {result && result.items && result.items.length > 0 && (
                <div className="mt-4 border border-gray-200 bg-white" data-testid="p2p-result-list">
                  <div className="bg-gray-50 px-4 py-2 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 border-b border-gray-200">
                    Sample records · {result.items.length} of {result.fetched}
                  </div>
                  <div className="divide-y divide-gray-100 max-h-[55vh] overflow-y-auto">
                    {result.items.map((it, i) => (
                      <details key={i} className="px-4 py-2.5 group">
                        <summary className="cursor-pointer text-[12px] font-medium text-gray-800 flex items-center justify-between gap-3">
                          <span className="truncate font-mono">
                            {Object.entries(it).slice(0, 4).map(([k, v]) => `${k}: ${String(v).slice(0, 40)}`).join("  ·  ")}
                          </span>
                          <CaretRight size={12} weight="bold" className="shrink-0 transition-transform group-open:rotate-90" />
                        </summary>
                        <pre className="mt-2 text-[11px] font-mono bg-[#0B1733] text-emerald-300 p-3 overflow-x-auto whitespace-pre-wrap break-words">
                          {JSON.stringify(it, null, 2)}
                        </pre>
                      </details>
                    ))}
                  </div>
                </div>
              )}
              {result && (!result.items || result.items.length === 0) && (
                <div className="mt-4 border border-emerald-200 bg-emerald-50 p-6 text-center text-sm text-emerald-800" data-testid="p2p-empty-results">
                  <CheckCircle size={24} weight="fill" className="text-emerald-600 mx-auto mb-2" />
                  <div className="font-semibold">Fusion responded — no matching records.</div>
                  <div className="text-[12px] text-emerald-700 mt-1">
                    Your Oracle profile is working. This use case&apos;s filter didn&apos;t match any rows in this Fusion instance — try another use case or a different tenant.
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}

const Row = ({ k, v }) => (
  <div>
    <div className="text-[10px] tracking-[0.18em] uppercase font-bold text-gray-500 mb-0.5">{k}</div>
    <div className="text-[12px] text-gray-800">{v || "—"}</div>
  </div>
);
