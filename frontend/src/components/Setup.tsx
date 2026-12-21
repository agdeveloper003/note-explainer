import { AudioLines, Check, Cpu, Download, PenLine, ShieldCheck, Server } from 'lucide-react'
import type { ReactNode } from 'react'
import { type AppStatus, api, type SetupTask } from '../api'
import { t } from '../i18n'
import { cx, toast } from '../lib'
import { Logo } from './ui'

interface Props {
  status: AppStatus
  refresh: () => void
  onSkip: () => void
}

export default function Setup({ status, refresh, onSkip }: Props) {
  const s = status.setup
  const ready = s.ollama.running && s.llm.installed && s.tts.installed

  const start = async (kind: 'llm' | 'tts' | 'asr') => {
    try {
      await api.startSetup(kind)
      refresh()
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  return (
    <div className="setup">
      <div className="setup-card">
        <Logo size={44} />
        <h1>
          {t('Prepariamo')} <span style={{ fontStyle: 'italic' }}>{t('tutto')}</span>.
        </h1>
        <p>
          {t('Note Explainer funziona interamente sul tuo computer. Serve scaricare i modelli una volta sola, poi puoi anche staccare internet.')}
        </p>

        <div className="checklist">
          <Check_
            ok={s.gpu.cuda}
            icon={<Cpu size={17} />}
            title={t('Scheda video')}
            text={
              s.gpu.cuda
                ? `${s.gpu.name} · ${s.gpu.vram_gb} GB`
                : t('Nessuna GPU NVIDIA trovata: funziona lo stesso, ma la voce sarà molto lenta')
            }
          />
          <Check_
            ok={s.ollama.running}
            icon={<Server size={17} />}
            title="Ollama"
            text={
              s.ollama.running
                ? t('In esecuzione · v{v}', { v: s.ollama.version ?? '' })
                : t('Non risponde. Installalo da ollama.com, avvialo e premi “Ricontrolla”.')
            }
            action={
              !s.ollama.running && (
                <button className="btn btn-soft btn-sm" onClick={refresh}>
                  {t('Ricontrolla')}
                </button>
              )
            }
          />
          <Check_
            ok={s.llm.installed}
            icon={<PenLine size={17} />}
            title={t('Modello per il copione')}
            text={s.llm.installed ? s.llm.model : `${s.llm.model} · ${t('circa {n} GB', { n: 8 })}`}
            task={s.tasks.llm}
            action={
              s.ollama.running &&
              !s.llm.installed && <DownloadButton task={s.tasks.llm} onClick={() => start('llm')} />
            }
          />
          <Check_
            ok={s.tts.installed}
            icon={<AudioLines size={17} />}
            title={t('Voce')}
            text={s.tts.installed ? 'Qwen3-TTS 1.7B' : `Qwen3-TTS 1.7B · ${t('circa {n} GB', { n: '4,5' })}`}
            task={s.tasks.tts}
            action={!s.tts.installed && <DownloadButton task={s.tasks.tts} onClick={() => start('tts')} />}
          />
          <Check_
            ok={s.asr.installed}
            icon={<ShieldCheck size={17} />}
            title={t('Controllo pronuncia · facoltativo')}
            text={
              s.asr.installed
                ? t('Whisper riascolta ogni frase e rigenera quelle sbagliate')
                : `Whisper large-v3-turbo · ${t('circa {n} GB', { n: '1,6' })}`
            }
            task={s.tasks.asr}
            action={!s.asr.installed && <DownloadButton task={s.tasks.asr} onClick={() => start('asr')} />}
          />
        </div>

        <div className="setup-foot">
          <button className="btn btn-ghost btn-sm" onClick={onSkip}>
            {t('Salta per ora')}
          </button>
          <button className="btn btn-accent" disabled={!ready} onClick={onSkip}>
            {t('Inizia')}
          </button>
        </div>
      </div>
    </div>
  )
}

function DownloadButton({ task, onClick }: { task?: SetupTask; onClick: () => void }) {
  if (task?.status === 'running') {
    return <span className="chip accent">{Math.round((task.progress || 0) * 100)}%</span>
  }
  return (
    <button className="btn btn-primary btn-sm" onClick={onClick}>
      <Download size={14} />
      {task?.status === 'error' ? t('Riprova') : t('Scarica')}
    </button>
  )
}

function Check_({
  ok,
  icon,
  title,
  text,
  action,
  task,
}: {
  ok: boolean
  icon: ReactNode
  title: string
  text: string
  action?: ReactNode
  task?: SetupTask
}) {
  const running = task?.status === 'running'
  return (
    <div className={cx('check', ok && 'ok')}>
      <div className="check-icon">{ok ? <Check size={17} strokeWidth={2.4} /> : icon}</div>
      <div className="check-text">
        <strong>{title}</strong>
        <span>{task?.status === 'error' ? t('Errore: {detail}', { detail: task.detail ?? '' }) : text}</span>
        {running && (
          <div className={cx('bar', !task.progress && 'indeterminate')}>
            <i style={{ width: `${(task.progress || 0) * 100}%` }} />
          </div>
        )}
      </div>
      <div>{action}</div>
    </div>
  )
}
