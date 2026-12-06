import { ReactNode } from "react";
import { AlertTriangle } from "lucide-react";
import { useApi } from "../hooks/useApi";
import type { Engine } from "../types";

export const Badge = ({ tone, children }: { tone: "green" | "amber" | "red" | "slate" | "indigo"; children: ReactNode }) => {
  const c = { green: "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300",
    amber: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
    red: "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300",
    slate: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300",
    indigo: "bg-indigo-100 text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300" }[tone];
  return <span className={`badge ${c}`}>{children}</span>;
};
export const PageTitle = ({ title, sub, action }: { title: string; sub?: string; action?: ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
    <div><h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      {sub && <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{sub}</p>}</div>{action}
  </div>
);
export const Stat = ({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) => (
  <div className="card"><div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
    <div className="mt-2 text-2xl font-semibold">{value}</div>{hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}</div>
);
export const Empty = ({ children }: { children: ReactNode }) => (
  <div className="rounded-2xl border border-dashed border-slate-300 p-10 text-center text-sm text-slate-500 dark:border-slate-700">{children}</div>
);
export const ErrorBox = ({ msg }: { msg: string }) => (
  <div className="mb-4 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300">
    <AlertTriangle size={16} className="mt-0.5 shrink-0" /><span>{msg}</span></div>
);
export const EngineNotice = () => {
  const { data } = useApi<Engine>("/engine", 6000);
  if (!data || data.ready) return null;
  return (
    <div className="mb-6 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-300">
      <AlertTriangle size={16} className="mt-0.5 shrink-0" />
      <span><b>Image and scanned-page OCR is not available yet.</b> {data.message} DOCX, Markdown, TXT and digital PDFs still work without models.</span></div>
  );
};
