import { Upload, Crosshair, BarChart3 } from 'lucide-react'

const STEPS = [
  { id: 'upload', label: '上傳影片', icon: Upload },
  { id: 'contact', label: '鎖定擊球瞬間', icon: Crosshair },
  { id: 'result', label: '分析報告', icon: BarChart3 },
]

export default function Stepper({ step, onJump, hasResult, hasVideo }) {
  const idx = STEPS.findIndex((s) => s.id === step)
  return (
    <ol className="my-6 flex items-center gap-2 sm:gap-4">
      {STEPS.map((s, i) => {
        const Icon = s.icon
        const active = i === idx
        const done = i < idx
        const clickable = (s.id === 'result' && hasResult) || (s.id === 'contact' && hasVideo) || (s.id === 'upload' && idx > 0)
        return (
          <li key={s.id} className="flex flex-1 items-center gap-2 sm:gap-4">
            <button
              disabled={!clickable}
              onClick={() => onJump(s.id)}
              className={`flex items-center gap-2 rounded-full px-3 py-1.5 text-sm transition ${
                active ? 'bg-volt/10 text-volt ring-1 ring-volt/40' : done ? 'text-slate-300 hover:text-white' : 'text-slate-600'
              }`}
            >
              <Icon size={16} />
              <span className="hidden sm:inline">{s.label}</span>
              <span className="sm:hidden">{i + 1}</span>
            </button>
            {i < STEPS.length - 1 && <div className={`h-px flex-1 ${done ? 'bg-volt/40' : 'bg-white/10'}`} />}
          </li>
        )
      })}
    </ol>
  )
}
