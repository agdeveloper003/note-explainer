import { ArrowLeft, Check, MoreHorizontal, Play, Trash2 } from 'lucide-react'
import { useMemo, useState, type MouseEvent as ReactMouseEvent } from 'react'
import { api, pageImage, type Project, type Settings, type Style, type Voice } from '../api'
import { plural, t } from '../i18n'
import { cx, go, toast } from '../lib'
import { VoicePicker } from './SettingsPanel'
import { Confirm, followHint, InstructionsField, Menu, Segmented, styleOptions, Toggle } from './ui'

// translated where shown
const REASON: Record<string, string> = {
  copertina: 'Copertina',
  indice: 'Indice',
  premessa: 'Premessa',
  bibliografia: 'Bibliografia',
  'indice analitico': 'Indice analitico',
  'pagina vuota': 'Vuota',
  'scelta tua': 'Esclusa',
}

/**
 * A freshly added document: nothing runs until the user presses Avvia. Here they choose which pages
 * to narrate (covers and tables of contents come pre-excluded), the style, the voice and any
 * indications for the script.
 */
export default function DraftView({
  project,
  voices,
  settings,
  onSettingsChange,
  refresh,
}: {
  project: Project
  voices: Voice[]
  settings: Settings | null
  onSettingsChange: (s: Settings) => void
  refresh: () => void
}) {
  const suggested = useMemo(() => project.pages.filter((p) => p.skip).map((p) => p.index), [project.pages])
  const [skip, setSkip] = useState<Set<number>>(() => new Set(suggested))
  const [anchor, setAnchor] = useState<number | null>(null)
  const [style, setStyle] = useState<Style>(project.options.style)
  const [followAlong, setFollowAlong] = useState(!!project.options.follow_along)
  const [instructions, setInstructions] = useState(project.options.instructions ?? '')
  const [starting, setStarting] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)

  const lang = project.options.language === 'en' ? 'en' : 'it'
  const voiceList = voices.filter((v) => v.lang === lang)
  const [voice, setVoice] = useState(() =>
    voiceList.some((v) => v.id === project.options.voice) ? project.options.voice : (voiceList[0]?.id ?? ''),
  )
  const included = project.page_count - skip.size
  const styleHint = styleOptions().find((o) => o.value === style)?.hint

  // Click toggles a page; shift-click applies the same choice to the whole range since the last click.
  const toggle = (index: number, e: ReactMouseEvent) => {
    const next = new Set(skip)
    const exclude = !skip.has(index)
    const [from, to] = e.shiftKey && anchor !== null ? [Math.min(anchor, index), Math.max(anchor, index)] : [index, index]
    for (let i = from; i <= to; i++) {
      if (exclude) next.add(i)
      else next.delete(i)
    }
    setSkip(next)
    setAnchor(index)
  }

  const start = async () => {
    if (included === 0) return
    setStarting(true)
    try {
      await api.start(project.id, { style, voice, follow_along: followAlong, instructions: instructions.trim(), skip: [...skip] })
      // what you choose here becomes the default for the next document
      if (settings && (settings.style !== style || settings.voice !== voice || settings.follow_along !== followAlong)) {
        api.saveSettings({ style, voice, follow_along: followAlong }).then(onSettingsChange).catch(() => undefined)
      }
      refresh()
    } catch (e) {
      toast((e as Error).message, 'error')
      setStarting(false)
    }
  }

  return (
    <div className="app project">
      <header className="topbar">
        <button className="icon-btn" onClick={go.library} aria-label={t('Indietro')}>
          <ArrowLeft size={19} />
        </button>
        <div className="project-title">
          <button disabled>{project.title}</button>
          <small>
            {project.page_count} {plural(project.page_count, 'pagina', 'pagine')} · {t('bozza')}
          </small>
        </div>
        <div className="spacer" />
        <Menu
          trigger={<MoreHorizontal size={19} />}
          items={[{ label: t('Elimina'), icon: <Trash2 size={15} />, onSelect: () => setConfirmDelete(true), danger: true }]}
        />
      </header>

      <div className="draft scroll">
        <div className="draft-inner">
          <section className="draft-pages">
            <div className="draft-head">
              <div>
                <h2>{t('Pagine da raccontare')}</h2>
                <p className="muted">
                  {t('{n} di {total}. Clicca per escludere una pagina, tieni premuto Maiusc per un intervallo.', {
                    n: included,
                    total: project.page_count,
                  })}
                  {suggested.length > 0 && ` ${t('Copertina, indice e premesse sono già esclusi.')}`}
                </p>
              </div>
              <div className="draft-head-actions">
                {suggested.length > 0 && (
                  <button className="link-btn" onClick={() => setSkip(new Set(suggested))}>
                    {t('Suggerite')}
                  </button>
                )}
                <button className="link-btn" onClick={() => setSkip(new Set())}>
                  {t('Tutte')}
                </button>
              </div>
            </div>
            <div className="draft-grid">
              {project.pages.map((pg) => {
                const off = skip.has(pg.index)
                const reason = off ? REASON[(suggested.includes(pg.index) && pg.skip_reason) || 'scelta tua'] : null
                return (
                  <button
                    key={pg.index}
                    className={cx('draft-page', off && 'off')}
                    onClick={(e) => toggle(pg.index, e)}
                    aria-pressed={!off}
                    title={off ? t('Esclusa: clicca per includerla') : t('Inclusa: clicca per escluderla')}
                  >
                    <img src={pageImage(project.id, pg.index, 320)} alt={t('Pagina {n}', { n: pg.index + 1 })} loading="lazy" draggable={false} />
                    <span className="draft-check">{!off && <Check size={12} strokeWidth={3} />}</span>
                    <span className="draft-num">{pg.index + 1}</span>
                    {reason && <span className="draft-reason">{t(reason)}</span>}
                  </button>
                )
              })}
            </div>
          </section>

          <aside className="draft-side">
            <div className="draft-card">
              <div className="option-row stack">
                <div>
                  <div className="option-label">{t('Stile')}</div>
                  <div className="option-hint">{styleHint}</div>
                </div>
                <Segmented value={style} options={styleOptions().map(({ value, label }) => ({ value, label }))} onChange={setStyle} />
              </div>
              <div className="voice-field">
                <div className="option-label">{t('Voce')}</div>
                <VoicePicker voices={voiceList} value={voice} onChange={setVoice} />
              </div>
              <div className="option-row">
                <div>
                  <div className="option-label">{t('Seguo il PDF mentre ascolto')}</div>
                  <div className="option-hint">{followHint(followAlong)}</div>
                </div>
                <Toggle checked={followAlong} label={t('Seguo il PDF mentre ascolto')} onChange={setFollowAlong} />
              </div>
              <div className="instructions-block">
                <div className="option-label">{t('Indicazioni per il copione')}</div>
                <div className="option-hint">{t('Facoltative: come vuoi che ti venga raccontato.')}</div>
                <InstructionsField value={instructions} onChange={setInstructions} />
              </div>
            </div>
            <button className="btn btn-primary draft-start" onClick={start} disabled={starting || included === 0}>
              {starting ? <span className="spinner" /> : <Play size={16} fill="currentColor" />}
              {t('Avvia')} · {included} {plural(included, 'pagina', 'pagine')}
            </button>
          </aside>
        </div>
      </div>

      {confirmDelete && (
        <Confirm
          title={t('Eliminare gli appunti?')}
          body={t('“{title}” verrà rimosso da questo computer.', { title: project.title })}
          confirm={t('Elimina')}
          danger
          onConfirm={async () => {
            await api.remove(project.id)
            go.library()
          }}
          onClose={() => setConfirmDelete(false)}
        />
      )}
    </div>
  )
}
