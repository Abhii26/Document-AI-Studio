import { useState } from "react";
import { Trash2, Eye, Ban, Copy } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { api, fmtDate } from "../services/api";
import { Badge, Empty, ErrorBox, PageTitle } from "../components/ui";
import type { JobRec, ResultResp } from "../types";

const tone = (s: string) => (s === "completed" ? "green" : s === "failed" ? "red" : s === "partial" ? "amber" : s === "running" ? "indigo" : "slate") as "green" | "red" | "amber" | "indigo" | "slate";

function ResultView({ jobId }: { jobId: string }) {
  const { data, error } = useApi<ResultResp>(`/jobs/${jobId}/result`);
  if (error) return <ErrorBox msg={error} />;
  if (!data) return <div className="text-xs text-slate-500">Loading…</div>;
  const all = data.pages.map((p) => p.text).join("\n\n");
  return (
    <div className="mt-3 space-y-3">
      <button className="btn-ghost" onClick={() => void navigator.clipboard.writeText(all)}><Copy size={14} />Copy all text</button>
      {data.pages.map((p) => (
        <div key={p.page_no} className="rounded-xl border border-slate-200 p-3 dark:border-slate-700">
          <div className="mb-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <b className="text-slate-700 dark:text-slate-200">Page {p.page_no}</b>
            <Badge tone={p.status === "failed" ? "red" : "slate"}>{p.method}</Badge>
            {p.model && <span>{p.model}</span>}{p.parser && !p.model && <span>{p.parser}</span>}
            {p.duration_s != null && <span>{p.duration_s.toFixed(1)} s</span>}<span>{p.chars} chars</span>
            {p.details.escalated_from && <Badge tone="amber">escalated from {p.details.escalated_from}</Badge>}</div>
          {p.error && <ErrorBox msg={p.error} />}
          {(p.details.warnings ?? []).map((w, i) => <div key={i} className="mb-1 text-xs text-amber-700 dark:text-amber-300">⚠ {w}</div>)}
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words text-sm">{p.text || "(no text)"}</pre>
        </div>))}
    </div>
  );
}

export default function HistoryPage() {
  const { data, error, reload } = useApi<JobRec[]>("/jobs", 2000);
  const [open, setOpen] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const act = async (fn: () => Promise<unknown>) => { setMsg(null); try { await fn(); } catch (e) { setMsg((e as Error).message); } void reload(); };
  return (
    <>
      <PageTitle title="Processing History" sub="Persistent job records stored in local SQLite. Extracted text is stored as files in the local data folder." />
      {error && <ErrorBox msg={error} />}
      {msg && <ErrorBox msg={msg} />}
      {data && data.length === 0 && <Empty>No processing jobs yet. Start one from New OCR or Documents.</Empty>}
      <div className="grid gap-3">
        {data?.map((j) => (
          <div key={j.id} className="card">
            <div className="flex flex-wrap items-center gap-3">
              <div className="min-w-0 flex-1"><div className="truncate font-medium">{j.document_name ?? "(document deleted)"}</div>
                <div className="text-xs text-slate-500">{fmtDate(j.created_at)} · mode {j.mode}{j.pipeline ? ` · pipeline ${j.pipeline}` : ""} · {j.pages_processed}/{j.page_count ?? "–"} pages{j.model ? ` · ${j.model}` : ""}{j.duration_s != null ? ` · ${j.duration_s.toFixed(1)} s` : ""}</div>
                {j.error && <div className="mt-1 text-xs text-red-600 dark:text-red-400">{j.error}</div>}
                {j.warnings.slice(0, 3).map((w, i) => <div key={i} className="mt-1 text-xs text-amber-700 dark:text-amber-300">⚠ {w}</div>)}</div>
              <Badge tone={tone(j.status)}>{j.status}</Badge>
              {j.has_result && <button className="btn-ghost" onClick={() => setOpen(open === j.id ? null : j.id)}><Eye size={16} />{open === j.id ? "Hide" : "View text"}</button>}
              {(j.status === "queued" || j.status === "running") && <button className="btn-ghost" onClick={() => void act(() => api(`/jobs/${j.id}/cancel`, { method: "POST" }))}><Ban size={16} />Cancel</button>}
              {!(j.status === "queued" || j.status === "running") && <button className="btn-danger" aria-label="Delete job" onClick={() => void act(() => api(`/jobs/${j.id}`, { method: "DELETE" }))}><Trash2 size={16} /></button>}
            </div>
            {open === j.id && <ResultView jobId={j.id} />}
          </div>))}
      </div>
    </>
  );
}
