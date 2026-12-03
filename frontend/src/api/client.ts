export interface JobResult {
  job_id: string;
  tool: string;
  filename: string;
  download_url: string;
  mime_type: string;
  input_bytes: number;
  output_bytes: number;
  page_count: number | null;
  summary: string;
  details: Record<string, unknown>;
}

export interface PageMeta {
  page: number;
  width: number;
  height: number;
  rotation: number;
  thumbnail: string | null;
}

export interface FormFieldInfo {
  page: number;
  name: string;
  label: string;
  type: string;
  value: unknown;
  options: string[];
  rect_norm: { x: number; y: number; width: number; height: number };
}

export interface InspectResult {
  filename: string;
  file_size: number;
  is_encrypted: boolean;
  locked: boolean;
  page_count: number;
  has_text: boolean;
  pages: PageMeta[];
  form_fields: FormFieldInfo[];
}

export interface AppSettings {
  ai_provider: string;
  ai_model: string;
  ai_api_key: string;
  has_api_key: boolean;
  ai_base_url: string;
  default_compression: string;
  default_ocr_lang: string;
  retain_history: boolean;
  auto_cleanup_hours: number;
}

export interface Capabilities {
  pymupdf: boolean;
  pikepdf: boolean;
  rapidocr: boolean;
  pdf2docx: boolean;
  pdfplumber: boolean;
  pyhanko: boolean;
  browser_html_pdf: boolean;
  libreoffice: boolean;
  ghostscript: boolean;
  ms_office: { word: boolean; excel: boolean; powerpoint: boolean };
}

export interface HistoryEntry {
  job_id: string;
  tool: string;
  filename: string;
  download_url: string;
  input_bytes: number;
  output_bytes: number;
  summary: string;
  created_at: string;
  available: boolean;
}

export interface WorkflowStep {
  tool: string;
  params: Record<string, unknown>;
}

export interface WorkflowPreset {
  id: string;
  name: string;
  description: string;
  builtin?: boolean;
  steps: WorkflowStep[];
}

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

async function parseResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") msg = data.detail;
    } catch {
      // ignore parse failure
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export async function inspectPdf(
  file: File,
  password = "",
  includeThumbnails = true
): Promise<InspectResult> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("password", password);
  fd.append("include_thumbnails", String(includeThumbnails));
  const res = await fetch(apiUrl("/api/inspect"), { method: "POST", body: fd });
  return parseResponse<InspectResult>(res);
}

export async function renderPdfPageUrl(
  file: File,
  page: number,
  dpi = 144,
  password = ""
): Promise<string> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("page", String(page));
  fd.append("dpi", String(dpi));
  fd.append("password", password);
  const res = await fetch(apiUrl("/api/render-page"), { method: "POST", body: fd });
  if (!res.ok) {
    let msg = "Could not render page preview.";
    try {
      const data = await res.json();
      if (data?.detail) msg = data.detail;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export async function runToolEndpoint(
  endpoint: string,
  formData: FormData
): Promise<JobResult> {
  const res = await fetch(apiUrl(`/api/tools/${endpoint}`), {
    method: "POST",
    body: formData,
  });
  return parseResponse<JobResult>(res);
}

export async function fetchFileFromJob(url: string, filename: string): Promise<File> {
  const res = await fetch(apiUrl(url));
  if (!res.ok) throw new Error("Failed to load output file for chaining.");
  const blob = await res.blob();
  return new File([blob], filename, { type: blob.type || "application/pdf" });
}

export async function getSettings(): Promise<AppSettings> {
  const res = await fetch(apiUrl("/api/settings"));
  return parseResponse<AppSettings>(res);
}

export async function saveSettings(
  payload: Partial<AppSettings>
): Promise<AppSettings> {
  const res = await fetch(apiUrl("/api/settings"), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseResponse<AppSettings>(res);
}

export async function getCapabilities(): Promise<Capabilities> {
  const res = await fetch(apiUrl("/api/capabilities"));
  return parseResponse<Capabilities>(res);
}

export async function getHistory(): Promise<HistoryEntry[]> {
  const res = await fetch(apiUrl("/api/history"));
  return parseResponse<HistoryEntry[]>(res);
}

export async function clearHistory(): Promise<void> {
  const res = await fetch(apiUrl("/api/history"), { method: "DELETE" });
  await parseResponse(res);
}

export async function getWorkflows(): Promise<WorkflowPreset[]> {
  const res = await fetch(apiUrl("/api/workflows"));
  return parseResponse<WorkflowPreset[]>(res);
}

export async function saveWorkflowPreset(
  preset: WorkflowPreset
): Promise<WorkflowPreset[]> {
  const res = await fetch(apiUrl("/api/workflows"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(preset),
  });
  return parseResponse<WorkflowPreset[]>(res);
}

export async function deleteWorkflowPreset(id: string): Promise<WorkflowPreset[]> {
  const res = await fetch(apiUrl(`/api/workflows/${encodeURIComponent(id)}`), {
    method: "DELETE",
  });
  return parseResponse<WorkflowPreset[]>(res);
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return `${val < 10 && idx > 0 ? val.toFixed(1) : Math.round(val)} ${units[idx]}`;
}
