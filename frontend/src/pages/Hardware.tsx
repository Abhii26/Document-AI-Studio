import { useApi } from "../hooks/useApi";
import { api, fmtBytes } from "../services/api";
import { Badge, ErrorBox, PageTitle, Stat } from "../components/ui";
import type { Gpu, Hardware } from "../types";

const PROFILES = [["low_resource", "Low Resource", "CPU-first, sequential pages"], ["balanced", "Balanced", "Automatic CPU/GPU, moderate concurrency"],
  ["performance", "Performance", "GPU acceleration when compatible"]] as const;

const gpuMem = (g: Gpu): string => g.memory_mb ? `${g.memory_mb} MB` : (g.memory_note ?? "memory unknown");

export default function HardwarePage() {
  const { data: h, error, reload } = useApi<Hardware>("/hardware", 4000);
  const setProfile = async (p: string) => { await api(`/settings/profile/${p}`, { method: "PUT" }); void reload(); };
  return (
    <>
      <PageTitle title="Hardware & Runtime" sub="Detected live from this machine and the local Ollama runtime." />
      {error && <ErrorBox msg={error} />}
      {h && <>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="CPU" value={<span className="text-base">{h.cpu_name}</span>} hint={`${h.cpu_cores_physical ?? "?"} physical / ${h.cpu_cores_logical ?? "?"} logical cores`} />
          <Stat label="RAM" value={`${h.ram_available_gb} / ${h.ram_total_gb} GB`} hint="available / total" />
          <Stat label="GPU" value={<span className="text-base">{h.gpu ? h.gpu.name : "None detected"}</span>}
            hint={h.gpu ? `${h.gpu.kind} · ${gpuMem(h.gpu)}` : "CPU inference will be used"} />
          <Stat label="Free disk (app data)" value={`${h.disk_free_gb} GB`} hint="Model storage is shown in Model Manager" />
        </div>
        {h.gpus.length > 1 && (
          <div className="card mt-6"><h2 className="mb-2 font-medium">Graphics devices</h2>
            {h.gpus.map((g, i) => (
              <div key={i} className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 py-2 text-sm first:border-0 dark:border-slate-800">
                <span>{g.name}</span>
                <span className="text-xs text-slate-500">{g.kind} ({g.kind_basis}) · {gpuMem(g)}{g.driver ? ` · driver ${g.driver}` : ""}</span></div>))}</div>)}
        <div className="card mt-6"><h2 className="mb-3 font-medium">Ollama runtime</h2>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between"><span>Connection</span>{h.ollama.running ? <Badge tone="green">Running v{h.ollama.version}</Badge> : <Badge tone="red">Not reachable</Badge>}</div>
            <div className="flex justify-between"><span>Loaded model</span><span>{h.loaded_models.length ? h.loaded_models.map((m) => `${m.name} (${fmtBytes(m.size)})`).join(", ") : "None loaded"}</span></div>
            <div className="flex justify-between"><span>Inference device</span>
              <span>{h.loaded_models.length ? h.loaded_models.map((m) => `${m.name}: ${m.device}`).join(", ") : "Unknown until a model is loaded"}</span></div>
            <div className="flex items-center justify-between gap-3"><span>GPU acceleration</span>
              <span className="flex items-center gap-2 text-right">{h.gpu_acceleration.verified ? <Badge tone="green">Verified</Badge> : <Badge tone="slate">Not verified</Badge>}
                <span className="text-xs text-slate-500">{h.gpu_acceleration.evidence}</span></span></div></div>
          {!h.ollama.running && <p className="mt-3 text-xs text-slate-500">Start Ollama with <code>ollama serve</code>.</p>}</div>
        <div className="card mt-6"><h2 className="mb-1 font-medium">Processing profile</h2>
          <p className="mb-3 text-xs text-slate-500">Recommended for this hardware: <b>{h.recommended_profile}</b>. The profile applies to new OCR jobs (render DPI, image size, context length, model unloading).</p>
          <div className="grid gap-3 sm:grid-cols-3">
            {PROFILES.map(([id, label, desc]) => (
              <button key={id} onClick={() => void setProfile(id)}
                className={`rounded-xl border p-3 text-left text-sm transition ${h.selected_profile === id ? "border-indigo-500 bg-indigo-50 dark:bg-indigo-950" : "border-slate-200 hover:border-indigo-300 dark:border-slate-700"}`}>
                <div className="font-medium">{label}</div><div className="text-xs text-slate-500">{desc}</div></button>))}</div></div>
      </>}
    </>
  );
}
