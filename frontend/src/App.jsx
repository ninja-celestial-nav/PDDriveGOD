import { useCallback, useState } from 'react'
import Header from './components/Header.jsx'
import UploadStep from './components/UploadStep.jsx'
import ContactStep from './components/ContactStep.jsx'
import ResultView from './components/ResultView.jsx'
import Stepper from './components/Stepper.jsx'
import HistoryView from './components/HistoryView.jsx'
import CompareView from './components/CompareView.jsx'
import PrintReport from './components/PrintReport.jsx'

export default function App() {
  const [tab, setTab] = useState('analyze') // analyze | history | compare
  const [step, setStep] = useState('upload') // upload | contact | result
  const [settings, setSettings] = useState({ handedness: 'right', view: 'side', quality: 'accurate' })
  const [video, setVideo] = useState(null)
  const [contact, setContact] = useState({ frames: [], selected: 0, sources: {} })
  const [result, setResult] = useState(null)
  const [compareSeed, setCompareSeed] = useState(null)

  const reset = useCallback(() => {
    setVideo(null); setResult(null); setContact({ frames: [], selected: 0, sources: {} }); setStep('upload')
  }, [])

  const openResult = (r) => { setResult(r); setVideo(null); setStep('result'); setTab('analyze') }

  return (
    <div className="min-h-screen">
      <Header tab={tab} setTab={setTab} />
      <main className="mx-auto max-w-7xl px-4 pb-16 sm:px-6 print:hidden">
        {tab === 'analyze' && (
          <>
            <Stepper step={step} onJump={(s) => (s === 'upload' ? reset() : (s === 'contact' ? video : result) && setStep(s))}
                     hasResult={!!result} hasVideo={!!video} />
            {step === 'upload' && (
              <UploadStep settings={settings} setSettings={setSettings}
                          onUploaded={(v) => { setVideo(v); setStep('contact') }} />
            )}
            {step === 'contact' && video && (
              <ContactStep video={video} settings={settings} setSettings={setSettings} contact={contact}
                           setContact={setContact} onBack={reset}
                           onDone={(r) => { setResult(r); setStep('result') }} />
            )}
            {step === 'result' && result && (
              <ResultView result={result} onAdjust={video ? () => setStep('contact') : null} onNew={reset}
                          onCompare={() => { setCompareSeed({ a: result.history_id }); setTab('compare') }} />
            )}
          </>
        )}
        {tab === 'history' && (
          <HistoryView onOpen={openResult}
                       onCompare={(id) => { setCompareSeed({ a: id }); setTab('compare') }} />
        )}
        {tab === 'compare' && <CompareView seed={compareSeed} />}
      </main>
      {tab === 'analyze' && step === 'result' && result && <PrintReport result={result} />}
      <footer className="pb-8 text-center text-xs text-slate-600 print:hidden">
        PB Drive AI · YOLO11 Pose 骨架追蹤 · 評分僅供練習參考，2D 影像量測會受拍攝角度影響
      </footer>
    </div>
  )
}
