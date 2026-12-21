import {
  ArrowLeft,
  AudioLines,
  Check,
  ChevronFirst,
  ChevronLast,
  FileText,
  Download,
  EyeOff,
  MoreHorizontal,
  Pause,
  Package,
  PenLine,
  Pencil,
  Play,
  RefreshCw,
  RotateCcw,
  RotateCw,
  Trash2,
  Wand2,
  X,
} from 'lucide-react'
import { memo, useEffect, useMemo, useRef, useState, type MouseEvent as ReactMouseEvent } from 'react'
import {
  type ActiveJob,
  api,
  exportFile,
  isActive,
  type Page,
  pageImage,
  type Project,
  type Sentence,
  type Settings,
  type Style,
  type Voice,
  type WorkerState,
} from '../api'
import { plural, t, tServer } from '../i18n'
import { clock, cx, go, toast, usePoll } from '../lib'
import { type Player, usePlayer } from '../usePlayer'
import DraftView from './DraftView'
import { VoicePicker } from './SettingsPanel'
import { Confirm, followHint, InstructionsField, Menu, Modal, Segmented, Skeleton, styleOptions, Toggle, VoiceAvatar } from './ui'

interface Props {
  id: string
  voices: Voice[]
  settings: Settings | null
  onSettingsChange: (s: Settings) => void
}

