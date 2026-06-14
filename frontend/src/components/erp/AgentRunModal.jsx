import React from "react";
import api from "@/lib/api";
import { X, Gear, Star, Trash, Lightning, Calendar, ToggleLeft, ToggleRight, WarningCircle, Sparkle, CheckCircle } from "@phosphor-icons/react";
import { useErp } from "@/context/ErpContext";
import WizardFields from "@/components/erp/WizardFields";

const DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function timeUntil(iso) {
  if (!iso) return "—";
  const ms = new Date(iso).getTime() - Date.now();
  if (ms <= 0) return "due now";
  const m = Math.floor(ms / 60000);
  if (m < 60) return `in ${m}m`;
  const h = Math.floor(m / 60);
  if (h < 48) return `in ${h}h ${m % 60}m`;
  const d = Math.floor(h / 24);
  return `in ${d}d`;
}

function describeSchedule(s) {
  const hh = String(s.hour_utc).padStart(2, "0");
  if (s.cadence === "daily") return `Daily · ${hh}:00 UTC`;
  if (s.cadence === "weekly") return `Weekly · ${DOW[s.day_of_week] || "Mon"} · ${hh}:00 UTC`;
  return `Monthly · day ${s.day_of_month} · ${hh}:00 UTC`;
}

export default function AgentRunModal() {
  const { openAgent, setOpenAgent, setSetupOpen, profile, agents, launchAgent } = useErp();
  const [prompt, setPrompt] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState(null);
  const [saved, setSaved] = React.useState([]);
  const [schedules, setSchedules] = React.useState([]);
  const [savedBusy, setSavedBusy] = React.useState(false);
  const [openSchedFor, setOpenSchedFor] = React.useState(null);
  const [schedForm, setSchedForm] = React.useState({ cadence: "monthly", day_of_week: 0, day_of_month: 1, hour_utc: 8 });
  const [fieldValues, setFieldValues] = React.useState({});
  const [missingFields, setMissingFields] = React.useState([]);
  const [fieldErrors, setFieldErrors] = React.useState({});       // {field: msg}
  const [fieldWarnings, setFieldWarnings] = React.useState({});   // {field: msg}
  const [validating, setValidating] = React.useState(false);
  const [suggestions, setSuggestions] = React.useState([]);       // [{field, label, value, validated, type, lookup}]
  const [suggesting, setSuggesting] = React.useState(false);

  const agent = agents.find((a) => a.key === openAgent);

  const loadSaved = React.useCallback(async (key) => {
    if (!key) return;
    try {
      const [{ data: sq }, { data: sch }] = await Promise.all([
        api.get(`/erp-agents/saved-queries?agent_key=${key}`),
        api.get(`/erp-agents/schedules`),
      ]);
      setSaved(sq || []);
      setSchedules(sch || []);
    } catch { setSaved([]); setSchedules([]); }
  }, []);

  React.useEffect(() => {
    setPrompt(""); setResult(null); setOpenSchedFor(null);
    setFieldValues({}); setMissingFields([]); setFieldErrors({}); setFieldWarnings({});
    setSuggestions([]);
    if (openAgent) loadSaved(openAgent);
  }, [openAgent, loadSaved]);

  // Debounced LLM-backed autosuggest while the user types in the prompt
  React.useEffect(() => {
    if (!openAgent || !prompt || prompt.trim().length < 8) {
      setSuggestions([]);
      return;
    }
    const id = setTimeout(async () => {
      setSuggesting(true);
      try {
        const { data } = await api.post(`/erp-agents/${openAgent}/suggest`, {
          prompt, field_values: fieldValues,
        });
        // Hide suggestions that match already-set values
        const filtered = (data.suggestions || []).filter((s) => !fieldValues[s.field]);
        setSuggestions(filtered);
      } catch {
        setSuggestions([]);
      } finally { setSuggesting(false); }
    }, 600);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prompt, openAgent]);

  if (!openAgent) return null;

  const close = () => { setOpenAgent(null); setPrompt(""); setResult(null); setFieldValues({}); setMissingFields([]); setFieldErrors({}); setFieldWarnings({}); };

  // Convert any rich attachment-object arrays in fieldValues into plain ID lists for the API
  const payloadFieldValues = () => {
    const out = {};
    for (const [k, v] of Object.entries(fieldValues)) {
      if (Array.isArray(v) && v.length && typeof v[0] === "object" && v[0]?.attachment_id) {
        out[k] = v.map((it) => it.attachment_id);
      } else {
        out[k] = v;
      }
    }
    return out;
  };

  const validateOnly = async () => {
    setValidating(true); setFieldErrors({}); setFieldWarnings({});
    try {
      const { data } = await api.post(`/erp-agents/${openAgent}/validate`, {
        prompt, field_values: payloadFieldValues(),
      });
      setFieldErrors(data.field_errors || {});
      setFieldWarnings(data.field_warnings || {});
      return data;
    } catch (e) {
      setResult({ status: "error", message: e?.response?.data?.detail || e.message });
      return { ok: false };
    } finally { setValidating(false); }
  };

  const run = async (forceSubmit = false) => {
    // Always validate first (unless user clicked "Submit anyway")
    if (!forceSubmit) {
      const v = await validateOnly();
      if (!v?.ok) {
        // Block submit — errors will render inline next to each field
        return;
      }
    } else {
      setFieldErrors({}); setFieldWarnings({});
    }
    setBusy(true); setResult(null); setMissingFields([]);
    try {
      const { data } = await api.post(`/erp-agents/${openAgent}/run`, {
        prompt, field_values: payloadFieldValues(), force_run: forceSubmit,
      });
      if (data?.status === "needs_input") {
        setMissingFields(data.missing_fields || []);
      }
      setResult(data);
    } catch (e) {
      setResult({ status: "error", message: e?.response?.data?.detail || e.message });
    } finally { setBusy(false); }
  };

  const onCreateNew = (createAgentKey) => {
    close();
    setTimeout(() => launchAgent(createAgentKey), 100);
  };

  const saveCurrentRun = async () => {
    if (!result?.parsed_payload || result.status !== "ok") return;
    const label = window.prompt(
      "Name this saved query (e.g. 'Apr-26 Vision Operations TB'):",
      `${agent?.label} · ${new Date().toISOString().slice(0, 10)}`,
    );
    if (!label) return;
    setSavedBusy(true);
    try {
      await api.post(`/erp-agents/saved-queries`, {
        agent_key: openAgent,
        label: label.trim(),
        prompt,
        parsed_payload: result.parsed_payload,
      });
      await loadSaved(openAgent);
    } catch (e) {
      window.alert(`Save failed: ${e?.response?.data?.detail || e.message}`);
    } finally { setSavedBusy(false); }
  };

  const replay = async (sid) => {
    setBusy(true); setResult(null);
    try {
      const { data } = await api.post(`/erp-agents/saved-queries/${sid}/replay`);
      setResult(data);
      await loadSaved(openAgent);
    } catch (e) {
      setResult({ status: "error", message: e?.response?.data?.detail || e.message });
    } finally { setBusy(false); }
  };

  const removeSaved = async (sid) => {
    if (!window.confirm("Delete this saved query?")) return;
    try {
      await api.delete(`/erp-agents/saved-queries/${sid}`);
      await loadSaved(openAgent);
    } catch (e) {
      window.alert(`Delete failed: ${e?.response?.data?.detail || e.message}`);
    }
  };

  const createSchedule = async (saved_query_id) => {
    try {
      await api.post(`/erp-agents/schedules`, { saved_query_id, ...schedForm });
      setOpenSchedFor(null);
      setSchedForm({ cadence: "monthly", day_of_week: 0, day_of_month: 1, hour_utc: 8 });
      await loadSaved(openAgent);
    } catch (e) {
      window.alert(`Schedule create failed: ${e?.response?.data?.detail || e.message}`);
    }
  };

  const toggleSchedule = async (id) => {
    try {
      await api.post(`/erp-agents/schedules/${id}/toggle`);
      await loadSaved(openAgent);
    } catch (e) {
      window.alert(`Toggle failed: ${e?.response?.data?.detail || e.message}`);
    }
  };

  const deleteSchedule = async (id) => {
    if (!window.confirm("Delete this schedule?")) return;
    try {
      await api.delete(`/erp-agents/schedules/${id}`);
      await loadSaved(openAgent);
    } catch (e) {
      window.alert(`Delete failed: ${e?.response?.data?.detail || e.message}`);
    }
  };

  const schedsFor = (sid) => schedules.filter((s) => s.saved_query_id === sid);

  const canSave = result?.parsed_payload && result?.status === "ok" && !result?.replayed;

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
          {saved.length > 0 && (
            <div data-testid="agent-saved-queries" className="border border-gray-200 bg-amber-50 p-3">
              <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-600 mb-2 flex items-center gap-2">
                <Star size={12} weight="fill" className="text-amber-500" /> Saved queries · {saved.length}
              </div>
              <div className="space-y-2">
                {saved.map((s) => {
                  const ss = schedsFor(s.id);
                  return (
                    <div key={s.id} className="bg-white border border-gray-200" data-testid={`saved-${s.id}`}>
                      <div className="flex items-center justify-between gap-2 px-3 py-2">
                        <div className="min-w-0 flex-1">
                          <div className="text-sm font-semibold truncate">{s.label}</div>
                          <div className="text-[11px] text-gray-500 font-mono truncate">
                            {s.run_count > 0 ? `Run ${s.run_count}× · last ${(s.last_run_at || "").slice(0, 10)}` : "Never replayed"}
                          </div>
                        </div>
                        <button
                          onClick={() => setOpenSchedFor(openSchedFor === s.id ? null : s.id)}
                          data-testid={`agent-add-schedule-${s.id}`}
                          className="text-gray-600 hover:text-[#0020C2] text-xs font-bold inline-flex items-center gap-1 shrink-0"
                          title="Schedule automatic replay"
                        >
                          <Calendar size={12} weight="bold" /> {ss.length > 0 ? `+ Add Schedule` : `+ Schedule`}
                        </button>
                        <button
                          onClick={() => replay(s.id)}
                          data-testid={`agent-replay-${s.id}`}
                          disabled={busy}
                          className="text-[#0020C2] hover:underline text-xs font-bold inline-flex items-center gap-1 shrink-0 disabled:opacity-40"
                          title="Replay this query — uses the cached payload, no LLM cost"
                        >
                          <Lightning size={12} weight="bold" /> Replay
                        </button>
                        <button
                          onClick={() => removeSaved(s.id)}
                          data-testid={`agent-saved-del-${s.id}`}
                          className="text-[#DC2626] hover:underline text-xs font-bold shrink-0"
                        >
                          <Trash size={12} weight="bold" />
                        </button>
                      </div>
                      {ss.length > 0 && (
                        <div className="border-t border-gray-100 px-3 py-2 space-y-1.5 bg-gray-50">
                          {ss.map((sch) => (
                            <div key={sch.id} className="flex items-center justify-between gap-2 text-[11px]" data-testid={`schedule-${sch.id}`}>
                              <div className="flex items-center gap-2 min-w-0 flex-1">
                                <span className="font-mono font-bold text-gray-800 truncate">{describeSchedule(sch)}</span>
                                <span className={`px-1.5 py-0.5 text-[9px] tracking-wider uppercase font-bold ${sch.enabled ? "bg-green-100 text-green-800" : "bg-gray-200 text-gray-600"}`}>
                                  {sch.enabled ? "Active" : "Paused"}
                                </span>
                                <span className="text-gray-500 font-mono">{sch.enabled ? `next ${timeUntil(sch.next_run_at)}` : "—"}</span>
                                {sch.last_status && (
                                  <span className={`px-1.5 py-0.5 text-[9px] tracking-wider uppercase font-bold ${
                                    sch.last_status === "ok" ? "bg-green-100 text-green-800"
                                    : sch.last_status.includes("error") ? "bg-red-100 text-red-700"
                                    : "bg-gray-100 text-gray-600"
                                  }`}>last: {sch.last_status}</span>
                                )}
                              </div>
                              <button
                                onClick={() => toggleSchedule(sch.id)}
                                data-testid={`schedule-toggle-${sch.id}`}
                                className="text-gray-600 hover:text-[#0020C2] shrink-0"
                                title={sch.enabled ? "Pause" : "Resume"}
                              >
                                {sch.enabled ? <ToggleRight size={16} weight="fill" /> : <ToggleLeft size={16} weight="bold" />}
                              </button>
                              <button
                                onClick={() => deleteSchedule(sch.id)}
                                data-testid={`schedule-del-${sch.id}`}
                                className="text-[#DC2626] hover:underline font-bold shrink-0"
                              >
                                <Trash size={12} weight="bold" />
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                      {openSchedFor === s.id && (
                        <div className="border-t border-gray-100 px-3 py-3 bg-blue-50 space-y-2" data-testid={`sched-form-${s.id}`}>
                          <div className="grid grid-cols-4 gap-2">
                            <select
                              value={schedForm.cadence}
                              onChange={(e) => setSchedForm({ ...schedForm, cadence: e.target.value })}
                              data-testid="sched-cadence"
                              className="border border-gray-300 px-2 py-1.5 text-xs"
                            >
                              <option value="daily">Daily</option>
                              <option value="weekly">Weekly</option>
                              <option value="monthly">Monthly</option>
                            </select>
                            {schedForm.cadence === "weekly" && (
                              <select
                                value={schedForm.day_of_week}
                                onChange={(e) => setSchedForm({ ...schedForm, day_of_week: parseInt(e.target.value) })}
                                data-testid="sched-dow"
                                className="border border-gray-300 px-2 py-1.5 text-xs"
                              >
                                {DOW.map((d, i) => <option key={d} value={i}>{d}</option>)}
                              </select>
                            )}
                            {schedForm.cadence === "monthly" && (
                              <select
                                value={schedForm.day_of_month}
                                onChange={(e) => setSchedForm({ ...schedForm, day_of_month: parseInt(e.target.value) })}
                                data-testid="sched-dom"
                                className="border border-gray-300 px-2 py-1.5 text-xs"
                              >
                                {Array.from({ length: 28 }, (_, i) => i + 1).map((d) => <option key={d} value={d}>Day {d}</option>)}
                              </select>
                            )}
                            {schedForm.cadence === "daily" && <span />}
                            <select
                              value={schedForm.hour_utc}
                              onChange={(e) => setSchedForm({ ...schedForm, hour_utc: parseInt(e.target.value) })}
                              data-testid="sched-hour"
                              className="border border-gray-300 px-2 py-1.5 text-xs font-mono"
                            >
                              {Array.from({ length: 24 }, (_, i) => i).map((h) => <option key={h} value={h}>{`${String(h).padStart(2, "0")}:00 UTC`}</option>)}
                            </select>
                            <button
                              onClick={() => createSchedule(s.id)}
                              data-testid={`sched-save-${s.id}`}
                              className="bg-[#0020C2] text-white px-3 py-1.5 text-xs font-bold uppercase tracking-wider hover:bg-[#001AA3]"
                            >
                              Save
                            </button>
                          </div>
                          <div className="flex items-center justify-between text-[10px] text-gray-600">
                            <span>UTC clock — convert to your local TZ before setting.</span>
                            <button onClick={() => setOpenSchedFor(null)} className="hover:text-gray-900">Cancel</button>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
          {/* === Guided wizard (per-agent structured fields) === */}
          <WizardFields
            agentKey={openAgent}
            values={fieldValues}
            onChange={setFieldValues}
            missingFields={missingFields}
            onCreateNew={onCreateNew}
            fieldErrors={fieldErrors}
            fieldWarnings={fieldWarnings}
          />
          <div className="flex items-center justify-between">
            <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block">
              Natural-language command <span className="text-gray-400 normal-case font-normal">(optional — the wizard fields above are the source of truth)</span>
            </label>
            <button onClick={() => { close(); setSetupOpen(true); }} data-testid="agent-open-profile"
              className="text-[11px] font-semibold text-gray-500 hover:text-[#0020C2] flex items-center gap-1">
              <Gear size={13} weight="bold" /> {profile?.oracle_username || "Set up profile"}
            </button>
          </div>
          <textarea data-testid="agent-prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3}
            className="w-full border border-gray-300 px-3 py-2.5 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-[#0020C2]" placeholder={agent?.hint} />

          {/* Smart suggestions: LLM-parsed candidate values from the prompt */}
          {(suggesting || suggestions.length > 0) && (
            <div data-testid="agent-suggestions" className="border border-blue-200 bg-blue-50/40 px-3 py-2.5 -mt-1">
              <div className="flex items-center justify-between mb-1.5">
                <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-[#0020C2] flex items-center gap-1.5">
                  <Sparkle size={11} weight="fill" /> Smart suggestions {suggesting && <span className="text-gray-400 font-normal normal-case">· thinking…</span>}
                </div>
                {suggestions.length > 1 && (
                  <button data-testid="agent-suggestions-apply-all"
                    onClick={() => {
                      const next = { ...fieldValues };
                      suggestions.forEach((s) => { if (s.validated !== "invalid") next[s.field] = s.value; });
                      setFieldValues(next);
                      setSuggestions([]);
                    }}
                    className="text-[10px] font-bold uppercase tracking-wider text-[#0020C2] hover:underline">
                    Apply all
                  </button>
                )}
              </div>
              {suggestions.length === 0 && !suggesting && (
                <div className="text-[11px] text-gray-500">No values to suggest yet.</div>
              )}
              <div className="flex flex-wrap gap-1.5">
                {suggestions.map((s) => {
                  const tone = s.validated === "ok"
                    ? "border-emerald-300 bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                    : s.validated === "not_found" || s.validated === "invalid"
                      ? "border-red-300 bg-red-50 text-[#DC2626] hover:bg-red-100"
                      : "border-amber-300 bg-amber-50 text-amber-700 hover:bg-amber-100";
                  return (
                    <button key={s.field}
                      data-testid={`agent-suggestion-${s.field}`}
                      onClick={() => {
                        setFieldValues({ ...fieldValues, [s.field]: s.value });
                        setSuggestions(suggestions.filter((x) => x.field !== s.field));
                      }}
                      title={`Apply to ${s.label}`}
                      className={`text-[11px] px-2 py-1 border inline-flex items-center gap-1 ${tone}`}>
                      <span className="font-bold uppercase tracking-wider">{s.label}:</span>
                      <span className="font-mono">{s.value}</span>
                      {s.validated === "ok" && <CheckCircle size={10} weight="fill" />}
                      {(s.validated === "not_found" || s.validated === "invalid") && <WarningCircle size={10} weight="fill" />}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          <div className="flex items-center gap-3 flex-wrap">
            <button onClick={() => run(false)} disabled={busy || validating} data-testid="agent-run"
              className="bg-[#0020C2] text-white px-4 py-2.5 text-xs font-bold uppercase tracking-wider hover:bg-[#001AA3] disabled:opacity-50">
              {validating ? "Validating…" : busy ? "Running…" : "Send to Oracle Fusion"}
            </button>
            <button onClick={validateOnly} disabled={busy || validating} data-testid="agent-validate"
              className="border border-[#0020C2] text-[#0020C2] hover:bg-[#0020C2] hover:text-white px-3 py-2.5 text-xs font-bold uppercase tracking-wider disabled:opacity-50">
              Dry-run validate
            </button>
            {Object.keys(fieldErrors).length > 0 && (
              <button onClick={() => run(true)} disabled={busy} data-testid="agent-submit-anyway"
                className="border border-[#DC2626] text-[#DC2626] hover:bg-red-50 px-3 py-2.5 text-xs font-bold uppercase tracking-wider disabled:opacity-50"
                title="Bypass validation errors and submit anyway">
                Submit anyway
              </button>
            )}
            {canSave && (
              <button
                onClick={saveCurrentRun}
                disabled={savedBusy}
                data-testid="agent-save-query"
                className="border border-amber-400 text-amber-700 hover:bg-amber-50 px-3 py-2.5 text-xs font-bold uppercase tracking-wider inline-flex items-center gap-2 disabled:opacity-50"
                title="Save this as a saved query for one-click replay later"
              >
                <Star size={14} weight="fill" /> {savedBusy ? "Saving…" : "Save as saved query"}
              </button>
            )}
          </div>
          {/* Summary banner: validation errors (red) or warnings (amber) */}
          {Object.keys(fieldErrors).length > 0 && (
            <div data-testid="validation-errors-banner" className="border border-[#DC2626] bg-red-50 px-3 py-2.5 text-xs text-[#DC2626] flex items-start gap-2">
              <WarningCircle size={14} weight="fill" className="mt-0.5 shrink-0" />
              <div>
                <div className="font-bold">{Object.keys(fieldErrors).length} validation error{Object.keys(fieldErrors).length > 1 ? "s" : ""} — fix above or click &quot;Submit anyway&quot;.</div>
              </div>
            </div>
          )}
          {Object.keys(fieldErrors).length === 0 && Object.keys(fieldWarnings).length > 0 && (
            <div data-testid="validation-warnings-banner" className="border border-amber-400 bg-amber-50 px-3 py-2.5 text-xs text-amber-800 flex items-start gap-2">
              <WarningCircle size={14} weight="fill" className="mt-0.5 shrink-0" />
              <div>
                <div className="font-bold">{Object.keys(fieldWarnings).length} warning{Object.keys(fieldWarnings).length > 1 ? "s" : ""} — Oracle could not verify these values, but you can still submit.</div>
              </div>
            </div>
          )}
          {missingFields.length > 0 && (
            <div data-testid="wizard-missing-banner" className="border border-[#DC2626] bg-red-50 px-3 py-2.5 text-xs text-[#DC2626] flex items-start gap-2">
              <WarningCircle size={14} weight="fill" className="mt-0.5 shrink-0" />
              <div>
                <div className="font-bold">Fill the highlighted field{missingFields.length > 1 ? "s" : ""} above to continue.</div>
                <div className="text-[11px] mt-0.5 font-mono">{missingFields.join(" · ")}</div>
              </div>
            </div>
          )}
          {result && (
            <div className="border border-gray-200 bg-gray-50 p-4" data-testid="agent-result">
              <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">
                Status: {result.status}{result.http_status ? ` · HTTP ${result.http_status}` : ""}
                {result.replayed && <span className="ml-2 text-amber-600">· Replayed from saved query</span>}
              </div>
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
