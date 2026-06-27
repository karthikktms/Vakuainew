import React from "react";

/**
 * Result panel shown below the action buttons in AgentRunModal — renders
 * status, AI insights, email send result, parsed payload, and raw Oracle
 * response. Pure-presentational.
 */
export default function AgentResultPanel({ result }) {
  if (!result) return null;
  return (
    <div className="rounded-xl border border-gray-200 bg-gray-50 p-4 shadow-sm" data-testid="agent-result">
      <div className="text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">
        Status: {result.status}{result.http_status ? ` · HTTP ${result.http_status}` : ""}
        {result.replayed && <span className="ml-2 text-amber-600">· Replayed from saved query</span>}
      </div>
      {result.message && <div className="text-sm mt-2 text-gray-700">{result.message}</div>}

      {result.insights && result.insights.headline && (
        <div className="mt-3 rounded-lg border-l-4 border-[#0020C2] bg-white p-3 shadow-sm" data-testid="agent-insights">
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
        <div data-testid="agent-email-result"
          className={`mt-3 text-xs px-3 py-2 border rounded-md ${
            result.email_result.sent
              ? "border-green-200 bg-green-50 text-green-800"
              : "border-yellow-200 bg-yellow-50 text-yellow-800"
          }`}>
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
          <pre className="text-[11px] font-mono bg-white border border-gray-200 p-2 mt-1 rounded-md overflow-x-auto max-h-40">{JSON.stringify(result.parsed_payload, null, 2)}</pre>
        </>
      )}

      {result.oracle_response && (
        <>
          <div className="mt-3 text-[10px] tracking-[0.2em] uppercase font-bold text-gray-500">Oracle Fusion response</div>
          <pre className="text-[11px] font-mono bg-white border border-gray-200 p-2 mt-1 rounded-md overflow-x-auto max-h-60">{JSON.stringify(result.oracle_response, null, 2).slice(0, 2000)}</pre>
        </>
      )}
    </div>
  );
}
