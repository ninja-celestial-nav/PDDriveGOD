import { useMemo, useState } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const GROUPS = {
  angles: {
    label: '關節角度',
    unit: '°',
    lines: [
      { key: 'elbow', name: '慣用手肘', color: '#c6f432' },
      { key: 'knee_dominant', name: '慣用側膝', color: '#22d3ee' },
      { key: 'knee_other', name: '對側膝', color: '#a78bfa' },
    ],
  },
  rotation: {
    label: '髖肩轉動',
    unit: '°',
    lines: [
      { key: 'hip_rot', name: '髖部轉角', color: '#22d3ee' },
      { key: 'shoulder_rot', name: '肩膀轉角', color: '#fcd34d' },
    ],
  },
  speed: {
    label: '手腕速度',
    unit: ' 軀幹長/秒',
    lines: [{ key: 'wrist_speed', name: '手腕速度', color: '#fb7185' }],
  },
}

/** 擊球前後時間序列；currentFrame 由影片同步，點擊圖表可跳到該幀。 */
export default function TimeSeriesChart({ series, currentFrame, onSeek, window: win }) {
  const [group, setGroup] = useState('angles')
  const g = GROUPS[group]
  const cur = useMemo(() => {
    if (currentFrame == null || !series?.length) return null
    let best = series[0]
    for (const p of series) if (Math.abs(p.frame - currentFrame) < Math.abs(best.frame - currentFrame)) best = p
    return Math.abs(best.frame - currentFrame) <= 2 ? best.t_ms : null
  }, [series, currentFrame])
  if (!series?.length) return null
  const winStart = series.find((p) => p.frame >= win?.start)?.t_ms
  const winEnd = [...series].reverse().find((p) => p.frame <= win?.end)?.t_ms

  return (
    <div className="card p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="label">動作時間序列</p>
          <p className="mt-1 text-xs text-slate-500">t = 0 為擊球瞬間；播放影片時白線同步移動，點擊圖表可跳到該幀。</p>
        </div>
        <div className="seg">
          {Object.entries(GROUPS).map(([k, v]) => (
            <button key={k} data-on={group === k} onClick={() => setGroup(k)} className="!py-1.5 text-xs">{v.label}</button>
          ))}
        </div>
      </div>
      <div className="h-64 w-full">
        <ResponsiveContainer>
          <LineChart data={series} margin={{ top: 8, right: 12, bottom: 4, left: -8 }}
                     onClick={(e) => e?.activePayload?.[0] && onSeek?.(e.activePayload[0].payload.frame)}>
            <CartesianGrid stroke="#1f2735" strokeDasharray="3 3" />
            <XAxis dataKey="t_ms" type="number" domain={['dataMin', 'dataMax']} tick={{ fill: '#64748b', fontSize: 11 }}
                   tickFormatter={(v) => `${v}ms`} />
            <YAxis tick={{ fill: '#64748b', fontSize: 11 }} width={44} />
            {winStart != null && winEnd != null && (
              <ReferenceArea x1={winStart} x2={winEnd} fill="#22d3ee" fillOpacity={0.05} />
            )}
            <ReferenceLine x={0} stroke="#fcd34d" strokeDasharray="4 4" label={{ value: '擊球', fill: '#fcd34d', fontSize: 11, position: 'top' }} />
            {cur != null && <ReferenceLine x={cur} stroke="#ffffff" strokeWidth={1.5} />}
            <Tooltip contentStyle={{ background: '#10151e', border: '1px solid rgba(255,255,255,.1)', borderRadius: 12, fontSize: 12 }}
                     labelFormatter={(v) => `t = ${v} ms`} formatter={(v, n) => [`${v}${g.unit}`, n]} />
            {g.lines.map((l) => (
              <Line key={l.key} dataKey={l.key} name={l.name} stroke={l.color} dot={false} strokeWidth={2} connectNulls isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-400">
        {g.lines.map((l) => (
          <span key={l.key} className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded" style={{ background: l.color }} />{l.name}</span>
        ))}
      </div>
    </div>
  )
}
