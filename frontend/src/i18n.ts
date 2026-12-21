import { useSyncExternalStore } from 'react'
import { EN } from './i18n.en'

// ---------------------------------------------------------------------------
// Interface language and theme: per-computer preferences kept in localStorage.
// The source strings are Italian; `t()` looks up the English one when needed.
// ---------------------------------------------------------------------------

export type UiLang = 'it' | 'en'
export type Theme = 'system' | 'light' | 'dark'

const listeners = new Set<() => void>()
const emit = () => listeners.forEach((l) => l())
const subscribe = (l: () => void) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

function initialLang(): UiLang {
  const saved = localStorage.getItem('ne.lang')
  if (saved === 'it' || saved === 'en') return saved
  return navigator.language.toLowerCase().startsWith('it') ? 'it' : 'en'
}

let lang: UiLang = initialLang()
let theme: Theme = (['system', 'light', 'dark'] as const).find((x) => x === localStorage.getItem('ne.theme')) ?? 'system'

export function applyPrefs() {
  const root = document.documentElement
  if (theme === 'system') root.removeAttribute('data-theme')
  else root.setAttribute('data-theme', theme)
  root.lang = lang
}

export function setUiLang(next: UiLang) {
  lang = next
  localStorage.setItem('ne.lang', next)
  applyPrefs()
  emit()
}

export function setTheme(next: Theme) {
  theme = next
  localStorage.setItem('ne.theme', next)
  applyPrefs()
  emit()
}

export const getUiLang = () => lang
export const useUiLang = () => useSyncExternalStore(subscribe, () => lang)
export const useTheme = () => useSyncExternalStore(subscribe, () => theme)

/** The dark/light look actually on screen (resolves 'system'). */
export function isDark(): boolean {
  if (theme !== 'system') return theme === 'dark'
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

/**
 * Translate an Italian interface string. `{name}` placeholders are filled from `vars`.
 * Strings without an English entry are shown as they are.
 */
export function t(it: string, vars?: Record<string, string | number>): string {
  let s = lang === 'en' ? (EN[it] ?? it) : it
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v))
  return s
}

/** Italian/English plural: plural(3, 'pagina', 'pagine') -> "pagine", translated. */
export const plural = (n: number, one: string, many: string) => t(n === 1 ? one : many)

// Progress messages come from the server in Italian: translate the known shapes.
const SERVER: [RegExp, string][] = [
  [/^Scrivo la spiegazione · pagina (\d+) \((\d+) di (\d+)\)$/, 'Writing the explanation · page $1 ($2 of $3)'],
  [/^Riscrivo la pagina (\d+)$/, 'Rewriting page $1'],
  [/^Registro la pagina (\d+)$/, 'Recording page $1'],
]

export function tServer(text: string): string {
  if (lang === 'it' || !text) return text
  if (EN[text]) return EN[text]
  for (const [re, en] of SERVER) if (re.test(text)) return text.replace(re, en)
  return text
}
