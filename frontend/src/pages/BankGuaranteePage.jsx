import React from "react";
import api from "@/lib/api";
import { PageHeader } from "@/components/layout/PageHeader";

export default function BankGuaranteePage() {
  const [rows, setRows] = React.useState([]);
  const [open, setOpen] = React.useState(false);
  const [f, setF] = React.useState({ beneficiary: "", amount: "", currency: "USD", issue_date: new Date().toISOString().slice(0, 10), expiry_date: "", purpose: "", reference: "" });

  const load = async () => { const { data } = await api.get("/bank-guarantees"); setRows(data); };
  React.useEffect(() => { load(); }, []);

  const submit = async (e) => {
    e.preventDefault();
    await api.post("/bank-guarantees", { ...f, amount: parseFloat(f.amount) });
    setOpen(false); setF({ ...f, beneficiary: "", amount: "", expiry_date: "", purpose: "", reference: "" });
    load();
  };

  return (
    <div>
      <PageHeader eyebrow="Trade Finance" title="Bank Guarantees" subtitle="Issued bank guarantees with beneficiary, amount and expiry tracking." testid="bg-title"
        actions={<button onClick={() => setOpen(true)} data-testid="new-bg-btn" className="bg-[#0020C2] text-white px-4 py-2 text-xs font-bold uppercase tracking-wider hover:bg-[#001AA3]">+ New BG</button>} />
      <div className="p-8">
        <div className="border border-gray-200 bg-white overflow-x-auto">
          <table className="w-full text-sm" data-testid="bg-table">
            <thead className="bg-gray-50"><tr className="text-left">
              {["Reference","Beneficiary","Amount","Ccy","Issue","Expiry","Purpose"].map((h) => <th key={h} className={`px-4 py-3 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 border-b border-gray-300 ${h === "Amount" ? "text-right" : ""}`}>{h}</th>)}
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-b border-gray-100 hover:bg-gray-50">
                  <td className="px-4 py-3 font-mono text-xs">{r.reference}</td>
                  <td className="px-4 py-3 font-semibold">{r.beneficiary}</td>
                  <td className="px-4 py-3 text-right font-mono">{r.amount.toLocaleString()}</td>
                  <td className="px-4 py-3 font-mono text-xs">{r.currency}</td>
                  <td className="px-4 py-3 font-mono text-xs">{r.issue_date}</td>
                  <td className="px-4 py-3 font-mono text-xs">{r.expiry_date}</td>
                  <td className="px-4 py-3 text-gray-600 text-xs">{r.purpose}</td>
                </tr>
              ))}
              {rows.length === 0 && <tr><td colSpan={7} className="px-4 py-12 text-center text-sm text-gray-500">No bank guarantees issued yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
      {open && (
        <div className="fixed inset-0 bg-black/40 z-50 flex items-stretch justify-end" onClick={() => setOpen(false)}>
          <form onClick={(e) => e.stopPropagation()} onSubmit={submit} className="w-full max-w-md bg-white h-full overflow-y-auto" data-testid="bg-form">
            <div className="p-6 border-b border-gray-200"><h2 className="text-2xl font-black tracking-tight">New Bank Guarantee</h2></div>
            <div className="p-6 space-y-4">
              {[["reference","Reference","text"],["beneficiary","Beneficiary","text"],["amount","Amount","number"],["issue_date","Issue Date","date"],["expiry_date","Expiry Date","date"],["purpose","Purpose","text"]].map(([k, label, type]) => (
                <div key={k}>
                  <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block mb-1.5">{label}</label>
                  <input type={type} step="any" required value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} data-testid={`bg-${k}`} className="w-full border border-gray-300 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#0020C2]" />
                </div>
              ))}
              <div>
                <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block mb-1.5">Currency</label>
                <select value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value })} data-testid="bg-currency" className="w-full border border-gray-300 px-3 py-2.5 text-sm">
                  {["USD","EUR","GBP","AED","INR","JPY","CHF","SGD"].map((c) => <option key={c}>{c}</option>)}
                </select>
              </div>
            </div>
            <div className="p-6 border-t border-gray-200"><button type="submit" data-testid="bg-submit" className="w-full bg-[#0020C2] text-white py-3 text-sm font-bold uppercase tracking-wider hover:bg-[#001AA3]">Issue guarantee</button></div>
          </form>
        </div>
      )}
    </div>
  );
}
