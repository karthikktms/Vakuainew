/** Consolidation — Currency Translation: monthly Average/Ending exchange rates. */
import React, { useEffect, useState } from "react";
import api from "@/lib/api";
import { toast } from "sonner";
import { FloppyDisk } from "@phosphor-icons/react";
import { Field, Input, Select, Card, Btn, useYearOptions } from "./common";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export default function CurrencySection() {
  const [currencies, setCurrencies] = useState([]);
  const [scenarios, setScenarios] = useState([]);
  const [filters, setFilters] = useState({ year: "", scenario: "" });
  const [rows, setRows] = useState([]);
  const years = useYearOptions();
  const [draft, setDraft] = useState({ year: "", scenario: "", from_currency: "", to_currency: "", rate_type: "Average Rate", rates: {} });

  useEffect(() => {
    api.get("/consolidation/dimensions/currency").then((r) => setCurrencies(r.data));
    api.get("/consolidation/dimensions/scenario").then((r) => setScenarios(r.data));
  }, []);
  const load = () => { api.get("/consolidation/exchange-rates", { params: filters }).then((r) => setRows(r.data)); };
  useEffect(() => { load(); }, [filters]); // eslint-disable-line

  const save = async () => {
    try {
      await api.post("/consolidation/exchange-rates", draft);
      toast.success("Exchange rates saved");
      setDraft({ year: "", scenario: "", from_currency: "", to_currency: "", rate_type: "Average Rate", rates: {} });
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Could not save"); }
  };

  return (
    <div className="space-y-5" data-testid="cons-currency-section">
      <Card title="Set Monthly Exchange Rates" testid="cons-fx-editor"
        subtitle="Average Rate translates the Income Statement; Ending Rate translates the Balance Sheet. Rates apply across all entities sharing this currency pair. The Adj period always uses the December rate.">
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <Field label="Scenario *"><Select data-testid="cons-fx-scenario" value={draft.scenario} onChange={(e) => setDraft({ ...draft, scenario: e.target.value })}>
            <option value="">—</option>{scenarios.map((s) => <option key={s.code} value={s.code}>{s.code}</option>)}</Select></Field>
          <Field label="Year *"><Select data-testid="cons-fx-year" value={draft.year} onChange={(e) => setDraft({ ...draft, year: e.target.value })}>
            <option value="">—</option>{years.map((y) => <option key={y}>{y}</option>)}</Select></Field>
          <Field label="From Currency *"><Select data-testid="cons-fx-currency" value={draft.from_currency} onChange={(e) => setDraft({ ...draft, from_currency: e.target.value })}>
            <option value="">—</option>{currencies.map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}</Select></Field>
          <Field label="To Currency *"><Select data-testid="cons-fx-to-currency" value={draft.to_currency} onChange={(e) => setDraft({ ...draft, to_currency: e.target.value })}>
            <option value="">—</option>{currencies.map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}</Select></Field>
          <Field label="Rate Type *"><Select data-testid="cons-fx-rate-type" value={draft.rate_type} onChange={(e) => setDraft({ ...draft, rate_type: e.target.value })}>
            <option>Average Rate</option><option>Ending Rate</option></Select></Field>
        </div>
        <div className="mt-3 grid grid-cols-4 md:grid-cols-6 gap-2">
          {MONTHS.map((m) => (
            <Field key={m} label={m}>
              <Input type="number" step="0.0001" data-testid={`cons-fx-rate-${m}`} value={draft.rates[m] ?? ""}
                onChange={(e) => setDraft({ ...draft, rates: { ...draft.rates, [m]: e.target.value } })} />
            </Field>
          ))}
        </div>
        <div className="mt-3 flex justify-end">
          <Btn onClick={save} data-testid="cons-fx-save" disabled={!draft.scenario || !draft.year || !draft.from_currency || !draft.to_currency}>
            <FloppyDisk size={12} className="inline mr-1" />Save rates
          </Btn>
        </div>
      </Card>

      <Card title="Saved Exchange Rates" testid="cons-fx-list">
        <div className="flex flex-wrap gap-3 mb-3">
          <Select value={filters.scenario} data-testid="cons-fx-filter-scenario" onChange={(e) => setFilters({ ...filters, scenario: e.target.value })} className="w-40">
            <option value="">— filter by scenario —</option>{scenarios.map((s) => <option key={s.code} value={s.code}>{s.code}</option>)}
          </Select>
          <Select value={filters.year} data-testid="cons-fx-filter-year" onChange={(e) => setFilters({ ...filters, year: e.target.value })} className="w-28">
            <option value="">— filter by year —</option>{years.map((y) => <option key={y}>{y}</option>)}
          </Select>
        </div>
        {rows.length === 0 ? <p className="text-sm text-slate-400">No exchange rates saved yet.</p> : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[10px] tracking-[0.15em] uppercase text-slate-500 border-b border-slate-200">
                <th className="py-2 pr-3">From</th><th className="py-2 pr-3">To</th><th className="py-2 pr-3">Type</th>
                {MONTHS.map((m) => <th key={m} className="py-2 pr-2">{m}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-b border-slate-100" data-testid={`cons-fx-row-${r.id}`}>
                  <td className="py-2 pr-3 font-mono">{r.from_currency}</td><td className="py-2 pr-3 font-mono">{r.to_currency}</td><td className="py-2 pr-3">{r.rate_type}</td>
                  {MONTHS.map((m) => <td key={m} className="py-2 pr-2 text-slate-600">{r.rates?.[m] ?? "—"}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
