/**
 * EPBCS Phase 2 — Revenue & OpEx sections (sub-view driven by sidebar route).
 */
import React, { useEffect, useState } from "react";
import { toast } from "sonner";
import api from "@/lib/api";
import BudgetGrid from "./BudgetGrid";
import ContractForm from "./ContractForm";
import HospitalityGrid from "./HospitalityGrid";
import { useDims } from "./povUtils";
import { Select } from "./common";

export function RevenueSection({ sub }) {
  const tab = ["other", "driver", "contract", "product", "hosp1", "hosp2"].includes(sub) ? sub : "other";
  return (
    <div data-testid="epbcs-revenue-section">
      {tab === "other" && <BudgetGrid form="revenue_other" />}
      {tab === "driver" && <BudgetGrid form="revenue_driver" />}
      {tab === "contract" && <ContractForm form="revenue_contract" />}
      {tab === "product" && <BudgetGrid form="revenue_product" />}
      {tab === "hosp1" && <HospitalityGrid form="revenue_hosp_form1" />}
      {tab === "hosp2" && <HospitalityGrid form="revenue_hosp_form2" />}
    </div>
  );
}

export function OpexSection({ sub }) {
  const tab = ["contract", "driver", "other", "hosp1", "hosp2", "material", "bom", "fuel", "fleet"].includes(sub)
    ? sub : "contract";
  return (
    <div data-testid="epbcs-opex-section">
      {tab === "contract" && <ContractForm form="opex_contract" />}
      {tab === "driver" && <BudgetGrid form="opex_driver" />}
      {tab === "other" && <BudgetGrid form="opex_other" />}
      {tab === "hosp1" && <HospitalityGrid form="opex_hosp_form1" />}
      {tab === "hosp2" && <HospitalityGrid form="opex_hosp_form2" />}
      {tab === "material" && <BudgetGrid form="opex_material" />}
      {tab === "bom" && <BomMasterTab />}
      {tab === "fuel" && <BudgetGrid form="opex_fuel" />}
      {tab === "fleet" && <BudgetGrid form="opex_fleet" />}
    </div>
  );
}

const BomMasterTab = () => {
  const dims = useDims();
  const [entity, setEntity] = useState("");
  const [rows, setRows] = useState(null);
  const [error, setError] = useState(null);
  const [drafts, setDrafts] = useState({});
  useEffect(() => { if (dims && !entity) setEntity(dims.entity?.[0]?.code || ""); }, [dims]); // eslint-disable-line
  const load = () => {
    if (!entity) return;
    api.post("/epbcs/bom-master/list", { entity })
      .then((r) => { setRows(r.data); setDrafts({}); })
      .catch((e) => setError(e?.response?.data?.detail || e.message));
  };
  useEffect(load, [entity]); // eslint-disable-line
  if (!dims) return <p className="text-sm text-slate-400">Loading masters…</p>;
  if (error) return <p className="text-sm text-red-600" data-testid="bom-error">{error}</p>;
  const canEdit = rows && (rows.perm === "input" || rows.perm === "full");
  const fgs = (dims.driver || []).filter((d) => d.attrs?.role === "fg");
  const rms = (dims.driver || []).filter((d) => d.attrs?.role === "rm");
  const qtyFor = (fg, rm) => (rows?.rows || []).find((r) => r.finished_good === fg && r.raw_material === rm);
  const cellKey = (fg, rm) => `${fg}|${rm}`;
  const cellValue = (fg, rm) => {
    const key = cellKey(fg, rm);
    if (key in drafts) return drafts[key];
    const cur = qtyFor(fg, rm);
    return cur ? cur.qty : "";
  };

  const setQty = async (fg, rm, val) => {
    const key = cellKey(fg, rm);
    const existing = qtyFor(fg, rm);
    const q = +val;
    const prevQty = existing ? existing.qty : 0;
    if ((!q || q <= 0) && !prevQty) { setDrafts((d) => ({ ...d, [key]: val })); return; }
    setDrafts((d) => ({ ...d, [key]: val }));
    try {
      if (!q || q <= 0) {
        await api.delete(`/epbcs/bom-master/${existing.id}`);
        toast.success("BOM link removed");
      } else {
        await api.post("/epbcs/bom-master", { entity, finished_good: fg, raw_material: rm, qty: q });
        toast.success("BOM quantity saved");
      }
      load();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Could not save BOM quantity");
      setDrafts((d) => { const n = { ...d }; delete n[key]; return n; });
    }
  };

  return (
    <div className="space-y-4" data-testid="bom-master-tab">
      <div className="flex items-center gap-2">
        <label className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Entity</label>
        <Select value={entity} data-testid="bom-entity-select" className="w-48"
          onChange={(e) => setEntity(e.target.value)}>
          {(dims.entity || []).map((e) => <option key={e.code} value={e.code}>{e.code} — {e.name}</option>)}
        </Select>
      </div>
      <p className="text-[11px] text-slate-500">
        Quantity of each Raw Material required to produce 1 unit of a Finished Good.
        Set to 0 or blank to remove a link. Feeds "Qty Required" on the Material Cost Budgeting form
        (Qty Required = Production Qty × BOM Quantity).
      </p>
      {!rows ? <p className="text-sm text-slate-400">Loading…</p> : fgs.length === 0 || rms.length === 0 ? (
        <p className="text-sm text-amber-700 rounded-sm border border-amber-200 bg-amber-50 p-4" data-testid="bom-no-drivers">
          No Finished Good / Raw Material drivers found — add drivers tagged Role = "fg" / "rm" under
          Setup &gt; Dimension Masters &gt; Drivers first.
        </p>
      ) : (
        <div className="rounded-sm border border-slate-200 bg-white shadow-sm overflow-x-auto">
          <table className="text-[12px] w-full">
            <thead>
              <tr className="text-left text-[9px] tracking-[0.12em] uppercase text-slate-500 border-b border-slate-200 bg-slate-50">
                <th className="py-2 px-3">Finished Good</th>
                {rms.map((rm) => <th key={rm.code} className="py-2 px-3 text-center min-w-[110px]">{rm.name}</th>)}
              </tr>
            </thead>
            <tbody>
              {fgs.map((fg) => (
                <tr key={fg.code} className="border-b border-slate-100">
                  <td className="py-1.5 px-3 font-medium whitespace-nowrap">{fg.code} — {fg.name}</td>
                  {rms.map((rm) => (
                    <td key={rm.code} className="py-1 px-2 text-center">
                      <input type="number" min="0" step="0.01" value={cellValue(fg.code, rm.code)} disabled={!canEdit}
                        data-testid={`bom-qty-${fg.code}-${rm.code}`}
                        onChange={(e) => setDrafts((d) => ({ ...d, [cellKey(fg.code, rm.code)]: e.target.value }))}
                        onBlur={(e) => setQty(fg.code, rm.code, e.target.value)}
                        className="w-20 border border-slate-200 px-1.5 py-0.5 text-[11px] text-right rounded" />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
