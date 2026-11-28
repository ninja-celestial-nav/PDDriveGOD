import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from 'recharts'
import { SHORT_NAMES } from './score.js'

export default function RadarPanel({ metrics }) {
  const data = metrics.map((m) => ({ name: SHORT_NAMES[m.key] || m.name, score: m.score ?? 0, ideal: 100 }))
  return (
    <div className="h-64 w-full">
      <ResponsiveContainer>
        <RadarChart data={data} outerRadius="72%">
          <PolarGrid stroke="#2b3547" />
          <PolarAngleAxis dataKey="name" tick={{ fill: '#cbd5e1', fontSize: 12 }} />
          <PolarRadiusAxis domain={[0, 100]} tickCount={5} tick={false} axisLine={false} />
          <Radar name="理想" dataKey="ideal" stroke="#334155" fill="transparent" strokeDasharray="4 4" />
          <Radar name="你的分數" dataKey="score" stroke="#c6f432" fill="#c6f432" fillOpacity={0.25} strokeWidth={2}
                 dot={{ r: 3, fill: '#c6f432' }} />
          <Tooltip
            contentStyle={{ background: '#10151e', border: '1px solid rgba(255,255,255,.1)', borderRadius: 12, fontSize: 12 }}
            formatter={(v, n) => (n === '理想' ? null : [`${v} 分`, n])}
          />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  )
}
