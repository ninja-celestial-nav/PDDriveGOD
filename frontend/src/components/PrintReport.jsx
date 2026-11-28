import { forwardRef } from 'react'
import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart } from 'recharts'
import { SHORT_NAMES } from './score.js'

/** 報告版面（白底）：平時放在畫面外，供「匯出 PNG」截圖；列印時也會顯示。 */
const PrintReport = forwardRef(function PrintReport({ result: r }, ref) {
  const shots = r.shots?.length ? r.shots : [r]
  const data = r.metrics.map((m) => ({ name: SHORT_NAMES[m.key] || m.name, score: m.score ?? 0 }))
  const date = new Date().toLocaleString('zh-TW', { hour12: false })
  return (
    <div ref={ref} id="pbd-report" aria-hidden="true"
         className="fixed left-[-10000px] top-0 w-[820px] bg-white p-8 text-[12px] leading-relaxed text-slate-900 print:static print:w-auto print:p-2">
      <div className="mb-4 flex items-end justify-between border-b-2 border-slate-900 pb-2">
        <div>
          <h1 className="text-2xl font-bold">匹克球正手抽球 動作分析報告</h1>
          <p className="text-slate-600">PB Drive AI · {date}</p>
        </div>
        <div className="text-right">
          <div className="text-4xl font-bold">{r.total_score}<span className="text-base font-normal text-slate-500"> / 100</span></div>
          <div className="text-sm">等級 {r.grade} · {r.grade_label}</div>
        </div>
      </div>
      <table className="mb-4 w-full text-left">
        <tbody>
          <tr><th className="w-28 py-0.5 text-slate-500">影片</th><td>{r.filename || '—'}</td>
            <th className="w-28 text-slate-500">慣用手</th><td>{r.handedness === 'left' ? '左手' : '右手'}</td></tr>
          <tr><th className="py-0.5 text-slate-500">拍攝視角</th><td>{r.view === 'oblique' ? '斜側面' : '正側面'}</td>
            <th className="text-slate-500">分析</th><td>{shots.length} 拍 · {r.quality === 'fast' ? '快速' : '精準'}模式 · {r.fps} fps</td></tr>
          {r.consistency != null && (
            <tr><th className="py-0.5 text-slate-500">穩定度</th><td>{r.consistency} 分（標準差 {r.score_std}）</td>
              <th className="text-slate-500">各拍總分</th><td>{r.shot_totals?.join(' / ')}</td></tr>
          )}
        </tbody>
      </table>
      <div className="mb-4 flex items-start gap-6">
        <RadarChart width={300} height={240} data={data} outerRadius={85}>
          <PolarGrid stroke="#cbd5e1" />
          <PolarAngleAxis dataKey="name" tick={{ fill: '#0f172a', fontSize: 11 }} />
          <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
          <Radar dataKey="score" stroke="#4d7c0f" fill="#84cc16" fillOpacity={0.35} isAnimationActive={false} />
        </RadarChart>
        <div className="flex-1">
          <h2 className="mb-1 text-base font-bold">總評</h2>
          <p>{r.summary}</p>
        </div>
      </div>
      <h2 className="mb-2 text-base font-bold">五大指標</h2>
      <table className="w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-slate-400 text-slate-600">
            <th className="py-1 pr-2">指標</th><th className="pr-2">分數</th><th className="pr-2">量測</th><th className="pr-2">理想區間</th><th>教練建議</th>
          </tr>
        </thead>
        <tbody>
          {r.metrics.map((m) => (
            <tr key={m.key} className="break-inside-avoid border-b border-slate-200 align-top">
              <td className="py-1.5 pr-2 font-semibold">{m.name}<div className="text-[10px] font-normal text-slate-500">權重 {Math.round(m.weight * 100)}%</div></td>
              <td className="pr-2 text-lg font-bold">{m.score ?? '—'}</td>
              <td className="pr-2">{m.measured}</td>
              <td className="pr-2 text-slate-600">{m.ideal}</td>
              <td>{m.feedback.map((f, i) => <p key={i}>• {f}</p>)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {shots.length > 1 && (
        <>
          <h2 className="mb-2 mt-4 text-base font-bold">各拍明細</h2>
          <table className="w-full border-collapse text-left">
            <thead><tr className="border-b border-slate-400 text-slate-600"><th className="py-1">拍</th><th>擊球幀</th><th>總分</th>
              {r.metrics.map((m) => <th key={m.key}>{SHORT_NAMES[m.key]}</th>)}</tr></thead>
            <tbody>
              {shots.map((s, i) => (
                <tr key={i} className="border-b border-slate-200">
                  <td className="py-1">第 {i + 1} 拍</td><td>#{s.contact_frame}</td><td className="font-bold">{s.total_score}</td>
                  {s.metrics.map((m) => <td key={m.key}>{m.score ?? '—'}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      <p className="mt-6 text-[10px] text-slate-500">本報告由 YOLO11 Pose 骨架追蹤自動產生，2D 影像量測會受拍攝角度影響，評分僅供練習參考。</p>
    </div>
  )
})

export default PrintReport
