import { useRef, useState } from "react";
import { UploadCloud, X, Eye, FileText } from "lucide-react";
import { PageTitle, EngineNotice, ErrorBox, Badge } from "../components/ui";
import { api, fmtBytes } from "../services/api";
import type { Doc, JobRec, OcrMode, Page, Settings } from "../types";
import { useApi } from "../hooks/useApi";

interface Item { file: File; state: "ready" | "uploading" | "stored" | "queued" | "error"; msg?: string; doc?: Doc }
const LANGS = ["auto", "English", "Hindi", "Kannada", "Tamil", "Telugu", "Spanish", "French", "German", "Chinese", "Japanese"];

export default function Upload({ go }: { go: (p: Page) => void }) {
  const [items, setItems] = useState<Item[]>([]);
  const [drag, setDrag] = useState(false);
  const [mode, setMode] = useState<OcrMode>("automatic");
  const [lang, setLang] = useState("auto");
  const [busy, setBusy] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const settings = useApi<Settings>("/settings");
  const exts = settings.data?.allowed_extensions ?? [];
  const add = (fl: FileList | null) => { if (fl) setItems((p) => [...p, ...Array.from(fl).map((file) => ({ file, state: "ready" as const }))]); };
  const patch = (i: number, v: Partial<Item>) => setItems((p) => p.map((x, k) => (k === i ? { ...x, ...v } : x)));
  const preview = (f: File) => window.open(URL.createObjectURL(f), "_blank", "noopener");

  const run = async (startOcr: boolean) => {
    setBusy(true);
    let started = 0;
    for (let i = 0; i < items.length; i++) {
      const it = items[i];
      if (it.state === "queued") continue;
      let doc = it.doc;
      if (!doc) {
        patch(i, { state: "uploading", msg: undefined });
        const fd = new FormData(); fd.append("file", it.file);
        try { doc = await api<Doc>("/upload", { method: "POST", body: fd }); patch(i, { state: "stored", doc }); }
        catch (e) { patch(i, { state: "error", msg: (e as Error).message }); continue; }
      }
      if (startOcr) {
        try { await api<JobRec>("/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ document_id: doc.id, mode, language: lang }) });
          patch(i, { state: "queued" }); started++; }
        catch (e) { patch(i, { state: "error", msg: (e as Error).message }); }
      }
    }
    setBusy(false);
    if (started > 0) go("history");
  };

  return (
    <>
      <PageTitle title="New OCR" sub="Add documents, choose how to read them, and process them with local models. Files never leave this machine." />
      <EngineNotice />
      <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files); }}
        onClick={() => input.current?.click()} role="button" tabIndex={0}
        className={`cursor-pointer rounded-2xl border-2 border-dashed p-12 text-center transition ${drag
          ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-950" : "border-slate-300 hover:border-indigo-400 dark:border-slate-700"}`}>
        <UploadCloud className="mx-auto mb-3 text-indigo-500" size={36} />
        <p className="font-medium">Drag & drop files here, or click to browse</p>
        <p className="mt-1 text-xs text-slate-500">{exts.join(" ")} · max {settings.data?.max_upload_mb ?? "…"} MB each</p>
        <input ref={input} type="file" multiple hidden accept={exts.join(",")} onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
      </div>
      {items.length > 0 && (
        <div className="card mt-6">
          <h2 className="mb-3 font-medium">Selected files ({items.length})</h2>
          {items.map((it, i) => (
            <div key={i} className="border-t border-slate-100 py-3 first:border-0 dark:border-slate-800">
              <div className="flex items-center gap-3 text-sm"><FileText size={18} className="text-slate-400" />
                <div className="min-w-0 flex-1"><div className="truncate font-medium">{it.file.name}</div>
                  <div className="text-xs text-slate-500">{it.file.name.split(".").pop()?.toUpperCase()} · {fmtBytes(it.file.size)} · {it.doc ? `pages: ${it.doc.page_count ?? "n/a"}` : "pages: known after upload"}</div></div>
                {it.state === "stored" && <Badge tone="green">Stored locally</Badge>}
                {it.state === "queued" && <Badge tone="indigo">OCR queued</Badge>}
                {it.state === "uploading" && <Badge tone="indigo">Uploading…</Badge>}
                {it.state === "error" && <Badge tone="red">Failed</Badge>}
                <button className="btn-ghost px-2" aria-label="Preview" onClick={() => preview(it.file)}><Eye size={16} /></button>
                <button className="btn-ghost px-2" aria-label="Remove" onClick={() => setItems((p) => p.filter((_, k) => k !== i))}><X size={16} /></button></div>
              {it.msg && <div className="mt-2"><ErrorBox msg={it.msg} /></div>}
            </div>))}
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <label className="text-xs text-slate-500">Processing mode
              <select className="input mt-1" value={mode} onChange={(e) => setMode(e.target.value as OcrMode)}>
                <option value="automatic">Automatic (recommended)</option>
                <option value="document_ocr">Printed / document (GLM-OCR)</option>
                <option value="handwriting">Handwriting (Qwen3.5)</option></select></label>
            <label className="text-xs text-slate-500">Language hint
              <select className="input mt-1" value={lang} onChange={(e) => setLang(e.target.value)}>
                {LANGS.map((l) => <option key={l} value={l}>{l === "auto" ? "Auto-detect" : l}</option>)}</select></label>
            <label className="text-xs text-slate-500">Model
              <select className="input mt-1" disabled><option>Chosen automatically by mode</option></select></label>
          </div>
          <p className="mt-2 text-xs text-slate-500">DOCX, Markdown, TXT and digital PDF pages are read directly without a model. The language hint is used by the handwriting model only; GLM-OCR takes no instructions.</p>
          <div className="mt-4 flex flex-wrap gap-3">
            <button className="btn-primary" disabled={busy} onClick={() => void run(true)}>{busy ? "Working…" : "Save & start OCR"}</button>
            <button className="btn-ghost" disabled={busy} onClick={() => void run(false)}>Save to library only</button>
            <button className="btn-ghost" onClick={() => go("documents")}>View library</button>
          </div>
        </div>)}
    </>
  );
}
