// Talks to the local ScriptToPod service when the app runs from it (http://127.0.0.1:8790).
// Opened as a plain file, the app still works for writing; recordings need the service.

export interface Health {
  ok: boolean;
  whisper: boolean;
  ffmpeg: boolean;
  roots: string[];
  home?: string; // the ScriptToPod folder
}

export let health: Health | null = null;

export async function detect(): Promise<Health | null> {
  if (location.protocol !== "http:") return null;
  try {
    const r = await fetch("/api/health");
    health = r.ok ? await r.json() : null;
  } catch {
    health = null;
  }
  return health;
}

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch(url, init);
  const v = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(v.error || `Request failed (${r.status})`);
  return v as T;
}

const q = (path: string) => encodeURIComponent(path);

export interface Listing {
  path: string | null;
  parent: string | null;
  dirs: { name: string; path: string }[];
  files: { name: string; path: string; size: number; modified: number; duration: number | null; transcript: boolean }[];
}
export type Word = [text: string, start: number, end: number, speaker: string | null];
export interface Marker {
  id: string;
  t: number;
  note: string;
}
export interface Recording {
  path: string;
  name: string;
  size: number;
  duration: number | null;
  transcript: { language: string | null; words: Word[]; file: string } | null;
  markers: Marker[];
  job: { id: string; started: number } | null;
}

export interface QueueStatus {
  total: number;
  done: number;
  queued: number;
  queuedPaths: string[];
  errors: Record<string, string>;
  current: { path: string; name: string; started: number } | null;
  busyElsewhere: boolean;
}

export const api = {
  list: (path?: string) => call<Listing>(`/api/list${path ? `?path=${q(path)}` : ""}`),
  recording: (path: string) => call<Recording>(`/api/recording?path=${q(path)}`),
  peaks: (path: string) => call<{ peaks: number[]; duration: number }>(`/api/peaks?path=${q(path)}`),
  audioUrl: (path: string) => `/api/audio?path=${q(path)}`,
  saveMarkers: (path: string, markers: Marker[]) =>
    call(`/api/markers`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path, markers }) }),
  transcribe: (path: string) =>
    call<{ job: string }>(`/api/transcribe`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path }) }),
  job: (id: string) => call<{ state: string; error?: string; started?: number; step?: string; result?: unknown }>(`/api/jobs/${id}`),
  exportRoughCut: (title: string, items: unknown[]) =>
    call<{ job: string }>(`/api/export`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ title, items }) }),
  reveal: (path: string) =>
    call(`/api/reveal`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path }) }),
  search: (folder: string, q: string) =>
    call<{ hits: { path: string; name: string; t: number; text: string }[]; scanned: number; more?: boolean }>(`/api/search?path=${encodeURIComponent(folder)}&q=${encodeURIComponent(q)}`),
  queue: (folder: string) => call<QueueStatus>(`/api/queue?path=${encodeURIComponent(folder)}`),
  queueAdd: (folder: string, action: "add" | "cancel" = "add") =>
    call<QueueStatus & { added?: number }>(`/api/queue`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path: folder, action }) }),
  transcripts: (folder: string) =>
    call<{ items: { path: string; name: string; folder: string; modified: number }[] }>(`/api/transcripts?path=${encodeURIComponent(folder)}`),
  pickFolder: () => call<{ path: string | null }>(`/api/pick-folder`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }),
  loadState: () => call<unknown>(`/api/state`),
  saveState: (state: unknown) =>
    call(`/api/state`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(state) }),
};

/** HH:MM:SS without milliseconds. */
export function hms(t: number) {
  t = Math.max(0, Math.floor(t || 0));
  const h = Math.floor(t / 3600),
    m = Math.floor((t % 3600) / 60),
    s = t % 60;
  return [h, m, s].map((n) => String(n).padStart(2, "0")).join(":");
}
