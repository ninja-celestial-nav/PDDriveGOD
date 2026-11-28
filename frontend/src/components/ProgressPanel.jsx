import { Loader2, Download, ScanLine, Calculator, Film, Crosshair, Microscope, X } from 'lucide-react'

const STAGES = {
  queued: { icon: Loader2, label: '排隊中' },
  model: { icon: Download, label: '準備 AI 模型' },
  pose: { icon: ScanLine, label: '骨架追蹤' },
  shots: { icon: Crosshair, label: '擊球切段與球軌跡定位' },
  pose2: { icon: Microscope, label: '精準模型分析擊球區段' },
  score: { icon: Calculator, label: '生物力學評分' },
  render: { icon: Film, label: '輸出影片' },
  done: { icon: Film, label: '完成' },
}

export default function ProgressPanel({ job, title = '分析中', onCancel }) {
  if (!job) return null
  const st = STAGES[job.stage] || STAGES.queued
  const Icon = st.icon
  const pct = Math.round((job.progress || 0) * 100)
  return (
    <div className="card p-5" data-testid="progress">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-medium text-white">
          <Icon size={18} className={`text-volt ${job.stage === 'queued' ? 'animate-spin' : ''}`} />
          {title}・{st.label}
        </div>
        <div className="flex items-center gap-2">
          <span className="num font-mono text-sm text-volt">{pct}%</span>
          {onCancel && (
            <button className="rounded-lg p-1 text-slate-400 hover:bg-white/10 hover:text-white" onClick={onCancel} title="取消">
              <X size={16} />
            </button>
          )}
        </div>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-ink-700">
        <div className="h-full rounded-full bg-gradient-to-r from-aqua to-volt transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-3 text-xs text-slate-400">{job.message}</p>
      {job.stage === 'model' && (
        <p className="mt-1 text-xs text-slate-500">首次使用需下載模型（約 20–40 MB），之後會直接使用本機檔案。</p>
      )}
    </div>
  )
}
