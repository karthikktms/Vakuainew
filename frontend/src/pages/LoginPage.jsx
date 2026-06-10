import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Buildings, Eye, EyeSlash } from "@phosphor-icons/react";

const IMAGES = {
  dashboard: "https://images.unsplash.com/photo-1551288049-bebda4e38f71?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjAzNTl8MHwxfHNlYXJjaHwyfHxmaW5hbmNpYWwlMjBkYXRhJTIwZGFzaGJvYXJkfGVufDB8fHx8MTc4MTExOTk0MHww&ixlib=rb-4.1.0&q=85",
  network: "https://images.unsplash.com/photo-1644088379091-d574269d422f?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA0MTJ8MHwxfHNlYXJjaHwxfHxhYnN0cmFjdCUyMHRlY2glMjBuZXR3b3JrfGVufDB8fHx8MTc4MTExOTk0MHww&ixlib=rb-4.1.0&q=85",
  skyline: "https://images.unsplash.com/photo-1512453979798-5ea266f8880c?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NTYxOTF8MHwxfHNlYXJjaHwxfHxkdWJhaSUyMG1vZGVybiUyMHNreWxpbmV8ZW58MHx8fHwxNzgxMTE5OTQwfDA&ixlib=rb-4.1.0&q=85",
};

export default function LoginPage() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPwd, setShowPwd] = useState(false);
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
    <div className="grid min-h-screen grid-cols-1 lg:grid-cols-2 bg-white">
      {/* Left — image bento panel */}
      <div className="hidden lg:grid bg-[#F3F4F6] p-8 gap-4 grid-cols-2 grid-rows-3 relative" data-testid="left-image-panel">
        <figure className="col-span-2 row-span-2 relative overflow-hidden border border-gray-200 group">
          <img src={IMAGES.dashboard} alt="AI ERP application dashboard"
            className="w-full h-full object-cover grayscale brightness-110 contrast-125 transition-transform duration-500 group-hover:scale-[1.03]" />
          <div className="absolute inset-0 bg-[#0020C2] mix-blend-multiply opacity-[0.18]" />
          <figcaption className="absolute bottom-0 left-0 right-0 p-4 bg-gradient-to-t from-black/70 to-transparent">
            <div className="text-[10px] font-mono uppercase tracking-[0.2em] text-white/70">AI ERP Applications</div>
            <div className="text-white font-black tracking-tight text-lg">Autonomous finance operations</div>
          </figcaption>
        </figure>
        <figure className="col-span-1 row-span-1 relative overflow-hidden border border-gray-200 group">
          <img src={IMAGES.network} alt="Financial transactions network"
            className="w-full h-full object-cover grayscale brightness-90 contrast-150 transition-transform duration-500 group-hover:scale-[1.03]" />
          <div className="absolute inset-0 bg-[#0020C2] mix-blend-multiply opacity-[0.18]" />
          <figcaption className="absolute bottom-0 left-0 right-0 p-3 bg-gradient-to-t from-black/70 to-transparent">
            <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-white/80">Transactions</div>
          </figcaption>
        </figure>
        <figure className="col-span-1 row-span-1 relative overflow-hidden border border-gray-200 group">
          <img src={IMAGES.skyline} alt="GCC skyline building"
            className="w-full h-full object-cover grayscale brightness-110 contrast-110 transition-transform duration-500 group-hover:scale-[1.03]" />
          <div className="absolute inset-0 bg-[#0020C2] mix-blend-multiply opacity-[0.18]" />
          <figcaption className="absolute bottom-0 left-0 right-0 p-3 bg-gradient-to-t from-black/70 to-transparent">
            <div className="text-[9px] font-mono uppercase tracking-[0.18em] text-white/80">GCC Enterprise</div>
          </figcaption>
        </figure>
      </div>

      {/* Right — login form */}
      <div className="flex flex-col justify-center px-8 sm:px-12 lg:px-24 w-full max-w-[640px] mx-auto">
        <div className="flex items-center gap-2 mb-2">
          <Buildings size={28} weight="bold" className="text-[#0020C2]" />
          <span className="font-black text-3xl tracking-tight">Vaku</span>
        </div>
        <div className="text-[11px] font-mono uppercase tracking-[0.2em] text-gray-500 border-b border-gray-200 pb-5 mb-10" data-testid="brand-lockup">
          powered by DigiTrans · the Only AI for your organization
        </div>

        <form onSubmit={submit} className="space-y-5" data-testid="login-form">
          <h2 className="text-4xl font-black tracking-tighter text-gray-900">Sign in to Vaku</h2>
          <div>
            <label className="block text-xs font-bold tracking-wider text-gray-900 mb-2 uppercase">Username</label>
            <input
              data-testid="login-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="h-14 w-full border border-gray-300 bg-white px-4 text-base text-gray-900 focus:outline-none focus:border-[#0020C2] transition-colors"
            />
          </div>
          <div>
            <label className="block text-xs font-bold tracking-wider text-gray-900 mb-2 uppercase">Password</label>
            <div className="relative">
              <input
                data-testid="login-password"
                type={showPwd ? "text" : "password"}
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="h-14 w-full border border-gray-300 bg-white px-4 pr-12 text-base text-gray-900 focus:outline-none focus:border-[#0020C2] transition-colors"
              />
              <button type="button" onClick={() => setShowPwd((s) => !s)} data-testid="toggle-password"
                className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-700">
                {showPwd ? <EyeSlash size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>
          {err && <div className="text-xs text-[#DC2626] font-semibold" data-testid="login-error">{err}</div>}
          <button
            data-testid="login-submit"
            type="submit"
            disabled={loading}
            className="h-14 w-full bg-[#0020C2] hover:bg-[#001A99] text-white text-base font-bold tracking-wide flex items-center justify-center transition-all shadow-[0_4px_14px_0_rgba(0,32,194,0.39)] hover:shadow-[0_6px_20px_rgba(0,32,194,0.23)] hover:-translate-y-0.5 disabled:opacity-50 disabled:hover:translate-y-0"
          >
            {loading ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}
