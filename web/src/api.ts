export class ApiError extends Error {
  key: string;
  status: number;
  data: Record<string, unknown>;
  constructor(key: string, status: number, data: Record<string, unknown> = {}) {
    super(key);
    this.key = key;
    this.status = status;
    this.data = data;
  }
}

async function request<T>(method: string, url: string, body?: unknown, raw?: BodyInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : {},
      body: raw ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new ApiError("network.offline", 0);
  }
  const type = response.headers.get("content-type") || "";
  const data = type.includes("json") ? await response.json() : {};
  if (!response.ok) throw new ApiError(typeof data.error === "string" ? data.error : `http.${response.status}`, response.status, data);
  return data as T;
}

export const api = {
  get: <T>(url: string) => request<T>("GET", url),
  post: <T>(url: string, body: unknown = {}) => request<T>("POST", url, body),
  patch: <T>(url: string, body: unknown) => request<T>("PATCH", url, body),
  put: <T>(url: string, body: unknown) => request<T>("PUT", url, body),
  del: <T>(url: string) => request<T>("DELETE", url),
  raw: <T>(url: string, data: BodyInit) => request<T>("POST", url, undefined, data),
  async blob(url: string, body: unknown): Promise<Blob> {
    const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new ApiError(data.error || `http.${response.status}`, response.status, data);
    }
    return response.blob();
  },
  /** POST and read newline-delimited JSON events as they stream in. */
  async stream(url: string, body: unknown, onEvent: (event: StreamEvent) => void, signal?: AbortSignal) {
    const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
    if (!response.ok || !response.body) {
      const data = await response.json().catch(() => ({}));
      throw new ApiError(data.error || `http.${response.status}`, response.status, data);
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index: number;
      while ((index = buffer.indexOf("\n")) >= 0) {
        const line = buffer.slice(0, index).trim();
        buffer = buffer.slice(index + 1);
        if (line) onEvent(JSON.parse(line));
      }
    }
  },
};

export interface StreamEvent {
  type: "status" | "delta" | "model_delta" | "translated_in" | "final" | "done" | "error" | "agent_step" | "agent_result" | "agent_progress";
  progress?: { job: string; stage: string; percent: number; detail?: string };
  step?: AgentStep;
  result?: { tool: string; preview: string };
  text?: string;
  key?: string;
  detail?: string;
  message?: Message;
  title?: string;
  stats?: { tps?: number; ttft?: number; model?: string };
}

export type EngineCap = "chat" | "image" | "tts" | "stt" | "video_script" | "video_voice" | "video_image";
export interface EngineConfig { mode: "local" | "api" | "inherit"; provider: string; model: string; url: string; voice: string }

export interface Prefs {
  ui_language: string;
  theme: string;
  onboarded: boolean;
  llm_model: string;
  llm_profile: "smart" | "context" | "speed";
  llm_context_override: number;
  llm_context_extend: boolean;
  engines: Record<EngineCap, EngineConfig>;
  translate_chat: boolean;
  translate_image: boolean;
  user_language: string;
  model_language: string;
  image_pack: string;
  tts_voice: string;
  stt_model: string;
  video_defaults: Record<string, unknown>;
  vault_auto_lock_minutes: number;
}

export interface Plan {
  ctx: number;
  cache_type: string;
  flash_attn: boolean;
  gpu_layers: number;
  device: "gpu" | "partial" | "cpu" | "moe_offload";
  weights_gb: number;
  kv_gb: number;
  total_gb: number;
  budget_gb: number;
  fits: boolean;
  note: string;
}

export interface LlmState {
  installed: boolean;
  build: string;
  running: boolean;
  loading: boolean;
  model: string;
  plan: Plan | null;
  error: string;
}

export interface VaultState { enabled: boolean; unlocked: boolean; auto_lock_minutes: number }

export interface Status {
  version: string;
  prefs: Prefs;
  vault: VaultState;
  llm: LlmState;
  image: { installed: boolean; running: boolean };
  voice: { voices: string[]; stt: string[] };
  models: number;
  root: string;
}

export interface Job {
  id: string;
  kind: string;
  label: string;
  status: "queued" | "running" | "verifying" | "paused" | "error" | "cancelled" | "done";
  percent: number;
  received: number;
  total: number;
  speed: number;
  eta: number;
  error: string;
}

export interface AgentForm { intro: string; questions: { id: string; question: string; options: string[] }[] }

export interface AgentStep { tool: string; detail: string; ok?: boolean; action?: string }

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  model_content?: string;
  images?: string[];
  attachments?: { name: string; chars: number }[];
  created: number;
  model?: string;
  tps?: number;
  seconds?: number;
  steps?: AgentStep[];
  form?: AgentForm;
}

export interface Chat {
  id: string;
  title: string;
  persona: string;
  messages: Message[];
  pinned?: boolean;
  options?: { system?: string; temperature?: number };
  locked?: boolean;
  updated?: number;
}

export interface LocalModel {
  id: string;
  file: string;
  name: string;
  size_gb: number;
  quant: string;
  architecture: string;
  context_length: number;
  size_label: string;
  vision: boolean;
}

export interface GalleryItem {
  id: string;
  kind: "image" | "video" | "audio" | "document" | "transcript";
  created: number;
  title?: string;
  files?: string[];
  favorite?: boolean;
  prompt?: string;
  final_prompt?: string;
  params?: Record<string, number>;
  text?: string;
  locked?: boolean;
  pack?: string;
  credits?: string[];
  duration?: number;
}

export const fmtBytes = (n: number) => {
  if (!n) return "0 B";
  const u = ["B", "KB", "MB", "GB", "TB"];
  const i = Math.min(Math.floor(Math.log(n) / Math.log(1024)), u.length - 1);
  return `${(n / 1024 ** i).toFixed(i >= 2 ? 1 : 0)} ${u[i]}`;
};
export const fmtEta = (s: number) => (!s ? "" : s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`);
export const fmtCtx = (n: number) => (n >= 1024 ? `${Math.round(n / 1024)}K` : String(n));
export const fileToDataUrl = (file: File) =>
  new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
