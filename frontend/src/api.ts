import { tServer } from './i18n'
// Typed client for the local Note Explainer API.

export type Status = 'draft' | 'queued' | 'reading' | 'writing' | 'speaking' | 'ready' | 'partial' | 'error' | 'cancelled'
export type Style = 'amico' | 'fedele' | 'ripasso'
export type Lang = 'auto' | 'it' | 'en'

export interface Sentence {
  text: string
  start: number
  end: number
  p?: boolean
}

export interface Page {
  index: number
  text: string
  visual: boolean
  script: string
  sentences: Sentence[]
  audio: string | null
  duration: number
  status: 'pending' | 'written' | 'voiced' | 'error'
  version?: number
  skip?: boolean // not narrated: cover, table of contents, or excluded by the user
  skip_reason?: string
}

export interface Options {
  style: Style
  voice: string
  language: Lang
  llm_model: string
  use_vision: boolean
  verify_audio: boolean
  follow_along?: boolean
  instructions?: string
}

export interface Outline {
  title: string
  subject: string
  overview: string
  topics: string[]
}

export interface Project {
  id: string
  title: string
  filename: string
  created: string
  updated: string
  page_count: number
  language: 'it' | 'en' | null
  options: Options
  status: Status
  error: string | null
  outline: Outline | null
  duration: number
  last_position: { page: number; time: number }
  paused?: 'closed' | null
  pages: Page[]
}

export interface Summary {
  id: string
  title: string
  filename: string
  created: string
  updated: string
  page_count: number
  language: 'it' | 'en' | null
  status: Status
  error: string | null
  duration: number
  subject: string
  voiced_pages: number
  included_pages?: number
  written_pages?: number
  outlined?: boolean
  options: Options
  last_position: { page: number; time: number }
  paused?: 'closed' | null
}

export interface ActiveJob {
  pid: string
  kind: string
  stage: '' | 'reading' | 'writing' | 'speaking'
  detail: string
  progress: number
  live: string
  page: number | null
  stopping?: boolean
}

export interface WorkerState {
  active: ActiveJob | null
  queued: string[]
}

export interface SetupTask {
  status: 'running' | 'done' | 'error'
  progress: number
  detail: string
}

export interface SetupStatus {
  ollama: { running: boolean; version: string | null }
  llm: { model: string; installed: boolean; available: string[] }
  tts: { model: string; installed: boolean }
  asr: { model: string; installed: boolean }
  gpu: { cuda: boolean; name: string; vram_gb: number }
  tasks: Partial<Record<'llm' | 'tts' | 'asr', SetupTask>>
}

export interface AppStatus {
  version: string
  setup: SetupStatus
  worker: WorkerState
  data_dir: string
  desktop?: boolean // true in the app window: exports open a native Save dialog
}

export interface Voice {
  id: string
  name: string
  lang: 'it' | 'en'
  gender: 'f' | 'm' | 'n' | ''
  description: string
  builtin: boolean
}

export interface Settings {
  llm_model: string
  ollama_url: string
  voice: string
  style: Style
  follow_along: boolean
  language: Lang
  use_vision: boolean
  verify_audio: boolean
  think: boolean
}

export interface ModelInfo {
  name: string
  size_gb: number
  vision: boolean
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init)
  if (!res.ok) {
    let message = `Errore ${res.status}`
    try {
      const body = await res.json()
      if (body?.detail) message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      /* not json */
    }
    throw new Error(tServer(message))
  }
  return res.json() as Promise<T>
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
})