export default function ProjectView({ id, voices, settings, onSettingsChange }: Props) {
  const { value: project, error, refresh } = usePoll(
    () => api.project(id),
    (p) => (p && isActive(p.status) ? 1200 : 6000),
    [id],
  )
  const { value: worker } = usePoll(
    () => api.worker(),
    (w) => (w?.active?.pid === id ? 600 : 2500),
    [id],
  )
  const player = usePlayer(project)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [voiceModal, setVoiceModal] = useState(false)
  const [rewriteModal, setRewriteModal] = useState(false)

  // Keyboard shortcuts
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement
      if (el.closest('input, textarea, select, [contenteditable]')) return
      if (e.code === 'Space') {
        e.preventDefault()
        player.toggle()
      } else if (e.key === 'ArrowLeft') player.skip(-5)
      else if (e.key === 'ArrowRight') player.skip(5)
      else if (e.key === 'PageDown' || e.key === ']') player.nextPage()
      else if (e.key === 'PageUp' || e.key === '[') player.prevPage()
    }
    window.addEventListener('keydown', on)
    return () => window.removeEventListener('keydown', on)
  }, [player])

  if (error && !project) {
    return (
      <div className="app">
        <div className="splash">
          <div style={{ textAlign: 'center' }}>
            <p className="muted">{t('Non trovo questi appunti.')}</p>
            <button className="btn btn-soft" onClick={go.library}>
              {t('Torna alla libreria')}
            </button>
          </div>
        </div>
      </div>
    )
  }
  if (!project) {
    return (
      <div className="app">
        <div className="splash">
          <span className="spinner" style={{ color: 'var(--accent)' }} />
        </div>
      </div>
    )
  }

  if (project.status === 'draft') {
    return (
      <DraftView project={project} voices={voices} settings={settings} onSettingsChange={onSettingsChange} refresh={refresh} />
    )
  }

  const active = worker?.active?.pid === id ? worker.active : null
  // a voice removed in an update is replaced by the first one of the same language (as the server does)
  const voice =
    voices.find((v) => v.id === project.options.voice) ?? voices.find((v) => v.lang === (project.language ?? 'it'))

  const doExport = async (kind: 'mp3' | 'zip') => {
    try {
      const name = await exportFile(id, kind)
      if (name) toast(t('Salvato: {name}', { name }))
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  return (
    <div className="app project">
      <TopBar
        project={project}
        onRename={async (title) => {
          await api.rename(id, title).catch((e) => toast(e.message, 'error'))
          refresh()
        }}
        onExport={doExport}
        onVoice={() => setVoiceModal(true)}
        onRewrite={() => setRewriteModal(true)}
        onDelete={() => setConfirmDelete(true)}
      />

      <div className="workspace">
        <PageList project={project} player={player} active={active} />
        <ScriptPanel project={project} player={player} active={active} worker={worker} refresh={refresh} />
      </div>

      <PlayerBar project={project} player={player} voice={voice} voices={voices} />

      {confirmDelete && (
        <Confirm
          title={t('Eliminare gli appunti?')}
          body={t('“{title}” e il suo audio verranno rimossi da questo computer.', { title: project.title })}
          confirm={t('Elimina')}
          danger
          onConfirm={async () => {
            await api.remove(id)
            go.library()
          }}
          onClose={() => setConfirmDelete(false)}
        />
      )}
      {rewriteModal && (
        <RewriteModal
          project={project}
          busy={!!active || isActive(project.status)}
          onClose={() => setRewriteModal(false)}
          onConfirm={async (body) => {
            try {
              await api.rewriteAll(id, body)
              setRewriteModal(false)
              toast(t('Riscrivo il copione con le nuove indicazioni'))
              refresh()
            } catch (e) {
              toast((e as Error).message, 'error')
            }
          }}
        />
      )}
      {voiceModal && (
        <VoiceModal
          voices={voices.filter((v) => !project.language || v.lang === project.language)}
          allVoices={voices}
          current={project.options.voice}
          onClose={() => setVoiceModal(false)}
          onPick={async (vid) => {
            setVoiceModal(false)
            await api.revoice(id, vid)
            toast(t('Rigenero l’audio con la nuova voce'))
            refresh()
          }}
        />
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Top bar
// ---------------------------------------------------------------------------

function TopBar({
  project,
  onRename,
  onExport,
  onVoice,
  onRewrite,
  onDelete,
}: {
  project: Project
  onRename: (t: string) => void
  onExport: (kind: 'mp3' | 'zip') => void
  onVoice: () => void
  onRewrite: () => void
  onDelete: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(project.title)
  useEffect(() => setTitle(project.title), [project.title])
  const style = styleOptions().find((s) => s.value === project.options.style)?.label
  const subject = project.outline?.subject
  const commit = () => {
    setEditing(false)
    if (title.trim() && title.trim() !== project.title) onRename(title.trim())
    else setTitle(project.title)
  }
  const hasAudio = project.pages.some((p) => p.audio)

  return (
    <header className="topbar">
      <button className="icon-btn" onClick={go.library} aria-label={t('Indietro')}>
        <ArrowLeft size={19} />
      </button>
      <div className="project-title">
        {editing ? (
          <input
            autoFocus
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            onBlur={commit}
            onKeyDown={(e) => {
              if (e.key === 'Enter') commit()
              if (e.key === 'Escape') {
                setTitle(project.title)
                setEditing(false)
              }
            }}
          />
        ) : (
          <button onClick={() => setEditing(true)} title={t('Rinomina')}>
            {project.title}
          </button>
        )}
        <small>
          {[subject, `${project.page_count} ${plural(project.page_count, 'pagina', 'pagine')}`, style]
            .filter(Boolean)
            .join(' · ')}
        </small>
      </div>
      <div className="spacer" />
      <Menu
        trigger={<Download size={18} />}
        label={t('Esporta')}
        items={[
          ...(hasAudio
            ? [{ label: t('Solo audio (MP3)'), icon: <AudioLines size={15} />, onSelect: () => onExport('mp3') }]
            : []),
          {
            label: t('Documento completo (.zip)'),
            icon: <Package size={15} />,
            onSelect: () => onExport('zip'),
            hint: t('PDF, copione e audio: si riapre con Importa'),
          },
        ]}
      />
      <Menu
        trigger={<MoreHorizontal size={19} />}
        items={[
          { label: t('Riscrivi il copione…'), icon: <PenLine size={15} />, onSelect: onRewrite },
          { label: t('Cambia voce…'), icon: <AudioLines size={15} />, onSelect: onVoice },
          { label: t('Elimina'), icon: <Trash2 size={15} />, onSelect: onDelete, danger: true, divider: true },
        ]}
      />
    </header>
  )
}

type Block = { kind: 'page'; page: Page } | { kind: 'skipped'; pages: Page[] }

/** Narrated pages one by one; consecutive skipped pages folded into one block. */
function blocks(pages: Page[]): Block[] {
  const out: Block[] = []
  for (const page of pages) {
    const last = out[out.length - 1]
    if (!page.skip) out.push({ kind: 'page', page })
    else if (last?.kind === 'skipped') last.pages.push(page)
    else out.push({ kind: 'skipped', pages: [page] })
  }
  return out
}

const pageRange = (pages: Page[]) =>
  pages.length === 1
    ? t('Pagina {n}', { n: pages[0].index + 1 })
    : t('Pagine {a}–{b}', { a: pages[0].index + 1, b: pages[pages.length - 1].index + 1 })

// ---------------------------------------------------------------------------
// Pages (the PDF)
// ---------------------------------------------------------------------------

function PageList({ project, player, active }: { project: Project; player: Player; active: ActiveJob | null }) {
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  const pane = useRef<HTMLDivElement>(null)
  const userScroll = useRef(0)

  useEffect(() => {
    if (Date.now() - userScroll.current < 4000) return
    refs.current[player.page]?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [player.page])

  return (
    <div
      className="pages-pane scroll"
      ref={pane}
      onWheel={() => (userScroll.current = Date.now())}
      onTouchMove={() => (userScroll.current = Date.now())}
    >
      <div className="pages-inner">
        {blocks(project.pages).map((b) =>
          b.kind === 'skipped' ? (
            <div key={`s${b.pages[0].index}`} className="pages-skipped">
              <EyeOff size={14} /> {pageRange(b.pages)} · {t('non raccontate')}
            </div>
          ) : (
          renderThumb(b.page)
          ),
        )}
      </div>
    </div>
  )

  // a render helper, not a component: a component declared here would remount (and reload images) on every render
  function renderThumb(pg: Page) {
    return (
          <button
            key={pg.index}
            ref={(el) => {
              refs.current[pg.index] = el
            }}
            className={cx('page-card', pg.index === player.page && !pg.skip && 'current', pg.skip && 'skipped')}
            onClick={() => !pg.skip && player.seek(pg.index, 0)}
            style={{ scrollMarginTop: 8 }}
          >
            <img src={pageImage(project.id, pg.index, 1200)} alt={t('Pagina {n}', { n: pg.index + 1 })} loading="lazy" draggable={false} />
            <span className="page-badge">
              {pg.index === player.page && player.playing ? (
                <span className="eq">
                  <i />
                  <i />
                  <i />
                </span>
              ) : null}
              {pg.index + 1}
            </span>
            <PageState page={pg} active={active} status={project.status} />
          </button>
    )
  }
}

function PageState({ page, active, status }: { page: Page; active: ActiveJob | null; status: Project['status'] }) {
  if (page.skip) {
    return (
      <span className="page-state">
        <span className="chip">
          <EyeOff size={11} /> {t('Non raccontata')}
        </span>
      </span>
    )
  }
  if (page.audio && !(active?.page === page.index)) return null
  let label: string | null = null
  if (active?.page === page.index) label = active.stage === 'writing' ? t('Scrivo…') : t('Registro…')
  else if (isActive(status)) label = page.script.trim() ? t('In attesa della voce') : t('In coda')
  if (!label) return null
  return (
    <span className="page-state">
      <span className="chip">
        {active?.page === page.index && <span className="spinner" style={{ width: 11, height: 11, borderWidth: 1.5 }} />}
        {label}
      </span>
    </span>
  )
}

// ---------------------------------------------------------------------------
// Script
// ---------------------------------------------------------------------------

function activeSentenceIndex(sentences: Sentence[], t: number): number {
  for (let i = sentences.length - 1; i >= 0; i--) {
    if (t >= sentences[i].start - 0.05) return i
  }
  return -1
}

function ScriptPanel({
  project,
  player,
  active,
  worker,
  refresh,
}: {
  project: Project
  player: Player
  active: ActiveJob | null
  worker: WorkerState | undefined
  refresh: () => void
}) {
  const pane = useRef<HTMLDivElement>(null)
  const userScroll = useRef(0)
  const current = project.pages[player.page]
  const sentenceIdx = current ? activeSentenceIndex(current.sentences, player.time) : -1

  // Keep the spoken sentence in view, unless the user is scrolling around
  useEffect(() => {
    if (Date.now() - userScroll.current < 4000) return
    const el = pane.current?.querySelector('.sentence.active') ?? pane.current?.querySelector('.sp-page.current')
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [sentenceIdx, player.page])

  const queued = worker?.queued.includes(project.id)

  return (
    <div
      className="script-pane scroll"
      ref={pane}
      onWheel={() => (userScroll.current = Date.now())}
      onTouchMove={() => (userScroll.current = Date.now())}
    >
      <div className="script-inner">
        <div className="overview">
          <div className="kicker">{project.outline?.subject || t('Appunti')}</div>
          <h1>{project.title}</h1>
          {project.outline?.overview ? <p>{project.outline.overview}</p> : !project.outline && <Skeleton lines={2} />}
        </div>

        <StatusCard project={project} active={active} queued={!!queued} refresh={refresh} />

        {blocks(project.pages).map((b) =>
          b.kind === 'skipped' ? (
            <SkippedPages
              key={`s${b.pages[0].index}`}
              projectId={project.id}
              pages={b.pages}
              busy={isActive(project.status)}
              refresh={refresh}
            />
          ) : (
          <PageScript
            key={b.page.index}
            projectId={project.id}
            page={b.page}
            topic={project.outline?.topics?.[b.page.index] ?? ''}
            current={b.page.index === player.page}
            activeIdx={b.page.index === player.page ? sentenceIdx : -1}
            live={active?.stage === 'writing' && active.page === b.page.index ? active.live : null}
            busy={isActive(project.status)}
            onSeek={player.seek}
            refresh={refresh}
            canExclude={project.pages.filter((p) => !p.skip).length > 1}
          />
          ),
        )}
      </div>
    </div>
  )
}

function StatusCard({
  project,
  active,
  queued,
  refresh,
}: {
  project: Project
  active: ActiveJob | null
  queued: boolean
  refresh: () => void
}) {
  const status = project.status
  const [stopRequested, setStopRequested] = useState(false)
  const stopping = stopRequested || !!active?.stopping
  if (status === 'error' || status === 'cancelled' || status === 'partial') {
    return (
      <div className={cx('status-card', status === 'error' && 'error')}>
        <p style={status !== 'error' ? { color: 'var(--ink-2)', margin: 0 } : undefined}>
          {status === 'error'
            ? tServer(project.error ?? '')
            : status === 'cancelled'
              ? project.paused === 'closed'
                ? t('L’app è stata chiusa mentre lavoravo. Quello che era pronto è salvato: riprendi da lì.')
                : t('Hai interrotto la generazione. Quello che era pronto è salvato: puoi riprendere da lì.')
              : t('Alcune pagine non hanno ancora l’audio.')}
        </p>
        <div>
          <button
            className="btn btn-primary btn-sm"
            onClick={async () => {
              setStopRequested(false)
              await api.resume(project.id)
              refresh()
            }}
          >
            <RefreshCw size={14} /> {status === 'error' ? t('Riprova') : t('Riprendi')}
          </button>
        </div>
      </div>
    )
  }
  if (!isActive(status) && !active) return null

  const stage = active?.stage || (status === 'queued' ? '' : status)
  const order = ['reading', 'writing', 'speaking']
  const idx = order.indexOf(stage)
  const steps = [
    { key: 'reading', label: t('Lettura'), icon: <FileText size={13} /> },
    { key: 'writing', label: t('Copione'), icon: <PenLine size={13} /> },
    { key: 'speaking', label: t('Voce'), icon: <AudioLines size={13} /> },
  ]
  const detail = stopping ? t('Mi fermo e salvo il lavoro fatto…') : tServer(active?.detail ?? '') || (queued || status === 'queued' ? t('In coda, parte appena finisce il lavoro in corso') : '…')
  const indeterminate = !active || active.stage === 'reading' || (active.stage === 'writing' && active.page === null)
  const percent = indeterminate ? null : Math.round((active?.progress ?? 0) * 100)

  return (
    <div className="status-card">
      <div className="steps">
        {steps.map((s, i) => (
          <div key={s.key} style={{ display: 'contents' }}>
            {i > 0 && <span className="step-line" />}
            <span className={cx('step', i < idx && 'done', i === idx && 'now')}>
              <span className="ico">{i < idx ? <Check size={13} strokeWidth={2.6} /> : s.icon}</span>
              {s.label}
            </span>
          </div>
        ))}
      </div>
      <div className="status-detail">
        <span>{detail}</span>
        {percent !== null && <span className="status-pct">{percent}%</span>}
        <button
          className="btn btn-ghost btn-sm"
          disabled={stopping}
          onClick={async () => {
            setStopRequested(true)
            await api.cancel(project.id)
            refresh()
          }}
        >
          {stopping ? <span className="spinner" style={{ width: 13, height: 13 }} /> : <X size={14} />} {t('Interrompi')}
        </button>
      </div>
      <div className={cx('bar', indeterminate && 'indeterminate')}>
        <i style={{ width: `${(active?.progress ?? 0) * 100}%` }} />
      </div>
    </div>
  )
}

const SKIP_REASON: Record<string, string> = {
  copertina: 'copertina',
  indice: 'indice',
  premessa: 'premessa',
  bibliografia: 'bibliografia',
  'indice analitico': 'indice analitico',
  'pagina vuota': 'pagina vuota',
}

function SkippedPages({
  projectId,
  pages,
  busy,
  refresh,
}: {
  projectId: string
  pages: Page[]
  busy: boolean
  refresh: () => void
}) {
  const [open, setOpen] = useState(false)
  const reasons = [...new Set(pages.map((p) => SKIP_REASON[p.skip_reason ?? ''] ?? 'escluse da te'))]
  const include = async (page: Page) => {
    try {
      await api.includePage(projectId, page.index)
      toast(t('Racconto anche la pagina {n}', { n: page.index + 1 }))
      refresh()
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }
  return (
    <section className="sp-page skipped">
      <div className="sp-head">
        <span className="sp-num">{pageRange(pages)}</span>
        <span className="sp-topic">{t('Non raccontate')} · {reasons.map((x) => t(x)).join(', ')}</span>
        {pages.length === 1 ? (
          <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => include(pages[0])}>
            {t('Racconta anche questa')}
          </button>
        ) : (
          <button className="btn btn-ghost btn-sm" onClick={() => setOpen(!open)}>
            {open ? t('Chiudi') : t('Mostra')}
          </button>
        )}
      </div>
      {open && (
        <div className="skipped-list">
          {pages.map((p) => (
            <div key={p.index} className="skipped-row">
              <span>{t('Pagina {n}', { n: p.index + 1 })}</span>
              <span className="muted">{t(SKIP_REASON[p.skip_reason ?? ''] ?? 'esclusa da te')}</span>
              <button className="link-btn" disabled={busy} onClick={() => include(p)}>
                {t('Racconta anche questa')}
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}

function paragraphs(sentences: Sentence[]): { s: Sentence; i: number }[][] {
  const out: { s: Sentence; i: number }[][] = [[]]
  sentences.forEach((s, i) => {
    out[out.length - 1].push({ s, i })
    if (s.p && i < sentences.length - 1) out.push([])
  })
  return out
}

const PageScript = memo(function PageScript({
  projectId,
  page,
  topic,
  current,
  activeIdx,
  live,
  busy,
  onSeek,
  refresh,
  canExclude,
}: {
  canExclude: boolean
  projectId: string
  page: Page
  topic: string
  current: boolean
  activeIdx: number
  live: string | null
  busy: boolean
  onSeek: Player['seek']
  refresh: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(page.script)
  const paras = useMemo(() => paragraphs(page.sentences), [page.sentences])

  const save = async () => {
    try {
      await api.saveScript(projectId, page.index, draft)
      setEditing(false)
      toast(t('Rigenero la voce di pagina {n}', { n: page.index + 1 }))
      refresh()
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  const rewrite = async () => {
    await api.rewritePage(projectId, page.index)
    toast(t('Riscrivo la pagina {n}', { n: page.index + 1 }))
    refresh()
  }

  let body
  if (editing) {
    body = (
      <div className="editor">
        <textarea value={draft} onChange={(e) => setDraft(e.target.value)} autoFocus />
        <div className="editor-actions">
          <button className="btn btn-ghost btn-sm" onClick={() => setEditing(false)}>
            {t('Annulla')}
          </button>
          <button className="btn btn-primary btn-sm" onClick={save}>
            {t('Salva e rigenera la voce')}
          </button>
        </div>
      </div>
    )
  } else if (live !== null) {
    body = (
      <div className="sp-text pending">
        <p className="live-caret">{live}</p>
      </div>
    )
  } else if (page.sentences.length > 0) {
    body = (
      <div className="sp-text">
        {paras.map((para, k) => (
          <p key={k}>
            {para.map(({ s, i }) => (
              <span
                key={i}
                className={cx('sentence', i === activeIdx && 'active', activeIdx >= 0 && i < activeIdx && 'past')}
                onClick={(e: ReactMouseEvent) => {
                  if (window.getSelection()?.toString()) return
                  e.stopPropagation()
                  onSeek(page.index, s.start + 0.01)
                }}
              >
                {s.text}{' '}
              </span>
            ))}
          </p>
        ))}
      </div>
    )
  } else if (page.script.trim()) {
    body = (
      <>
        <div className="sp-text pending">
          {page.script
            .trim()
            .split(/\n+/)
            .map((p, k) => (
              <p key={k}>{p}</p>
            ))}
        </div>
        {busy && (
          <div className="sp-note">
            <span className="spinner" style={{ width: 12, height: 12, borderWidth: 1.5 }} /> La voce arriva tra poco
          </div>
        )}
      </>
    )
  } else if (page.status === 'voiced' || (!busy && page.script === ' ')) {
    body = <div className="sp-text pending">{t('Pagina vuota, niente da dire.')}</div>
  } else {
    body = <Skeleton lines={5} />
  }

  return (
    <section className={cx('sp-page', current && 'current', editing && 'editing')}>
      <div className="sp-head">
        <span className="sp-num">{t('Pagina {n}', { n: page.index + 1 })}</span>
        <span className="sp-topic">{topic}</span>
        {!busy && page.script.trim() && !editing && (
          <div className="sp-actions">
            <button
              className="icon-btn sm"
              title={t('Modifica il testo')}
              onClick={() => {
                setDraft(page.script)
                setEditing(true)
              }}
            >
              <Pencil size={14} />
            </button>
            <button className="icon-btn sm" title={t('Riscrivi questa pagina')} onClick={rewrite}>
              <Wand2 size={14} />
            </button>
            {canExclude && (
              <button
                className="icon-btn sm"
                title={t('Non raccontare questa pagina')}
                onClick={async () => {
                  try {
                    await api.excludePage(projectId, page.index)
                    toast(t('Pagina {n} esclusa', { n: page.index + 1 }))
                    refresh()
                  } catch (e) {
                    toast((e as Error).message, 'error')
                  }
                }}
              >
                <EyeOff size={14} />
              </button>
            )}
          </div>
        )}
      </div>
      {body}
    </section>
  )
})

// ---------------------------------------------------------------------------
// Player bar
// ---------------------------------------------------------------------------

function PlayerBar({
  project,
  player,
  voice,
  voices,
}: {
  project: Project
  player: Player
  voice: Voice | undefined
  voices: Voice[]
}) {
  const topic = project.outline?.topics?.[player.page]
  return (
    <div className="player">
      <div className="transport">
        <button className="icon-btn" onClick={player.prevPage} aria-label={t('Pagina precedente')} title={t('Pagina precedente')}>
          <ChevronFirst size={19} />
        </button>
        <button className="icon-btn" onClick={() => player.skip(-10)} aria-label={t('Indietro 10 secondi')} title="-10 s">
          <RotateCcw size={18} />
        </button>
        <button
          className="play-btn"
          onClick={player.toggle}
          aria-label={player.playing ? t('Pausa') : t('Riproduci')}
          disabled={!player.hasAudio && !isActive(project.status)}
        >
          {player.waiting ? (
            <span className="spinner" style={{ width: 20, height: 20 }} />
          ) : player.playing ? (
            <Pause size={21} fill="currentColor" />
          ) : (
            <Play size={21} fill="currentColor" style={{ marginLeft: 2 }} />
          )}
        </button>
        <button className="icon-btn" onClick={() => player.skip(10)} aria-label={t('Avanti 10 secondi')} title="+10 s">
          <RotateCw size={18} />
        </button>
        <button className="icon-btn" onClick={player.nextPage} aria-label={t('Pagina successiva')} title={t('Pagina successiva')}>
          <ChevronLast size={19} />
        </button>
      </div>

      <div className="now">
        <div className="now-line">
          <span className={cx('eq', !player.playing && 'paused')} style={{ color: 'var(--accent)' }}>
            <i />
            <i />
            <i />
          </span>
          <strong>
            {t('Pagina {n} di {total}', { n: player.page + 1, total: project.page_count })}
          </strong>
          {player.waiting ? (
            <span className="waiting">{t('La voce di questa pagina è in preparazione…')}</span>
          ) : (
            topic && <span>{topic}</span>
          )}
        </div>
        <div className="track-row">
          <span style={{ minWidth: 38 }}>{clock(player.docTime)}</span>
          <Track project={project} player={player} />
          <span style={{ minWidth: 38, textAlign: 'right' }}>{clock(player.docDuration)}</span>
        </div>
      </div>

      <div className="player-side">
        <button className="rate-btn" onClick={player.cycleRate} title={t('Velocità')}>
          {String(Number(player.rate.toFixed(2))).replace('.', ',')}×
        </button>
        {voice && (
          <span title={t('Voce: {name}', { name: voice.name })}>
            <VoiceAvatar voice={voice} voices={voices} size={32} />
          </span>
        )}
      </div>
    </div>
  )
}

/**
 * One continuous timeline for the whole document (skipped pages take no room).
 * Played part in the accent colour, recorded-but-not-played in grey, not yet recorded striped;
 * page boundaries are thin ticks when there are few enough to read. Click or drag to seek.
 */
function Track({ project, player }: { project: Project; player: Player }) {
  const ref = useRef<HTMLDivElement>(null)
  const [drag, setDrag] = useState<number | null>(null) // fraction while dragging
  const [hover, setHover] = useState<number | null>(null)
  const total = player.docDuration

  // start time of every page on the document timeline
  const starts = useMemo(() => {
    const out: number[] = []
    let acc = 0
    for (const d of player.durations) {
      out.push(acc)
      acc += d
    }
    return out
  }, [player.durations])

  // contiguous stretches whose audio is ready, as [from, to] fractions
  const ready = useMemo(() => {
    const out: [number, number][] = []
    if (!total) return out
    project.pages.forEach((pg, i) => {
      const d = player.durations[i]
      if (!d || !pg.audio) return
      const a = starts[i] / total
      const b = (starts[i] + d) / total
      const last = out[out.length - 1]
      if (last && Math.abs(last[1] - a) < 1e-6) last[1] = b
      else out.push([a, b])
    })
    return out
  }, [project.pages, player.durations, starts, total])

  const narrated = player.durations.filter((d) => d > 0).length
  const ticks = narrated > 1 && narrated <= 60 ? starts.filter((st, i) => player.durations[i] > 0 && st > 0).map((st) => st / total) : []

  const fracAt = (clientX: number) => {
    const rect = ref.current?.getBoundingClientRect()
    if (!rect || !rect.width) return 0
    return Math.min(1, Math.max(0, (clientX - rect.left) / rect.width))
  }
  const pageAt = (frac: number) => {
    const sec = frac * total
    let page = 0
    for (let i = 0; i < starts.length; i++) if (player.durations[i] > 0 && starts[i] <= sec) page = i
    return page
  }

  const played = total ? Math.min(1, player.docTime / total) : 0
  const pos = drag ?? played
  const hint = hover ?? drag

  return (
    <div
      className={cx('track', drag !== null && 'dragging')}
      ref={ref}
      role="slider"
      tabIndex={0}
      aria-label={t('Posizione')}
      aria-valuemin={0}
      aria-valuemax={Math.round(total)}
      aria-valuenow={Math.round(player.docTime)}
      aria-valuetext={clock(player.docTime)}
      onPointerDown={(e) => {
        if (!total) return
        e.currentTarget.setPointerCapture(e.pointerId)
        setDrag(fracAt(e.clientX))
      }}
      onPointerMove={(e) => {
        const f = fracAt(e.clientX)
        setHover(f)
        if (drag !== null) setDrag(f)
      }}
      onPointerUp={(e) => {
        if (drag === null) return
        player.seekDoc(fracAt(e.clientX) * total)
        setDrag(null)
      }}
      onPointerCancel={() => setDrag(null)}
      onPointerLeave={() => setHover(null)}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          e.preventDefault()
          e.stopPropagation()
          player.skip(e.key === 'ArrowLeft' ? -5 : 5)
        }
      }}
    >
      <div className="track-rail">
        {ready.map(([a, b]) => (
          <span key={a} className="track-ready" style={{ left: `${a * 100}%`, width: `${(b - a) * 100}%` }} />
        ))}
        <span className="track-played" style={{ width: `${pos * 100}%` }} />
        {ticks.map((f) => (
          <span key={f} className="track-tick" style={{ left: `${f * 100}%` }} />
        ))}
      </div>
      <span className="track-knob" style={{ left: `${pos * 100}%` }} />
      {hint !== null && total > 0 && (
        <span className="track-hint" style={{ left: `clamp(40px, ${hint * 100}%, calc(100% - 40px))` }}>
          {clock(hint * total)} · {t('Pagina {n}', { n: pageAt(hint) + 1 })}
        </span>
      )}
    </div>
  )
}

function VoiceModal({
  voices,
  allVoices,
  current,
  onPick,
  onClose,
}: {
  voices: Voice[]
  allVoices: Voice[]
  current: string
  onPick: (id: string) => void
  onClose: () => void
}) {
  const [value, setValue] = useState(current)
  const list = voices.length ? voices : allVoices
  return (
    <Modal onClose={onClose}>
      <h3>{t('Cambia voce')}</h3>
      <p>{t('Il copione resta lo stesso: rigenero solo l’audio con la voce che scegli.')}</p>
      <VoicePicker voices={list} value={value} onChange={setValue} />
      <div className="modal-actions">
        <button className="btn btn-ghost" onClick={onClose}>
          {t('Annulla')}
        </button>
        <button className="btn btn-primary" disabled={value === current} onClick={() => onPick(value)}>
          {t('Rigenera l’audio')}
        </button>
      </div>
    </Modal>
  )
}

function RewriteModal({
  project,
  busy,
  onConfirm,
  onClose,
}: {
  project: Project
  busy: boolean
  onConfirm: (body: { style: Style; follow_along: boolean; instructions: string }) => void
  onClose: () => void
}) {
  const [style, setStyle] = useState<Style>(project.options.style)
  const [follow, setFollow] = useState(!!project.options.follow_along)
  const [instructions, setInstructions] = useState(project.options.instructions ?? '')
  return (
    <Modal onClose={onClose}>
      <h3>{t('Riscrivi il copione')}</h3>
      <p>{t('Riscrivo tutte le pagine con queste impostazioni e rigenero l’audio. Il copione attuale verrà sostituito.')}</p>
      <div className="modal-fields">
        <div className="option-row">
          <div className="option-label">{t('Stile')}</div>
          <Segmented value={style} options={styleOptions().map(({ value, label }) => ({ value, label }))} onChange={setStyle} />
        </div>
        <div className="option-row">
          <div>
            <div className="option-label">{t('Seguo il PDF mentre ascolto')}</div>
            <div className="option-hint">{followHint(follow)}</div>
          </div>
          <Toggle checked={follow} label={t('Seguo il PDF mentre ascolto')} onChange={setFollow} />
        </div>
        <div style={{ display: 'grid', gap: 8 }}>
          <div className="option-label">{t('Indicazioni per il copione')}</div>
          <InstructionsField value={instructions} onChange={setInstructions} />
        </div>
      </div>
      {busy && <p className="option-hint">{t('Sto ancora lavorando su questo documento: interrompi prima di riscriverlo.')}</p>}
      <div className="modal-actions">
        <button className="btn btn-ghost" onClick={onClose}>
          {t('Annulla')}
        </button>
        <button
          className="btn btn-primary"
          disabled={busy}
          onClick={() => onConfirm({ style, follow_along: follow, instructions: instructions.trim() })}
        >
          {t('Riscrivi e rigenera')}
        </button>
      </div>
    </Modal>
  )
}
