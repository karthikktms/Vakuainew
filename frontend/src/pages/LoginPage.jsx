import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Buildings } from "@phosphor-icons/react";

export default function LoginPage() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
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
    <div className="min-h-screen flex items-center justify-center bg-white p-8">
      <form onSubmit={submit} className="w-full max-w-sm space-y-8" data-testid="login-form">
        <div className="text-center">
          <div className="flex items-center justify-center gap-2">
            <Buildings size={26} weight="bold" className="text-[#0020C2]" />
            <span className="font-black text-2xl tracking-tight">Dhanada</span>
          </div>
          <div className="mt-2 text-xs tracking-[0.15em] uppercase text-gray-500">powered by DigiTrans</div>
          <div className="mt-4 text-sm font-semibold text-gray-700">the Only AI for your organization</div>
        </div>

        <div className="space-y-3">
          <div>
            <label className="text-xs font-bold uppercase tracking-wider text-gray-600 block mb-1.5">Username</label>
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
      </form>
    </div>
  );
}
