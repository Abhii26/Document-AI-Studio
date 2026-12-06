import { useState } from "react";
import { Download, RefreshCw, ShieldCheck, RotateCcw } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { api, fmtBytes, pullModel, PullEvent } from "../services/api";
import { Badge, ErrorBox, PageTitle } from "../components/ui";
import type { ModelsResp } from "../types";

interface Prog { busy: boolean; ev?: PullEvent; error?: string }
interface Ver { name: string; verified: boolean; detail: string }

export default function Models() {
  const { data, error, reload } = useApi<ModelsResp>("/models");
  const [prog, setProg] = useState<Record<string, Prog>>({});
  const [ver, setVer] = useState<Ver[] | null>(null);
  const [verErr, setVerErr] = useState<string | null>(null);

  const pull = async (name: string) => {
    setProg((p) => ({ ...p, [name]: { busy: true } }));
    try {
      let failed: string | undefined;
      await pullModel(name, (ev) => { if (ev.error) failed = ev.error; setProg((p) => ({ ...p, [name]: { busy: true, ev } })); });
      setProg((p) => ({ ...p, [name]: { busy: false, error: failed } }));
    } catch (e) { setProg((p) => ({ ...p, [name]: { busy: false, error: (e as Error).message } })); }
    void reload();
  };
  const missing = data?.models.filter((m) => m.installed === false) ?? [];
  const installMissing = async () => { for (const m of missing) await pull(m.name); };
  const verify = async () => {
    setVerErr(null);
    try { setVer((await api<{ results: Ver[] }>("/models/verify", { method: "POST" })).results); } catch (e) { setVerErr((e as Error).message); }
  };
  const any = Object.values(prog).some((p) => p.busy);

  return (
    <>
      <PageTitle title="Model Manager" sub="Models are downloaded once from the official Ollama registry and stored locally. Documents are never sent anywhere."
        action={<div className="flex flex-wrap gap-2">
          <button className="btn-ghost" onClick={() => void reload()}><RefreshCw size={16} />Check status</button>
          <button className="btn-ghost" onClick={() => void verify()} disabled={!data?.ollama.running}><ShieldCheck size={16} />Verify models</button>
          <button className="btn-primary" onClick={() => void installMissing()} disabled={!missing.length || any}><Download size={16} />Install missing ({missing.length})</button></div>} />
      {error && <ErrorBox msg={error} />}
      {data && !data.ollama.running && <ErrorBox msg={data.help ?? "Ollama is not running."} />}
      {verErr && <ErrorBox msg={verErr} />}
      {data && (
        <div className="card mb-4 text-sm">
          <div className="font-medium">Model storage</div>
          {data.storage.determined
            ? <div className="mt-1 text-slate-600 dark:text-slate-300"><code>{data.storage.path}</code> · {data.storage.free_gb} GB free
                <span className="text-xs text-slate-500"> (source: {data.storage.source})</span></div>
            : <div className="mt-1 text-amber-700 dark:text-amber-300">Location not determined, so free space cannot be checked before downloads. {data.storage.note}</div>}
          {data.storage.determined && data.storage.note && <div className="mt-1 text-xs text-slate-500">{data.storage.note}</div>}
        </div>)}
      <div className="grid gap-4">
        {data?.models.map((m) => {
          const p = prog[m.name]; const pct = p?.ev?.total && p.ev.completed != null ? Math.round((p.ev.completed / p.ev.total) * 100) : null;
          const v = ver?.find((x) => x.name === m.name);
          return (
            <div key={m.name} className="card">
              <div className="flex flex-wrap items-center gap-3">
                <div className="min-w-0 flex-1"><div className="font-medium">{m.name}</div><div className="text-xs text-slate-500">{m.purpose}</div></div>
                {m.installed === null ? <Badge tone="slate">Unknown — Ollama offline</Badge> : m.installed ? <Badge tone="green">Installed</Badge> : <Badge tone="amber">Not installed</Badge>}
                {m.installed === false && !p?.busy && !p?.error && <button className="btn-primary" onClick={() => void pull(m.name)}><Download size={16} />Download</button>}
                {p?.error && !p.busy && <button className="btn-ghost" onClick={() => void pull(m.name)}><RotateCcw size={16} />Retry download</button>}
              </div>
              {m.installed && <div className="mt-2 text-xs text-slate-500">Size on disk: {fmtBytes(m.size_bytes)} · stored in Ollama's local model directory</div>}
              {p?.busy && <div className="mt-3"><div className="text-xs text-slate-500">{p.ev?.status ?? "Starting…"}{p.ev?.total ? ` · ${fmtBytes(p.ev.completed)} / ${fmtBytes(p.ev.total)}` : ""}</div>
                {pct !== null && <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"><div className="h-full bg-indigo-500 transition-all" style={{ width: `${pct}%` }} /></div>}</div>}
              {p?.error && <div className="mt-3"><ErrorBox msg={p.error} /></div>}
              {v && <div className="mt-3 text-xs">{v.verified ? <Badge tone="green">Verified</Badge> : <Badge tone="red">Not verified</Badge>} <span className="ml-1 text-slate-500">{v.detail}</span></div>}
            </div>);
        })}
      </div>
    </>
  );
}
