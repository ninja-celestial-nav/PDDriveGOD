import { useEffect, useMemo, useState } from 'react'
import { GitCompareArrows, Loader2, Star, AlertCircle, Info } from 'lucide-react'
import { cancelJob, listHistory, startCompare, waitJob } from '../api.js'
import VideoPlayer from './VideoPlayer.jsx'
import ProgressPanel from './ProgressPanel.jsx'
import { scoreTone } from './score.js'

const fmt = (ts) => new Date(ts * 1000).toLocaleString('zh-TW', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false })

function Picker({ label, color, items, value, onChange, shot, setShot, shotsOf }) {
  const n = shotsOf(value)
  return (
    <div className="card p-5">
      <p className={`label mb-3 ${color}`}>{label}</p>
      <select value={value || ''} onChange={(e) => { onChange(e.target.value); setShot(0) }}
              className="w-full rounded-xl border border-white/10 bg-ink-850 px-3 py-2 text-sm text-slate-200">
        <option value="" disabled>選擇一筆分析紀錄</option>
        {[...items].reverse().map((h) => (
          <option key={h.id} value={h.id}>
            {h.is_demo ? '★ ' : ''}{fmt(h.created)}・{h.filename}・{Math.round(h.total_score)} 分{h.n_shots > 1 ? `（${h.n_shots} 拍）` : ''}
          </option>
        ))}
      </select>
      {n > 1 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {Array.from({ length: n }, (_, i) => (
            <button key={i} onClick={() => setShot(i)}
                    className={`rounded-lg border px-2.5 py-1 text-xs ${shot === i ? 'border-white/40 bg-white/10 text-white' : 'border-white/10 text-slate-400'}`}>
              第 {i + 1} 拍
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export default function CompareView({ seed }) {
  const [items, setItems] = useState(null)
  const [a, setA] = useState(seed?.a || '')
  const [b, setB] = useState('')
  const [sa, setSa] = useState(0)
  const [sb, setSb] = useState(0)
  const [job, setJob] = useState(null)
  const [res, setRes] = useState(null)
  const [error, setError] = useState('')
  const [nShots, setNShots] = useState({})

  useEffect(() => {
    listHistory().then((h) => {
      setItems(h.items)
      setNShots(Object.fromEntries(h.items.map((x) => [x.id, x.n_shots])))
      const demo = h.items.find((x) => x.is_demo && x.id !== (seed?.a || ''))
      if (demo) setB(demo.id)
      if (!seed?.a) {
        const mine = [...h.items].reverse().find((x) => !x.is_demo)
        if (mine) setA(mine.id)
      }
    }).catch((e) => setError(e.message))
  }, [seed])

  const shotsOf = useMemo(() => (id) => nShots[id] || 1, [nShots])

  async function run() {
    setError(''); setRes(null)
    try {
      const j = await startCompare({ a, b, shot_a: sa, shot_b: sb })
      setJob(j)
      setRes(await waitJob(j.id, setJob))
    } catch (e) { if (e.message !== '已取消') setError(e.message) } finally { setJob(null) }
  }

  if (!items) return <div className="card mt-6 flex items-center gap-2 p-6 text-slate-400"><Loader2 className="animate-spin" size={18} />載入中…</div>
  if (items.length < 2) {
    return (
      <div className="card mt-6 flex items-start gap-3 p-6 text-sm text-slate-400">
        <Info size={18} className="mt-0.5 shrink-0 text-aqua" />
        至少需要兩筆分析紀錄才能對照。建議先上傳一段教練或標準動作影片完成分析，到「歷史與進步」按 ★ 設為示範，再分析自己的影片來對照。
      </div>
    )
  }

  return (
    <div className="space-y-6 pt-6">
      <div className="grid gap-4 lg:grid-cols-[1fr_1fr_auto]">
        <Picker label="你的揮拍" color="!text-volt" items={items} value={a} onChange={setA} shot={sa} setShot={setSa} shotsOf={shotsOf} />
        <Picker label="示範／對照" color="!text-orange-300" items={items} value={b} onChange={setB} shot={sb} setShot={setSb} shotsOf={shotsOf} />
        <div className="flex flex-col justify-end gap-2">
          <button className="btn-primary h-12 px-6" disabled={!a || !b || a === b && sa === sb || !!job} onClick={run}>
            <GitCompareArrows size={18} />產生對照影片
          </button>
          {!items.some((x) => x.is_demo) && (
            <p className="flex max-w-[220px] items-center gap-1 text-[11px] text-slate-500"><Star size={12} />可在歷史頁把教練影片設為示範</p>
          )}
        </div>
      </div>

      {job && <ProgressPanel job={job} title="對照影片" onCancel={() => cancelJob(job.id)} />}
      {error && <div className="flex items-center gap-2 rounded-xl bg-rose-500/10 p-3 text-sm text-rose-300"><AlertCircle size={16} />{error}</div>}

      {res && (
        <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]" data-testid="compare-result">
          <VideoPlayer src={res.video_url} fps={30} contactFrame={24} downloadName="compare.mp4" />
          <div className="card p-5">
            <p className="label mb-1">分數差異</p>
            <p className="mb-4 text-xs text-slate-500">
              <span className="text-volt">你 {res.a.total}</span> vs <span className="text-orange-300">{res.b.is_demo ? '示範' : '對照'} {res.b.total}</span>
              ・影片三欄：你／骨架疊圖（綠＝你、橘＝示範，已對齊擊球幀）／示範
            </p>
            <ul className="space-y-4">
              {res.diff.map((d) => (
                <li key={d.key}>
                  <div className="mb-1 flex items-center justify-between text-sm">
                    <span className="text-slate-200">{d.name}</span>
                    <span className={`num font-mono text-xs ${d.diff == null ? 'text-slate-500' : d.diff >= 0 ? 'text-volt' : 'text-rose-400'}`}>
                      {d.diff == null ? '—' : `${d.diff >= 0 ? '+' : ''}${d.diff}`}
                    </span>
                  </div>
                  {[['a', 'bg-volt', d.a, d.a_measured], ['b', 'bg-orange-300', d.b, d.b_measured]].map(([k, bg, v, meas]) => (
                    <div key={k} className="mb-1 flex items-center gap-2">
                      <div className="h-2 flex-1 overflow-hidden rounded-full bg-ink-700">
                        <div className={`h-full rounded-full ${bg}`} style={{ width: `${v ?? 0}%` }} />
                      </div>
                      <span className={`num w-8 text-right font-mono text-xs ${scoreTone(v).text}`}>{v ?? '—'}</span>
                      <span className="w-40 truncate text-[11px] text-slate-500" title={meas}>{meas}</span>
                    </div>
                  ))}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  )
}

