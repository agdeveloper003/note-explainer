import { useEffect, useState } from 'react'
import { api, type Settings, type Voice } from './api'
import Library from './components/Library'
import ProjectView from './components/ProjectView'
import Setup from './components/Setup'
import { Logo, Toasts } from './components/ui'
import { useUiLang } from './i18n'
import { usePoll, useRoute } from './lib'

export default function App() {
  const route = useRoute()
  const uiLang = useUiLang() // switching language re-renders every view
  const [skipSetup, setSkipSetup] = useState(() => sessionStorage.getItem('ne.skipSetup') === '1')
  const [settings, setSettings] = useState<Settings | null>(null)
  const [voices, setVoices] = useState<Voice[]>([])

  const { value: status, refresh } = usePoll(
    () => api.status(),
    (s) => {
      if (!s) return 2000
      const downloading = Object.values(s.setup.tasks).some((t) => t?.status === 'running')
      const ready = s.setup.ollama.running && s.setup.llm.installed && s.setup.tts.installed
      return downloading || !ready ? 1500 : 15000
    },
  )

  useEffect(() => {
    api.settings().then(setSettings).catch(() => undefined)
    api.voices().then(setVoices).catch(() => undefined)
  }, [])

  if (!status) {
    return (
      <div className="app">
        <div className="splash">
          <Logo />
        </div>
      </div>
    )
  }

  const ready = status.setup.ollama.running && status.setup.llm.installed && status.setup.tts.installed
  if (!ready && !skipSetup) {
    return (
      <div className="app" key={uiLang}>
        <Setup
          status={status}
          refresh={refresh}
          onSkip={() => {
            sessionStorage.setItem('ne.skipSetup', '1')
            setSkipSetup(true)
          }}
        />
        <Toasts />
      </div>
    )
  }

  return (
    <div key={uiLang} style={{ display: 'contents' }}>
      {route.name === 'project' ? (
        <ProjectView key={route.id} id={route.id} voices={voices} settings={settings} onSettingsChange={setSettings} />
      ) : (
        <Library
          status={status}
          voices={voices}
          settings={settings}
          onSettingsChange={setSettings}
        />
      )}
      <Toasts />
    </div>
  )
}
