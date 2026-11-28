import { Footprints, RotateCw, Target, TrendingUp, BicepsFlexed, Ruler, Flag, MessageSquareQuote, ShieldCheck, ShieldAlert, Shield } from 'lucide-react'
import { scoreTone } from './score.js'

const ICONS = {
  lower_body: Footprints,
  kinetic_chain: RotateCw,
  contact_point: Target,
  low_to_high: TrendingUp,
  elbow_follow: BicepsFlexed,
}

const CONF = {
  high: { label: '可信度高', icon: ShieldCheck, cls: 'text-volt/80' },
  medium: { label: '可信度中', icon: Shield, cls: 'text-amber-300/80' },
  low: { label: '可信度低', icon: ShieldAlert, cls: 'text-rose-300' },
}

export default function MetricCard({ metric, index, priority }) {
  const conf = CONF[metric.confidence?.level] || CONF.high
  const ConfIcon = conf.icon
  const Icon = ICONS[metric.key] || Target
  const tone = scoreTone(metric.score)
  return (
    <article className={`card relative flex flex-col p-5 ${priority ? 'ring-1 ring-amber-300/40' : ''}`}>
      {priority && (
        <span className="absolute -top-2.5 right-4 rounded-full bg-amber-300 px-2 py-0.5 text-[11px] font-bold text-ink-950">優先改善</span>
      )}
      <header className="mb-4 flex items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-white/5 ring-1 ${tone.ring} ${tone.text}`}>
            <Icon size={20} />
          </div>
          <div>
            <p className="font-mono text-[11px] text-slate-500">0{index + 1} · 權重 {Math.round(metric.weight * 100)}%</p>
            <h3 className="font-semibold leading-tight text-white">{metric.name}</h3>
          </div>
        </div>
        <div className="text-right">
          <div className={`num font-mono text-3xl font-bold ${tone.text}`}>{metric.score ?? '—'}</div>
          <div className={`text-[11px] ${tone.text}`}>{tone.label}</div>
        </div>
      </header>

      <div className="mb-4 h-1.5 overflow-hidden rounded-full bg-ink-700">
        <div className={`h-full rounded-full ${tone.bg}`} style={{ width: `${metric.score ?? 0}%` }} />
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2 text-[11px]">
        <span className={`flex items-center gap-1 ${conf.cls}`}
              title={`使用到的關鍵點中有 ${Math.round((metric.confidence?.ratio ?? 1) * 100)}% 為直接偵測（其餘為補值推算）`}>
          <ConfIcon size={13} />{conf.label}（{Math.round((metric.confidence?.ratio ?? 1) * 100)}% 直接偵測）
        </span>
        {metric.per_shot?.length > 1 && (
          <span className="flex items-center gap-1 text-slate-500">
            各拍：{metric.per_shot.map((s, i) => <span key={i} className="num font-mono text-slate-300">{s ?? '—'}</span>)
              .reduce((a, b) => [a, ' / ', b])}
          </span>
        )}
      </div>

      <dl className="mb-4 space-y-2 text-sm">
        <div className="flex gap-2">
          <dt className="flex shrink-0 items-center gap-1.5 text-slate-500"><Ruler size={14} />量測</dt>
          <dd className="num text-slate-100">{metric.measured}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="flex shrink-0 items-center gap-1.5 text-slate-500"><Flag size={14} />理想</dt>
          <dd className="text-slate-300">{metric.ideal}</dd>
        </div>
      </dl>

      <div className="mt-auto rounded-xl bg-ink-850 p-3">
        <p className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-400">
          <MessageSquareQuote size={14} className="text-volt" />教練建議
        </p>
        <ul className="space-y-2 text-sm leading-relaxed text-slate-300">
          {metric.feedback.map((f, i) => <li key={i}>{f}</li>)}
        </ul>
      </div>
    </article>
  )
}
