import { useApi } from "../hooks/useApi";
import { Badge, EngineNotice, PageTitle, Stat, ErrorBox, Empty } from "../components/ui";
import { fmtDate } from "../services/api";
import type { Engine, Hardware, JobRec, ModelsResp, Page, Stats } from "../types";

export default function Dashboard({ go }: { go: (p: Page) => void }) {
  const stats = useApi<Stats>("/stats", 5000), hw = useApi<Hardware>("/hardware", 5000);
  const eng = useApi<Engine>("/engine", 5000), models = useApi<ModelsResp>("/models", 5000), jobs = useApi<JobRec[]>("/jobs", 5000);
  const s = stats.data;
  return (
    <>
      <PageTitle title="Dashboard" sub="Everything on this page is read from your local machine." />
      <EngineNotice />
      {(stats.error || hw.error) && <ErrorBox msg={`Backend unreachable: ${stats.error ?? hw.error}. Is it running on 127.0.0.1:8000?`} />}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Documents in library" value={s?.documents ?? "—"} />
        <Stat label="Pages processed" value={s?.pages_processed ?? "—"} hint="Counts completed OCR jobs only" />
        <Stat label="Avg processing time" value={s?.avg_duration_s != null ? `${s.avg_duration_s.toFixed(1)} s` : "—"}
          hint={s?.avg_duration_s == null ? "No completed jobs yet" : undefined} />
        <Stat label="Avg OCR quality" value="—" hint="Not available until Milestone 3 (quality estimation)" />
      </div>
      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <div className="card"><h2 className="mb-3 font-medium">Local engine</h2>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between"><span>Ollama</span>
              {hw.data ? (hw.data.ollama.running ? <Badge tone="green">Running v{hw.data.ollama.version}</Badge> : <Badge tone="red">Not reachable</Badge>) : "…"}</div>
            <div className="flex justify-between"><span>OCR models</span>{eng.data ? (eng.data.ready ? <Badge tone="green">Ready</Badge> : <Badge tone="amber">{eng.data.missing.length ? `Missing: ${eng.data.missing.join(", ")}` : "Ollama offline"}</Badge>) : "…"}</div>
            <div className="flex justify-between"><span>Profile</span><Badge tone="indigo">{hw.data?.selected_profile ?? "…"}</Badge></div>
          </div></div>
        <div className="card"><h2 className="mb-3 font-medium">Local AI models</h2>
          {models.data?.models.map((m) => (
            <div key={m.name} className="flex items-center justify-between py-1 text-sm"><span>{m.name}</span>
              {m.installed === null ? <Badge tone="slate">Unknown (Ollama offline)</Badge>
                : m.installed ? <Badge tone="green">Installed</Badge> : <Badge tone="amber">Not installed</Badge>}</div>))}
          <button className="btn-ghost mt-3" onClick={() => go("models")}>Open Model Manager</button></div>
      </div>
      <div className="card mt-6"><h2 className="mb-3 font-medium">Recent processing jobs</h2>
        {jobs.data && jobs.data.length > 0 ? jobs.data.slice(0, 5).map((j) => (
          <div key={j.id} className="flex justify-between border-t border-slate-100 py-2 text-sm dark:border-slate-800">
            <span>{j.document_name ?? j.document_id}</span><span className="text-slate-500">{j.status} · {fmtDate(j.created_at)}</span></div>))
          : <Empty>No jobs yet. Add a document on the New OCR page.</Empty>}</div>
    </>
  );
}
