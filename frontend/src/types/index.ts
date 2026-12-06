export interface Gpu {
  name: string; vendor: string; kind: "discrete" | "integrated" | "unknown"; kind_basis: string;
  memory_mb: number | null; memory_note?: string; driver: string | null; source: string;
}
export interface Hardware {
  cpu_name: string; cpu_cores_physical: number | null; cpu_cores_logical: number | null;
  ram_total_gb: number; ram_available_gb: number; disk_free_gb: number;
  gpu: Gpu | null; gpus: Gpu[];
  gpu_acceleration: { verified: boolean; evidence: string };
  recommended_profile: string; selected_profile: string;
  ollama: { running: boolean; version?: string; error?: string };
  loaded_models: { name: string; size: number; size_vram: number; device: "CPU" | "GPU" }[];
}
export interface ModelInfo { role: string; name: string; purpose: string; installed: boolean | null; size_bytes: number | null }
export interface Storage { path: string | null; free_gb: number | null; source: string | null; determined: boolean; note: string | null }
export interface ModelsResp { ollama: Hardware["ollama"]; models: ModelInfo[]; help?: string; storage: Storage }
export interface Doc { id: string; name: string; format: string; size_bytes: number; page_count: number | null; uploaded_at: string }
export interface JobRec { id: string; document_id: string; document_name: string | null; status: string; mode: string;
  model: string | null; error: string | null; created_at: string; duration_s: number | null; pages_processed: number;
  page_count: number | null; pipeline: string | null; has_result: boolean; warnings: string[] }
export interface Engine { ollama: { running: boolean; version?: string }; ready: boolean; missing: string[]; message: string | null }
export interface PageOut { page_no: number; method: string; parser: string | null; model: string | null; status: string; chars: number;
  duration_s: number | null; text: string; error: string | null; details: { warnings?: string[]; escalated_from?: string } }
export interface ResultResp { job_id: string; pipeline: string; page_count: number | null; status: string; models_used: string[]; pages: PageOut[] }
export type OcrMode = "automatic" | "handwriting" | "document_ocr";
export interface Stats { documents: number; jobs_total: number; jobs_completed: number; pages_processed: number;
  avg_duration_s: number | null; ocr_engine: string }
export interface Settings { profile: string; recommended_profile: string; max_upload_mb: number; ollama_url: string;
  data_dir: string; allowed_extensions: string[] }
export type Page = "dashboard" | "upload" | "documents" | "history" | "hardware" | "models" | "settings";
