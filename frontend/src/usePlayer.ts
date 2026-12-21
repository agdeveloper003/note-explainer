import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, type Project, pageAudio } from './api'
import { t } from './i18n'

const RATES = [0.85, 1, 1.15, 1.3, 1.5, 1.75, 2]
const ESTIMATE = 60 // seconds assumed for pages without audio yet

/** The nearest narrated page from `from` going in `dir` (skipped pages are never played). */
function narrated(p: Project, from: number, dir: 1 | -1): number | null {
  for (let i = from; i >= 0 && i < p.pages.length; i += dir) if (!p.pages[i].skip) return i
  return null
}

export interface Player {
  page: number
  time: number
  playing: boolean
  waiting: boolean
  rate: number
  durations: number[]
  docTime: number
  docDuration: number
  hasAudio: boolean
  toggle: () => void
  seek: (page: number, time: number, play?: boolean) => void
  seekDoc: (seconds: number) => void
  skip: (delta: number) => void
  nextPage: () => void
  prevPage: () => void
  cycleRate: () => void
}

export function usePlayer(project: Project | undefined): Player {
  const audio = useMemo(() => new Audio(), [])
  const [page, setPage] = useState(0)
  const [time, setTime] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [waiting, setWaiting] = useState(false)
  const [rate, setRate] = useState(() => Number(localStorage.getItem('ne.rate')) || 1)

  const projectRef = useRef(project)
  projectRef.current = project
  const pageRef = useRef(page)
  pageRef.current = page
  const wantPlay = useRef(false)
  const pendingSeek = useRef<number | null>(null)
  const loaded = useRef<{ id: string; page: number; version: number } | null>(null)
  const initFor = useRef<string | null>(null)

  // Restore the last position once per project
  useEffect(() => {
    if (!project || initFor.current === project.id) return
    initFor.current = project.id
    const pos = project.last_position ?? { page: 0, time: 0 }
    const wanted = Math.min(Math.max(0, pos.page), project.page_count - 1)
    const p = narrated(project, wanted, 1) ?? narrated(project, wanted, -1) ?? 0
    setPage(p)
    setTime(pos.time || 0)
    pendingSeek.current = pos.time || 0
  }, [project])

  // Load the audio of the current page whenever it appears or changes
  useEffect(() => {
    if (!project) return
    const pg = project.pages[page]
    if (!pg?.audio) {
      if (loaded.current?.page !== page || loaded.current?.id !== project.id) {
        audio.pause()
        audio.removeAttribute('src')
        loaded.current = null
      }
      if (wantPlay.current) setWaiting(true)
      return
    }
    const version = pg.version ?? 0
    const same = loaded.current?.id === project.id && loaded.current.page === page
    if (same && loaded.current!.version === version) return
    const resumeAt = same ? audio.currentTime : (pendingSeek.current ?? 0)
    loaded.current = { id: project.id, page, version }
    audio.src = pageAudio(project.id, page, version)
    audio.playbackRate = rate
    const onMeta = () => {
      audio.currentTime = Math.min(resumeAt, Math.max(0, (audio.duration || resumeAt) - 0.05))
      pendingSeek.current = null
      setTime(audio.currentTime)
      if (wantPlay.current) audio.play().catch(() => undefined)
    }
    audio.addEventListener('loadedmetadata', onMeta, { once: true })
    setWaiting(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project, page, audio])

  // Audio element events + a smooth clock
  useEffect(() => {
    const onPlay = () => setPlaying(true)
    const onPause = () => setPlaying(false)
    const onEnded = () => {
      const p = projectRef.current
      const cur = pageRef.current
      const next = p ? narrated(p, cur + 1, 1) : null
      if (p && next !== null) {
        pendingSeek.current = 0
        setPage(next)
        setTime(0)
        if (!p.pages[next].audio) setWaiting(true)
      } else {
        wantPlay.current = false
        setPlaying(false)
      }
    }
    audio.addEventListener('play', onPlay)
    audio.addEventListener('pause', onPause)
    audio.addEventListener('ended', onEnded)
    let raf = 0
    let last = -1
    const tick = () => {
      if (!audio.paused && Math.abs(audio.currentTime - last) > 0.08) {
        last = audio.currentTime
        setTime(last)
      }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => {
      cancelAnimationFrame(raf)
      audio.removeEventListener('play', onPlay)
      audio.removeEventListener('pause', onPause)
      audio.removeEventListener('ended', onEnded)
      audio.pause()
    }
  }, [audio])

  const durations = useMemo(
    () => project?.pages.map((p) => (p.skip ? 0 : p.audio ? p.duration : ESTIMATE)) ?? [],
    [project],
  )
  const docDuration = durations.reduce((a, b) => a + b, 0)
  const docTime = durations.slice(0, page).reduce((a, b) => a + b, 0) + time
  const hasAudio = !!project?.pages.some((p) => p.audio)

  const seek = useCallback(
    (target: number, t: number, play = true) => {
      const p = projectRef.current
      if (!p) return
      const clamped = Math.min(Math.max(0, target), p.page_count - 1)
      const idx = narrated(p, clamped, 1) ?? narrated(p, clamped, -1)
      if (idx === null) return
      if (idx !== clamped) t = 0
      if (play) wantPlay.current = true
      if (idx === pageRef.current && loaded.current?.page === idx && audio.src) {
        audio.currentTime = Math.max(0, t)
        setTime(Math.max(0, t))
        if (play) audio.play().catch(() => undefined)
      } else {
        pendingSeek.current = Math.max(0, t)
        setPage(idx)
        setTime(Math.max(0, t))
        if (!p.pages[idx].audio && play) setWaiting(true)
      }
    },
    [audio],
  )

  const toggle = useCallback(() => {
    const p = projectRef.current
    if (!p) return
    if (!audio.paused) {
      wantPlay.current = false
      audio.pause()
      return
    }
    wantPlay.current = true
    if (p.pages[pageRef.current]?.audio && audio.src) {
      audio.play().catch(() => undefined)
    } else {
      setWaiting(true)
    }
  }, [audio])

  const seekDoc = useCallback(
    (seconds: number) => {
      let rest = seconds
      for (let i = 0; i < durations.length; i++) {
        if ((rest < durations[i] && durations[i] > 0) || i === durations.length - 1) {
          seek(i, Math.max(0, rest), !audio.paused || wantPlay.current)
          return
        }
        rest -= durations[i]
      }
    },
    [durations, seek, audio],
  )

  const skip = useCallback(
    (delta: number) => {
      const p = projectRef.current
      if (!p) return
      const cur = pageRef.current
      const t = audio.currentTime + delta
      const dur = p.pages[cur]?.duration ?? 0
      const prev = narrated(p, cur - 1, -1)
      const next = narrated(p, cur + 1, 1)
      if (t < 0 && prev !== null) seek(prev, Math.max(0, (p.pages[prev].duration || 0) + t), !audio.paused)
      else if (t > dur && next !== null) seek(next, 0, !audio.paused)
      else seek(cur, Math.min(Math.max(0, t), dur), !audio.paused)
    },
    [audio, seek],
  )

  const nextPage = useCallback(() => {
    const p = projectRef.current
    const next = p ? narrated(p, pageRef.current + 1, 1) : null
    if (next !== null) seek(next, 0, !audio.paused)
  }, [audio, seek])

  const prevPage = useCallback(() => {
    const p = projectRef.current
    const prev = p ? narrated(p, pageRef.current - 1, -1) : null
    if (audio.currentTime > 3 || prev === null) seek(pageRef.current, 0, !audio.paused)
    else seek(prev, 0, !audio.paused)
  }, [audio, seek])

  const cycleRate = useCallback(() => {
    setRate((r) => {
      const next = RATES[(RATES.indexOf(r) + 1) % RATES.length] ?? 1
      audio.playbackRate = next
      localStorage.setItem('ne.rate', String(next))
      return next
    })
  }, [audio])

  // Save the listening position now and then
  useEffect(() => {
    if (!project) return
    const id = project.id
    const save = () => api.savePosition(id, pageRef.current, audio.currentTime || 0).catch(() => undefined)
    const timer = window.setInterval(() => !audio.paused && save(), 5000)
    audio.addEventListener('pause', save)
    return () => {
      window.clearInterval(timer)
      audio.removeEventListener('pause', save)
      save()
    }
  }, [project?.id, audio]) // eslint-disable-line react-hooks/exhaustive-deps

  // Media keys / system media controls
  useEffect(() => {
    const ms = navigator.mediaSession
    if (!ms || !project) return
    ms.metadata = new MediaMetadata({
      title: project.title,
      artist: t('Pagina {n} di {total}', { n: page + 1, total: project.page_count }),
      album: 'Note Explainer',
    })
    ms.setActionHandler('play', toggle)
    ms.setActionHandler('pause', toggle)
    ms.setActionHandler('seekbackward', () => skip(-10))
    ms.setActionHandler('seekforward', () => skip(10))
    ms.setActionHandler('previoustrack', prevPage)
    ms.setActionHandler('nexttrack', nextPage)
  }, [project?.title, project?.page_count, page, toggle, skip, prevPage, nextPage]) // eslint-disable-line react-hooks/exhaustive-deps

  return {
    page,
    time,
    playing,
    waiting: waiting && wantPlay.current && !playing,
    rate,
    durations,
    docTime,
    docDuration,
    hasAudio,
    toggle,
    seek,
    seekDoc,
    skip,
    nextPage,
    prevPage,
    cycleRate,
  }
}
