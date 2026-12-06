import { useState } from "react";
import { Trash2, ExternalLink, ScanText } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { api, fmtBytes, fmtDate } from "../services/api";
import { Empty, ErrorBox, PageTitle } from "../components/ui";
import type { Doc, Page } from "../types";

export default function Documents({ go }: { go: (p: Page) => void }) {
  const { data, error, reload } = useApi<Doc[]>("/documents");
  const [msg, setMsg] = useState<string | null>(null);
  const del = async (d: Doc) => { if (confirm(`Delete "${d.name}" and its results from local storage?`)) { await api(`/documents/${d.id}`, { method: "DELETE" }); void reload(); } };
  const ocr = async (d: Doc) => {
    setMsg(null);
    try { await api("/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document_id: d.id, mode: "automatic" }) }); go("history"); }
    catch (e) { setMsg((e as Error).message); }
  };
  return (
    <>
      <PageTitle title="Documents" sub="Files stored in your local library. Originals are never modified." action={<button className="btn-primary" onClick={() => go("upload")}>Add documents</button>} />
      {error && <ErrorBox msg={error} />}
      {msg && <ErrorBox msg={msg} />}
      {data && data.length === 0 && <Empty>No documents yet.</Empty>}
      <div className="grid gap-3">
        {data?.map((d) => (
          <div key={d.id} className="card flex flex-wrap items-center gap-3">
            {["jpg", "jpeg", "png", "webp", "bmp"].includes(d.format)
              ? <img src={`/api/documents/${d.id}/file`} alt="" className="h-14 w-14 rounded-lg object-cover" />
              : <div className="flex h-14 w-14 items-center justify-center rounded-lg bg-slate-100 text-xs font-semibold uppercase dark:bg-slate-800">{d.format}</div>}
            <div className="min-w-0 flex-1"><div className="truncate font-medium">{d.name}</div>
              <div className="text-xs text-slate-500">{fmtBytes(d.size_bytes)} · {d.page_count != null ? `${d.page_count} page(s)` : "pages n/a"} · {fmtDate(d.uploaded_at)}</div></div>
            <button className="btn-primary" onClick={() => void ocr(d)}><ScanText size={16} />Run OCR</button>
            <a className="btn-ghost" href={`/api/documents/${d.id}/file`} target="_blank" rel="noopener noreferrer"><ExternalLink size={16} />Open</a>
            <button className="btn-danger" onClick={() => void del(d)}><Trash2 size={16} />Delete</button>
          </div>))}
      </div>
    </>
  );
}
