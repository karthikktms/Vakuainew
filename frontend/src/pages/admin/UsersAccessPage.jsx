import React, { useCallback, useEffect, useState } from "react";
import api from "@/lib/api";
import { PageHeader } from "@/components/layout/PageHeader";
import { CheckCircle, Prohibit, ShieldCheck, X, ArrowCounterClockwise } from "@phosphor-icons/react";

const ROLE_COLOR = {
  product_admin: "border-[#0020C2] bg-blue-50 text-[#0020C2]",
  admin: "border-purple-300 bg-purple-50 text-purple-700",
  maker: "border-amber-300 bg-amber-50 text-amber-700",
  checker: "border-teal-300 bg-teal-50 text-teal-700",
  user: "border-gray-300 bg-gray-50 text-gray-700",
};

const UserOverrideDrawer = ({ user, catalog, onClose, onSaved }) => {
  const overrides = (user.agent_overrides || []).reduce((m, o) => { m[o.agent_key] = o.enabled; return m; }, {});
  const [busy, setBusy] = useState("");

  const set = async (agent_key, enabled) => {
    setBusy(agent_key);
    try {
      await api.put(`/erp-agents/admin/users/${user.id}/agent-overrides/${agent_key}`, { enabled });
      await onSaved();
    } finally { setBusy(""); }
  };

  const clear = async (agent_key) => {
    setBusy(agent_key);
    try {
      await api.delete(`/erp-agents/admin/users/${user.id}/agent-overrides/${agent_key}`);
      await onSaved();
    } finally { setBusy(""); }
  };

  const groups = catalog.reduce((m, a) => { (m[a.effective.category] = m[a.effective.category] || []).push(a); return m; }, {});

  return (
    <div className="fixed inset-0 bg-black/60 z-[60] flex items-center justify-center p-6" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()} className="bg-white text-gray-900 max-w-3xl w-full max-h-[90vh] overflow-y-auto border border-gray-300"
        data-testid="user-overrides-drawer">
        <div className="p-6 border-b border-gray-200 flex items-start justify-between">
          <div>
            <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-[#0020C2] flex items-center gap-1.5">
              <ShieldCheck size={12} weight="fill" /> Per-User Agent Access
            </div>
            <h3 className="text-2xl font-black tracking-tight mt-1">{user.name || user.email}</h3>
            <div className="text-xs text-gray-500 font-mono mt-1">{user.email} · {user.role}</div>
          </div>
          <button onClick={onClose} data-testid="user-overrides-close"><X size={18} /></button>
        </div>
        <div className="p-6 space-y-6">
          {Object.entries(groups).map(([cat, items]) => (
            <div key={cat}>
              <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-2">{cat.replace("_", " ")}</div>
              <div className="border border-gray-200 divide-y divide-gray-100">
                {items.map((row) => {
                  const ak = row.agent_key;
                  const override = overrides[ak];
                  const hasOverride = override !== undefined;
                  const effectiveOn = hasOverride ? override : row.effective.enabled;
                  return (
                    <div key={ak} className="flex items-center justify-between px-4 py-2.5 hover:bg-gray-50" data-testid={`user-agent-row-${ak}`}>
                      <div className="min-w-0">
                        <div className="text-sm font-medium truncate">{row.effective.name}</div>
                        <div className="text-[10px] font-mono text-gray-500 truncate">{ak} {!row.effective.enabled && "· tenant-disabled"}</div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <button onClick={() => set(ak, !effectiveOn)} disabled={busy === ak}
                          data-testid={`user-toggle-${ak}`}
                          className={`inline-flex items-center gap-1 px-2 py-1 text-[10px] font-bold tracking-wider uppercase border ${
                            effectiveOn
                              ? "border-emerald-300 bg-emerald-50 text-emerald-700"
                              : "border-red-300 bg-red-50 text-[#DC2626]"
                          }`}>
                          {effectiveOn ? <><CheckCircle size={10} weight="fill" /> On</> : <><Prohibit size={10} weight="fill" /> Off</>}
                        </button>
                        {hasOverride && (
                          <button onClick={() => clear(ak)} disabled={busy === ak}
                            data-testid={`user-clear-${ak}`}
                            title="Clear override (use tenant default)"
                            className="text-gray-400 hover:text-[#DC2626]">
                            <ArrowCounterClockwise size={12} weight="bold" />
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default function UsersAccessPage() {
  const [users, setUsers] = useState([]);
  const [catalog, setCatalog] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedUser, setSelectedUser] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [u, c] = await Promise.all([
        api.get("/erp-agents/admin/users"),
        api.get("/erp-agents/tenant-config"),
      ]);
      setUsers(u.data || []);
      setCatalog(c.data || []);
    } finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const onSaved = async () => {
    await load();
    if (selectedUser) {
      const fresh = (users || []).find((u) => u.id === selectedUser.id);
      if (fresh) setSelectedUser(fresh);
    }
  };

  // Keep selectedUser fresh after reload
  useEffect(() => {
    if (selectedUser) {
      const fresh = users.find((u) => u.id === selectedUser.id);
      if (fresh && fresh !== selectedUser) setSelectedUser(fresh);
    }
  }, [users, selectedUser]);

  return (
    <div>
      <PageHeader
        eyebrow="Admin Console"
        title="Users & Access"
        subtitle="Everyone in your tenant, their Oracle profile status, and which ERP agents each user can use. Per-user toggles override tenant defaults."
        testid="users-access-title"
      />
      <div className="p-8">
        <div className="border border-gray-200 bg-white overflow-x-auto">
          <table className="w-full text-sm" data-testid="users-access-table">
            <thead className="bg-gray-50">
              <tr className="text-left">
                {["Email", "Name", "Role", "Company", "Oracle Profile", "Agent Overrides", "Actions"].map((h) => (
                  <th key={h} className="px-4 py-3 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 border-b border-gray-300">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className="border-b border-gray-100 hover:bg-gray-50" data-testid={`user-row-${u.id}`}>
                  <td className="px-4 py-3 font-mono text-xs">{u.email}</td>
                  <td className="px-4 py-3 font-medium">{u.name || "—"}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-block px-2 py-0.5 text-[10px] font-bold tracking-wider uppercase border ${ROLE_COLOR[u.role] || ROLE_COLOR.user}`}>
                      {u.role}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-gray-700">{u.company || "—"}</td>
                  <td className="px-4 py-3">
                    {u.oracle_profile_configured ? (
                      <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-700">
                        <CheckCircle size={11} weight="fill" /> Configured
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[11px] font-bold text-gray-500">
                        <Prohibit size={11} weight="fill" /> Not set
                      </span>
                    )}
                    {u.oracle_base_url && <div className="text-[10px] font-mono text-gray-500 truncate max-w-xs mt-0.5">{u.oracle_base_url}</div>}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">
                    {(u.agent_overrides || []).length === 0
                      ? <span className="text-gray-400">none</span>
                      : `${u.agent_overrides.filter((o) => !o.enabled).length} disabled · ${u.agent_overrides.filter((o) => o.enabled).length} enabled`}
                  </td>
                  <td className="px-4 py-3">
                    <button onClick={() => setSelectedUser(u)} data-testid={`user-manage-${u.id}`}
                      className="text-[11px] font-bold uppercase tracking-wider text-[#0020C2] hover:underline">
                      Manage agents →
                    </button>
                  </td>
                </tr>
              ))}
              {users.length === 0 && (
                <tr><td colSpan={7} className="px-4 py-10 text-center text-sm text-gray-500">
                  {loading ? "Loading…" : "No users in your tenant yet."}
                </td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      {selectedUser && (
        <UserOverrideDrawer user={selectedUser} catalog={catalog}
          onClose={() => setSelectedUser(null)} onSaved={onSaved} />
      )}
    </div>
  );
}
