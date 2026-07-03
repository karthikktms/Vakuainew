import React from "react";

export const ACCENT = "#0020C2";

export const Field = ({ label, children }) => (
  <label className="block">
    <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-1">{label}</div>
    {children}
  </label>
);

export const Input = (props) => (
  <input {...props} className={`w-full border border-gray-300 px-2 py-1.5 text-sm rounded ${props.className || ""}`} />
);

export const Select = ({ children, ...props }) => (
  <select {...props} className={`w-full border border-gray-300 px-2 py-1.5 text-sm bg-white rounded ${props.className || ""}`}>
    {children}
  </select>
);

export const Card = ({ title, subtitle, children, testid, actions }) => (
  <div className="rounded-xl border border-gray-200 bg-white shadow-sm p-5" data-testid={testid}>
    {(title || actions) && (
      <div className="flex items-start justify-between gap-3 mb-3">
        <div>
          {title && <h3 className="font-bold tracking-tight">{title}</h3>}
          {subtitle && <p className="text-[12px] text-gray-500 mt-0.5">{subtitle}</p>}
        </div>
        {actions}
      </div>
    )}
    {children}
  </div>
);

export const PhaseBadge = ({ phase }) => (
  <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full border border-amber-300 bg-amber-50 text-amber-700">
    Phase {phase}
  </span>
);

export const Btn = ({ children, ...props }) => (
  <button {...props}
    className={`bg-[${ACCENT}] text-white px-3 py-1.5 text-[11px] font-bold uppercase tracking-wider rounded disabled:opacity-50 ${props.className || ""}`}
    style={{ backgroundColor: ACCENT, ...(props.style || {}) }}>
    {children}
  </button>
);
