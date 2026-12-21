import '@fontsource-variable/inter'
import '@fontsource/instrument-serif'
import '@fontsource/instrument-serif/400-italic.css'
import { createRoot } from 'react-dom/client'
import App from './App'
import { applyPrefs } from './i18n'
import './styles.css'

applyPrefs() // theme and language before the first paint
createRoot(document.getElementById('root')!).render(<App />)
