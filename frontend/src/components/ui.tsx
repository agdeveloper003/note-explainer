import { Check } from 'lucide-react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { Style, Voice } from '../api'
import { t } from '../i18n'
import { cx, useEscape, useToasts } from '../lib'

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <svg className="logo" width={size} height={size} viewBox="0 0 64 64" aria-hidden>
      <rect width="64" height="64" rx="18" fill="var(--accent)" />
      <rect x="17" y="24" width="6" height="16" rx="3" fill="#fff" />
      <rect x="29" y="16" width="6" height="32" rx="3" fill="#fff" />
      <rect x="41" y="21" width="6" height="22" rx="3" fill="#fff" />
    </svg>
  )
}

export function Brand() {
  return (
    <div className="brand">
      <Logo />
      <span>Note Explainer</span>
    </div>
  )
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
}) {
  return (
    <div className="segmented" role="group">
      {options.map((o) => (
        <button key={o.value} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      className="toggle"
      onClick={() => onChange(!checked)}
    />
  )
}

export const followHint = (on: boolean) =>
  on ? t('Ti indica dove guardare sulla pagina mentre segui il PDF') : t('Racconto da ascoltare ovunque: schemi e formule descritti a voce')

export function InstructionsField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <textarea
      className="instructions"
      value={value}
      maxLength={1200}
      rows={3}
      placeholder={t('Es. «Spiega con calma le dimostrazioni», «Salta gli esercizi», «Raccontamelo come se stessi guardando il documento»')}
      onChange={(e) => onChange(e.target.value)}
    />
  )
}

export const styleOptions = (): { value: Style; label: string; hint: string }[] => [
  { value: 'amico', label: t('Spiegazione'), hint: t('Ti spiega gli appunti come un amico, con esempi') },
  { value: 'fedele', label: t('Lettura guidata'), hint: t('Resta vicino al testo, ma parlato in modo naturale') },
  { value: 'ripasso', label: t('Ripasso'), hint: t('Solo i concetti chiave, per ripassare in fretta') },
]

const AVATAR_COLORS = ['#E4572E', '#3B6FD9', '#2F9E6B', '#8E5BD8', '#D29A14', '#1E9AAB']

export function voiceColor(voice: Pick<Voice, 'id'>, voices: Voice[]): string {
  const i = voices.findIndex((v) => v.id === voice.id)
  return AVATAR_COLORS[(i < 0 ? 0 : i) % AVATAR_COLORS.length]
}

export function VoiceAvatar({ voice, voices, size = 38 }: { voice: Voice; voices: Voice[]; size?: number }) {
  return (
    <span
      className="voice-avatar"
      style={{ background: voiceColor(voice, voices), width: size, height: size, fontSize: size * 0.38 }}
    >
      {voice.name[0]}
    </span>
  )
}

export function Modal({ children, onClose }: { children: ReactNode; onClose: () => void }) {
  useEscape(onClose)
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <div className="modal" role="dialog" aria-modal>
        {children}
      </div>
    </>
  )
}

export function Confirm({
  title,
  body,
  confirm,
  danger,
  onConfirm,
  onClose,
}: {
  title: string
  body: string
  confirm: string
  danger?: boolean
  onConfirm: () => void
  onClose: () => void
}) {
  return (
    <Modal onClose={onClose}>
      <h3>{title}</h3>
      <p>{body}</p>
      <div className="modal-actions">
        <button className="btn btn-ghost" onClick={onClose}>
          {t('Annulla')}
        </button>
        <button
          className={cx('btn', danger ? 'btn-danger' : 'btn-primary')}
          onClick={() => {
            onConfirm()
            onClose()
          }}
        >
          {confirm}
        </button>
      </div>
    </Modal>
  )
}

export interface MenuItem {
  label: string
  icon: ReactNode
  onSelect: () => void
  danger?: boolean
  divider?: boolean
  hint?: string
}

export function Menu({
  trigger,
  items,
  className,
  label,
}: {
  trigger: ReactNode
  items: MenuItem[]
  className?: string
  label?: string
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const on = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const key = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('mousedown', on)
    window.addEventListener('keydown', key)
    return () => {
      window.removeEventListener('mousedown', on)
      window.removeEventListener('keydown', key)
    }
  }, [open])
  return (
    <div className={cx('menu-wrap', className)} ref={ref} onClick={(e) => e.stopPropagation()}>
      <button
        className="icon-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={label}
        title={label}
        onClick={() => setOpen((o) => !o)}
      >
        {trigger}
      </button>
      {open && (
        <div className="menu" role="menu">
          {items.map((item) => (
            <div key={item.label} style={{ display: 'contents' }}>
              {item.divider && <hr />}
              <button
                role="menuitem"
                className={cx(item.danger && 'danger')}
                onClick={() => {
                  setOpen(false)
                  item.onSelect()
                }}
              >
                {item.icon}
                {item.hint ? (
                  <span className="menu-text">
                    {item.label}
                    <small>{item.hint}</small>
                  </span>
                ) : (
                  item.label
                )}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export function Toasts() {
  const toasts = useToasts()
  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={cx('toast', t.tone === 'error' && 'error')}>
          {t.text}
        </div>
      ))}
    </div>
  )
}

export function Skeleton({ lines = 4 }: { lines?: number }) {
  return (
    <div className="skeleton" aria-hidden>
      {Array.from({ length: lines }, (_, i) => (
        <i key={i} style={{ width: `${i === lines - 1 ? 55 : 92 - ((i * 13) % 20)}%` }} />
      ))}
    </div>
  )
}

/** A select in the same style as the app's menus: current choice on a button, options in a dropdown. */
export function Dropdown<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T
  options: { value: T; label: string; hint?: string }[]
  onChange: (v: T) => void
  label?: string
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const on = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const key = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('mousedown', on)
    window.addEventListener('keydown', key)
    return () => {
      window.removeEventListener('mousedown', on)
      window.removeEventListener('keydown', key)
    }
  }, [open])
  const current = options.find((o) => o.value === value)
  return (
    <div className="menu-wrap dropdown" ref={ref}>
      <button
        type="button"
        className="select dropdown-btn"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={label}
        onClick={() => setOpen((o) => !o)}
      >
        <span>{current?.label ?? value}</span>
        {current?.hint && <small>{current.hint}</small>}
      </button>
      {open && (
        <div className="menu dropdown-menu" role="listbox">
          {options.map((o) => (
            <button
              key={o.value}
              role="option"
              aria-selected={o.value === value}
              onClick={() => {
                setOpen(false)
                if (o.value !== value) onChange(o.value)
              }}
            >
              {o.value === value ? <Check size={15} /> : <span style={{ width: 15, flexShrink: 0 }} />}
              {o.hint ? (
                <span className="menu-text">
                  {o.label}
                  <small>{o.hint}</small>
                </span>
              ) : (
                o.label
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
