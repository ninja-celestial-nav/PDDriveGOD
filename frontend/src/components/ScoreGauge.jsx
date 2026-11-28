import { scoreTone } from './score.js'

export default function ScoreGauge({ score, grade, label }) {
  const r = 70
  const c = 2 * Math.PI * r
  const arc = 0.75 // 270° 儀表
  const tone = scoreTone(score)
  const dash = c * arc * (score / 100)
  return (
    <div className="flex flex-col items-center">
    <div className="relative h-48 w-48">
      <svg viewBox="0 0 180 180" className="h-full w-full -rotate-[225deg]">
        <circle cx="90" cy="90" r={r} fill="none" stroke="#1f2735" strokeWidth="14" strokeLinecap="round"
                strokeDasharray={`${c * arc} ${c}`} />
        <circle cx="90" cy="90" r={r} fill="none" stroke={tone.hex} strokeWidth="14" strokeLinecap="round"
                strokeDasharray={`${dash} ${c}`} style={{ filter: `drop-shadow(0 0 8px ${tone.hex}88)`, transition: 'stroke-dasharray 1s ease' }} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="num font-mono text-5xl font-bold text-white">{score}</span>
        <span className="text-xs text-slate-500">總分 / 100</span>
      </div>
    </div>
    <span className={`-mt-4 rounded-full px-3 py-1 text-xs font-semibold ring-1 ${tone.text} ${tone.ring}`}>
      等級 {grade} · {label}
    </span>
    </div>
  )
}
