import { Moon, Sun, Trash2 } from "lucide-react";
import { useState } from "react";
import { useApi } from "../hooks/useApi";
import { api } from "../services/api";
import { PageTitle, ErrorBox } from "../components/ui";
import type { Settings } from "../types";

export default function SettingsPage({ dark, toggle }: { dark: boolean; toggle: () => void }) {
  const { data: s } = useApi<Settings>("/settings");
  const [msg, setMsg] = useState<string | null>(null);
  const wipe = async () => {
    if (!confirm("Delete ALL uploaded documents, job history and download history? Model weights are not affected.")) return;
    try { const r = await api<{ documents_deleted: number }>("/data", { method: "DELETE" }); setMsg(`Deleted ${r.documents_deleted} document(s) and all history.`); }
    catch (e) { setMsg((e as Error).message); }
  };
  return (
    <>
      <PageTitle title="Application Settings" />
      <div className="grid gap-4">
        <div className="card flex items-center justify-between"><div><div className="font-medium">Theme</div><div className="text-xs text-slate-500">Stored in this browser.</div></div>
          <button className="btn-ghost" onClick={toggle}>{dark ? <Sun size={16} /> : <Moon size={16} />}{dark ? "Switch to light" : "Switch to dark"}</button></div>
        <div className="card text-sm"><h2 className="mb-2 font-medium">Local configuration (read-only)</h2>
          <dl className="grid gap-1 text-slate-600 dark:text-slate-300">
            <div>Ollama endpoint: <code>{s?.ollama_url}</code></div><div>Data directory: <code>{s?.data_dir}</code></div>
            <div>Max upload size: {s?.max_upload_mb} MB</div><div>Processing profile: {s?.profile} (change on Hardware page)</div></dl>
          <p className="mt-2 text-xs text-slate-500">Change these via environment variables; see <code>.env.example</code>.</p></div>
        <div className="card"><h2 className="mb-1 font-medium">Delete local data</h2>
          <p className="mb-3 text-xs text-slate-500">Removes uploaded files, job history and download history. Never touches model weights.</p>
          <button className="btn-danger" onClick={() => void wipe()}><Trash2 size={16} />Delete all documents and history</button>
          {msg && <div className="mt-3"><ErrorBox msg={msg} /></div>}</div>
      </div>
    </>
  );
}
