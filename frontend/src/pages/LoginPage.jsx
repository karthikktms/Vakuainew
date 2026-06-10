import React, { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Buildings } from "@phosphor-icons/react";

export default function LoginPage() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("admin@treasury.com");
  const [password, setPassword] = useState("admin123");
  const [err, setErr] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setErr(""); setLoading(true);
    try {
      await login(email, password);
      nav("/dashboard");
    } catch (e2) {
      const d = e2?.response?.data?.detail;
      setErr(typeof d === "string" ? d : "Login failed");
    } finally { setLoading(false); }
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-5 bg-white">
      <div className="lg:col-span-3 hidden lg:flex flex-col justify-between p-12 bg-gray-900 text-white">
        <div className="flex items-center gap-2">
          <Buildings size={24} weight="bold" />
          <span className="font-black tracking-tight">DHANADA</span>
          <span className="text-[10px] tracking-[0.2em] uppercase text-gray-400 ml-2">the Only App</span>
        </div>
        <div>
          <h1 className="text-5xl xl:text-6xl font-black tracking-tighter leading-[0.95]">
            Corporate <br/>
            <span className="text-[#7B8EFF]">treasury,</span><br/>
            in control.
          </h1>
          <p className="mt-6 text-gray-300 text-sm max-w-md leading-relaxed">
            Manage fixed deposits, loans, accruals, FX deals, and bank reconciliation
            across currencies — all from one auditable ledger.
          </p>
          <div className="mt-10 grid grid-cols-3 gap-6 max-w-md">
            {[
              ["Modules", "07"],
              ["Currencies", "08"],
              ["MTM", "LIVE"],
            ].map(([k, v]) => (
              <div key={k}>
                <div className="text-[10px] tracking-[0.2em] uppercase text-gray-500">{k}</div>
                <div className="text-2xl font-black font-mono mt-1">{v}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="text-xs text-gray-500">© Dhanada — the Only App</div>
      </div>

      <div className="lg:col-span-2 flex items-center justify-center p-8 lg:p-12">
        <form onSubmit={submit} className="w-full max-w-sm space-y-6" data-testid="login-form">
          <div>
            <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Sign in</div>
            <h2 className="text-3xl font-black mt-2 tracking-tight">Access your ledger</h2>
          </div>
          <div className="space-y-3">
            <div>
              <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block mb-1.5">Email</label>
              <input
                data-testid="login-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full border border-gray-300 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#0020C2]"
              />
            </div>
            <div>
              <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block mb-1.5">Password</label>
              <input
                data-testid="login-password"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full border border-gray-300 px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#0020C2]"
              />
            </div>
          </div>
          {err && <div className="text-xs text-[#DC2626] font-semibold" data-testid="login-error">{err}</div>}
          <button
            data-testid="login-submit"
            type="submit"
            disabled={loading}
            className="w-full bg-[#0020C2] text-white py-3 text-sm font-bold uppercase tracking-wider hover:bg-[#001AA3] disabled:opacity-50"
          >
            {loading ? "Signing in…" : "Sign in"}
          </button>
          <div className="text-xs text-gray-500">
            New to Dhanada?{" "}
            <Link to="/register" className="text-[#0020C2] font-semibold underline" data-testid="register-link">
              Create an account
            </Link>
          </div>
          <div className="text-[10px] text-gray-400 border-t border-gray-200 pt-4">
            Demo: admin@treasury.com / admin123
          </div>
        </form>
      </div>
    </div>
  );
}
