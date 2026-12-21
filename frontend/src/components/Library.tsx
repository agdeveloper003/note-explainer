import { AudioLines, Check, Eye, FileUp, Import, Languages, Lock, Moon, MoreHorizontal, Package, Play, Sparkles, Sun, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { type AppStatus, api, exportFile, isActive, type Lang, pageImage, type Settings, type Style, type Summary, type Voice } from '../api'
import { isDark, plural, setTheme, setUiLang, t, useTheme, useUiLang } from '../i18n'
import { cx, go, minutes, relativeDate, toast, usePoll } from '../lib'
import SettingsPanel from './SettingsPanel'
import { Brand, Confirm, Menu } from './ui'

interface Props {
  status: AppStatus
  voices: Voice[]
  settings: Settings | null
  onSettingsChange: (s: Settings) => void
}

export default function Library({ status, voices, settings, onSettingsChange }: Props) {
  const { value: projects, refresh } = usePoll(
    () => api.projects(),
    (v) => (v?.some((p) => isActive(p.status)) ? 1500 : 8000),
  )
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [toDelete, setToDelete] = useState<Summary | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const importInput = useRef<HTMLInputElement>(null)
  const dragDepth = useRef(0)

  const style: Style = settings?.style ?? 'amico'
  const language: Lang = settings?.language ?? 'auto'
  const followAlong = settings?.follow_along ?? false
  const voicesForLang = voices.filter((v) => v.lang === (language === 'en' ? 'en' : 'it'))
  // a voice that no longer exists (e.g. removed in an update) falls back to the first one
  const voice = voicesForLang.some((v) => v.id === settings?.voice) ? settings!.voice : (voicesForLang[0]?.id ?? 'giulia')

  const upload = useCallback(
    async (file: File | undefined) => {
      if (!file) return
      const isZip = file.name.toLowerCase().endsWith('.zip')
      if (!isZip && !file.name.toLowerCase().endsWith('.pdf') && file.type !== 'application/pdf') {
        toast(t('Serve un PDF, oppure un .zip esportato da Note Explainer'), 'error')
        return
      }
      setUploading(true)
      try {
        if (isZip) {
          const imported = await api.importBundle(file)
          toast(t('Documento importato'))
          go.project(imported.id)
          return
        }
        // the document opens as a draft: pages, voice and indications are chosen there, then Avvia
        const p = await api.create(file, { style, voice, language, followAlong, instructions: '' })
        go.project(p.id)
      } catch (e) {
        toast((e as Error).message, 'error')
      } finally {
        setUploading(false)
      }
    },
    [style, voice, language, followAlong],
  )

  // Drop a PDF anywhere on the window
  useEffect(() => {
    const enter = (e: DragEvent) => {
      if (!e.dataTransfer?.types.includes('Files')) return
      dragDepth.current += 1
      setDragging(true)
    }
    const leave = () => {
      dragDepth.current = Math.max(0, dragDepth.current - 1)
      if (dragDepth.current === 0) setDragging(false)
    }
    const over = (e: DragEvent) => e.preventDefault()
    const drop = (e: DragEvent) => {
      e.preventDefault()
      dragDepth.current = 0
      setDragging(false)
      upload(e.dataTransfer?.files?.[0])
    }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragleave', leave)
    window.addEventListener('dragover', over)
    window.addEventListener('drop', drop)
    return () => {
      window.removeEventListener('dragenter', enter)
      window.removeEventListener('dragleave', leave)
      window.removeEventListener('dragover', over)
      window.removeEventListener('drop', drop)
    }
  }, [upload])

  const remove = async (p: Summary) => {
    try {
      await api.remove(p.id)
      refresh()
      toast(t('Appunti eliminati'))
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  const warning = !status.setup.ollama.running ? t('Ollama spento') : !status.setup.gpu.cuda ? t('Modalità CPU') : null

  return (
    <div className="app">
      <header className="topbar">
        <Brand />
        <div className="spacer" />
        {warning && (
          <span className="status-pill warn">
            <span className="dot" />
            {warning}
          </span>
        )}
        <LanguageMenu />
        <ThemeButton />
      </header>

      <main className="library scroll">
        <div className="library-inner">
          <section className="hero">
            <div>
              <h1>
                {t('Ascolta i tuoi')}
                <br />
                <em>{t('appunti')}</em>.
              </h1>
              <p>
                {t(
                  'Trascina un PDF: diventa una spiegazione a voce, raccontata con calma come una puntata di podcast. Da ascoltare ovunque, o seguendo le note.',
                )}
              </p>
              <div className="hero-points">
                <span>
                  <Lock size={14} /> {t('Niente cloud')}
                </span>
                <span>
                  <Eye size={14} /> {t('Legge anche formule e schemi')}
                </span>
                <span>
                  <AudioLines size={14} /> {t('Pronuncia verificata')}
                </span>
              </div>
            </div>

            <div className="composer">
              <button
                type="button"
                className={cx('drop', dragging && 'over')}
                onClick={() => input.current?.click()}
                disabled={uploading}
              >
                <div style={{ display: 'grid', placeItems: 'center', gap: 4 }}>
                  <div className="drop-icon">
                    {uploading ? <span className="spinner" /> : <FileUp size={24} strokeWidth={1.8} />}
                  </div>
                  <strong>{uploading ? t('Carico il file…') : t('Trascina qui i tuoi appunti')}</strong>
                  <small>{t('oppure clicca per scegliere un PDF · prima di partire scegli pagine, voce e indicazioni')}</small>

                </div>
              </button>
              <input
                ref={input}
                type="file"
                accept="application/pdf,.pdf,.zip,application/zip"
                hidden
                onChange={(e) => {
                  upload(e.target.files?.[0])
                  e.target.value = ''
                }}
              />
            </div>
          </section>

          {settings && <SettingsPanel status={status} settings={settings} onChange={onSettingsChange} />}

          <section>
            <div className="section-head">
              <h2>{t('I tuoi appunti')}</h2>
              <div className="section-actions">
                {projects && projects.length > 0 && (
                  <span className="muted" style={{ fontSize: 13 }}>
                    {projects.length} {plural(projects.length, 'documento', 'documenti')}
                  </span>
                )}
                <button className="btn btn-soft btn-sm" onClick={() => importInput.current?.click()} title={t('Importa un documento esportato (.zip)')}>
                  <Import size={15} /> {t('Importa')}
                </button>
                <input
                  ref={importInput}
                  type="file"
                  accept=".zip,application/zip"
                  hidden
                  onChange={(e) => {
                    upload(e.target.files?.[0])
                    e.target.value = ''
                  }}
                />
              </div>
            </div>
            {projects && projects.length === 0 && (
              <div className="empty">
                <Sparkles size={20} style={{ marginBottom: 8 }} />
                <div>{t('Qui troverai i tuoi appunti già trasformati in audio.')}</div>
              </div>
            )}
            <div className="grid">
              {projects?.map((p) => (
                <ProjectCard key={p.id} p={p} active={status.worker.active?.pid === p.id} onDelete={() => setToDelete(p)} />
              ))}
            </div>
          </section>

        </div>
      </main>

      {dragging && (
        <div className="drop-overlay">
          <div>{t('Rilascia per iniziare')}</div>
        </div>
      )}
      {toDelete && (
        <Confirm
          title={t('Eliminare gli appunti?')}
          body={t('“{title}” e il suo audio verranno rimossi da questo computer.', { title: toDelete.title })}
          confirm={t('Elimina')}
          danger
          onConfirm={() => remove(toDelete)}
          onClose={() => setToDelete(null)}
        />
      )}
    </div>
  )
}

const STATUS_LABEL: Record<string, string> = {
  draft: 'Bozza · da avviare',
  queued: 'In coda',
  reading: 'Leggo il PDF',
  writing: 'Scrivo la spiegazione',
  speaking: 'Registro la voce',
  error: 'Errore',
  cancelled: 'Interrotto',
  partial: 'Incompleto',
}

function ProjectCard({ p, onDelete }: { p: Summary; active: boolean; onDelete: () => void }) {
  const working = isActive(p.status)
  const narrated = p.included_pages ?? p.page_count
  const showPhases = working || p.status === 'partial' || p.status === 'cancelled' || p.status === 'error'
  return (
    <div
      className="pcard"
      role="button"
      tabIndex={0}
      onClick={() => go.project(p.id)}
      onKeyDown={(e) => e.key === 'Enter' && go.project(p.id)}
    >
      <div className="pcard-thumb">
        <img src={pageImage(p.id, 0, 480)} alt="" loading="lazy" draggable={false} />
        {p.status === 'ready' && (
          <span className="pcard-play">
            <Play size={17} fill="currentColor" />
          </span>
        )}
      </div>
      <Menu
        className="pcard-menu"
        trigger={<MoreHorizontal size={17} />}
        items={[
          {
            label: t('Esporta (.zip)'),
            icon: <Package size={15} />,
            onSelect: async () => {
              try {
                const name = await exportFile(p.id, 'zip')
                if (name) toast(t('Salvato: {name}', { name }))
              } catch (e) {
                toast((e as Error).message, 'error')
              }
            },
          },
          { label: t('Elimina'), icon: <Trash2 size={15} />, onSelect: onDelete, danger: true, divider: true },
        ]}
      />
      <div className="pcard-body">
        <div className="pcard-title">{p.title}</div>
        <div className="pcard-meta">
          {relativeDate(p.created)} · {p.page_count} {plural(p.page_count, 'pagina', 'pagine')}
          {p.duration > 0 && ` · ${minutes(p.duration)}`}
        </div>
        {showPhases && <Phases p={p} narrated={narrated} />}
        {!working && p.status !== 'ready' && p.status !== 'partial' && (
          <div style={{ marginTop: 6 }}>
            <span className={cx('chip', p.status === 'error' ? 'danger' : p.status === 'draft' ? 'accent' : '')}>{t(STATUS_LABEL[p.status])}</span>
          </div>
        )}
      </div>
    </div>
  )
}

/** Light/dark switch. Until it is first used the app follows the Windows theme. */
function ThemeButton() {
  useTheme() // re-render when the theme changes
  const dark = isDark()
  return (
    <button
      className="icon-btn"
      onClick={() => setTheme(dark ? 'light' : 'dark')}
      aria-label={dark ? t('Tema chiaro') : t('Tema scuro')}
      title={dark ? t('Tema chiaro') : t('Tema scuro')}
    >
      {dark ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  )
}

/** Interface language: a globe-style icon opening a small dropdown. */
function LanguageMenu() {
  const lang = useUiLang()
  const item = (code: 'it' | 'en', name: string) => ({
    label: name,
    icon: code === lang ? <Check size={15} /> : <span style={{ width: 15 }} />,
    onSelect: () => setUiLang(code),
  })
  return (
    <Menu
      trigger={<Languages size={18} />}
      label={t('Lingua dell’app')}
      items={[item('it', 'Italiano'), item('en', 'English')]}
    />
  )
}

/** Reading, script and voice: one progress bar each, with its percentage. */
function Phases({ p, narrated }: { p: Summary; narrated: number }) {
  const written = p.written_pages ?? 0
  const share = (n: number) => (narrated ? Math.min(1, n / narrated) : 0)
  const rows = [
    { key: 'reading', label: t('Lettura'), value: p.outlined || written > 0 ? 1 : 0 },
    { key: 'writing', label: t('Copione'), value: share(written) },
    { key: 'speaking', label: t('Voce'), value: share(p.voiced_pages) },
  ]
  return (
    <div className="pcard-phases">
      {rows.map((row) => {
        const now = row.key === p.status
        const pending = now && row.key === 'reading' // a single model call: no meaningful percentage
        return (
          <div key={row.key} className={cx('phase', now && 'now', row.value >= 1 && 'done')}>
            <span className="phase-label">
              {now && <span className="dot pulse" />}
              {row.label}
            </span>
            <div className={cx('bar', pending && 'indeterminate')}>
              <i style={{ width: `${row.value * 100}%` }} />
            </div>
            <span className="phase-pct">{pending ? '…' : `${Math.round(row.value * 100)}%`}</span>
          </div>
        )
      })}
    </div>
  )
}