export const api = {
  status: () => call<AppStatus>('/api/status'),
  worker: () => call<WorkerState>('/api/worker'),
  settings: () => call<Settings>('/api/settings'),
  saveSettings: (patch: Partial<Settings>) => call<Settings>('/api/settings', json('PUT', patch)),
  models: () => call<ModelInfo[]>('/api/models'),
  startSetup: (kind: 'llm' | 'tts' | 'asr') => call<unknown>(`/api/setup/${kind}`, { method: 'POST' }),
  voices: () => call<Voice[]>('/api/voices'),
  projects: () => call<Summary[]>('/api/projects'),
  project: (id: string) => call<Project>(`/api/projects/${id}`),
  create: (
    file: File,
    opts: { style: Style; voice: string; language: Lang; followAlong: boolean; instructions: string },
  ) => {
    const form = new FormData()
    form.append('file', file)
    form.append('style', opts.style)
    form.append('voice', opts.voice)
    form.append('language', opts.language)
    form.append('follow_along', opts.followAlong ? '1' : '0')
    form.append('instructions', opts.instructions)
    return call<Summary>('/api/projects', { method: 'POST', body: form })
  },
  start: (
    id: string,
    body: { style: Style; voice: string; follow_along: boolean; instructions: string; skip: number[] },
  ) => call<Summary>(`/api/projects/${id}/start`, json('POST', body)),
  includePage: (id: string, page: number) => call<Summary>(`/api/projects/${id}/pages/${page}/include`, { method: 'POST' }),
  excludePage: (id: string, page: number) => call<Summary>(`/api/projects/${id}/pages/${page}/exclude`, { method: 'POST' }),
  rename: (id: string, title: string) => call<Summary>(`/api/projects/${id}`, json('PATCH', { title })),
  savePosition: (id: string, page: number, time: number) =>
    call<Summary>(`/api/projects/${id}`, json('PATCH', { last_position: { page, time } })),
  remove: (id: string) => call<unknown>(`/api/projects/${id}`, { method: 'DELETE' }),
  cancel: (id: string) => call<unknown>(`/api/projects/${id}/cancel`, { method: 'POST' }),
  resume: (id: string) => call<unknown>(`/api/projects/${id}/resume`, { method: 'POST' }),
  importBundle: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return call<Summary>('/api/import', { method: 'POST', body: form })
  },
  rewriteAll: (id: string, body: { style: Style; follow_along: boolean; instructions: string }) =>
    call<unknown>(`/api/projects/${id}/rewrite`, json('POST', body)),
  rewritePage: (id: string, page: number) => call<unknown>(`/api/projects/${id}/pages/${page}/rewrite`, { method: 'POST' }),
  saveScript: (id: string, page: number, script: string) =>
    call<unknown>(`/api/projects/${id}/pages/${page}/script`, json('PUT', { script })),
  revoice: (id: string, voice: string) => call<unknown>(`/api/projects/${id}/revoice`, json('POST', { voice })),
}

export const pageImage = (id: string, page: number, width: number) =>
  `/api/projects/${id}/pages/${page}/image?w=${Math.round(width)}`
export const pageAudio = (id: string, page: number, version = 0) => `/api/projects/${id}/audio/${page}?v=${version}`
export const voiceSample = (id: string) => `/api/voices/${id}/sample`

export const ACTIVE: Status[] = ['queued', 'reading', 'writing', 'speaking']
export const isActive = (s: Status) => ACTIVE.includes(s)

let desktop: Promise<boolean> | null = null

/**
 * Export the audio (one MP3) or the whole document (.zip, to import elsewhere).
 * In the app window a "Save as" dialog asks where; in a browser it is a normal download.
 * Returns the saved file name, or null when the user cancelled.
 */
export async function exportFile(id: string, kind: 'mp3' | 'zip'): Promise<string | null> {
  desktop ??= api.status().then((s) => !!s.desktop).catch(() => false)
  if (!(await desktop)) {
    const a = document.createElement('a')
    a.href = `/api/projects/${id}/download/${kind}`
    a.download = ''
    a.click()
    return ''
  }
  const r = await call<{ saved: boolean; name?: string }>(`/api/projects/${id}/save/${kind}`, { method: 'POST' })
  return r.saved ? (r.name ?? '') : null
}
