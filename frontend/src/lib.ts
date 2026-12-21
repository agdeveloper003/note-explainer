import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { getUiLang, t, type UiLang } from './i18n'

// ---------------------------------------------------------------------------
// Formatting
// ---------------------------------------------------------------------------

export function clock(seconds: number): string {
  const s = Number.isFinite(seconds) && seconds > 0 ? Math.floor(seconds) : 0
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const r = s % 60
  const mm = h ? String(m).padStart(2, '0') : String(m)
  return `${h ? `${h}:` : ''}${mm}:${String(r).padStart(2, '0')}`
}

export function minutes(seconds: number): string {
  const m = Math.max(1, Math.round(seconds / 60))
  if (m < 60) return `${m} min`
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`
}

const MONTHS: Record<UiLang, string[]> = {
  it: ['gen', 'feb', 'mar', 'apr', 'mag', 'giu', 'lug', 'ago', 'set', 'ott', 'nov', 'dic'],
  en: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
}

export function relativeDate(iso: string): string {
  const d = new Date(iso)
  const now = new Date()
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const diff = Math.round((day(now) - day(d)) / 86400000)
  if (diff === 0) return t('Oggi')
  if (diff === 1) return t('Ieri')
  if (diff < 7) return t('{n} giorni fa', { n: diff })
  return `${d.getDate()} ${MONTHS[getUiLang()][d.getMonth()]}${d.getFullYear() !== now.getFullYear() ? ` ${d.getFullYear()}` : ''}`
}

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(' ')

// ---------------------------------------------------------------------------
// Toasts
// ---------------------------------------------------------------------------

export interface Toast {
  id: number
  text: string
  tone: 'default' | 'error'
}

let toasts: Toast[] = []
const listeners = new Set<() => void>()
let nextId = 1

export function toast(text: string, tone: Toast['tone'] = 'default') {
  const t = { id: nextId++, text, tone }
  toasts = [...toasts, t]
  listeners.forEach((l) => l())
  window.setTimeout(() => {
    toasts = toasts.filter((x) => x.id !== t.id)
    listeners.forEach((l) => l())
  }, 4200)
}

export function useToasts(): Toast[] {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb)
      return () => listeners.delete(cb)
    },
    () => toasts,
  )
}

// ---------------------------------------------------------------------------
// Hooks
// ---------------------------------------------------------------------------

/** Calls `fn` now and then every `interval` ms (a function of the last value), skipping while hidden. */
export function usePoll<T>(fn: () => Promise<T>, interval: (value: T | undefined) => number, deps: unknown[] = []) {
  const [value, setValue] = useState<T>()
  const [error, setError] = useState<Error | null>(null)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const intervalRef = useRef(interval)
  intervalRef.current = interval
  const timer = useRef<number>(0)
  const latest = useRef<T | undefined>(undefined)

  const refresh = useCallback(async () => {
    window.clearTimeout(timer.current)
    try {
      const v = await fnRef.current()
      latest.current = v
      setValue(v)
      setError(null)
    } catch (e) {
      setError(e as Error)
    }
    timer.current = window.setTimeout(refresh, intervalRef.current(latest.current))
  }, [])

  useEffect(() => {
    latest.current = undefined
    refresh()
    return () => window.clearTimeout(timer.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  return { value, error, refresh }
}

export type Route = { name: 'library' } | { name: 'project'; id: string }

function parseHash(): Route {
  const m = window.location.hash.match(/^#\/p\/([\w-]+)/)
  return m ? { name: 'project', id: m[1] } : { name: 'library' }
}

export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(parseHash)
  useEffect(() => {
    const on = () => setRoute(parseHash())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return route
}

export const go = {
  library: () => {
    window.location.hash = '#/'
  },
  project: (id: string) => {
    window.location.hash = `#/p/${id}`
  },
}

/** Close on Escape. */
export function useEscape(onEscape: () => void) {
  useEffect(() => {
    const on = (e: KeyboardEvent) => e.key === 'Escape' && onEscape()
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [onEscape])
}
