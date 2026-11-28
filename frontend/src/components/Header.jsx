import { useEffect, useState } from 'react'
import { Activity, Cpu, Download, CheckCircle2, AlertTriangle, ScanLine, History, GitCompareArrows } from 'lucide-react'
import { getModelStatus } from '../api.js'

const TABS = [
  { id: 'analyze', label: '動作分析', icon: ScanLine },
  { id: 'history', label: '歷史與進步', icon: History },
  { id: 'compare', label: '對照示範', icon: GitCompareArrows },
]

export default function Header({ tab, setTab }) {
  const [model, setModel] = useState(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    let alive = true
    const tick = () =>
      getModelStatus()
        .then((m) => { if (alive) { setModel(m); setOffline(false) } })
        .catch(() => alive && setOffline(true))
    tick()
    const id = setInterval(tick, 4000)
    return () => { alive = false; clearInterval(id) }
  }, [])

  let badge
  if (offline) {
    badge = <span className="flex items-center gap-1.5 text-rose-400"><AlertTriangle size={14} />後端未連線</span>
  } else if (!model) {
    badge = <span className="text-slate-500">檢查模型中…</span>
  } else if (model.state === 'downloading') {
    badge = <span className="flex items-center gap-1.5 text-aqua"><Download size={14} className="animate-bounce" />下載模型 {Math.round(model.progress * 100)}%</span>
  } else if (model.state === 'ready' || model.state === 'loading') {
    badge = <span className="flex items-center gap-1.5 text-volt"><CheckCircle2 size={14} />模型已就緒</span>
  } else if (model.downloaded) {
    badge = <span className="flex items-center gap-1.5 text-slate-300"><Cpu size={14} />模型已下載（分析時載入）</span>
  } else {
    badge = <span className="flex items-center gap-1.5 text-amber-300"><Download size={14} />首次分析將自動下載模型</span>
  }

  return (
    <header className="sticky top-0 z-20 print:hidden border-b border-white/5 bg-ink-950/80 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-volt text-ink-950 shadow-glow">
            <Activity size={20} strokeWidth={2.5} />
          </div>
          <div>
            <h1 className="text-base font-bold tracking-wide text-white sm:text-lg">PB Drive AI</h1>
            <p className="text-[11px] text-slate-500 sm:text-xs">匹克球正手抽球 · 生物力學動作分析</p>
          </div>
        </div>
        <nav className="order-3 flex w-full gap-1 rounded-xl border border-white/10 bg-ink-900 p-1 md:order-none md:w-auto">
          {TABS.map((t) => {
            const Icon = t.icon
            return (
              <button key={t.id} onClick={() => setTab(t.id)}
                      className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-sm transition md:flex-none ${
                        tab === t.id ? 'bg-ink-700 text-white' : 'text-slate-400 hover:text-white'}`}>
                <Icon size={15} />{t.label}
              </button>
            )
          })}
        </nav>
        <div className="flex items-center gap-2 rounded-full border border-white/10 bg-ink-900 px-3 py-1.5 text-xs">
          <Cpu size={14} className="text-slate-500" />
          <span className="hidden text-slate-500 lg:inline">YOLO11 Pose</span>
          {badge}
        </div>
      </div>
    </header>
  )
}
