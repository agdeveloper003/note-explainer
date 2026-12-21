import { Cpu, Pause, Play } from 'lucide-react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { type AppStatus, api, type ModelInfo, type Settings, type Voice, voiceSample } from '../api'
import { t } from '../i18n'
import { toast } from '../lib'
import { Dropdown, Segmented, Toggle, VoiceAvatar } from './ui'

interface Props {
  status: AppStatus
  settings: Settings
  onChange: (s: Settings) => void
}

/** Every app-wide setting, shown inline on the dashboard (style, voice and mode live in the composer above). */
export default function SettingsPanel({ status, settings, onChange }: Props) {
  const [models, setModels] = useState<ModelInfo[]>([])

  useEffect(() => {
    api.models().then(setModels).catch(() => setModels([]))
  }, [])

  const save = async (patch: Partial<Settings>) => {
    onChange({ ...settings, ...patch })
    try {
      onChange(await api.saveSettings(patch))
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  const names = models.map((m) => m.name)
  const modelOptions = names.includes(settings.llm_model) ? models : [{ name: settings.llm_model, size_gb: 0, vision: false }, ...models]

  return (
    <section className="settings">
      <div className="section-head">
        <h2>{t('Impostazioni')}</h2>
        <span className="muted settings-meta">
          <Cpu size={13} /> v{status.version} · {status.setup.gpu.name || t('nessuna GPU')}
        </span>
      </div>
      <div className="settings-grid">
        <div className="settings-card">
          <Field label={t('Lingua degli appunti')}>
            <Segmented
              value={settings.language}
              options={[
                { value: 'auto', label: t('Automatica') },
                { value: 'it', label: 'Italiano' },
                { value: 'en', label: 'English' },
              ]}
              onChange={(v) => save({ language: v })}
            />
          </Field>
          <Field label={t('Modello per il copione')}>
            <Dropdown
              label={t('Modello per il copione')}
              value={settings.llm_model}
              options={modelOptions.map((m) => ({
                value: m.name,
                label: m.name,
                hint: [m.size_gb ? `${m.size_gb} GB` : '', m.vision ? t('legge le immagini') : ''].filter(Boolean).join(' · ') || undefined,
              }))}
              onChange={(v) => save({ llm_model: v })}
            />
          </Field>
        </div>
        <div className="settings-card">
          <SwitchRow
            title={t('Guarda le pagine')}
            text={t("Il modello vede l'immagine di ogni pagina: formule, schemi, scrittura a mano")}
            checked={settings.use_vision}
            onChange={(v) => save({ use_vision: v })}
          />
          <SwitchRow
            title={t('Controllo pronuncia')}
            text={
              status.setup.asr.installed
                ? t('Whisper riascolta ogni frase e rigenera quelle sbagliate')
                : t('Scarica Whisper dalla configurazione iniziale per attivarlo')
            }
            checked={settings.verify_audio}
            onChange={(v) => save({ verify_audio: v })}
          />
          <SwitchRow
            title={t('Ragionamento esteso')}
            text={t('Il modello pensa prima di scrivere: più lento, a volte più preciso')}
            checked={settings.think}
            onChange={(v) => save({ think: v })}
          />
        </div>
      </div>
    </section>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="field">
      <div className="field-label">{label}</div>
      {children}
    </div>
  )
}

function SwitchRow({
  title,
  text,
  checked,
  onChange,
}: {
  title: string
  text: string
  checked: boolean
  onChange: (v: boolean) => void
}) {
  return (
    <label className="switch-row" onClick={(e) => e.target === e.currentTarget && onChange(!checked)}>
      <div>
        <strong>{title}</strong>
        <span>{text}</span>
      </div>
      <Toggle checked={checked} onChange={onChange} label={title} />
    </label>
  )
}

export function VoicePicker({
  voices,
  value,
  onChange,
}: {
  voices: Voice[]
  value: string
  onChange: (id: string) => void
}) {
  const [playing, setPlaying] = useState<string | null>(null)
  const audio = useRef<HTMLAudioElement | null>(null)

  useEffect(() => () => audio.current?.pause(), [])

  const preview = (id: string) => {
    if (!audio.current) {
      audio.current = new Audio()
      audio.current.onended = () => setPlaying(null)
    }
    if (playing === id) {
      audio.current.pause()
      setPlaying(null)
      return
    }
    audio.current.src = voiceSample(id)
    audio.current.play().catch(() => setPlaying(null))
    setPlaying(id)
  }

  const groups: [string, Voice[]][] = [
    ['Italiano', voices.filter((v) => v.lang === 'it')],
    ['English', voices.filter((v) => v.lang === 'en')],
  ]

  return (
    <div className="voice-list">
      {groups.map(
        ([label, list]) =>
          list.length > 0 && (
            <div key={label} style={{ display: 'grid', gap: 8 }}>
              {label === 'English' && <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>{label}</div>}
              {list.map((v) => (
                <div
                  key={v.id}
                  className="voice-card"
                  role="button"
                  tabIndex={0}
                  aria-pressed={v.id === value}
                  onClick={() => onChange(v.id)}
                  onKeyDown={(e) => e.key === 'Enter' && onChange(v.id)}
                >
                  <VoiceAvatar voice={v} voices={voices} />
                  <div className="voice-info">
                    <strong>{v.name}</strong>
                    <span>{t(v.description)}</span>
                  </div>
                  <button
                    className="icon-btn sm"
                    aria-label={t('Ascolta {name}', { name: v.name })}
                    onClick={(e) => {
                      e.stopPropagation()
                      preview(v.id)
                    }}
                  >
                    {playing === v.id ? <Pause size={15} /> : <Play size={15} />}
                  </button>
                </div>
              ))}
            </div>
          ),
      )}
    </div>
  )
}
