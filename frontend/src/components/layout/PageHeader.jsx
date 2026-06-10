import React from "react";

export function PageHeader({ eyebrow, title, subtitle, actions, testid }) {
  return (
    <div className="px-8 py-8 border-b border-gray-200 flex items-end justify-between gap-6 bg-white">
      <div>
        {eyebrow && (
          <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500 mb-2">
            {eyebrow}
          </div>
        )}
        <h1 className="text-3xl sm:text-4xl tracking-tight font-black text-gray-900" data-testid={testid}>
          {title}
        </h1>
        {subtitle && <p className="text-sm text-gray-600 mt-2 max-w-xl">{subtitle}</p>}
      </div>
      {actions && <div className="flex gap-2 items-center">{actions}</div>}
    </div>
  );
}
