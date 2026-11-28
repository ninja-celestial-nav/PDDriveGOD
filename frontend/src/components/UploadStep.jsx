import { useRef, useState } from 'react'
import { UploadCloud, Film, Lightbulb, Loader2, AlertCircle } from 'lucide-react'
import { uploadVideo } from '../api.js'
import SettingsPanel from './SettingsPanel.jsx'

const TIPS = [
  '球員全身（含腳踝）完整入鏡，避免被球網或其他人遮擋',
  '正側面：鏡頭與擊球方向垂直；斜側面：約 45° 角拍攝',
  '建議 30–60 fps，只拍一次正手抽球（約 2–4 秒）效果最好',
  '固定手機（三腳架），光線充足可大幅提升骨架偵測準確度',
]

export default function UploadStep({ settings, setSettings, onUploaded }) {
  const inputRef = useRef(null)
  const [drag, setDrag] = useState(false)
  const [progress, setProgress] = useState(null)
  const [phase, setPhase] = useState('')
  const [error, setError] = useState('')

  async function handle(file) {
    if (!file) return
    setError('')
    const ok = /\.(mp4|mov)$/i.test(file.name)
    if (!ok) { setError('僅支援 .mp4 或 .mov 影片'); return }
    try {
      setPhase('上傳中'); setProgress(0)
      const v = await uploadVideo(file, (p) => {
        setProgress(p)
        if (p >= 1) setPhase('轉檔為 H.264 中（統一幀率以便逐幀定位）')
      })
      onUploaded({ ...v, localName: file.name })
    } catch (e) {
      setError(e.message)
      setProgress(null)
    }
  }

  const busy = progress !== null

  return (
    <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); handle(e.dataTransfer.files?.[0]) }}
        onClick={() => !busy && inputRef.current?.click()}
        className={`card group relative flex min-h-[340px] cursor-pointer flex-col items-center justify-center overflow-hidden border-2 border-dashed p-8 text-center transition ${
          drag ? 'border-volt bg-volt/5' : 'border-white/10 hover:border-volt/50'
        }`}
      >
        <div className="pointer-events-none absolute inset-0 opacity-[0.07] [background-image:linear-gradient(rgba(255,255,255,.6)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,.6)_1px,transparent_1px)] [background-size:32px_32px]" />
        <input ref={inputRef} type="file" accept=".mp4,.mov,video/mp4,video/quicktime" hidden
               onChange={(e) => handle(e.target.files?.[0])} />
        {busy ? (
          <div className="relative w-full max-w-sm">
            <Loader2 className="mx-auto mb-4 animate-spin text-volt" size={44} />
            <p className="mb-3 text-sm text-slate-300">{phase}</p>
            <div className="h-2 overflow-hidden rounded-full bg-ink-700">
              <div className="h-full bg-gradient-to-r from-aqua to-volt transition-[width]" style={{ width: `${Math.round(progress * 100)}%` }} />
            </div>
            <p className="num mt-2 font-mono text-xs text-slate-500">{Math.round(progress * 100)}%</p>
          </div>
        ) : (
          <div className="relative">
            <div className="mx-auto mb-5 grid h-20 w-20 place-items-center rounded-2xl bg-volt/10 text-volt ring-1 ring-volt/30 transition group-hover:scale-105">
              <UploadCloud size={40} />
            </div>
            <h2 className="text-xl font-semibold text-white">拖曳正手抽球影片到這裡</h2>
            <p className="mt-2 text-sm text-slate-400">或點擊選擇檔案・支援 <span className="text-slate-200">.mp4</span>、<span className="text-slate-200">.mov</span></p>
            <div className="mt-6 inline-flex items-center gap-2 rounded-full bg-white/5 px-3 py-1 text-xs text-slate-400">
              <Film size={14} />影片只在你的電腦本機分析，不會上傳到雲端
            </div>
          </div>
        )}
        {error && (
          <div className="relative mt-6 flex items-center gap-2 rounded-xl bg-rose-500/10 px-4 py-2 text-sm text-rose-300">
            <AlertCircle size={16} />{error}
          </div>
        )}
      </div>

      <div className="flex flex-col gap-6">
        <div className="card p-5">
          <p className="label mb-4">分析參數</p>
          <SettingsPanel settings={settings} setSettings={setSettings} compact />
        </div>
        <div className="card p-5">
          <p className="label mb-3 flex items-center gap-2"><Lightbulb size={14} className="text-amber-300" />拍攝建議</p>
          <ul className="space-y-2.5 text-sm text-slate-400">
            {TIPS.map((t) => (
              <li key={t} className="flex gap-2"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-volt" />{t}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  )
}
